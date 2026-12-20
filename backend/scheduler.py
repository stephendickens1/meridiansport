"""Stateful priority-decay slide scheduler.

Score = base_weight * live_multiplier * drama_multiplier * recency_decay

Rules
- Cooldown: a league may not repeat within the last 5 slides if it has live games, 12 if quiet.
- Super Chats preempt everything: current slide is cut to <=5s, then a 90s deep dive runs.
- Free !team / !player requests: at most one drained every 4 slides.
- Every 12th slide: Tier 4 wildcard league.
- Every 6th slide with an empty request queue: automatic Team or Player deep dive.
"""
from __future__ import annotations

import asyncio
import itertools
import logging
import math
import zlib
import os
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from . import deepdive
from .db import Repo
from .hub import Hub
from .providers import LeagueSnapshot, LiveProvider

log = logging.getLogger("sports_desk.scheduler")

LEAGUE_SECONDS = int(os.environ.get("LEAGUE_SLIDE_SECONDS", "60"))
DEEP_DIVE_SECONDS = int(os.environ.get("DEEP_DIVE_SECONDS", "60"))
SUPERCHAT_SECONDS = 90
PAGE_SECONDS = 30
FIXTURES_PER_PAGE = 6
PREEMPT_MAX_REMAINING = 5.0
FREE_DRAIN_EVERY = 4
COOLDOWN_LIVE, COOLDOWN_QUIET = 5, 12
FREE_QUEUE_MAX = 25
CLOSE_MARGIN = {"soccer": 1, "nfl": 8, "cfl": 8, "nba": 6, "mlb": 2, "nhl": 1, "rugby": 7, "cricket": 15}


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


@dataclass
class Request:
    entity_type: str     # team | player
    entity_id: int
    display_name: str    # canonical DB name, never raw chat text
    superchat: Optional[dict] = None


@dataclass
class SlideState:
    slide_id: int
    slide_type: str                     # league | team_deep_dive | player_deep_dive
    duration_sec: float
    started_at: datetime
    ends_at: datetime
    payload: dict
    league_id: Optional[int] = None
    meta: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"slide_id": self.slide_id, "slide_type": self.slide_type, "duration_sec": self.duration_sec,
                "started_at_utc": _iso(self.started_at), "ends_at_utc": _iso(self.ends_at),
                "payload": self.payload, "meta": self.meta}


