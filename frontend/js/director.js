// The studio and its cameras.
//
// The studio has a presenter (Ava, at her own desk) and a panel of four (A-D, left to right). It is drawn once
// per CAMERA, each a picture of the set from that angle with the people placed and sized for it:
//   panel      - "the panel head on": the four in a row behind the branded desk front
//   panelview  - "the panel, presenter view": from Ava's seat, the desk curving towards camera
//   stage      - "the presenter and the panel stage right": all five, the desk running away from camera
//   presenter  - "presenter head on": Ava alone, the story on the screen beside her
// Shots: the four wides above, plus "panel X head on" (close) and "panel X and Y head on" (two), framed from the
// panel camera, and graphic (the map wall, "...and now to Italy").
// Cuts are instant like a vision mixer. A big moment pans out. Held shots creep in slowly.

export const PRESENTER = "ava";
export const PANEL = ["maya", "jess", "sofia", "lena"];        // panel A, B, C, D
const EVERYONE = [PRESENTER, ...PANEL];
const GRAPHIC_HOLD_MS = 9000;
const MOMENT_HOLD_MS = 8000;
const SETUP_OF = { panel: "panel", close: "panel", two: "panel", panelview: "panelview", stage: "stage", presenter: "presenter" };

let feed, stage, back, front, screen, W = 0, H = 0, setup = null;
let seat = {};                                                 // id -> {x, y, w, h, cx, deskY}
let shot = { kind: "panel", target: null };
let lockedUntil = 0, afterLock = null, driftTimer = null, lockTimer = null, graphicTimer = null, reactTimer = null;
let lastSpeaker = null;

export function buildStudio() {
  feed = document.getElementById("feed");
  stage = document.getElementById("set");
  back = document.getElementById("set-back");
  front = document.getElementById("set-front");
  screen = stage.querySelector(".set-screen");
  W = feed.clientWidth; H = feed.clientHeight;
  frame("panel");
  new ResizeObserver(() => {                                   // late styles or a different OBS canvas
    if (feed.clientWidth === W && feed.clientHeight === H) return;
    W = feed.clientWidth; H = feed.clientHeight;
    setup = null;
    if (shot.kind !== "graphic") frame(shot.kind, shot.target);
  }).observe(feed);
}

// ---------------------------------------------------------------- drawing helpers
function rng(seed) { return () => { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; }; }
const f1 = (n) => n.toFixed(1);
const poly = (pts) => pts.map(([x, y], i) => `${i ? "L" : "M"}${f1(x)} ${f1(y)}`).join(" ");
const curve = (fn, n = 48) => Array.from({ length: n + 1 }, (_, i) => [W * i / n, fn(W * i / n)]);
const band = (topPts, botPts) => `${poly(topPts)} ${poly(botPts.slice().reverse()).replace("M", "L")} Z`;

function screenBank(x0, x1, y0, rows, tile, r, tint = 1) {
  let out = "";
  const gap = tile * 0.14, th = tile * 0.62;
  for (let row = 0; row < rows; row++) {
    for (let x = x0; x + tile <= x1; x += tile + gap) {
      const y = y0 + row * (th + gap);
      out += `<rect x="${f1(x)}" y="${f1(y)}" width="${f1(tile)}" height="${f1(th)}" rx="1.5" fill="hsl(${205 + r() * 20},${55 + r() * 30}%,${34 + r() * 30 * tint}%)"/>`;
      if (r() < 0.6) out += `<rect x="${f1(x + tile * 0.12)}" y="${f1(y + th * 0.6)}" width="${f1(tile * (0.3 + r() * 0.5))}" height="${f1(th * 0.12)}" fill="#E8F4FF" opacity=".55"/>`;
    }
  }
  return out;
}

