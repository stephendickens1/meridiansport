"""Merge Gibraltar (GIB) from Natural Earth 1:10m Admin-0 into frontend/geo/admin0.geojson.

Gibraltar is too small to exist at 1:50m, so the Gibraltar Football League slide had nothing to highlight.
Usage: python scripts/patch_gibraltar.py [path-to-ne_10m_admin_0_countries.geojson]
(downloads the 10m file if no path is given)
"""
import json
import sys
import tempfile
import urllib.request
from pathlib import Path

URL = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_admin_0_countries.geojson"
TARGET = Path(__file__).resolve().parent.parent / "frontend" / "geo" / "admin0.geojson"


def main() -> None:
    if len(sys.argv) > 1:
        src = Path(sys.argv[1])
    else:
        src = Path(tempfile.gettempdir()) / "ne_10m_admin_0_countries.geojson"
        if not src.exists():
            print(f"downloading {URL}")
            urllib.request.urlretrieve(URL, src)
    ten = json.loads(src.read_text(encoding="utf-8"))
    gib = next(f for f in ten["features"] if f["properties"].get("ADM0_A3") == "GIB")
    p = gib["properties"]
    gib["properties"] = {"NAME": p.get("NAME", "Gibraltar"), "ADM0_A3": "GIB", "GU_A3": "GIB", "ISO_A3": "GIB",
                         "SOVEREIGNT": p.get("SOVEREIGNT"), "source": "ne_10m_admin_0_countries"}

    data = json.loads(TARGET.read_text(encoding="utf-8"))
    data["features"] = [f for f in data["features"] if f["properties"].get("GU_A3") != "GIB"] + [gib]
    TARGET.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    print(f"patched {TARGET} with Gibraltar ({gib['geometry']['type']})")


if __name__ == "__main__":
    main()
