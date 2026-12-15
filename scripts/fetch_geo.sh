#!/usr/bin/env bash
# Download Natural Earth 1:50m Admin-0 (map units, so England/Scotland/Wales/NI are separate) and Admin-1 GeoJSON
# into frontend/geo/ so the map works without hitting GitHub at runtime.
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)/frontend/geo"
BASE="https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson"
mkdir -p "$DIR"
curl -fL --retry 3 -o "$DIR/admin0.geojson" "$BASE/ne_50m_admin_0_map_units.geojson"
curl -fL --retry 3 -o "$DIR/admin1.geojson" "$BASE/ne_50m_admin_1_states_provinces.geojson"

python3 "$(dirname "$0")/patch_gibraltar.py"
