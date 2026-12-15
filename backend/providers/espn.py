"""ESPNProvider: polls ESPN's public site API for allowlisted leagues only.

Manifest: at start-up and every day at 04:00 GMT we probe each allowlisted league
(provider='espn') for events today; only leagues with games today are polled.
  scoreboard: https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/scoreboard?dates=YYYYMMDD
  standings:  https://site.api.espn.com/apis/v2/sports/{sport}/{league}/standings
"""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from rapidfuzz import fuzz

from .base import Fixture, LeagueSnapshot, LiveProvider, StandingRow, TeamContext

log = logging.getLogger("sports_desk.espn")

SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard"
STANDINGS = "https://site.api.espn.com/apis/v2/sports/{path}/standings"
POLL_SECONDS = float(os.environ.get("ESPN_POLL_SECONDS", "30"))
STANDINGS_SECONDS = float(os.environ.get("ESPN_STANDINGS_SECONDS", "900"))
MANIFEST_HOUR_UTC = 4


def _next_manifest_time(now: datetime) -> datetime:
    t = now.replace(hour=MANIFEST_HOUR_UTC, minute=0, second=0, microsecond=0)
    return t if t > now else t + timedelta(days=1)


class ESPNProvider(LiveProvider):
    name = "espn"

    def __init__(self, leagues: list[dict], teams: list[dict]):
        self.leagues = {lg["id"]: lg for lg in leagues if lg["provider"] == "espn" and lg["provider_league_id"]}
        self.teams_by_league: dict[int, list[dict]] = {}
        for t in teams:
            self.teams_by_league.setdefault(t["league_id"], []).append(t)
        self.manifest: set[int] = set()
        self.snapshots: dict[int, LeagueSnapshot] = {}
        self.form: dict[str, list[str]] = {}
        self.client: Optional[httpx.AsyncClient] = None
        self._tasks: list[asyncio.Task] = []
        self.last_error: Optional[str] = None

    async def start(self) -> None:
        self.client = httpx.AsyncClient(timeout=10, headers={"User-Agent": "sports-desk/1.0"})
        self._tasks = [asyncio.create_task(self._manifest_loop()), asyncio.create_task(self._poll_loop()),
                       asyncio.create_task(self._standings_loop())]

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        if self.client:
            await self.client.aclose()

    # ---------------------------------------------------------------- loops
    async def _manifest_loop(self) -> None:
        while True:
            await self.refresh_manifest()
            now = datetime.now(timezone.utc)
            await asyncio.sleep((_next_manifest_time(now) - now).total_seconds())

    async def refresh_manifest(self) -> None:
        today = datetime.now(timezone.utc).strftime("%Y%m%d")
        found: set[int] = set()
        sem = asyncio.Semaphore(6)

        async def probe(lid: int, lg: dict):
            async with sem:
                data = await self._get(SCOREBOARD.format(path=lg["provider_league_id"]), {"dates": today})
                if data and data.get("events"):
                    found.add(lid)
                    self.snapshots.setdefault(lid, LeagueSnapshot(league_id=lid)).fixtures = self._parse_events(lid, data)

        await asyncio.gather(*(probe(lid, lg) for lid, lg in self.leagues.items()))
        self.manifest = found
        log.info("ESPN manifest refreshed: %d leagues with games today", len(found))

    async def _poll_loop(self) -> None:
        await asyncio.sleep(5)
        while True:
            today = datetime.now(timezone.utc).strftime("%Y%m%d")
            for lid in list(self.manifest):
                data = await self._get(SCOREBOARD.format(path=self.leagues[lid]["provider_league_id"]), {"dates": today})
                if data is not None:
                    self.snapshots.setdefault(lid, LeagueSnapshot(league_id=lid)).fixtures = self._parse_events(lid, data)
            await asyncio.sleep(POLL_SECONDS)

    async def _standings_loop(self) -> None:
        await asyncio.sleep(10)
        while True:
            for lid in list(self.manifest):
                data = await self._get(STANDINGS.format(path=self.leagues[lid]["provider_league_id"]))
                if data is not None:
                    self.snapshots.setdefault(lid, LeagueSnapshot(league_id=lid)).standings = self._parse_standings(lid, data)
            await asyncio.sleep(STANDINGS_SECONDS)

    async def _get(self, url: str, params: Optional[dict] = None) -> Optional[dict]:
        try:
            r = await self.client.get(url, params=params)
            r.raise_for_status()
            return r.json()
        except Exception as e:  # network errors must never crash the stream
            self.last_error = f"{url}: {e}"
            log.warning("ESPN request failed: %s", self.last_error)
            return None

    # -------------------------------------------------------------- parsing
    def _match_team(self, lid: int, name: str) -> Optional[dict]:
        best, best_score = None, 0.0
        for t in self.teams_by_league.get(lid, []):
            for cand in [t["name"], *t["aliases"]]:
                s = fuzz.token_sort_ratio(name.lower(), cand.lower())
                if s > best_score:
                    best, best_score = t, s
        return best if best_score >= 88 else None

    def _parse_events(self, lid: int, data: dict) -> list[Fixture]:
        out = []
        for ev in data.get("events", []):
            try:
                comp = ev["competitions"][0]
                sides = {c["homeAway"]: c for c in comp["competitors"]}
                h, a = sides["home"], sides["away"]
                state = ev["status"]["type"]["state"]
                status = {"pre": "scheduled", "in": "live", "post": "final"}.get(state, "scheduled")
                hn, an = h["team"].get("displayName", "?"), a["team"].get("displayName", "?")
                ht, at = self._match_team(lid, hn), self._match_team(lid, an)
                fx = Fixture(id=f"espn-{ev['id']}", league_id=lid, home=hn, away=an,
                             home_score=int(float(h.get("score") or 0)), away_score=int(float(a.get("score") or 0)),
                             status=status, clock=ev["status"]["type"].get("shortDetail", ""),
                             kickoff_utc=ev.get("date", ""), progress=0.9 if status == "live" and ev["status"].get("period", 0) >= 4 else 0.5 if status == "live" else (1.0 if status == "final" else 0.0),
                             home_team_id=ht["id"] if ht else None, away_team_id=at["id"] if at else None,
                             home_code=h["team"].get("abbreviation", hn[:3].upper()), away_code=a["team"].get("abbreviation", an[:3].upper()))
                out.append(fx)
                for side, opp, team in ((h, a, hn), (a, h, an)):
                    if status == "final" and side.get("winner") is not None:
                        res = "W" if side.get("winner") else ("D" if fx.home_score == fx.away_score else "L")
                        self.form[team] = (self.form.get(team, []) + [res])[-5:]
            except (KeyError, IndexError, ValueError, TypeError):
                continue
        order = {"live": 0, "scheduled": 1, "final": 2}
        return sorted(out, key=lambda f: (order[f.status], f.kickoff_utc))

    def _parse_standings(self, lid: int, data: dict) -> list[StandingRow]:
        groups = data.get("children") or [data]
        entries = (groups[0].get("standings") or {}).get("entries", []) if groups else []
        rows = []
        for e in entries:
            stats = {s.get("name"): s.get("value") for s in e.get("stats", [])}
            name = e.get("team", {}).get("displayName", "?")
            t = self._match_team(lid, name)
            rows.append(StandingRow(pos=0, team=name, played=int(stats.get("gamesPlayed") or 0),
                                    points=int(stats.get("points") or stats.get("wins") or 0),
                                    team_id=t["id"] if t else None, code=e.get("team", {}).get("abbreviation", "")))
        rows.sort(key=lambda r: -r.points)
        for i, r in enumerate(rows):
            r.pos = i + 1
        return rows

    # --------------------------------------------------------------- public
    def active_league_ids(self) -> list[int]:
        return sorted(self.manifest)

    def snapshot(self, league_id: int) -> Optional[LeagueSnapshot]:
        return self.snapshots.get(league_id)

    def team_context(self, team_id: int, team_name: str, league_id: int) -> TeamContext:
        ctx = TeamContext(form=list(self.form.get(team_name, [])))
        snap = self.snapshots.get(league_id)
        if not snap:
            return ctx
        for f in snap.fixtures:
            if team_id in (f.home_team_id, f.away_team_id):
                if f.status == "live":
                    ctx.live_fixture = f
                elif f.status == "scheduled" and not ctx.next_fixture:
                    ctx.next_fixture = f
                else:
                    ctx.last_fixture = f
        for r in snap.standings:
            if r.team_id == team_id:
                ctx.rank = r.pos
        ctx.league_size = len(snap.standings) or None
        return ctx

    def debug_status(self) -> dict:
        return {"provider": self.name, "allowlisted": len(self.leagues), "manifest": sorted(self.manifest),
                "last_error": self.last_error}


class HybridProvider(LiveProvider):
    """ESPN for leagues ESPN covers today, mock for everything else."""
    name = "hybrid"

    def __init__(self, espn: ESPNProvider, mock):
        self.espn, self.mock = espn, mock

    async def start(self) -> None:
        await self.espn.start()
        await self.mock.start()

    async def stop(self) -> None:
        await self.espn.stop()
        await self.mock.stop()

    def _for(self, lid: int):
        return self.espn if lid in self.espn.manifest else self.mock

    def active_league_ids(self) -> list[int]:
        espn = set(self.espn.active_league_ids())
        return sorted(espn | {l for l in self.mock.active_league_ids() if l not in self.espn.leagues})

    def snapshot(self, league_id: int):
        return self._for(league_id).snapshot(league_id)

    def team_context(self, team_id, team_name, league_id):
        return self._for(league_id).team_context(team_id, team_name, league_id)

    def debug_status(self) -> dict:
        return {"provider": self.name, "espn": self.espn.debug_status(), "mock": self.mock.debug_status()}
