"""Builds Team / Player deep-dive payloads from DB dossiers + live provider context."""
from __future__ import annotations

from typing import Optional

from .db import Repo
from .providers import LiveProvider


def _fx(f) -> Optional[dict]:
    return f.to_dict() if f else None


async def team_payload(repo: Repo, provider: LiveProvider, team_id: int) -> Optional[dict]:
    team = await repo.team(team_id)
    if not team:
        return None
    league = await repo.league(team["league_id"])
    ctx = provider.team_context(team_id, team["name"], team["league_id"])
    return {
        "entity_type": "team",
        "sport": league["sport"],
        "team": {k: team[k] for k in ("id", "name", "short_code", "primary_color", "secondary_color", "stadium_name",
                                      "stadium_lat", "stadium_lng", "history_summary", "key_achievements", "best_moments")},
        "league": {"id": league["id"], "name": league["name"], "country_codes": league["country_codes"]},
        "live_fixture": _fx(ctx.live_fixture),
        "next_fixture": _fx(ctx.next_fixture),
        "last_fixture": _fx(ctx.last_fixture),
        "rank": ctx.rank,
        "league_size": ctx.league_size,
        "form": ctx.form[-5:],
        "map": {"lat": team["stadium_lat"], "lng": team["stadium_lng"], "zoom": 15.5, "pitch": 60},
    }


async def player_payload(repo: Repo, provider: LiveProvider, player_id: int) -> Optional[dict]:
    p = await repo.player(player_id)
    if not p:
        return None
    current = await repo.team(p["current_team_id"]) if p["current_team_id"] else None
    best = await repo.team(p["best_known_for_team_id"]) if p["best_known_for_team_id"] else None
    clubs = p["career_clubs"]
    anchor_team = current or best
    if anchor_team:
        focus = {"lat": anchor_team["stadium_lat"], "lng": anchor_team["stadium_lng"]}
    elif clubs:
        anchor = next((c for c in clubs if c.get("to") is None), clubs[-1])
        focus = {"lat": anchor["lat"], "lng": anchor["lng"]}
    else:
        focus = {"lat": 20, "lng": 0}
    current_name = current["name"] if current else next((c["name"] for c in clubs if c.get("to") is None), None)
    best_name = best["name"] if best else (max(clubs, key=lambda c: (c.get("to") or 2100) - c["from"])["name"] if clubs else None)
    live = None
    if current:
        ctx = provider.team_context(current["id"], current["name"], current["league_id"])
        live = _fx(ctx.live_fixture or ctx.next_fixture)
    return {
        "entity_type": "player",
        "sport": p["sport"],
        "player": {"id": p["id"], "name": p["name"], "is_retired": bool(p["is_retired"]), "honours": p["honours"],
                   "summary": p["summary"], "career_clubs": clubs},
        "current_team": current_name if not p["is_retired"] else None,
        "best_known_for": best_name,
        "team_color": (anchor_team or {}).get("primary_color", "#3fa9f5"),
        "live_fixture": live,
        "map": {**focus, "zoom": 13.5, "pitch": 50},
    }
