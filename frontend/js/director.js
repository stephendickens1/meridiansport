// The studio and its virtual cameras.
//
// One studio set (four presenters behind a desk, a big screen behind them) is framed by a "camera": a CSS
// transform on the set. Shots:
//   close  - one presenter, head and shoulders, the others out of focus
//   two    - two neighbouring presenters
//   wide   - all four at the desk (the pan-out for big moments)
//   graphic- cut away to the map wall ("...and now to Italy")
// Cuts are instant, like a vision mixer; the pan-out is a slow zoom; every held shot drifts in very slightly.

export const ORDER = ["ava", "maya", "jess", "sofia"];       // seats, left to right
const GRAPHIC_HOLD_MS = 9000;
const MOMENT_HOLD_MS = 6500;

let feed, stage, W = 0, H = 0, deskTop = 0;
const seat = {};                                               // id -> {x, y, w, h} in stage pixels
let shot = { kind: "wide", target: null };
let lockedUntil = 0, lockKind = null, afterLock = null, driftTimer = null, graphicTimer = null;
let lastSpeaker = null;

/** Lay out the set inside #feed. Presenter cards (elements with id p-<id>) are moved into their seats. */
export function buildStudio() {
  feed = document.getElementById("feed");
  stage = document.getElementById("set");
  layout();
  frame("wide", null, false);
  // re-lay the set if the feed changes size (fonts/styles arriving late, a different OBS canvas)
  new ResizeObserver(() => {
    if (feed.clientWidth === W && feed.clientHeight === H) return;
    layout();
    if (shot.kind !== "graphic") frame(shot.kind, shot.target, false);
  }).observe(feed);
}

function layout() {
  W = feed.clientWidth; H = feed.clientHeight;
  stage.style.width = `${W}px`; stage.style.height = `${H}px`;
  const w = Math.round(W * 0.235), h = Math.round(w * 4 / 3), top = Math.round(H * 0.19);
  deskTop = Math.round(top + h * 0.82);                        // the desk hides them from mid-chest down
  ORDER.forEach((id, i) => {
    const cx = W * (0.17 + 0.22 * i);
    seat[id] = { x: Math.round(cx - w / 2), y: top, w, h };
    const el = document.getElementById(`p-${id}`);
    Object.assign(el.style, { left: `${seat[id].x}px`, top: `${top}px`, width: `${w}px`, height: `${h}px` });
    const plate = document.getElementById(`plate-${id}`);
    if (plate) plate.style.left = `${Math.round(cx)}px`;
  });
  document.documentElement.style.setProperty("--desk-top", `${deskTop}px`);
}

// ---------------------------------------------------------------- camera
function regionFor(kind, target) {
  if (kind === "close") {
    const s = seat[target];
    return { x: s.x - s.w * 0.08, y: s.y - s.h * 0.05, w: s.w * 1.16, h: deskTop - s.y + s.h * 0.16 };
  }
  if (kind === "two") {
    const [a, b] = target.map((id) => seat[id]);
    const x0 = Math.min(a.x, b.x) - a.w * 0.08, x1 = Math.max(a.x, b.x) + a.w * 1.08;
    return { x: x0, y: a.y - a.h * 0.1, w: x1 - x0, h: deskTop - a.y + a.h * 0.36 };
  }
  return { x: 0, y: 0, w: W, h: H };
}

function transformFor(r, extra = 1) {
  let s = Math.min(W / r.w, H / r.h) * extra;
  s = Math.max(1, s);
  let tx = W / 2 - (r.x + r.w / 2) * s, ty = H / 2 - (r.y + r.h / 2) * s;
  tx = Math.min(0, Math.max(W - W * s, tx));                  // never show past the edge of the set
  ty = Math.min(0, Math.max(H - H * s, ty));
  return `translate(${tx.toFixed(1)}px, ${ty.toFixed(1)}px) scale(${s.toFixed(4)})`;
}

/** Point the camera. animate=false is a cut; true is a smooth move (the pan-out). */
function frame(kind, target, animate, ms = 2200) {
  clearTimeout(driftTimer);
  shot = { kind, target };
  feed.classList.toggle("graphic", kind === "graphic");
  if (kind === "graphic") return;
  const r = regionFor(kind, target);
  stage.style.transition = animate ? `transform ${ms}ms cubic-bezier(.45,.05,.25,1)` : "none";
  stage.style.transform = transformFor(r);
  ORDER.forEach((id) => {
    const inFocus = kind === "wide" || id === target || (Array.isArray(target) && target.includes(id));
    document.getElementById(`p-${id}`)?.classList.toggle("soft", !inFocus);
  });
  feed.dataset.shot = kind;
  // a held shot creeps in slowly, so the picture is never completely static
  driftTimer = setTimeout(() => {
    stage.style.transition = "transform 14s linear";
    stage.style.transform = transformFor(r, kind === "wide" ? 1.03 : 1.035);
  }, animate ? ms + 50 : 60);
}

function locked() { return performance.now() < lockedUntil; }

function lock(kind, ms, then) {
  lockKind = kind; lockedUntil = performance.now() + ms;
  clearTimeout(graphicTimer);
  afterLock = then;
  graphicTimer = setTimeout(() => { lockKind = null; afterLock?.(); }, ms);
}

// ---------------------------------------------------------------- directing
const neighbours = (a, b) => a && b && Math.abs(ORDER.indexOf(a) - ORDER.indexOf(b)) === 1;

/** A presenter starts a line. Choose the shot like a studio director would. */
export function onLine(line) {
  const prev = lastSpeaker;
  lastSpeaker = line.speaker;
  if (locked()) { afterLock = () => cutToSpeaker(line.speaker, prev); return; }
  if (line.cue === "fly") {
    frame("close", line.speaker, false);                            // anchor on camera for the hand-off...
    setTimeout(() => cutToGraphic(), 2300);                         // ...then cut to the map as it flies
    return;
  }
  if (prev === line.speaker && shot.kind !== "graphic" && Math.random() < 0.75) return;   // hold the shot
  cutToSpeaker(line.speaker, prev);
}

function cutToSpeaker(id, prev) {
  if (!id) return frame("wide", null, false);
  const r = Math.random();
  if (prev && prev !== id && neighbours(prev, id) && r < 0.28) {
    const pair = ORDER.indexOf(prev) < ORDER.indexOf(id) ? [prev, id] : [id, prev];
    frame("two", pair, false);
  } else if (r > 0.92) frame("wide", null, false);
  else frame("close", id, false);
}

export function cutToGraphic() {
  frame("graphic", null, false);
  lock("graphic", GRAPHIC_HOLD_MS, () => cutToSpeaker(lastSpeaker, null));
}

/** Something big happened: pan out to all four, hold, then go back to whoever is talking. */
export function panOut() {
  if (shot.kind === "graphic") feed.classList.remove("graphic");
  frame("wide", null, true, 2000);
  lock("moment", MOMENT_HOLD_MS, () => cutToSpeaker(lastSpeaker, null));
}

/** Nobody talking for a while: settle on the wide shot. */
export function onIdle() {
  lastSpeaker = null;
  if (!locked()) frame("wide", null, true, 3000);
}

export const currentShot = () => shot;