function windowWall(y0, y1, r, mullions = 9) {
  const sky = `<rect y="${f1(y0)}" width="${W}" height="${f1(y1 - y0)}" fill="url(#sky)"/>`;
  let city = "";
  for (const [base, maxH, fill] of [[y1 - (y1 - y0) * 0.18, (y1 - y0) * 0.38, "#7D98B4"], [y1 - (y1 - y0) * 0.1, (y1 - y0) * 0.22, "#64809C"]]) {
    for (let x = 0; x < W;) {
      const bw = 12 + r() * 44, bh = maxH * (0.2 + r() * 0.8);
      city += `<rect x="${f1(x)}" y="${f1(base - bh)}" width="${f1(bw)}" height="${f1(bh + (y1 - base))}" fill="${fill}"/>`;
      x += bw + r() * 8;
    }
  }
  const bars = Array.from({ length: mullions + 1 }, (_, i) => `<rect x="${f1(W * i / mullions - 3)}" y="${f1(y0)}" width="6" height="${f1(y1 - y0)}" fill="#1B2739"/>`).join("");
  return sky + city + bars + `<rect y="${f1(y0 + (y1 - y0) * 0.3)}" width="${W}" height="3" fill="#1B2739" opacity=".7"/>`;
}

const DEFS = `
  <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8FB3D6"/><stop offset="1" stop-color="#D3E3F0"/></linearGradient>
  <linearGradient id="ceil" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0A1120"/><stop offset="1" stop-color="#1B2A40"/></linearGradient>
  <linearGradient id="bulk" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#F4F8FB"/><stop offset="1" stop-color="#B9C6D3"/></linearGradient>
  <linearGradient id="deskTop" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#EEF3F8"/><stop offset="1" stop-color="#A9B7C6"/></linearGradient>
  <linearGradient id="led" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#132A52"/><stop offset=".55" stop-color="#0B1A38"/><stop offset="1" stop-color="#060E22"/></linearGradient>
  <linearGradient id="floor" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0B3E8A"/><stop offset="1" stop-color="#041634"/></linearGradient>
  <linearGradient id="endpiece" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#DCE4EC"/><stop offset="1" stop-color="#F7FAFC"/></linearGradient>
  <pattern id="leddots" width="6" height="6" patternUnits="userSpaceOnUse"><circle cx="3" cy="3" r="1" fill="#2B5DA8" opacity=".35"/></pattern>
  <filter id="glow"><feGaussianBlur stdDeviation="5"/></filter>`;

function brand(x, y, size, anchor = "middle") {
  // MERIDIAN in white, SPORT reversed out of a sky-blue box
  const sw = size * 3.6, gap = size * 0.35;
  const mw = size * 5.3;
  const x0 = anchor === "middle" ? x - (mw + gap + sw) / 2 : x;
  return `<text x="${f1(x0)}" y="${f1(y)}" font-family="Outfit, sans-serif" font-weight="800" font-size="${f1(size)}" fill="#F1F5F9" letter-spacing="${f1(size * 0.02)}">MERIDIAN</text>
    <rect x="${f1(x0 + mw + gap)}" y="${f1(y - size * 0.86)}" width="${f1(sw)}" height="${f1(size * 1.08)}" rx="${f1(size * 0.08)}" fill="#0EA5E9"/>
    <text x="${f1(x0 + mw + gap + sw / 2)}" y="${f1(y)}" text-anchor="middle" font-family="Outfit, sans-serif" font-weight="800" font-size="${f1(size)}" fill="#04121F">SPORT</text>`;
}

function monitor(cx, deskY, w, skew = 0) {
  const mh = w * 0.16, x0 = cx - w / 2;
  return `<path d="M${f1(x0)} ${f1(deskY + 2)} L${f1(x0 + w * 0.05 + skew)} ${f1(deskY - mh)} L${f1(x0 + w * 0.95 + skew)} ${f1(deskY - mh)} L${f1(x0 + w)} ${f1(deskY + 2)} Z" fill="#090D15"/>
    <rect x="${f1(x0 + w * 0.05 + skew)}" y="${f1(deskY - mh)}" width="${f1(w * 0.9)}" height="2" fill="#566377"/>`;
}

function placeSeats(list) {
  const seats = {};
  for (const [id, cx, w, deskY] of list) {
    const h = w * 4 / 3;
    seats[id] = { x: cx - w / 2, y: deskY - h * 0.8, w, h, cx, deskY };
  }
  return seats;
}

