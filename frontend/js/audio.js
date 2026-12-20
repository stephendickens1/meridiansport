// Procedural, royalty-free soundtrack: Web Audio only, no samples, nothing for Content ID to match.
// Reactive generative music driven by stream state (setMusicState):
//  - tempo glides 68 BPM (quiet) -> 92 BPM (many live games / Super Chats / deep dives)
//  - rotates between warm modal progressions every 4-8 bars, one chord per bar
//  - pad low-pass breathes 280-520 Hz on a slow 0.04 Hz LFO, with asynchronous stereo drift
//  - FM-bell melody density follows energy: sparse single notes -> syncopated pentatonic phrases
//  - muted sub-bass root pulse when busy; Super Chats get a filter swell + ascending arpeggio
const params = new URLSearchParams(location.search);
const STORE_KEY = "meridian.audio";

const mtof = (m) => 440 * Math.pow(2, (m - 69) / 12);
// chords voiced low and close; `penta` is the melody scale (MIDI, octave 5); `root` per chord for the bass
const PROGRESSIONS = [
  { name: "F-C-Am-G6",  chords: [[53, 57, 60, 64], [48, 55, 59, 64], [45, 52, 55, 60], [43, 50, 52, 59]], roots: [41, 36, 45, 43], penta: [72, 74, 76, 79, 81] },
  { name: "D-Bm-G-A6",  chords: [[50, 54, 57, 61], [47, 50, 54, 57], [43, 50, 54, 59], [45, 52, 54, 61]], roots: [38, 47, 43, 45], penta: [74, 76, 78, 81, 83] },
  { name: "C-Em-F-Gsus",chords: [[48, 52, 55, 59], [52, 55, 59, 62], [53, 57, 60, 64], [43, 48, 50, 55]], roots: [36, 40, 41, 43], penta: [72, 74, 76, 79, 81] },
  { name: "Eb-Cm-Ab-Bb6",chords: [[51, 55, 58, 62], [48, 51, 55, 58], [44, 51, 55, 60], [46, 53, 55, 62]], roots: [39, 36, 44, 46], penta: [75, 77, 79, 82, 84] },
];
const BPM_MIN = 68, BPM_MAX = 92;
const PAD_GAIN = 0.08;
const LOOKAHEAD = 0.25;                 // seconds of audio scheduled ahead of the clock

let ctx = null, out = null, master = null, speechBus = null, padBus = null, fxIn = null, padLP = null, padPan = null;
let running = false, enabled = localStorage.getItem(STORE_KEY) !== "off";
let timer = null;
const pill = () => document.getElementById("audio-toggle");

// ---- stream state -> musical energy (0..1)
const mood = { liveTotal: 0, deepDive: false, superchatAt: -1e9, bpm: BPM_MIN };
let prog = 0, chordIdx = 0, barsLeft = 6, nextBarAt = 0;

/** Feed stream state in; the music follows over the next bars. */
export function setMusicState({ liveTotal, deepDive } = {}) {
  if (typeof liveTotal === "number") mood.liveTotal = liveTotal;
  if (typeof deepDive === "boolean") mood.deepDive = deepDive;
}
function energy() {
  const live = Math.min(1, mood.liveTotal / 40);                                   // ~40 live games = full
  const sc = Math.max(0, 1 - (performance.now() - mood.superchatAt) / 90000);      // Super Chat glow, ~90 s
  return Math.min(1, live * 0.65 + (mood.deepDive ? 0.25 : 0) + sc * 0.5);
}

function impulse(seconds = 2.8, decay = 2.6) {
  const len = Math.floor(ctx.sampleRate * seconds);
  const buf = ctx.createBuffer(2, len, ctx.sampleRate);
  for (let c = 0; c < 2; c++) {
    const d = buf.getChannelData(c);
    for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, decay);
  }
  return buf;
}

function lfo(freq, depth, target, type = "sine") {
  const o = ctx.createOscillator(), g = ctx.createGain();
  o.type = type; o.frequency.value = freq; g.gain.value = depth;
  o.connect(g).connect(target); o.start();
}