class Scheduler:
    def __init__(self, repo: Repo, provider: LiveProvider, hub: Hub):
        self.repo, self.provider, self.hub = repo, provider, hub
        self.leagues: dict[int, dict] = {}
        self.slide_index = 0
        self.history: deque[Optional[int]] = deque(maxlen=50)   # league_id per slide (None = deep dive)
        self.last_shown: dict[int, int] = {}                       # league_id -> slide index
        self.free_queue: deque[Request] = deque()
        self.super_queue: deque[Request] = deque()
        self.last_free_drain = -FREE_DRAIN_EVERY
        self.current: Optional[SlideState] = None
        self.banner: Optional[dict] = None
        self._auto_cycle = itertools.count()
        self._wake = asyncio.Event()
        self._task: Optional[asyncio.Task] = None
        self._teams: list[dict] = []
        self._players: list[dict] = []
        self._dive_log: deque[tuple[str, int]] = deque(maxlen=20)
        self._tele_hist: deque = deque(maxlen=24)
        self.on_new_slide = None          # callback(slide_dict): the presenter desk writes its script here
        self.on_moment = None             # callback(kind, data): goals on air and Super Chats -> the desk reacts

    async def start(self) -> None:
        self.leagues = {lg["id"]: lg for lg in await self.repo.leagues()}
        self._teams = await self.repo.teams()
        self._players = await self.repo.players()
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()

    # ---------------------------------------------------------------- scoring
    def _drama(self, snap: LeagueSnapshot, sport: str) -> float:
        margin = CLOSE_MARGIN.get(sport, 1)
        d = 1.0
        for f in snap.live:
            close = abs(f.home_score - f.away_score) <= margin
            if close:
                d += 0.1
                if f.progress >= 0.8:
                    d += 0.25
        return min(d, 2.5)

    def score_league(self, lid: int) -> tuple[float, dict]:
        lg = self.leagues[lid]
        snap = self.provider.snapshot(lid)
        if not snap or not snap.has_content:
            return 0.0, {}
        n_live = len(snap.live)
        live_mult = 3.0 + 0.15 * min(n_live, 6) if n_live else (1.2 if any(f.status == "final" for f in snap.fixtures) else 0.6)
        drama = self._drama(snap, lg["sport"])
        since = self.slide_index - self.last_shown[lid] if lid in self.last_shown else None
        recency = 1.0 if since is None else 1 - math.exp(-since / 6)
        score = lg["base_weight"] * live_mult * drama * recency
        return score, {"live_mult": round(live_mult, 2), "drama": round(drama, 2), "recency": round(recency, 3),
                       "n_live": n_live}

    def _in_cooldown(self, lid: int, has_live: bool) -> bool:
        window = COOLDOWN_LIVE if has_live else COOLDOWN_QUIET
        return lid in list(self.history)[-window:]

    def ranked_leagues(self, tier: Optional[str] = None) -> list[tuple[float, int, dict]]:
        out = []
        for lid in self.provider.active_league_ids():
            if lid not in self.leagues or (tier and self.leagues[lid]["tier"] != tier):
                continue
            s, parts = self.score_league(lid)
            if s <= 0:
                continue
            if self._in_cooldown(lid, parts.get("n_live", 0) > 0):
                continue
            out.append((s, lid, parts))
        out.sort(key=lambda x: (-x[0], x[1]))   # deterministic tie-break
        return out

    # ------------------------------------------------------------ slide build
    def league_payload(self, lid: int) -> dict:
        lg = self.leagues[lid]
        snap = self.provider.snapshot(lid) or LeagueSnapshot(league_id=lid)
        st = snap.standings
        top = [r.__dict__ for r in st[:5]]
        bottom = [r.__dict__ for r in st[-3:]] if len(st) > 8 else []
        return {
            # tier is an internal scheduler weight: never sent to the broadcast page
            "league": {k: lg[k] for k in ("id", "name", "sport", "country_codes", "center_lat", "center_lng", "zoom")},
            "sport": lg["sport"],
            "fixtures": [f.to_dict() for f in snap.fixtures],
            "page_size": FIXTURES_PER_PAGE,
            "page_seconds": PAGE_SECONDS,
            "standings_top": top,
            "standings_bottom": bottom,
            "live_count": len(snap.live),
            "nodes": self._fixture_nodes(lg, snap),
        }

    def _fixture_nodes(self, lg: dict, snap: LeagueSnapshot) -> list[dict]:
        """Radar node per fixture: seeded stadium coords, else a stable pseudo-position near the league centre."""
        teams = {t["id"]: t for t in self._teams}
        spread = 18 / 2 ** max(lg["zoom"] - 2, 0)
        out = []
        for f in snap.fixtures[:18]:
            t = teams.get(f.home_team_id) if f.home_team_id else None
            if t and t["stadium_lat"] is not None:
                lat, lng, place = t["stadium_lat"], t["stadium_lng"], t["stadium_name"]
            else:
                h = zlib.crc32(f.home.encode())
                lat = lg["center_lat"] + ((h & 0xFFFF) / 0xFFFF - 0.5) * spread
                lng = lg["center_lng"] + (((h >> 16) & 0xFFFF) / 0xFFFF - 0.5) * spread * 1.4
                place = f.home
            tag = f.clock if f.status != "scheduled" else "KO " + f.kickoff_utc[11:16]
            out.append({"lat": lat, "lng": lng, "status": f.status, "label": f"{place} • {tag}"})
        return out

    async def telemetry(self) -> dict:
        by_sport: dict[str, int] = {}
        active, countries, busiest = 0, set(), (0, None)
        for lid in self.provider.active_league_ids():
            lg = self.leagues.get(lid)
            snap = self.provider.snapshot(lid)
            if not lg or not snap:
                continue
            n = len(snap.live)
            if n:
                active += 1
                countries.update(c.split("-")[0] for c in lg["country_codes"])
                by_sport[lg["sport"]] = by_sport.get(lg["sport"], 0) + n
                if n > busiest[0]:
                    busiest = (n, lg["name"])
        total = sum(by_sport.values())
        queue = list(self.super_queue) + list(self.free_queue)
        now = datetime.now(timezone.utc)
        if not self._tele_hist or (now - self._tele_hist[-1][0]).total_seconds() >= 5:
            self._tele_hist.append((now, total, active, len(queue)))
        lb = await self.repo.leaderboard(5)
        recent = await self.repo.recent_superchats(10)
        return {
            "live_total": total, "live_by_sport": dict(sorted(by_sport.items(), key=lambda kv: -kv[1])),
            "active_leagues": active, "countries": len(countries),
            "busiest": {"league": busiest[1], "live": busiest[0]} if busiest[1] else None,
            "top_superchat": lb[0] if lb else None, "recent_superchats": recent,
            "queue_len": len(queue), "queue_next": queue[0].display_name if queue else None,
            "slide_remaining": max(0, round((self.current.ends_at - now).total_seconds())) if self.current else 0,
            "hist_live": [h[1] for h in self._tele_hist], "hist_active": [h[2] for h in self._tele_hist],
            "hist_queue": [h[3] for h in self._tele_hist],
        }

    async def _deep_dive(self, req: Request, duration: float) -> Optional[SlideState]:
        if req.entity_type == "team":
            payload = await deepdive.team_payload(self.repo, self.provider, req.entity_id)
            kind = "team_deep_dive"
        else:
            payload = await deepdive.player_payload(self.repo, self.provider, req.entity_id)
            kind = "player_deep_dive"
        if not payload:
            return None
        if req.superchat:
            payload["superchat"] = req.superchat
        now = datetime.now(timezone.utc)
        return SlideState(0, kind, duration, now, now + timedelta(seconds=duration), payload,
                          meta={"reason": "superchat" if req.superchat else "request"})

    def _auto_request(self) -> Request:
        """Rotate through dossiers, preferring teams that are playing right now."""
        for t in self._teams:
            ctx = self.provider.team_context(t["id"], t["name"], t["league_id"])
            if ctx.live_fixture and ("team", t["id"]) not in self._recent_dives:
                return Request("team", t["id"], t["name"])
        n = next(self._auto_cycle)
        pool = [("team", t) for t in self._teams] + [("player", p) for p in self._players]
        pool.sort(key=lambda x: (x[0], x[1]["id"]))
        kind, ent = pool[(n * 7) % len(pool)]   # stride through the pool deterministically
        return Request(kind, ent["id"], ent["name"])

    @property
    def _recent_dives(self) -> set:
        return set(list(self._dive_log)[-8:])

    async def _next_slide(self) -> SlideState:
        n = self.slide_index + 1
        slide: Optional[SlideState] = None
        reason = "priority"

        if self.super_queue:
            req = self.super_queue.popleft()
            slide = await self._deep_dive(req, SUPERCHAT_SECONDS)
            reason = "superchat"
        elif self.free_queue and n - self.last_free_drain >= FREE_DRAIN_EVERY:
            req = self.free_queue.popleft()
            self.last_free_drain = n
            slide = await self._deep_dive(req, DEEP_DIVE_SECONDS)
            reason = "chat_request"
        elif n % 12 == 0:
            ranked = self.ranked_leagues(tier="4")
            if ranked:
                slide = self._league_slide(ranked[0][1], ranked[0][2])
                reason = "tier4_wildcard"
        if slide is None and n % 6 == 0 and not self.free_queue:
            slide = await self._deep_dive(self._auto_request(), DEEP_DIVE_SECONDS)
            reason = "auto_deep_dive"
        if slide is None:
            ranked = self.ranked_leagues()
            if not ranked:  # everything on cooldown -> least recently shown league with content
                cands = [l for l in self.provider.active_league_ids()
                         if l in self.leagues and self.score_league(l)[0] > 0]
                if cands:
                    lid = min(cands, key=lambda l: (self.last_shown.get(l, -1), l))
                    ranked = [(0, lid, {})]
            if ranked:
                slide = self._league_slide(ranked[0][1], ranked[0][2])
            else:
                slide = await self._deep_dive(self._auto_request(), DEEP_DIVE_SECONDS)
                reason = "fallback_deep_dive"

        self.slide_index = n
        slide.slide_id = n
        slide.meta = {**slide.meta, "reason": reason, "slide_index": n}
        self.history.append(slide.league_id)
        if slide.league_id is not None:
            self.last_shown[slide.league_id] = n
        else:
            p = slide.payload
            self._dive_log.append((p["entity_type"], (p.get("team") or p.get("player"))["id"]))
        return slide

    def _league_slide(self, lid: int, parts: dict) -> SlideState:
        payload = self.league_payload(lid)
        pages = max(1, math.ceil(len(payload["fixtures"]) / FIXTURES_PER_PAGE))
        duration = max(LEAGUE_SECONDS, min(pages, 4) * PAGE_SECONDS)
        now = datetime.now(timezone.utc)
        return SlideState(0, "league", duration, now, now + timedelta(seconds=duration), payload, league_id=lid,
                          meta={"score_parts": parts})

    # ------------------------------------------------------------------- loop
    async def _run(self) -> None:
        refresh_at = 0.0
        while True:
            try:
                now = datetime.now(timezone.utc)
                if self.current is None or now >= self.current.ends_at:
                    self.current = await self._next_slide()
                    self.banner = None
                    await self.broadcast_slide()
                    if self.on_new_slide:
                        self.on_new_slide(self.current.to_dict())
                    refresh_at = 0.0
                else:
                    refresh_at += 0.25
                    if refresh_at >= 5:   # live score refresh without resetting the timer
                        refresh_at = 0
                        await self._refresh_payload()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("scheduler loop error")
                await asyncio.sleep(1)
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=0.25)
            except asyncio.TimeoutError:
                pass
            self._wake.clear()

    async def _refresh_payload(self) -> None:
        c = self.current
        if c.slide_type == "league":
            before = {f["id"]: (f["home_score"], f["away_score"]) for f in c.payload.get("fixtures", [])}
            c.payload = self.league_payload(c.league_id)
            if self.on_moment:                       # a goal in a game we're showing: a big moment for the desk
                for f in c.payload["fixtures"]:
                    old = before.get(f["id"])
                    if old and f["status"] == "live" and f["home_score"] + f["away_score"] > sum(old):
                        self.on_moment("goal", {"fixture": f, "league": c.payload["league"], "slide_id": c.slide_id,
                                                "home_scored": f["home_score"] > old[0]})
        else:
            p = c.payload
            fresh = await (deepdive.team_payload(self.repo, self.provider, p["team"]["id"]) if p["entity_type"] == "team"
                           else deepdive.player_payload(self.repo, self.provider, p["player"]["id"]))
            if fresh:
                if "superchat" in p:
                    fresh["superchat"] = p["superchat"]
                c.payload = fresh
        await self.hub.broadcast({"type": "slide_update", "slide_id": c.slide_id, "payload": c.payload,
                                  "telemetry": await self.telemetry(), "leaderboard": await self.repo.leaderboard(5)})

    async def broadcast_slide(self) -> None:
        await self.hub.broadcast(await self.state_message())

    async def state_message(self) -> dict:
        return {"type": "slide", "server_now_utc": _iso(datetime.now(timezone.utc)),
                "slide": self.current.to_dict() if self.current else None,
                "banner": self.banner, "leaderboard": await self.repo.leaderboard(5),
                "telemetry": await self.telemetry()}

    # ----------------------------------------------------------- chat inputs
    def enqueue_free(self, req: Request) -> dict[str, Any]:
        if any(r.entity_type == req.entity_type and r.entity_id == req.entity_id for r in self.free_queue):
            return {"queued": False, "reason": "already_queued"}
        if len(self.free_queue) >= FREE_QUEUE_MAX:
            return {"queued": False, "reason": "queue_full"}
        self.free_queue.append(req)
        return {"queued": True, "position": len(self.free_queue)}

    async def enqueue_superchat(self, req: Request) -> dict[str, Any]:
        self.super_queue.append(req)
        now = datetime.now(timezone.utc)
        # Never cut short a paid deep dive that is already playing; the new one queues behind it.
        if self.current and self.current.meta.get("reason") != "superchat":
            remaining = (self.current.ends_at - now).total_seconds()
            if remaining > PREEMPT_MAX_REMAINING:
                self.current.ends_at = now + timedelta(seconds=PREEMPT_MAX_REMAINING)
        self.banner = {"kind": "superchat_incoming", **req.superchat,
                       "entity_name": req.display_name, "entity_type": req.entity_type,
                       "starts_in_sec": max(0.0, (self.current.ends_at - now).total_seconds()) if self.current else 0}
        if self.on_moment:
            self.on_moment("superchat", {"author": req.superchat.get("author"), "amount_gbp": req.superchat.get("amount_gbp"),
                                         "entity": req.display_name})
        await self.hub.broadcast({"type": "superchat_incoming", "banner": self.banner,
                                  "ends_at_utc": _iso(self.current.ends_at) if self.current else None})
        await self.broadcast_slide()
        return {"queued": True, "position": len(self.super_queue)}

    async def skip(self) -> None:
        if self.current:
            self.current.ends_at = datetime.now(timezone.utc)
        self._wake.set()

    def debug(self) -> dict:
        ranked = self.ranked_leagues()[:10]
        return {"slide_index": self.slide_index,
                "current": self.current.to_dict()["slide_type"] if self.current else None,
                "free_queue": [r.display_name for r in self.free_queue],
                "super_queue": [r.display_name for r in self.super_queue],
                "history": list(self.history)[-12:],
                "top_candidates": [{"league": self.leagues[l]["name"], "score": round(s, 1), **p} for s, l, p in ranked]}