// ---------------------------------------------------------------- the cameras
const SETUPS = {
  // "the panel head on": camera square to the desk, a touch above it
  panel() {
    const r = rng(11);
    const deskY = (x) => H * (0.555 + 0.012 * Math.sin(Math.PI * x / W));
    const w = W * 0.19;
    const seats = placeSeats(PANEL.map((id, i) => { const cx = W * [0.14, 0.375, 0.61, 0.835][i]; return [id, cx, w, deskY(cx)]; }));
    const faceTop = (x) => deskY(x) + H * 0.03, faceBot = (x) => H * (0.8 + 0.012 * Math.sin(Math.PI * x / W));
    const backSvg = `
      <rect width="${W}" height="${H}" fill="#0E1624"/>
      ${windowWall(H * 0.19, H * 0.56, r, 7)}
      ${screenBank(W * 0.43, W * 0.56, H * 0.25, 4, W * 0.028, r)}
      ${screenBank(W * 0.0, W * 0.1, H * 0.33, 4, W * 0.024, r, 0.8)}
      ${screenBank(W * 0.62, W * 0.76, H * 0.36, 3, W * 0.024, r, 0.8)}
      <rect width="${W}" height="${f1(H * 0.11)}" fill="url(#ceil)"/>
      ${[0.04, 0.27, 0.5, 0.73].map((x) => `<rect x="${f1(W * x)}" y="${f1(H * 0.03)}" width="${f1(W * 0.2)}" height="${f1(H * 0.05)}" rx="6" fill="#1E5FB4" opacity=".85"/>`).join("")}
      <rect y="${f1(H * 0.11)}" width="${W}" height="${f1(H * 0.085)}" fill="url(#bulk)"/>
      <rect y="${f1(H * 0.11)}" width="${W}" height="3" fill="#38BDF8" opacity=".8"/>
      <rect y="${f1(H * 0.195)}" width="${W}" height="${f1(H * 0.012)}" fill="#7DD3FC" opacity=".8"/>
      <rect y="${f1(H * 0.5)}" width="${W}" height="${f1(H * 0.07)}" fill="#22324A"/>`;
    const frontSvg = `
      ${Object.values(seats).map((s) => monitor(s.cx + s.w * 0.02, s.deskY + H * 0.004, s.w * 0.62)).join("")}
      <path d="${band(curve(deskY), curve((x) => faceTop(x)))}" fill="url(#deskTop)"/>
      <path d="${band(curve(faceTop), curve(faceBot))}" fill="url(#led)"/>
      <path d="${band(curve(faceTop), curve(faceBot))}" fill="url(#leddots)"/>
      ${brand(W * 0.42, H * 0.69, H * 0.068)}
      <path d="${poly(curve(faceBot))}" stroke="#38BDF8" stroke-width="6" fill="none" filter="url(#glow)"/>
      <path d="${poly(curve(faceBot))}" stroke="#BAE6FD" stroke-width="2" fill="none"/>
      <path d="${band(curve(faceBot), curve((x) => faceBot(x) + H * 0.045))}" fill="#0A1426"/>
      <path d="${band(curve((x) => faceBot(x) + H * 0.045), curve(() => H + 2))}" fill="url(#floor)"/>
      <g opacity=".12" transform="translate(0 ${f1(H * 1.75)}) scale(1 -1)">${brand(W * 0.42, H * 0.69, H * 0.068)}</g>
      <path d="M${f1(W * 0.93)} ${f1(H * 0.6)} C${f1(W * 0.97)} ${f1(H * 0.585)} ${f1(W * 1.0)} ${f1(H * 0.58)} ${f1(W * 1.02)} ${f1(H * 0.58)}
        L${f1(W * 1.02)} ${f1(H * 0.85)} C${f1(W * 0.97)} ${f1(H * 0.85)} ${f1(W * 0.92)} ${f1(H * 0.83)} ${f1(W * 0.905)} ${f1(H * 0.74)} Z" fill="url(#endpiece)"/>
      <ellipse cx="${f1(W * 0.975)}" cy="${f1(H * 0.74)}" rx="${f1(W * 0.035)}" ry="${f1(H * 0.035)}" fill="#1D4ED8" opacity=".9"/>
      <ellipse cx="${f1(W * 0.975)}" cy="${f1(H * 0.74)}" rx="${f1(W * 0.035)}" ry="${f1(H * 0.035)}" fill="url(#leddots)"/>`;
    return { seats, backSvg, frontSvg };
  },

  // "the panel, presenter view": from the presenter's seat, the desk bowing towards camera
  panelview() {
    const r = rng(7);
    const deskY = (x) => H * (0.585 + 0.075 * Math.sin(Math.PI * x / W));
    const thick = (x) => H * (0.03 + 0.022 * Math.sin(Math.PI * x / W));
    const seats = placeSeats(PANEL.map((id, i) => {
      const cx = W * (0.155 + 0.23 * i), d = Math.sin(Math.PI * cx / W);
      return [id, cx, W * 0.2 * (0.9 + 0.14 * d), deskY(cx)];
    }));
    const edge = (x) => deskY(x) + thick(x);
    const backSvg = `
      <rect width="${W}" height="${H}" fill="#0E1624"/>
      ${windowWall(H * 0.08, H * 0.54, r)}
      <rect width="${W}" height="${f1(H * 0.09)}" fill="url(#ceil)"/>
      ${[0.08, 0.3, 0.52, 0.74].map((x) => `<rect x="${f1(W * x)}" y="${f1(H * 0.035)}" width="${f1(W * 0.18)}" height="${f1(H * 0.014)}" rx="4" fill="#EAF6FF" opacity=".9"/>`).join("")}
      ${screenBank(W * 0.01, W * 0.27, H * 0.38, 4, W * 0.034, r)}
      ${screenBank(W * 0.73, W * 0.99, H * 0.38, 4, W * 0.034, r)}
      <rect y="${f1(H * 0.535)}" width="${W}" height="${f1(H * 0.12)}" fill="#1A2638"/>`;
    const frontSvg = `
      ${Object.values(seats).map((s) => monitor(s.cx + s.w * 0.08, s.deskY, s.w * 0.62)).join("")}
      <path d="${band(curve(deskY), curve(edge))}" fill="url(#deskTop)"/>
      <path d="${poly(curve(edge))} L${W} ${H} L0 ${H} Z" fill="url(#led)"/>
      <path d="${poly(curve(edge))} L${W} ${H} L0 ${H} Z" fill="url(#leddots)"/>
      <path d="${poly(curve(edge))}" stroke="#38BDF8" stroke-width="5" fill="none" filter="url(#glow)"/>
      <path d="${poly(curve(edge))}" stroke="#BAE6FD" stroke-width="2" fill="none"/>
      ${brand(W * 0.56, H * 0.86, H * 0.075)}`;
    return { seats, backSvg, frontSvg };
  },

  // "the presenter and the panel stage right": the desk runs away from camera, Ava nearest
  stage() {
    const r = rng(19);
    const deskY = (x) => H * (0.7 - 0.13 * (x / W));
    const faceBottom = (x) => H * (1.02 - 0.3 * (x / W));
    const spots = [[0.11, 1.1], [0.38, 0.9], [0.56, 0.8], [0.73, 0.72], [0.89, 0.65]];
    const seats = placeSeats(EVERYONE.map((id, i) => { const [fx, sc] = spots[i]; return [id, W * fx, W * 0.2 * sc, deskY(W * fx)]; }));
    const edge = (x) => deskY(x) + H * (0.045 - 0.025 * x / W);
    const backSvg = `
      <defs><linearGradient id="arc" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#CFEAFB"/><stop offset=".55" stop-color="#4DA8E8"/><stop offset="1" stop-color="#1D6FB8"/></linearGradient></defs>
      <rect width="${W}" height="${H}" fill="#0B1322"/>
      <rect x="${f1(W * 0.09)}" y="${f1(H * 0.05)}" width="${f1(W * 0.07)}" height="${f1(H * 0.52)}" fill="#5A3B2C" opacity=".75"/>
      ${screenBank(0, W * 0.24, H * 0.3, 6, W * 0.036, r, 0.9)}
      ${screenBank(W * 0.33, W, H * 0.33, 6, W * 0.03, r, 0.8)}
      <path d="M${f1(W * 0.27)} ${f1(H * 0.14)} Q${f1(W * 0.62)} ${f1(H * 0.1)} ${f1(W * 1.02)} ${f1(H * 0.03)} L${f1(W * 1.02)} ${f1(H * 0.19)} Q${f1(W * 0.62)} ${f1(H * 0.25)} ${f1(W * 0.27)} ${f1(H * 0.27)} Z" fill="url(#arc)"/>
      <path d="M${f1(W * 0.27)} ${f1(H * 0.14)} Q${f1(W * 0.62)} ${f1(H * 0.1)} ${f1(W * 1.02)} ${f1(H * 0.03)}" stroke="#E6F6FF" stroke-width="3" fill="none"/>
      <rect y="${f1(H * 0.56)}" width="${W}" height="${f1(H * 0.1)}" fill="#111B2C"/>`;
    const lights = Array.from({ length: 5 }, (_, i) => {
      const x0 = W * (0.04 + i * 0.2), x1 = x0 + W * 0.12;
      const y = (x) => edge(x) + (faceBottom(x) - edge(x)) * 0.35;
      return `<path d="M${f1(x0)} ${f1(y(x0))} L${f1(x1)} ${f1(y(x1))} L${f1(x1)} ${f1(y(x1) + H * 0.035)} L${f1(x0)} ${f1(y(x0) + H * 0.04)} Z" fill="#E8F6FF" opacity=".85"/>`;
    }).join("");
    const frontSvg = `
      ${Object.values(seats).map((s) => monitor(s.cx - s.w * 0.28, s.deskY, s.w * 0.5, s.w * 0.05)).join("")}
      <path d="${band(curve(deskY), curve(edge))}" fill="#4A6EA8"/>
      <path d="${poly(curve(edge))}" stroke="#7DD3FC" stroke-width="3" fill="none"/>
      <path d="${poly(curve(edge))} L${W} ${f1(faceBottom(W))} L0 ${f1(faceBottom(0))} Z" fill="url(#endpiece)"/>
      ${lights}
      <path d="M0 ${f1(faceBottom(0))} L${W} ${f1(faceBottom(W))} L${W} ${H} L0 ${H} Z" fill="#070B13"/>
      <g transform="translate(${f1(W * 0.28)} ${f1(H * 0.7)}) skewY(-6)">
        <rect width="${f1(W * 0.19)}" height="${f1(H * 0.26)}" fill="url(#led)"/>
        <rect width="${f1(W * 0.19)}" height="${f1(H * 0.26)}" fill="url(#leddots)"/>
        <text x="${f1(W * 0.095)}" y="${f1(H * 0.1)}" text-anchor="middle" font-family="Outfit, sans-serif" font-weight="800" font-size="${f1(H * 0.045)}" fill="#F1F5F9">MERIDIAN</text>
        <rect x="${f1(W * 0.035)}" y="${f1(H * 0.125)}" width="${f1(W * 0.12)}" height="${f1(H * 0.06)}" rx="3" fill="#0EA5E9"/>
        <text x="${f1(W * 0.095)}" y="${f1(H * 0.172)}" text-anchor="middle" font-family="Outfit, sans-serif" font-weight="800" font-size="${f1(H * 0.045)}" fill="#04121F">SPORT</text>
      </g>`;
    return { seats, backSvg, frontSvg };
  },

  // "presenter head on": Ava at her desk, the story on the screen beside her
  presenter() {
    const r = rng(23);
    const deskY = (x) => H * (0.73 - 0.02 * Math.sin(Math.PI * x / W));
    const seats = placeSeats([[PRESENTER, W * 0.34, W * 0.36, deskY(W * 0.34)]]);
    const edge = (x) => deskY(x) + H * 0.035;
    const backSvg = `
      <rect width="${W}" height="${H}" fill="#0C1423"/>
      ${windowWall(H * 0.06, H * 0.5, r, 6)}
      ${screenBank(0, W * 0.2, H * 0.48, 4, W * 0.04, r)}
      ${screenBank(W * 0.55, W, H * 0.5, 4, W * 0.04, r)}
      <rect x="${f1(W * 0.56)}" y="${f1(H * 0.09)}" width="${f1(W * 0.4)}" height="${f1(H * 0.36)}" rx="12" fill="#0A1426" stroke="#38BDF8" stroke-opacity=".5" stroke-width="2"/>
      <rect y="${f1(H * 0.58)}" width="${W}" height="${f1(H * 0.15)}" fill="#1A2638"/>`;
    const frontSvg = `
      ${monitor(W * 0.62, deskY(W * 0.62), W * 0.22, W * 0.01)}
      <path d="${band(curve(deskY), curve(edge))}" fill="url(#deskTop)"/>
      <path d="${poly(curve(edge))} L${W} ${H} L0 ${H} Z" fill="url(#led)"/>
      <path d="${poly(curve(edge))} L${W} ${H} L0 ${H} Z" fill="url(#leddots)"/>
      <path d="${poly(curve(edge))}" stroke="#38BDF8" stroke-width="5" fill="none" filter="url(#glow)"/>
      ${brand(W * 0.5, H * 0.9, H * 0.07)}`;
    return { seats, backSvg, frontSvg, screen: { x: W * 0.565, y: H * 0.095, w: W * 0.39, h: H * 0.35 } };
  },
};

