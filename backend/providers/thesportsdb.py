"""TheSportsDBProvider: global football + secondary leagues from TheSportsDB (premium key).

- Live scores: ONE bulk request, GET /api/v2/json/livescore/all, every 120s (all sports' live matches).
- Standings: staggered background refreshes (v1 lookuptable), one league at a time.
- Every request goes through a token bucket capped below 1.5 req/s (<= 90/min), with exponential
  backoff on HTTP 429.
- Only leagues in the SQLite allowlist (is_mens_verified = 1) are kept; anything else in the bulk feed is dropped.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import time
from datetime import datetime, timezone
from typing import Optional

import httpx

from .base import Fixture, LeagueSnapshot, LiveProvider, StandingRow, TeamContext

log = logging.getLogger("sports_desk.thesportsdb")

V2 = "https://www.thesportsdb.com/api/v2/json"
V1 = "https://www.thesportsdb.com/api/v1/json"
LIVESCORE_SECONDS = 120
STANDINGS_CYCLE_SECONDS = 30 * 60
MAX_RPS = 1.4            # strictly below 1.5 req/s -> at most 84 req/min

# TheSportsDB idLeague -> our league name (allowlist). Names not listed fall back to an exact, normalised
# name match against the allowlist; anything still unmatched is dropped.
TSDB_LEAGUE_IDS = {
    "4328": "Premier League", "4329": "EFL Championship", "4330": "Scottish Premiership", "4331": "Bundesliga",
    "4332": "Serie A", "4334": "Ligue 1", "4335": "La Liga", "4336": "Greek Super League", "4337": "Eredivisie",
    "4338": "Belgian Pro League", "4339": "Süper Lig", "4340": "Danish Superliga", "4344": "Primeira Liga",
    "4346": "Major League Soccer", "4347": "Allsvenskan", "4350": "Liga MX", "4351": "Brasileirão Série A",
    "4356": "A-League Men", "4358": "Eliteserien", "4406": "Argentine Liga Profesional",
    "4380": "NHL", "4387": "NBA", "4391": "NFL", "4424": "MLB",
}
WOMENS = re.compile(r"\b(women|womens|women's|feminin\w*|femenin\w*|frauen|wsl|nwsl|ladies|girls|w-league)\b", re.I)
FINAL = {"FT", "AET", "PEN", "AP", "FINISHED", "MATCH FINISHED", "FINAL", "AOT", "AFTER OT"}
NOT_STARTED = {"NS", "NOT STARTED", "TBD", "SCHEDULED", "POSTPONED", "PST", "CANC"}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class RateLimiter:
    """Token bucket (MAX_RPS) + exponential backoff window after HTTP 429."""

    def __init__(self, rps: float = MAX_RPS):
        self.rps, self.tokens, self.updated = rps, 1.0, time.monotonic()
        self.backoff_until, self.backoff_sec = 0.0, 0.0
        self.sent: list[float] = []
        self.throttled = 0
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            while True:
                now = time.monotonic()
                if now < self.backoff_until:
                    await asyncio.sleep(self.backoff_until - now)
                    continue
                self.tokens = min(1.0, self.tokens + (now - self.updated) * self.rps)
                self.updated = now
                if self.tokens >= 1:
                    self.tokens -= 1
                    self.sent = [t for t in self.sent if now - t < 60] + [now]
                    return
                await asyncio.sleep((1 - self.tokens) / self.rps)

    def on_429(self, retry_after: Optional[str]) -> None:
        self.throttled += 1
        self.backoff_sec = min(300.0, max(2.0, self.backoff_sec * 2 or 2.0))
        wait = float(retry_after) if (retry_after or "").isdigit() else self.backoff_sec
        self.backoff_until = time.monotonic() + wait

    def on_success(self) -> None:
        self.backoff_sec = 0.0

    def status(self) -> dict:
        now = time.monotonic()
        used = len([t for t in self.sent if now - t < 60])
        cap = int(self.rps * 60)
        return {"max_rps": self.rps, "requests_last_60s": used, "headroom_per_min": max(0, cap - used),
                "throttled_429": self.throttled, "backing_off_sec": round(max(0.0, self.backoff_until - now), 1)}


class TheSportsDBProvider(LiveProvider):
    name = "thesportsdb"

    def __init__(self, leagues: list[dict], teams: list[dict], api_key: Optional[str] = None):
        self.api_key = api_key or os.environ.get("THESPORTSDB_API_KEY", "")
        self.allow = {lg["id"]: lg for lg in leagues if lg.get("is_mens_verified") == 1}
        self.by_name = {_norm(lg["name"]): lid for lid, lg in self.allow.items()}
        self.name_to_lid = {n: lid for lid, lg in self.allow.items() for n in [lg["name"]]}
        self.tsdb_to_lid = {k: self.name_to_lid[v] for k, v in TSDB_LEAGUE_IDS.items() if v in self.name_to_lid}
        self.teams_by_league: dict[int, list[dict]] = {}
        for t in teams:
            self.teams_by_league.setdefault(t["league_id"], []).append(t)
        self.fixtures: dict[int, list[Fixture]] = {}
        self.standings: dict[int, list[StandingRow]] = {}
        self.seasons: dict[str, str] = {}
        self.limiter = RateLimiter()
        self.client: Optional[httpx.AsyncClient] = None
        self._tasks: list[asyncio.Task] = []
        self.last_livescore_at: Optional[str] = None
        self.last_standings_at: Optional[str] = None
        self.last_error: Optional[str] = None
        self.dropped_unlisted = 0

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    async def start(self) -> None:
        if not self.enabled:
            log.warning("TheSportsDB disabled: THESPORTSDB_API_KEY not set")
            return
        self.client = httpx.AsyncClient(timeout=15, headers={"X-API-KEY": self.api_key, "User-Agent": "meridian-sport/1.0"})
        self._tasks = [asyncio.create_task(self._livescore_loop()), asyncio.create_task(self._standings_loop())]

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        if self.client:
            await self.client.aclose()

    async def _get(self, url: str, params: Optional[dict] = None) -> Optional[dict]:
        for _ in range(5):
            await self.limiter.acquire()
            try:
                r = await self.client.get(url, params=params)
            except Exception as e:
                self.last_error = f"{url}: {e}"
                return None
            if r.status_code == 429:
                self.limiter.on_429(r.headers.get("Retry-After"))
                log.warning("TheSportsDB 429, backing off %.0fs", self.limiter.backoff_sec)
                continue
            if r.status_code >= 400:
                self.last_error = f"{url}: HTTP {r.status_code}"
                return None
            self.limiter.on_success()
            try:
                return r.json()
            except ValueError:
                return None
        return None

    # --------------------------------------------------------------- loops
    async def _livescore_loop(self) -> None:
        while True:
            data = await self._get(f"{V2}/livescore/all")
            if data is not None:
                self.ingest_livescore(data)
                self.last_livescore_at = _now_iso()
            await asyncio.sleep(LIVESCORE_SECONDS)

    async def _standings_loop(self) -> None:
        await asyncio.sleep(15)
        while True:
            ids = list(self.tsdb_to_lid.items())
            gap = STANDINGS_CYCLE_SECONDS / max(1, len(ids))   # staggered: spread one cycle over 30 min
            for tsdb_id, lid in ids:
                await self.refresh_standings(tsdb_id, lid)
                await asyncio.sleep(gap)

    async def refresh_standings(self, tsdb_id: str, lid: int) -> None:
        key = self.api_key
        if tsdb_id not in self.seasons:
            info = await self._get(f"{V1}/{key}/lookupleague.php", {"id": tsdb_id})
            league = ((info or {}).get("leagues") or [{}])[0]
            if league.get("strCurrentSeason"):
                self.seasons[tsdb_id] = league["strCurrentSeason"]
        season = self.seasons.get(tsdb_id)
        if not season:
            return
        data = await self._get(f"{V1}/{key}/lookuptable.php", {"l": tsdb_id, "s": season})
        if data and data.get("table"):
            self.standings[lid] = self.parse_table(lid, data["table"])
            self.last_standings_at = _now_iso()

    # ------------------------------------------------------------- parsing
    def resolve_league(self, ev: dict) -> Optional[int]:
        if WOMENS.search(ev.get("strLeague") or "") or WOMENS.search(ev.get("strHomeTeam") or ""):
            return None
        lid = self.tsdb_to_lid.get(str(ev.get("idLeague") or ""))
        if lid is None:
            lid = self.by_name.get(_norm(ev.get("strLeague") or ""))
        return lid if lid in self.allow else None

    def _team_id(self, lid: int, name: str) -> Optional[int]:
        n = _norm(name)
        for t in self.teams_by_league.get(lid, []):
            if n == _norm(t["name"]) or n in {_norm(a) for a in t["aliases"]}:
                return t["id"]
        return None

    def ingest_livescore(self, data: dict) -> None:
        events = data.get("livescore") or data.get("events") or []
        fresh: dict[int, list[Fixture]] = {}
        for ev in events:
            lid = self.resolve_league(ev)
            if lid is None:
                self.dropped_unlisted += 1
                continue
            status_raw = (ev.get("strStatus") or "").upper().strip()
            status = "final" if status_raw in FINAL else "scheduled" if status_raw in NOT_STARTED else "live"
            prog = (ev.get("strProgress") or "").strip()
            clock = "FT" if status == "final" else (f"{prog}'" if prog.isdigit() else prog or status_raw)
            minute = int(prog) if prog.isdigit() else 0
            home, away = ev.get("strHomeTeam") or "?", ev.get("strAwayTeam") or "?"
            fresh.setdefault(lid, []).append(Fixture(
                id=f"tsdb-{ev.get('idEvent')}", league_id=lid, home=home, away=away,
                home_score=int(ev.get("intHomeScore") or 0), away_score=int(ev.get("intAwayScore") or 0),
                status=status, clock=clock, progress=min(1.0, minute / 90) if minute else (1.0 if status == "final" else 0.5),
                kickoff_utc=f"{ev.get('dateEvent', '')}T{(ev.get('strEventTime') or '00:00:00')[:8]}Z",
                home_team_id=self._team_id(lid, home), away_team_id=self._team_id(lid, away),
                home_code=(ev.get("strHomeTeamShort") or home[:3]).upper(), away_code=(ev.get("strAwayTeamShort") or away[:3]).upper()))
        self.fixtures = fresh

    def parse_table(self, lid: int, rows: list[dict]) -> list[StandingRow]:
        out = [StandingRow(pos=int(r.get("intRank") or i + 1), team=r.get("strTeam") or "?", played=int(r.get("intPlayed") or 0),
                           points=int(r.get("intPoints") or 0), team_id=self._team_id(lid, r.get("strTeam") or ""))
               for i, r in enumerate(rows)]
        return sorted(out, key=lambda r: r.pos)

    # --------------------------------------------------------------- public
    def active_league_ids(self) -> list[int]:
        return sorted(self.fixtures)   # leagues with matches in the live feed

    def snapshot(self, league_id: int) -> Optional[LeagueSnapshot]:
        if league_id not in self.fixtures and league_id not in self.standings:
            return None
        return LeagueSnapshot(league_id=league_id, fixtures=list(self.fixtures.get(league_id, [])),
                              standings=list(self.standings.get(league_id, [])))

    def team_context(self, team_id: int, team_name: str, league_id: int) -> TeamContext:
        ctx = TeamContext()
        for f in self.fixtures.get(league_id, []):
            if team_id in (f.home_team_id, f.away_team_id):
                if f.status == "live":
                    ctx.live_fixture = f
                elif f.status == "scheduled":
                    ctx.next_fixture = ctx.next_fixture or f
                else:
                    ctx.last_fixture = f
        table = self.standings.get(league_id, [])
        ctx.rank = next((r.pos for r in table if r.team_id == team_id), None)
        ctx.league_size = len(table) or None
        return ctx

    def debug_status(self) -> dict:
        return {"provider": self.name, "enabled": self.enabled, "last_livescore_at": self.last_livescore_at,
                "last_standings_at": self.last_standings_at, "livescore_interval_sec": LIVESCORE_SECONDS,
                "leagues_live": len(self.fixtures), "leagues_with_standings": len(self.standings),
                "dropped_unlisted_events": self.dropped_unlisted, "rate_limit": self.limiter.status(),
                "last_error": self.last_error}
