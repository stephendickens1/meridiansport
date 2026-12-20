"""Spoken place names for league country codes, from the Natural Earth file the map already uses."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

GEO = Path(__file__).resolve().parents[2] / "frontend" / "geo" / "admin0.geojson"
FIX = {"United States of America": "the United States", "United Kingdom": "the UK", "Netherlands": "the Netherlands",
       "Czechia": "the Czech Republic", "Dem. Rep. Congo": "DR Congo", "Bosnia and Herz.": "Bosnia",
       "Dominican Rep.": "the Dominican Republic", "Fr. Polynesia": "Tahiti", "United Arab Emirates": "the UAE"}


@lru_cache(maxsize=1)
def _names() -> dict:
    out: dict[str, str] = {}
    try:
        for f in json.loads(GEO.read_text(encoding="utf-8"))["features"]:
            p = f["properties"]
            name = FIX.get(p.get("NAME"), p.get("NAME"))
            for key in ("GU_A3", "ADM0_A3", "ISO_A2"):
                if p.get(key) and p[key] not in out:
                    out[p[key]] = name
    except FileNotFoundError:
        pass
    return out


def region_name(codes: list[str]) -> str:
    """'Italy' for ['ITA']; '' for continental competitions, so the league name is used instead."""
    if not codes or len(codes) > 2:
        return ""
    return _names().get(codes[0].split("-")[0], "")