/** Switch the set to another camera's view. Returns true if it changed. */
function useSetup(name) {
  if (setup === name) return false;
  setup = name;
  const s = SETUPS[name]();
  seat = s.seats;
  stage.style.width = `${W}px`; stage.style.height = `${H}px`;
  stage.dataset.setup = name;
  const svg = (body, defs = "") => `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}"><defs>${DEFS}${defs}</defs>${body}</svg>`;
  back.innerHTML = svg(s.backSvg);
  front.innerHTML = svg(s.frontSvg);
  for (const id of EVERYONE) {
    const el = document.getElementById(`p-${id}`), p = seat[id];
    if (!el) continue;
    el.classList.toggle("off", !p);
    if (p) Object.assign(el.style, { left: `${p.x}px`, top: `${p.y}px`, width: `${p.w}px`, height: `${p.h}px` });
  }
  if (s.screen) Object.assign(screen.style, { left: `${s.screen.x}px`, top: `${s.screen.y}px`, width: `${s.screen.w}px`, height: `${s.screen.h}px` });
  return true;
}

// ---------------------------------------------------------------- camera
function regionFor(kind, target) {
  if (kind === "close") {
    const s = seat[target];
    return { x: s.x - s.w * 0.1, y: s.y - s.h * 0.06, w: s.w * 1.2, h: s.deskY - s.y + s.h * 0.14 };
  }
  if (kind === "two") {
    const [a, b] = target.map((id) => seat[id]);
    const x0 = a.x - a.w * 0.06, x1 = b.x + b.w * 1.06, y0 = Math.min(a.y, b.y) - a.h * 0.08;
    return { x: x0, y: y0, w: x1 - x0, h: Math.max(a.deskY, b.deskY) - y0 + a.h * 0.3 };
  }
  return { x: 0, y: 0, w: W, h: H };
}

