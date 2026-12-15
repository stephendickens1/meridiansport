import os

from .base import Fixture, LeagueSnapshot, LiveProvider, StandingRow, TeamContext  # noqa: F401
from .espn import ESPNProvider, HybridProvider
from .mock import MockLiveProvider


def make_provider(leagues: list[dict], teams: list[dict]) -> LiveProvider:
    """SPORTS_DESK_PROVIDER = mock (default) | espn | hybrid"""
    kind = os.environ.get("SPORTS_DESK_PROVIDER", "mock").lower()
    if kind == "espn":
        return ESPNProvider(leagues, teams)
    if kind == "hybrid":
        return HybridProvider(ESPNProvider(leagues, teams), MockLiveProvider(leagues, teams))
    return MockLiveProvider(leagues, teams)
