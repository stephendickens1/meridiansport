// MapLibre controller. All GeoJSON sources are created ONCE at boot; every later change uses source.setData().
import { whoosh } from "./audio.js";
import { FALLBACK_STYLE, PALETTE, radarStyle } from "./map_style.js";

const params = new URLSearchParams(location.search);
const GEO = {
  admin0: ["/geo/admin0.geojson",
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_admin_0_map_units.geojson"],
  admin1: ["/geo/admin1.geojson",
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_admin_1_states_provinces.geojson"],
};
const EMPTY = { type: "FeatureCollection", features: [] };
const STATUS_COLOR = { live: "#22D3EE", final: "#F59E0B", scheduled: "#64748B", target: "#38BDF8" };
const SOURCES = ["highlight", "arcs", "clubs", "nodes"];

let map, ready = false, pending = null, orbitRaf = null, settleTimer = null;
let admin0 = EMPTY, admin1 = EMPTY;
const dbg = (m) => {
  if (params.get("debug") !== "1") return;
  const d = document.getElementById("debug"); d.classList.remove("hidden"); d.textContent = `${d.textContent} | ${m}`.slice(-400);
};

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
  const choice = params.get("style");
  const style = choice === "fallback" ? FALLBACK_STYLE : choice ? choice : radarStyle();
  map = new maplibregl.Map({
    container: "map", style, center: [0, 25], zoom: 1.6, interactive: false,
    attributionControl: false, fadeDuration: 0, maxPitch: 70,
    preserveDrawingBuffer: params.get("capture") === "1",   // for headless Chromium / FFmpeg capture
  });
  map.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-right");
  map.on("error", (e) => { console.warn("map error", e.error || e); dbg(`err:${e.error?.message || e}`); });
  let lastZ = null;
  map.on("idle", () => { const z = map.getZoom().toFixed(1); if (z !== lastZ) dbg(`idle z=${lastZ = z}`); });

  map.on("load", async () => {
    const [a0, a1] = await Promise.all([fetchJson(GEO.admin0), fetchJson(GEO.admin1)]);
    admin0 = a0 || EMPTY; admin1 = a1 || EMPTY;
    if (style === FALLBACK_STYLE && a0) {   // offline mode: draw land from Natural Earth (once)
      map.addSource("world", { type: "geojson", data: admin0 });
      map.addLayer({ id: "world-fill", type: "fill", source: "world", paint: { "fill-color": PALETTE.land } });
      map.addLayer({ id: "world-line", type: "line", source: "world", paint: { "line-color": PALETTE.coast, "line-width": 0.6 } });
    }
    for (const id of SOURCES) map.addSource(id, { type: "geojson", data: EMPTY });
    const A = PALETTE.accent;
    map.addLayer({ id: "highlight-fill", type: "fill", source: "highlight", paint: { "fill-color": A, "fill-opacity": 0.16 } });
    map.addLayer({ id: "highlight-line", type: "line", source: "highlight", paint: { "line-color": A, "line-width": 1.5 } });
    // luminous career arcs: wide soft glow + crisp core
    map.addLayer({ id: "arcs-glow", type: "line", source: "arcs", layout: { "line-cap": "round" },
      paint: { "line-color": A, "line-width": 8, "line-opacity": 0.18, "line-blur": 6 } });
    map.addLayer({ id: "arcs-core", type: "line", source: "arcs", layout: { "line-cap": "round" },
      paint: { "line-color": "#E0F2FE", "line-width": 1.6, "line-opacity": 0.9 } });
    map.addLayer({ id: "clubs-dot", type: "circle", source: "clubs",
      paint: { "circle-radius": 4, "circle-color": "#fff", "circle-stroke-color": A, "circle-stroke-width": 2 } });
    map.addLayer({ id: "clubs-label", type: "symbol", source: "clubs",
      layout: { "text-field": ["get", "label"], "text-font": ["Noto Sans Regular"], "text-size": 12, "text-offset": [0, 1.3], "text-anchor": "top" },
      paint: { "text-color": "#BAE6FD", "text-halo-color": "#05070C", "text-halo-width": 1.5 } });
    // radar nodes: pulsing outer ring, mid ring, white core, telemetry label
    map.addLayer({ id: "nodes-pulse", type: "circle", source: "nodes",
      paint: { "circle-radius": 14, "circle-opacity": 0, "circle-stroke-color": ["get", "color"],
        "circle-stroke-width": 1.5, "circle-stroke-opacity": 0.6, "circle-pitch-alignment": "map" } });
    map.addLayer({ id: "nodes-ring", type: "circle", source: "nodes",
      paint: { "circle-radius": 8, "circle-color": ["get", "color"], "circle-opacity": 0.22, "circle-blur": 0.4,
        "circle-stroke-color": ["get", "color"], "circle-stroke-width": 1, "circle-pitch-alignment": "map" } });
    map.addLayer({ id: "nodes-core", type: "circle", source: "nodes",
      paint: { "circle-radius": 3.2, "circle-color": "#ffffff", "circle-pitch-alignment": "map" } });
    map.addLayer({ id: "nodes-label", type: "symbol", source: "nodes",
      layout: { "text-field": ["get", "label"], "text-font": ["Noto Sans Regular"], "text-size": 12.5,
        "text-offset": [1.1, 0], "text-anchor": "left", "text-optional": true },
      paint: { "text-color": "#F8FAFC", "text-halo-color": "rgba(8,11,16,0.9)", "text-halo-width": 2 } });
    startPulse();
    ready = true;
    if (pending) { const p = pending; pending = null; showSlide(p); }
  });
}

// Every camera move goes through here so the whoosh is scaled by the real distance travelled.
function fly(opts) {
  const c = map.getCenter();
  const w = whoosh([c.lng, c.lat], opts.center);
  if (w) dbg(`whoosh ${w.tier} ${w.km}km`);
  map.flyTo(opts);
}
function fitTo(bounds, opts) {
  const c = map.getCenter(), t = bounds.getCenter();
  whoosh([c.lng, c.lat], [t.lng, t.lat]);
  map.fitBounds(bounds, opts);
}

function set(id, data) { map.getSource(id)?.setData(data); }
const fc = (features) => ({ type: "FeatureCollection", features });
const pt = (lng, lat, props) => ({ type: "Feature", properties: props, geometry: { type: "Point", coordinates: [lng, lat] } });

function startPulse() {
  const step = (t) => {
    const k = (t % 2000) / 2000;
    map.setPaintProperty("nodes-pulse", "circle-radius", 8 + k * 18);
    map.setPaintProperty("nodes-pulse", "circle-stroke-opacity", 0.7 * (1 - k));
    requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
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
  const feats = [];
  for (const code of codes.filter((c) => !c.includes("-"))) {
    let hits = admin0.features.filter((f) => f.properties.GU_A3 === code);
    if (!hits.length) hits = admin0.features.filter((f) => f.properties.ADM0_A3 === code || f.properties.ISO_A3 === code);
    feats.push(...hits);
  }
  const a1 = new Set(codes.filter((c) => c.includes("-")));
  if (a1.size) feats.push(...admin1.features.filter((f) => a1.has(f.properties.iso_3166_2)));
  return fc(feats);
}

// curved arc: quadratic Bézier bowed to one side, in lng/lat space
function curve(a, b, n = 48) {
  const [x1, y1] = a, [x2, y2] = b;
  const mx = (x1 + x2) / 2, my = (y1 + y2) / 2, dx = x2 - x1, dy = y2 - y1;
  const cx = mx - dy * 0.22, cy = my + dx * 0.22;
  const pts = [];
  for (let i = 0; i <= n; i++) {
    const t = i / n, u = 1 - t;
    pts.push([u * u * x1 + 2 * u * t * cx + t * t * x2, u * u * y1 + 2 * u * t * cy + t * t * y2]);
  }
  return pts;
}

function clear() { for (const id of SOURCES) set(id, EMPTY); }

export function updateNodes(slide) {
  if (!ready || slide.slide_type !== "league") return;
  set("nodes", fc((slide.payload.nodes || []).map((n) =>
    pt(n.lng, n.lat, { color: STATUS_COLOR[n.status] || STATUS_COLOR.scheduled, label: n.label }))));
}

function liveTag(f) { return f ? (f.status === "scheduled" ? "KO " + (f.kickoff_utc || "").slice(11, 16) : f.clock) : ""; }

export function showSlide(slide) {
  if (!ready) { pending = slide; return; }
  stopOrbit();
  clearTimeout(settleTimer);
  clear();
  const p = slide.payload;
  if (slide.slide_type === "league") {
    const lg = p.league;
    set("highlight", regionFeatures(lg.country_codes));
    updateNodes(slide);
    fly({ center: [lg.center_lng, lg.center_lat], zoom: lg.zoom, pitch: 0, bearing: 0, duration: 4500, essential: true });
  } else if (slide.slide_type === "team_deep_dive") {
    const t = p.team, f = p.live_fixture || p.next_fixture;
    const tag = liveTag(f);
    set("nodes", fc([pt(t.stadium_lng, t.stadium_lat, { color: f?.status === "live" ? STATUS_COLOR.live : STATUS_COLOR.target,
      label: `${t.stadium_name}${tag ? " • " + tag : ""}` })]));
    fly({ center: [t.stadium_lng, t.stadium_lat], zoom: 15.5, pitch: 60, bearing: -20, duration: 6000, essential: true });
    map.once("moveend", () => startOrbit());
  } else if (slide.slide_type === "player_deep_dive") {
    const clubs = p.player.career_clubs || [];
    const arcs = [];
    for (let i = 1; i < clubs.length; i++) {
      arcs.push({ type: "Feature", properties: {},
        geometry: { type: "LineString", coordinates: curve([clubs[i - 1].lng, clubs[i - 1].lat], [clubs[i].lng, clubs[i].lat]) } });
    }
    set("arcs", fc(arcs));
    set("clubs", fc(clubs.map((c) => pt(c.lng, c.lat, { label: `${c.name} ${c.from}` }))));
    set("nodes", fc([pt(p.map.lng, p.map.lat, { color: STATUS_COLOR.target, label: p.current_team || p.best_known_for || "" })]));
    if (clubs.length > 1) {
      const b = new maplibregl.LngLatBounds();
      clubs.forEach((c) => b.extend([c.lng, c.lat]));
      fitTo(b, { padding: 180, pitch: 0, bearing: 0, duration: 3500, maxZoom: 6 });
      settleTimer = setTimeout(() => {
        fly({ center: [p.map.lng, p.map.lat], zoom: p.map.zoom, pitch: p.map.pitch, bearing: 0, duration: 6000, essential: true });
        map.once("moveend", () => startOrbit(1.5));
      }, 14000);
    } else {
      fly({ center: [p.map.lng, p.map.lat], zoom: p.map.zoom, pitch: p.map.pitch, duration: 5000, essential: true });
      map.once("moveend", () => startOrbit(1.5));
    }
  }
}

const SHORT_NAMES = { "United States of America": "United States", "Bosnia and Herz.": "Bosnia", "Dem. Rep. Congo": "DR Congo",
  "Central African Rep.": "CAR", "Dominican Rep.": "Dominican Republic", "Fr. Polynesia": "Tahiti" };

// Human-readable region for a league's codes, from Natural Earth names ("England", "Spain +6").
export function regionName(codes) {
  const names = [];
  for (const c of codes) {
    const f = c.includes("-")
      ? admin1.features.find((x) => x.properties.iso_3166_2 === c)
      : admin0.features.find((x) => x.properties.GU_A3 === c) || admin0.features.find((x) => x.properties.ADM0_A3 === c);
    const n = f ? (f.properties.NAME || f.properties.name || c) : c;
    names.push(SHORT_NAMES[n] || n);
  }
  if (!names.length) return "Global";
  return names.length > 2 ? `${names[0]} +${names.length - 1}` : names.join(" & ");
}