function transformFor(r, extra = 1) {
  const s = Math.max(1, Math.min(W / r.w, H / r.h) * extra);
  let tx = W / 2 - (r.x + r.w / 2) * s, ty = H / 2 - (r.y + r.h / 2) * s;
  tx = Math.min(0, Math.max(W - W * s, tx));                  // never show past the edge of the set
  ty = Math.min(0, Math.max(H - H * s, ty));
  return `translate(${f1(tx)}px, ${f1(ty)}px) scale(${s.toFixed(4)})`;
}

/**
 * Take a shot. Options: animate (a camera move within the same camera), pull (cut in tight, then pull back), ms.
 * Changing camera is always a cut.
 */
function frame(kind, target = null, { animate = false, pull = false, ms = 2200 } = {}) {
  clearTimeout(driftTimer);
  shot = { kind, target };
  feed.classList.toggle("graphic", kind === "graphic");
  feed.dataset.shot = kind;
  if (kind === "graphic") return;
  const changed = useSetup(SETUP_OF[kind]);
  const r = regionFor(kind, target);
  let move = animate && !changed;
  if (pull) {
    stage.style.transition = "none";
    stage.style.transform = transformFor(r, 1.25);
    void stage.offsetWidth;                                    // commit the tight framing before pulling back
    move = true;
  }
  stage.style.transition = move ? `transform ${ms}ms cubic-bezier(.45,.05,.25,1)` : "none";
  stage.style.transform = transformFor(r);
  const inFocus = (id) => (kind !== "close" && kind !== "two") || id === target || (Array.isArray(target) && target.includes(id));
  for (const id of EVERYONE) document.getElementById(`p-${id}`)?.classList.toggle("soft", !inFocus(id));
  driftTimer = setTimeout(() => {                              // held shots creep in slowly
    stage.style.transition = "transform 14s linear";
    stage.style.transform = transformFor(r, kind === "close" || kind === "two" ? 1.035 : 1.025);
  }, move ? ms + 50 : 60);
}