function build() {
  ctx = new (window.AudioContext || window.webkitAudioContext)();
  // out = the AUDIO ON / MUTE gain for everything; master = music + effects (ducked under the presenters)
  out = ctx.createGain();
  out.gain.value = 0;
  master = ctx.createGain();
  const comp = ctx.createDynamicsCompressor();
  comp.threshold.value = -18; comp.ratio.value = 3;
  master.connect(comp).connect(out).connect(ctx.destination);
  speechBus = ctx.createGain();
  speechBus.gain.value = 1.0;
  speechBus.connect(out);

  // shared effects: reverb + stereo ping-pong delay
  fxIn = ctx.createGain();
  const verb = ctx.createConvolver(); verb.buffer = impulse();
  const verbGain = ctx.createGain(); verbGain.gain.value = 0.55;
  fxIn.connect(verb).connect(verbGain).connect(master);
  const merger = ctx.createChannelMerger(2);
  const dl = ctx.createDelay(2), dr = ctx.createDelay(2), fb = ctx.createGain(), dGain = ctx.createGain();
  dl.delayTime.value = 0.37; dr.delayTime.value = 0.53; fb.gain.value = 0.32; dGain.gain.value = 0.35;
  fxIn.connect(dl); dl.connect(dr); dr.connect(fb).connect(dl);
  dl.connect(merger, 0, 0); dr.connect(merger, 0, 1);
  merger.connect(dGain).connect(master);

  // pad bus: breathing low-pass (400 Hz ± 120 Hz at 0.04 Hz) and asynchronous stereo drift
  padLP = ctx.createBiquadFilter();
  padLP.type = "lowpass"; padLP.frequency.value = 400; padLP.Q.value = 0.6;
  lfo(0.04, 120, padLP.frequency);
  padPan = ctx.createStereoPanner();
  lfo(0.027, 0.28, padPan.pan, "triangle");
  padBus = ctx.createGain(); padBus.gain.value = PAD_GAIN;
  padBus.connect(padLP).connect(padPan);
  padPan.connect(master); padPan.connect(fxIn);
}

function padChord(notes, t, barDur) {
  const dur = barDur + 3.5;                                    // overlaps into the next bar
  const swell = Math.min(2.6, barDur * 0.7);
  for (const m of notes) {
    for (const [type, cents, pan] of [["sine", -7, -0.4], ["triangle", 6, 0.4]]) {
      const o = ctx.createOscillator(), g = ctx.createGain(), p = ctx.createStereoPanner();
      o.type = type; o.frequency.value = mtof(m); o.detune.value = cents + (Math.random() * 4 - 2);
      p.pan.value = pan;
      g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(0.2, t + swell);
      g.gain.setValueAtTime(0.2, t + barDur);
      g.gain.linearRampToValueAtTime(0, t + dur);
      o.connect(g).connect(p).connect(padBus);
      o.start(t); o.stop(t + dur + 0.1);
    }
  }
}

// soft FM bell
function bell(midi, when = 0, level = 0.05, decay = 1.8, at = null) {
  const t = at ?? ctx.currentTime + when, f = mtof(midi);
  const car = ctx.createOscillator(), mod = ctx.createOscillator(), modGain = ctx.createGain(), env = ctx.createGain();
  car.type = "sine"; mod.type = "sine";
  car.frequency.value = f; mod.frequency.value = f * 3.5;
  modGain.gain.setValueAtTime(f * 1.2, t);
  modGain.gain.exponentialRampToValueAtTime(f * 0.05, t + decay * 0.6);
  mod.connect(modGain).connect(car.frequency);
  env.gain.setValueAtTime(0.0001, t);
  env.gain.exponentialRampToValueAtTime(level, t + 0.012);
  env.gain.exponentialRampToValueAtTime(0.0001, t + decay);
  car.connect(env);
  env.connect(master); env.connect(fxIn);
  car.start(t); mod.start(t);
  car.stop(t + decay + 0.1); mod.stop(t + decay + 0.1);
}

