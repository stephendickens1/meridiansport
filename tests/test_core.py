import asyncio
import time

import pytest
from fastapi.testclient import TestClient

from backend.chat.fx import FXConverter
from backend.chat.matcher import EntityMatcher
from backend.chat.youtube_provider import parse_item
from backend.providers.thesportsdb import RateLimiter, TheSportsDBProvider
import json
from pathlib import Path

SEED = Path(__file__).resolve().parent.parent / "seed_data"
TEAMS = json.loads((SEED / "teams.json").read_text(encoding="utf-8"))
PLAYERS = json.loads((SEED / "players.json").read_text(encoding="utf-8"))
LEAGUES = [dict(lg, id=i + 1, is_mens_verified=1) for i, lg in enumerate(json.loads((SEED / "leagues.json").read_text(encoding="utf-8")))]
LID = {lg["name"]: lg["id"] for lg in LEAGUES}


def test_allowlist_has_200_mens_leagues():
    assert len(LEAGUES) == 200
    assert not any("women" in lg["name"].lower() for lg in LEAGUES)


def test_matcher_whole_word_and_commands():
    teams = [dict(t, id=i + 1) for i, t in enumerate(TEAMS)]
    players = [dict(p, id=i + 1) for i, p in enumerate(PLAYERS)]
    m = EntityMatcher(teams, players)
    assert m.resolve("gunners", "team").name == "Arsenal"
    assert m.resolve("leo messi", "player").name == "Lionel Messi"
    assert m.find_in_text("love the stream") is None          # no fuzzy false positive (was Liverpool)
    assert m.find_in_text("come on you gunners!!").name == "Arsenal"
    assert m.resolve("<script>zzqx", "team") is None


def test_youtube_superchat_parsing():
    item = {"id": "m1", "authorDetails": {"displayName": "Mehmet"},
            "snippet": {"type": "superChatEvent",
                        "superChatDetails": {"amountMicros": "250000000", "currency": "TRY", "userComment": "!team cimbom"}}}
    msg = parse_item(item)
    assert msg.is_superchat and msg.amount == 250.0 and msg.currency == "TRY" and msg.text == "!team cimbom"
    assert parse_item({"snippet": {"type": "newSponsorEvent"}}) is None


def test_fx_static_and_cache():
    fx = FXConverter(live=False)
    assert asyncio.run(fx.to_gbp(10, "GBP")) == 10
    assert 0 < asyncio.run(fx.to_gbp(100, "USD")) < 100
    assert "USD" in fx.status()["cached_currencies"]


def test_thesportsdb_allowlist_and_womens_filter():
    p = TheSportsDBProvider(LEAGUES, [], api_key="test")
    p.ingest_livescore({"livescore": [
        {"idEvent": "1", "idLeague": "4328", "strLeague": "English Premier League", "strHomeTeam": "Arsenal",
         "strAwayTeam": "Chelsea", "intHomeScore": "2", "intAwayScore": "1", "strStatus": "2H", "strProgress": "67",
         "dateEvent": "2026-12-15", "strEventTime": "15:00:00"},
        {"idEvent": "2", "idLeague": "4849", "strLeague": "English Womens Super League", "strHomeTeam": "Arsenal Women",
         "strAwayTeam": "Chelsea Women", "strStatus": "1H", "strProgress": "20"},
        {"idEvent": "3", "idLeague": "9999", "strLeague": "Some Unlisted League", "strHomeTeam": "A", "strAwayTeam": "B",
         "strStatus": "FT"},
    ]})
    assert p.active_league_ids() == [LID["Premier League"]]
    f = p.snapshot(LID["Premier League"]).fixtures[0]
    assert (f.status, f.clock, f.home_score, f.away_score) == ("live", "67'", 2, 1)
    assert p.dropped_unlisted == 2


def test_rate_limiter_stays_under_1_5_rps():
    async def run():
        rl = RateLimiter(rps=1.4)
        t0 = time.monotonic()
        for _ in range(4):
            await rl.acquire()
        return time.monotonic() - t0
    assert asyncio.run(run()) >= 3 / 1.4 - 0.15       # 4 requests need >= ~2.1s


def test_rate_limiter_backoff_on_429():
    rl = RateLimiter()
    rl.on_429(None)
    first = rl.backoff_sec
    rl.on_429(None)
    assert rl.backoff_sec == first * 2 and rl.status()["throttled_429"] == 2


def test_health_and_superchat_flow():
    from backend.app import app
    with TestClient(app) as c:
        h = c.get("/api/health").json()
        assert h["ok"] and h["use_mock_data"] is True
        assert h["database"]["mens_verified_leagues"] == 200
        assert "rate_limit" not in h["provider"]          # mock provider
        r = c.post("/api/mock/superchat", json={"author": "Sam", "amount": 20, "currency": "USD", "message": "!player mahomes"}).json()
        assert r["entity"] == "Patrick Mahomes" and r["amount_gbp"] > 0
        assert c.get("/api/leaderboard").json()[0]["name"] == "Kansas City Chiefs"
        state = c.get("/api/state").json()
        assert "tier" not in str(state["slide"]["payload"].get("league", {}))   # tiers never reach the page


def test_dossier_library_size_and_shape():
    assert len(TEAMS) == 150 and len(PLAYERS) == 100
    names = {l["name"] for l in LEAGUES}
    for t in TEAMS:
        assert t["league"] in names
        assert -90 <= t["stadium_lat"] <= 90 and -180 <= t["stadium_lng"] <= 180
        assert len(t["best_moments"]) >= 1
    for p in PLAYERS:
        assert p["career_clubs"], p["name"]
        assert all(-90 <= c["lat"] <= 90 and -180 <= c["lng"] <= 180 for c in p["career_clubs"])


def test_desk_template_and_grounding():
    from backend.desk.script import TemplateWriter, grounded, say_clock, story_facts
    from backend.desk.presenters import specialist_for
    assert specialist_for("nba", ["USA"]) == "jess" and specialist_for("soccer", ["ITA"]) == "maya"
    assert specialist_for("soccer", ["JPN"]) == "sofia" and specialist_for("rugby", ["NZL"]) == "sofia"
    assert say_clock("81'") == "after 81 minutes" and say_clock("HT") == "at half-time"
    slide = {"slide_type": "league", "duration_sec": 60, "payload": {
        "league": {"name": "Serie A", "sport": "soccer", "country_codes": ["ITA"]},
        "fixtures": [{"home": "Roma", "away": "Lazio", "home_score": 2, "away_score": 1, "status": "live", "clock": "67'"}],
        "standings_top": [{"rank": 1, "team": "Napoli", "points": 40}]}}
    facts = story_facts(slide, "Italy")
    lines = TemplateWriter().write(facts)
    assert lines[0]["speaker"] == "ava" and lines[0]["cue"] == "fly" and "Italy" in lines[0]["text"]
    assert any("Roma 2, Lazio 1" in l["text"] for l in lines)
    import json
    fj = json.dumps(facts)
    assert grounded("Roma lead 2-1 after 67 minutes", fj)
    assert not grounded("Roma have won 9 in a row", fj)       # invented number is rejected
