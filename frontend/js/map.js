// MapLibre controller. All GeoJSON sources are created ONCE at boot; every later change uses source.setData().
const params = new URLSearchParams(location.search);
const STYLE_URL = params.get("style") || "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json";
const GEO = {
  admin0: ["/geo/admin0.geojson",
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_admin_0_map_units.geojson"],
  admin1: ["/geo/admin1.geojson",
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_admin_1_states_provinces.geojson"],
};
const EMPTY = { type: "FeatureCollection", features: [] };
const FALLBACK_STYLE = {
  version: 8, sources: {}, glyphs: undefined,
  layers: [{ id: "bg", type: "background", paint: { "background-color": "#0b0f17" } }],
};

let map, ready = false, pending = null, orbitRaf = null, settleTimer = null;
let admin0 = EMPTY, admin1 = EMPTY;

async function fetchJson(urls, timeoutMs = 15000) {
  for (const url of urls) {
    try {
      const ctl = new AbortController();
      const t = setTimeout(() => ctl.abort(), timeoutMs);
      const r = await fetch(url, { signal: ctl.signal });
      clearTimeout(t);
      if (r.ok) return await r.json();
    } catch (e) { /* try next */ }
  }
  return null;
}

export async function initMap() {
  const style = (await fetchJson([STYLE_URL], 6000)) || FALLBACK_STYLE;
  const fallback = style === FALLBACK_STYLE;
  map = new maplibregl.Map({
    container: "map", style, center: [0, 25], zoom: 1.6, interactive: false,
    attributionControl: { compact: true }, fadeDuration: 0, maxPitch: 70,
    // ?capture=1 keeps the WebGL buffer readable for headless Chromium / FFmpeg screen capture
    preserveDrawingBuffer: params.get("capture") === "1",
  });
  const dbg = (m) => { if (params.get("debug") === "1") { const d = document.getElementById("conn"); d.classList.remove("hidden"); d.textContent += ` | ${m}`; } };
  dbg(`style:${fallback ? "fallback" : "remote"} webgl2:${!!document.createElement("canvas").getContext("webgl2")}`);
  map.on("error", (e) => { console.warn("map error", e.error || e); dbg(`err:${(e.error && e.error.message) || e}`); });
  let lastZ = null;
  map.on("idle", () => { const z = map.getZoom().toFixed(1); if (z !== lastZ) dbg(`idle z=${lastZ = z}`); });
  map.on("load", async () => {
    const [a0, a1] = await Promise.all([fetchJson(GEO.admin0), fetchJson(GEO.admin1)]);
    admin0 = a0 || EMPTY; admin1 = a1 || EMPTY;
    if (fallback && a0) {   // offline/no-style mode: draw country outlines ourselves (once)
      map.addSource("world", { type: "geojson", data: admin0 });
      map.addLayer({ id: "world-fill", type: "fill", source: "world", paint: { "fill-color": "#141b28" } });
      map.addLayer({ id: "world-line", type: "line", source: "world", paint: { "line-color": "#2a3447", "line-width": 0.6 } });
    }
    for (const id of ["highlight", "arcs", "clubs", "stadium"]) map.addSource(id, { type: "geojson", data: EMPTY });
    map.addLayer({ id: "highlight-fill", type: "fill", source: "highlight",
      paint: { "fill-color": "#3fa9f5", "fill-opacity": 0.22 } });
    map.addLayer({ id: "highlight-line", type: "line", source: "highlight",
      paint: { "line-color": "#7dd3fc", "line-width": 1.6, "line-opacity": 0.85 } });
    map.addLayer({ id: "arcs-line", type: "line", source: "arcs", layout: { "line-cap": "round" },
      paint: { "line-color": ["get", "color"], "line-width": 2.5, "line-opacity": 0.75, "line-dasharray": [2, 1.5] } });
    map.addLayer({ id: "clubs-halo", type: "circle", source: "clubs",
      paint: { "circle-radius": 11, "circle-color": ["get", "color"], "circle-opacity": 0.25 } });
    map.addLayer({ id: "clubs-dot", type: "circle", source: "clubs",
      paint: { "circle-radius": 5, "circle-color": "#ffffff", "circle-stroke-color": ["get", "color"], "circle-stroke-width": 2 } });
    map.addLayer({ id: "stadium-halo", type: "circle", source: "stadium",
      paint: { "circle-radius": 28, "circle-color": ["get", "color"], "circle-opacity": 0.22, "circle-pitch-alignment": "map" } });
    map.addLayer({ id: "stadium-dot", type: "circle", source: "stadium",
      paint: { "circle-radius": 9, "circle-color": ["get", "color"], "circle-stroke-color": "#fff", "circle-stroke-width": 3, "circle-pitch-alignment": "map" } });
    ready = true;
    if (pending) { const p = pending; pending = null; showSlide(p); }
  });
}

function set(id, data) { map.getSource(id)?.setData(data); }

function stopOrbit() { if (orbitRaf) cancelAnimationFrame(orbitRaf); orbitRaf = null; }
function startOrbit(degPerSec = 2.2) {
  stopOrbit();
  let last = performance.now();
  const step = (t) => {
    const dt = (t - last) / 1000; last = t;
    if (!map.isMoving()) map.setBearing((map.getBearing() + degPerSec * dt) % 360);
    orbitRaf = requestAnimationFrame(step);
  };
  orbitRaf = requestAnimationFrame(step);
}

function regionFeatures(codes) {
  const want = new Set(codes);
  const feats = [];
  const a1codes = codes.filter((c) => c.includes("-"));
  const a0codes = codes.filter((c) => !c.includes("-"));
  for (const code of a0codes) {
    let hits = admin0.features.filter((f) => f.properties.GU_A3 === code);
    if (!hits.length) hits = admin0.features.filter((f) => f.properties.ADM0_A3 === code || f.properties.ISO_A3 === code);
    feats.push(...hits);
  }
  if (a1codes.length) feats.push(...admin1.features.filter((f) => want.has(f.properties.iso_3166_2)));
  return { type: "FeatureCollection", features: feats };
}

// great-circle interpolation for career arcs
function gcLine(a, b, n = 64) {
  const toR = Math.PI / 180, toD = 180 / Math.PI;
  const [lng1, lat1] = [a[0] * toR, a[1] * toR], [lng2, lat2] = [b[0] * toR, b[1] * toR];
  const d = 2 * Math.asin(Math.sqrt(Math.sin((lat2 - lat1) / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin((lng2 - lng1) / 2) ** 2));
  if (d < 1e-6) return [a, b];
  const pts = [];
  for (let i = 0; i <= n; i++) {
    const f = i / n, A = Math.sin((1 - f) * d) / Math.sin(d), B = Math.sin(f * d) / Math.sin(d);
    const x = A * Math.cos(lat1) * Math.cos(lng1) + B * Math.cos(lat2) * Math.cos(lng2);
    const y = A * Math.cos(lat1) * Math.sin(lng1) + B * Math.cos(lat2) * Math.sin(lng2);
    const z = A * Math.sin(lat1) + B * Math.sin(lat2);
    pts.push([Math.atan2(y, x) * toD, Math.atan2(z, Math.sqrt(x * x + y * y)) * toD]);
  }
  return pts;
}

function clear() { for (const id of ["highlight", "arcs", "clubs", "stadium"]) set(id, EMPTY); }

export function showSlide(slide) {
  if (!ready) { pending = slide; return; }
  stopOrbit();
  clearTimeout(settleTimer);
  clear();
  const p = slide.payload;
  if (slide.slide_type === "league") {
    const lg = p.league;
    set("highlight", regionFeatures(lg.country_codes));
    map.flyTo({ center: [lg.center_lng, lg.center_lat], zoom: lg.zoom, pitch: 0, bearing: 0, duration: 4500, essential: true });
  } else if (slide.slide_type === "team_deep_dive") {
    const t = p.team, color = t.primary_color === "#FFFFFF" ? (t.secondary_color || "#3fa9f5") : t.primary_color;
    set("stadium", { type: "FeatureCollection", features: [{ type: "Feature", properties: { color },
      geometry: { type: "Point", coordinates: [t.stadium_lng, t.stadium_lat] } }] });
    map.flyTo({ center: [t.stadium_lng, t.stadium_lat], zoom: 15.5, pitch: 60, bearing: -20, duration: 6000, essential: true });
    map.once("moveend", () => startOrbit());
  } else if (slide.slide_type === "player_deep_dive") {
    const color = p.team_color || "#3fa9f5";
    const clubs = p.player.career_clubs || [];
    const arcs = [];
    for (let i = 1; i < clubs.length; i++) {
      arcs.push({ type: "Feature", properties: { color },
        geometry: { type: "LineString", coordinates: gcLine([clubs[i - 1].lng, clubs[i - 1].lat], [clubs[i].lng, clubs[i].lat]) } });
    }
    set("arcs", { type: "FeatureCollection", features: arcs });
    set("clubs", { type: "FeatureCollection", features: clubs.map((c) => ({ type: "Feature", properties: { color },
      geometry: { type: "Point", coordinates: [c.lng, c.lat] } })) });
    set("stadium", { type: "FeatureCollection", features: [{ type: "Feature", properties: { color },
      geometry: { type: "Point", coordinates: [p.map.lng, p.map.lat] } }] });
    // Show the whole career first, then settle on the current / best-known club.
    if (clubs.length > 1) {
      const b = new maplibregl.LngLatBounds();
      clubs.forEach((c) => b.extend([c.lng, c.lat]));
      map.fitBounds(b, { padding: 140, pitch: 0, bearing: 0, duration: 3500, maxZoom: 6 });
      settleTimer = setTimeout(() => {
        map.flyTo({ center: [p.map.lng, p.map.lat], zoom: p.map.zoom, pitch: p.map.pitch, bearing: 0, duration: 6000, essential: true });
        map.once("moveend", () => startOrbit(1.5));
      }, 14000);
    } else {
      map.flyTo({ center: [p.map.lng, p.map.lat], zoom: p.map.zoom, pitch: p.map.pitch, duration: 5000, essential: true });
      map.once("moveend", () => startOrbit(1.5));
    }
  }
}