// muted sub-bass pulse: sine + a touch of triangle, low-passed, short thump
function bass(midi, t, level) {
  const o = ctx.createOscillator(), o2 = ctx.createOscillator(), lp = ctx.createBiquadFilter(), g = ctx.createGain();
  o.type = "sine"; o2.type = "triangle";
  o.frequency.value = mtof(midi); o2.frequency.value = mtof(midi);
  lp.type = "lowpass"; lp.frequency.value = 160;
  g.gain.setValueAtTime(0.0001, t);
  g.gain.exponentialRampToValueAtTime(level, t + 0.03);
  g.gain.exponentialRampToValueAtTime(0.0001, t + 0.9);
  o.connect(lp); o2.connect(lp); lp.connect(g).connect(master);
  o.start(t); o2.start(t); o.stop(t + 1); o2.stop(t + 1);
}

const pick = (a) => a[Math.floor(Math.random() * a.length)];

function scheduleBar(t) {
  const e = energy();
  mood.bpm += ((BPM_MIN + (BPM_MAX - BPM_MIN) * e) - mood.bpm) * 0.35;   // glide, never jump
  const beat = 60 / mood.bpm, barDur = beat * 4;
  const P = PROGRESSIONS[prog];

  padChord(P.chords[chordIdx], t, barDur);

  // melody: density follows energy
  if (e < 0.35) {
    if (Math.random() < 0.55) bell(pick(P.penta), 0, 0.042, 2.2, t + beat * pick([0, 1, 2]));   // contemplative
  } else {
    const steps = 8, prob = 0.18 + e * 0.32;
    let last = pick(P.penta);
    for (let i = 0; i < steps; i++) {
      const offbeat = i % 2 === 1;
      if (Math.random() < prob * (offbeat ? 1.25 : 0.8)) {            // lean on the off-beats: syncopation
        const idx = P.penta.indexOf(last) + pick([-1, 1, 1, 2]);       // stepwise phrase motion
        last = P.penta[Math.max(0, Math.min(P.penta.length - 1, idx))];
        bell(last, 0, offbeat ? 0.034 : 0.04, 1.3, t + i * beat / 2 + (offbeat ? beat * 0.04 : 0));
      }
    }
  }
  // sub-bass root pulse when several games are live or a deep dive is on
  if (e >= 0.45 || mood.deepDive) {
    const lvl = 0.05 + 0.05 * e;
    bass(P.roots[chordIdx], t, lvl);
    bass(P.roots[chordIdx], t + beat * 2.5, lvl * 0.7);
  }

  chordIdx = (chordIdx + 1) % P.chords.length;
  if (--barsLeft <= 0 && chordIdx === 0) {                         // rotate progression on a phrase boundary
    let next; do { next = Math.floor(Math.random() * PROGRESSIONS.length); } while (next === prog);
    prog = next; barsLeft = 4 + Math.floor(Math.random() * 5);    // 4-8 bars
  }
  return barDur;
}

function loop() {
  while (nextBarAt < ctx.currentTime + LOOKAHEAD) nextBarAt += scheduleBar(nextBarAt);
  timer = setTimeout(loop, 100);
}

async function start() {
  if (!ctx) build();
  render();
  if (ctx.state === "suspended") { try { await ctx.resume(); } catch (e) { /* needs a gesture */ } }
  if (ctx.state !== "running") { render(); return; }
  if (!running) { running = true; nextBarAt = ctx.currentTime + 0.1; loop(); }
  out.gain.cancelScheduledValues(ctx.currentTime);
  out.gain.setValueAtTime(out.gain.value, ctx.currentTime);
  out.gain.linearRampToValueAtTime(1, ctx.currentTime + 2);
  render();
}
function stop() {
  if (ctx && out) {
    out.gain.cancelScheduledValues(ctx.currentTime);
    out.gain.setValueAtTime(out.gain.value, ctx.currentTime);
    out.gain.linearRampToValueAtTime(0, ctx.currentTime + 0.4);
    // stop scheduling new bars once faded; the context stays running so un-muting needs no new gesture
    setTimeout(() => { if (!enabled) { clearTimeout(timer); running = false; } }, 500);
  }
  render();
}

