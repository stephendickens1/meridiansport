from backend.config import env_bool

from .base import Fixture, LeagueSnapshot, LiveProvider, StandingRow, TeamContext  # noqa: F401
from .espn import ESPNProvider  # noqa: F401
from .live_hybrid import LiveHybridProvider
from .mock import MockLiveProvider
from .thesportsdb import TheSportsDBProvider  # noqa: F401


def make_provider(leagues: list[dict], teams: list[dict]) -> LiveProvider:
    """USE_MOCK_DATA=true (default) -> simulated world; false -> ESPN + TheSportsDB live data."""
    leagues = [lg for lg in leagues if lg.get("is_mens_verified") == 1]
    if env_bool("USE_MOCK_DATA", True):
        return MockLiveProvider(leagues, teams)
    return LiveHybridProvider(leagues, teams)
