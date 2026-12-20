"""The four (fictional, AI) presenters on the Meridian Sport desk.

They are original characters: no name, face or voice here is meant to resemble a real person.
Voice IDs are ElevenLabs premade voices by default; override each with DESK_VOICE_<ID> in .env.
"""
from __future__ import annotations

import os

PRESENTERS = [
    {"id": "ava", "name": "Ava Sterling", "role": "Lead anchor",
     "beat": "runs the desk, opens every story and hands over between leagues and countries",
     "voice": "Xb7hH8MSUJpSbSDYk0k2"},
    {"id": "maya", "name": "Maya Okafor", "role": "European football",
     "beat": "European football: England, Spain, Germany, Italy, France and the rest of Europe",
     "voice": "pFZP5JQG7iQjIQuC4Bku"},
    {"id": "jess", "name": "Jess Calloway", "role": "US sports",
     "beat": "NFL, NBA, MLB, NHL, MLS and Canadian football",
     "voice": "EXAVITQu4vr4xnAQ5XFL"},
    {"id": "sofia", "name": "Sofia Reyes", "role": "World sport",
     "beat": "football in the Americas, Asia, Africa and Oceania, plus rugby and cricket",
     "voice": "XrExE9yKIg1WjnnlVkGX"},
]
BY_ID = {p["id"]: p for p in PRESENTERS}
EUROPE = {"ENG", "SCO", "WLS", "NIR", "ESP", "DEU", "ITA", "FRA", "NLD", "PRT", "BEL", "TUR", "GRC", "AUT", "CHE",
          "DNK", "SWE", "NOR", "FIN", "POL", "CZE", "HRV", "SRB", "UKR", "RUS", "ROU", "HUN", "IRL", "GIB", "SMR",
          "BGR", "SVK", "SVN", "CYP", "ISL", "BIH", "MKD", "ALB", "MNE", "KOS", "LUX", "MLT", "EST", "LVA", "LTU"}
US_SPORTS = {"nfl", "nba", "mlb", "nhl", "cfl"}


def voice_for(pid: str) -> str:
    return os.environ.get(f"DESK_VOICE_{pid.upper()}", BY_ID[pid]["voice"])


def specialist_for(sport: str, country_codes: list[str]) -> str:
    """Which presenter covers this story after the anchor's hand-off."""
    if sport in US_SPORTS or (sport == "soccer" and any(c.startswith(("USA", "CAN", "US-", "CA-")) for c in country_codes)):
        return "jess"
    if sport == "soccer" and any(c.split("-")[0] in EUROPE for c in country_codes):
        return "maya"
    return "sofia"
