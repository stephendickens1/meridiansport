"""LiveHybridProvider: real data, routed per league.

- ESPN (US sports + major football) for allowlisted leagues it has games for today (04:00 GMT manifest).
- TheSportsDB bulk live feed for global football and secondary leagues (needs THESPORTSDB_API_KEY).
- Only leagues in the SQLite allowlist with is_mens_verified = 1 are ever exposed.
Mock mode is selected separately with USE_MOCK_DATA=true (see make_provider).
"""
from __future__ import annotations

from typing import Optional

from .base import LeagueSnapshot, LiveProvider, TeamContext
from .espn import ESPNProvider
from .thesportsdb import TheSportsDBProvider


class LiveHybridProvider(LiveProvider):
    name = "live_hybrid"

    def __init__(self, leagues: list[dict], teams: list[dict]):
        mens = [lg for lg in leagues if lg.get("is_mens_verified") == 1]
        self.allow = {lg["id"] for lg in mens}
        self.espn = ESPNProvider(mens, teams)
        self.tsdb = TheSportsDBProvider(mens, teams)

    async def start(self) -> None:
        await self.espn.start()
        await self.tsdb.start()

    async def stop(self) -> None:
        await self.espn.stop()
        await self.tsdb.stop()

    def _for(self, lid: int) -> Optional[LiveProvider]:
        if lid not in self.allow:
            return None
        espn = self.espn.snapshot(lid) if lid in self.espn.manifest else None
        if espn and espn.has_content:
            return self.espn
        if self.tsdb.snapshot(lid):
            return self.tsdb
        return self.espn if lid in self.espn.manifest else None

    def active_league_ids(self) -> list[int]:
        ids = set(self.espn.active_league_ids()) | set(self.tsdb.active_league_ids())
        return sorted(ids & self.allow)

    def snapshot(self, league_id: int) -> Optional[LeagueSnapshot]:
        p = self._for(league_id)
        snap = p.snapshot(league_id) if p else None
        if snap and p is self.espn and not snap.standings:   # ESPN fixtures + TheSportsDB table if ESPN has none
            t = self.tsdb.snapshot(league_id)
            if t and t.standings:
                snap.standings = t.standings
        return snap

    def team_context(self, team_id: int, team_name: str, league_id: int) -> TeamContext:
        p = self._for(league_id)
        return p.team_context(team_id, team_name, league_id) if p else TeamContext()

    def debug_status(self) -> dict:
        return {"provider": self.name, "allowlisted_mens_leagues": len(self.allow),
                "espn": self.espn.debug_status(), "thesportsdb": self.tsdb.debug_status()}