function locked() { return performance.now() < lockedUntil; }
function lock(ms, then) {
  lockedUntil = performance.now() + ms;
  clearTimeout(lockTimer);
  afterLock = then;
  lockTimer = setTimeout(() => afterLock?.(), ms);
}

// ---------------------------------------------------------------- directing
const pick = (a) => a[Math.floor(Math.random() * a.length)];
const neighbours = (a, b) => PANEL.includes(a) && PANEL.includes(b) && Math.abs(PANEL.indexOf(a) - PANEL.indexOf(b)) === 1;

/** Someone starts a line: choose the shot like a studio director would. */
export function onLine(line) {
  const prev = lastSpeaker;
  lastSpeaker = line.speaker;
  if (locked()) { afterLock = () => cutTo(line.speaker, prev); return; }
  if (line.cue === "fly") {                                     // presenter head on for the hand-off...
    frame("presenter");
    clearTimeout(graphicTimer);
    graphicTimer = setTimeout(cutToGraphic, 2300);              // ...then cut to the map as it flies
    return;
  }
  if (prev === line.speaker && shot.kind !== "graphic" && Math.random() < 0.75) return;   // hold the shot
  cutTo(line.speaker, prev);
}

function cutTo(id, prev) {
  if (!id) return frame(pick(["panel", "panelview", "stage"]));
  const r = Math.random();
  if (id === PRESENTER) return frame(r < 0.72 ? "presenter" : "stage");
  if (neighbours(prev, id) && r < 0.45) {                      // "panel B and C head on"
    return frame("two", PANEL.indexOf(prev) < PANEL.indexOf(id) ? [prev, id] : [id, prev]);
  }
  if (r > 0.9) return frame("panelview");
  frame("close", id);                                          // "panel C head on"
}

function cutToGraphic() {
  frame("graphic");
  lock(GRAPHIC_HOLD_MS, () => cutTo(lastSpeaker, null));
}

/** Something big happened: pull out to the whole panel, then the reaction from the presenter's view. */
export function panOut() {
  clearTimeout(graphicTimer); clearTimeout(reactTimer);
  if (setup === "panel" && (shot.kind === "close" || shot.kind === "two")) {
    frame("panel", null, { animate: true, ms: 1800 });
    reactTimer = setTimeout(() => frame("panelview", null, { pull: true, ms: 2600 }), 2600);
  } else {
    frame("panelview", null, { pull: true, ms: 2600 });
  }
  lock(MOMENT_HOLD_MS, () => cutTo(lastSpeaker, null));
}

/** Nobody talking: settle on one of the wides. */
export function onIdle() {
  lastSpeaker = null;
  if (!locked()) frame(pick(["panel", "panelview", "stage"]));
}

export const currentShot = () => shot;

/** Take a named shot directly (for testing from the console): take("close", "jess"), take("two", ["jess", "sofia"]). */
export function take(kind, target = null) { lock(0, null); frame(kind, target); }
