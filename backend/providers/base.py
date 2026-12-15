"""Data-provider interface. Every provider returns plain dicts so the scheduler/HUD stay provider-agnostic."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Optional


@dataclass
class Fixture:
    id: str
    league_id: int
    home: str
    away: str
    home_score: int = 0
    away_score: int = 0
    status: str = "scheduled"        # scheduled | live | final
    clock: str = ""                  # display clock e.g. "67'", "Q3 08:12"
    kickoff_utc: str = ""
    progress: float = 0.0            # 0..1, for drama scoring
    home_team_id: Optional[int] = None
    away_team_id: Optional[int] = None
    home_code: str = ""
    away_code: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class StandingRow:
    pos: int
    team: str
    played: int
    points: int
    team_id: Optional[int] = None
    code: str = ""


@dataclass
class LeagueSnapshot:
    league_id: int
    fixtures: list[Fixture] = field(default_factory=list)
    standings: list[StandingRow] = field(default_factory=list)

    @property
    def live(self) -> list[Fixture]:
        return [f for f in self.fixtures if f.status == "live"]

    @property
    def has_content(self) -> bool:
        return bool(self.fixtures or self.standings)


@dataclass
class TeamContext:
    live_fixture: Optional[Fixture] = None
    next_fixture: Optional[Fixture] = None
    last_fixture: Optional[Fixture] = None
    rank: Optional[int] = None
    league_size: Optional[int] = None
    form: list[str] = field(default_factory=list)   # most recent last: W/D/L


class LiveProvider(ABC):
    name = "base"

    @abstractmethod
    async def start(self) -> None: ...

    @abstractmethod
    async def stop(self) -> None: ...

    @abstractmethod
    def active_league_ids(self) -> list[int]:
        """Leagues with fixtures today (or standings worth showing)."""

    @abstractmethod
    def snapshot(self, league_id: int) -> Optional[LeagueSnapshot]: ...

    @abstractmethod
    def team_context(self, team_id: int, team_name: str, league_id: int) -> TeamContext: ...

    def debug_status(self) -> dict:
        return {"provider": self.name}
