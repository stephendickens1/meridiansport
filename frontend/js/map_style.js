// Meridian Sport "dark radar" basemap on OpenFreeMap vector tiles (OpenMapTiles schema). No POI icons.
export const PALETTE = {
  land: "#080B10", water: "#101B2B", coast: "#192940", park: "#0B1017",
  motorway: "#2D394B", primary: "#222B3A", minor: "#18202C", label: "#64748B",
  border: "#1E293B", accent: "#38BDF8",
};

const FONT = ["Noto Sans Regular"];

export function radarStyle() {
  const P = PALETTE;
  const road = (id, classes, color, widths, minzoom = 4) => ({
    id, type: "line", source: "omt", "source-layer": "transportation", minzoom,
    filter: ["in", ["get", "class"], ["literal", classes]],
    layout: { "line-cap": "round", "line-join": "round" },
    paint: { "line-color": color, "line-width": ["interpolate", ["linear"], ["zoom"], ...widths] },
  });
  return {
    version: 8,
    name: "meridian-radar",
    glyphs: "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
    sources: { omt: { type: "vector", url: "https://tiles.openfreemap.org/planet" } },
    layers: [
      { id: "land", type: "background", paint: { "background-color": P.land } },
      { id: "park", type: "fill", source: "omt", "source-layer": "park", paint: { "fill-color": P.park } },
      { id: "landcover-wood", type: "fill", source: "omt", "source-layer": "landcover",
        filter: ["in", ["get", "class"], ["literal", ["wood", "grass"]]], paint: { "fill-color": P.park, "fill-opacity": 0.6 } },
      { id: "water", type: "fill", source: "omt", "source-layer": "water", paint: { "fill-color": P.water } },
      { id: "coast", type: "line", source: "omt", "source-layer": "water",
        paint: { "line-color": P.coast, "line-width": ["interpolate", ["linear"], ["zoom"], 2, 0.4, 10, 1.2] } },
      { id: "waterway", type: "line", source: "omt", "source-layer": "waterway", minzoom: 6,
        paint: { "line-color": P.water, "line-width": ["interpolate", ["linear"], ["zoom"], 6, 0.5, 14, 2.5] } },
      { id: "building", type: "fill", source: "omt", "source-layer": "building", minzoom: 14,
        paint: { "fill-color": "#0D121A", "fill-outline-color": "#151C27" } },
      road("road-minor", ["minor", "service", "tertiary", "track"], P.minor, [11, 0.3, 16, 1.6], 11),
      road("road-primary", ["primary", "secondary", "trunk"], P.primary, [6, 0.3, 16, 2.2], 6),
      road("road-motorway", ["motorway"], P.motorway, [4, 0.3, 16, 2.8], 4),
      { id: "rail", type: "line", source: "omt", "source-layer": "transportation", minzoom: 11,
        filter: ["==", ["get", "class"], "rail"], paint: { "line-color": "#1A2230", "line-width": 0.8, "line-dasharray": [3, 3] } },
      { id: "border-country", type: "line", source: "omt", "source-layer": "boundary",
        filter: ["all", ["==", ["get", "admin_level"], 2], ["!=", ["get", "maritime"], 1]],
        paint: { "line-color": P.border, "line-width": ["interpolate", ["linear"], ["zoom"], 2, 0.6, 8, 1.4] } },
      { id: "border-region", type: "line", source: "omt", "source-layer": "boundary", minzoom: 4,
        filter: ["all", ["==", ["get", "admin_level"], 4], ["!=", ["get", "maritime"], 1]],
        paint: { "line-color": "#141B26", "line-width": 0.6, "line-dasharray": [2, 2] } },
      { id: "road-label", type: "symbol", source: "omt", "source-layer": "transportation_name", minzoom: 13,
        layout: { "symbol-placement": "line", "text-field": ["get", "name"], "text-font": FONT, "text-size": 10 },
        paint: { "text-color": P.label, "text-halo-color": P.land, "text-halo-width": 1 } },
      { id: "place-city", type: "symbol", source: "omt", "source-layer": "place", minzoom: 5,
        filter: ["in", ["get", "class"], ["literal", ["city", "town"]]],
        layout: { "text-field": ["get", "name:latin"], "text-font": FONT,
          "text-size": ["interpolate", ["linear"], ["zoom"], 5, 10, 12, 13], "text-transform": "uppercase", "text-letter-spacing": 0.08 },
        paint: { "text-color": P.label, "text-halo-color": P.land, "text-halo-width": 1.2 } },
      { id: "place-country", type: "symbol", source: "omt", "source-layer": "place", maxzoom: 6,
        filter: ["==", ["get", "class"], "country"],
        layout: { "text-field": ["get", "name:latin"], "text-font": FONT, "text-size": 11, "text-transform": "uppercase", "text-letter-spacing": 0.2 },
        paint: { "text-color": "#3B4658", "text-halo-color": P.land, "text-halo-width": 1 } },
    ],
  };
}

// Offline fallback: plain background; map.js draws Natural Earth outlines on top.
export const FALLBACK_STYLE = {
  version: 8, sources: {}, glyphs: "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
  layers: [{ id: "land", type: "background", paint: { "background-color": PALETTE.water } }],
};