function render() {
  const el = pill();
  if (!el) return;
  const live = enabled && ctx && ctx.state === "running";
  el.classList.toggle("on", !!live);
  el.querySelector("span").textContent = !enabled ? "MUTE" : live ? "AUDIO ON" : "AUDIO ON · TAP";
}

// Super Chat harmonic lift: pad filter swells to ~750 Hz, warm ascending arpeggio of the current chord
function lift() {
  const t = ctx.currentTime, f = padLP.frequency;
  f.cancelScheduledValues(t);
  f.setValueAtTime(f.value, t);
  f.linearRampToValueAtTime(750, t + 1.2);
  f.setValueAtTime(750, t + 3.5);
  f.linearRampToValueAtTime(400, t + 9);
  const P = PROGRESSIONS[prog], chord = P.chords[(chordIdx + P.chords.length - 1) % P.chords.length];
  [...chord, chord[0] + 12].forEach((m, i) => bell(m + 24, 0.35 + i * 0.16, 0.05 - i * 0.004, 2.4));
}

// ---------------------------------------------------------------- presenter voices
/** True when sound is switched on and the browser has let the audio context start. */
export const audioLive = () => enabled && !!ctx && ctx.state === "running";
export const audioEnabled = () => enabled;

/** Route a presenter's <audio> element through the mixer; returns an AnalyserNode for lip-sync. */
export function connectVoice(el) {
  if (!ctx) return null;
  const src = ctx.createMediaElementSource(el), an = ctx.createAnalyser();
  an.fftSize = 512;
  src.connect(an).connect(speechBus);
  return an;
}

/** Dip the music under a presenter, and bring it back afterwards. */
export function duck(on) {
  if (!ctx || !master) return;
  const t = ctx.currentTime;
  master.gain.cancelScheduledValues(t);
  master.gain.setValueAtTime(master.gain.value, t);
  master.gain.linearRampToValueAtTime(on ? 0.32 : 1, t + (on ? 0.25 : 1.2));
}

export function chime(kind = "slide") {
  if (!enabled || !ctx || ctx.state !== "running") return;
  if (kind === "superchat") {
    mood.superchatAt = performance.now();
    bell(79, 0, 0.11, 2.4); bell(84, 0.28, 0.1, 2.8);                              // G5 -> C6, brighter
    lift();
  } else { bell(76, 0, 0.07, 1.6); bell(72, 0.32, 0.06, 2.0); }                     // E5 -> C5 "bing-bong"
}

// ---------------------------------------------------------------- map whoosh
const R_KM = 6371;
export function haversineKm([lng1, lat1], [lng2, lat2]) {
  const r = Math.PI / 180, dLat = (lat2 - lat1) * r, dLng = (lng2 - lng1) * r;
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(lat1 * r) * Math.cos(lat2 * r) * Math.sin(dLng / 2) ** 2;
  return 2 * R_KM * Math.asin(Math.min(1, Math.sqrt(a)));
}

// Distance tiers: duration range (s), sweep path (Hz), peak gain, optional sub-bass drop (Hz)
const WHOOSH = {
  long:   { dur: [1.4, 1.8],  sweep: [180, 950, 240],  peak: 0.20, sub: [105, 42], q: 1.1 },
  medium: { dur: [0.8, 1.1],  sweep: [260, 1200, 350], peak: 0.13, sub: null, q: 1.4 },
  short:  { dur: [0.35, 0.55], sweep: [450, 1400],     peak: 0.06, sub: null, q: 1.8 },
};
export const whooshTier = (km) => (km > 3000 ? "long" : km >= 500 ? "medium" : "short");
const jitter = (v, pct) => v * (1 + (Math.random() * 2 - 1) * pct);
let noiseBuf = null;

function pinkNoise(seconds = 2.5) {
  // Paul Kellet's economy pink-noise filter over white noise
  const len = Math.floor(ctx.sampleRate * seconds), buf = ctx.createBuffer(1, len, ctx.sampleRate), d = buf.getChannelData(0);
  let b0 = 0, b1 = 0, b2 = 0;
  for (let i = 0; i < len; i++) {
    const w = Math.random() * 2 - 1;
    b0 = 0.99765 * b0 + w * 0.099046; b1 = 0.963 * b1 + w * 0.2965162; b2 = 0.57 * b2 + w * 1.0526913;
    d[i] = (b0 + b1 + b2 + w * 0.1848) * 0.2;
  }
  return buf;
}

