"""Fuzzy entity matcher: maps free chat text to a known team/player via DB aliases.

Only canonical DB names are ever returned for display - raw user strings never become entity names.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Optional

from rapidfuzz import fuzz, process

SCORE_CUTOFF = 84


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text[:80]).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]+", " ", text.lower()).strip()


@dataclass
class Match:
    entity_type: str
    entity_id: int
    name: str
    score: float


class EntityMatcher:
    def __init__(self, teams: list[dict], players: list[dict]):
        self.choices: dict[str, dict[str, tuple[int, str]]] = {"team": {}, "player": {}}
        for kind, rows in (("team", teams), ("player", players)):
            for r in rows:
                for alias in [r["name"], *r["aliases"]]:
                    key = normalize(alias)
                    if key:
                        self.choices[kind].setdefault(key, (r["id"], r["name"]))

    def resolve(self, query: str, kind: Optional[str] = None) -> Optional[Match]:
        q = normalize(query)
        if len(q) < 2:
            return None
        best: Optional[Match] = None
        for k in ([kind] if kind else ["team", "player"]):
            table = self.choices[k]
            if q in table:   # exact alias wins
                eid, name = table[q]
                return Match(k, eid, name, 100.0)
            hit = process.extractOne(q, table.keys(), scorer=fuzz.WRatio, score_cutoff=SCORE_CUTOFF)
            if hit and (best is None or hit[1] > best.score):
                eid, name = table[hit[0]]
                best = Match(k, eid, name, hit[1])
        return best

    def find_in_text(self, text: str) -> Optional[Match]:
        """Strict mode for free text (Super Chat comments without a command):
        only whole-word alias mentions count; the longest alias wins."""
        padded = f" {normalize(text[:200])} "
        best: Optional[Match] = None
        best_len = 0
        for k in ("team", "player"):
            for alias, (eid, name) in self.choices[k].items():
                if len(alias) >= 3 and len(alias) > best_len and f" {alias} " in padded:
                    best, best_len = Match(k, eid, name, 100.0), len(alias)
        return best