/** Air-sweep for a camera move from `from` to `to` ([lng, lat]); scaled by great-circle distance. */
export function whoosh(from, to) {
  if (!enabled || !ctx || ctx.state !== "running" || !from || !to) return null;
  const km = haversineKm(from, to), tier = whooshTier(km), cfg = WHOOSH[tier];
  const t0 = ctx.currentTime + 0.02;
  const dur = cfg.dur[0] + Math.random() * (cfg.dur[1] - cfg.dur[0]);
  const attack = dur * jitter(0.42, 0.15);                         // envelope timing varies every jump

  if (!noiseBuf) noiseBuf = pinkNoise();
  const src = ctx.createBufferSource();
  src.buffer = noiseBuf;
  src.playbackRate.value = jitter(1, 0.08);
  const bp = ctx.createBiquadFilter();
  bp.type = "bandpass";
  bp.Q.value = jitter(cfg.q, 0.15);                                 // Q ±15%
  const [f0, f1, f2] = cfg.sweep.map((f) => jitter(f, 0.12));       // centre frequency ±12%
  bp.frequency.setValueAtTime(f0, t0);
  bp.frequency.exponentialRampToValueAtTime(f1, t0 + attack);
  if (f2) bp.frequency.exponentialRampToValueAtTime(f2, t0 + dur);
  const lp = ctx.createBiquadFilter();
  lp.type = "lowpass"; lp.frequency.value = 3200;

  // pan from the side we leave towards the side we travel to (longitude delta, wrapped)
  let dLng = to[0] - from[0];
  if (dLng > 180) dLng -= 360; else if (dLng < -180) dLng += 360;
  const side = Math.max(-1, Math.min(1, dLng / 60)) * 0.6;
  const pan = ctx.createStereoPanner();
  pan.pan.setValueAtTime(-side, t0);
  pan.pan.linearRampToValueAtTime(side, t0 + dur);

  const g = ctx.createGain();
  g.gain.setValueAtTime(0.0001, t0);
  g.gain.exponentialRampToValueAtTime(jitter(cfg.peak, 0.08), t0 + attack);
  g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
  src.connect(bp).connect(lp).connect(pan).connect(g);
  g.connect(master); g.connect(fxIn);
  src.start(t0, Math.random() * 0.5);
  src.stop(t0 + dur + 0.05);

  if (cfg.sub) {                                                    // sub-bass drop on long leaps
    const o = ctx.createOscillator(), sg = ctx.createGain();
    o.type = "sine";
    o.frequency.setValueAtTime(cfg.sub[0], t0);
    o.frequency.exponentialRampToValueAtTime(cfg.sub[1], t0 + dur);
    sg.gain.setValueAtTime(0.0001, t0);
    sg.gain.exponentialRampToValueAtTime(0.09, t0 + attack * 0.8);
    sg.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    o.connect(sg).connect(master);
    o.start(t0); o.stop(t0 + dur + 0.05);
  }
  return { km: Math.round(km), tier, dur: +dur.toFixed(2) };
}

export function initAudio() {
  const el = pill();
  el?.addEventListener("click", (e) => {
    e.stopPropagation();
    enabled = !enabled;
    localStorage.setItem(STORE_KEY, enabled ? "on" : "off");
    enabled ? start() : stop();
  });
  // Browsers block audio until a gesture; OBS / headless (with ?autoplay=1 and an autoplay policy flag) start at once.
  const resume = () => { if (enabled) start(); };
  ["pointerdown", "keydown", "touchstart"].forEach((ev) => window.addEventListener(ev, resume, { once: true, passive: true }));
  if (enabled || params.get("autoplay") === "1") {
    if (params.get("autoplay") === "1") enabled = true;
    start();
  }
  render();
}
