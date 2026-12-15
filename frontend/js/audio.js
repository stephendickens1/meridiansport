// Procedural, royalty-free soundtrack: Web Audio only, no samples, nothing for Content ID to match.
//  - warm detuned pad through a ~380 Hz low-pass, stereo ping-pong delay and a generated reverb
//  - sparse bell-like FM "bing-bong" melody on a pentatonic set
//  - two-note chimes for slide transitions and Super Chats
const params = new URLSearchParams(location.search);
const STORE_KEY = "meridian.audio";

const mtof = (m) => 440 * Math.pow(2, (m - 69) / 12);
// Fmaj7 -> Cmaj7 -> Am7 -> G6, voiced low and close
const CHORDS = [[53, 57, 60, 64], [48, 55, 59, 64], [45, 52, 55, 60], [43, 50, 52, 59]];
const MELODY = [72, 76, 79, 71, 74];          // C5 E5 G5 B4 D5
const CHORD_SECONDS = 9;
const PAD_GAIN = 0.08;

let ctx = null, master = null, padBus = null, fxIn = null;
let running = false, enabled = localStorage.getItem(STORE_KEY) !== "off";
let chordIdx = 0, chordTimer = null, melodyTimer = null;
const pill = () => document.getElementById("audio-toggle");

function impulse(seconds = 2.8, decay = 2.6) {
  const len = Math.floor(ctx.sampleRate * seconds);
  const buf = ctx.createBuffer(2, len, ctx.sampleRate);
  for (let c = 0; c < 2; c++) {
    const d = buf.getChannelData(c);
    for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, decay);
  }
  return buf;
}

function build() {
  ctx = new (window.AudioContext || window.webkitAudioContext)();
  master = ctx.createGain();
  master.gain.value = 0;
  const comp = ctx.createDynamicsCompressor();
  comp.threshold.value = -18; comp.ratio.value = 3;
  master.connect(comp).connect(ctx.destination);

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

  // pad bus: low-pass warmth
  const lp = ctx.createBiquadFilter();
  lp.type = "lowpass"; lp.frequency.value = 380; lp.Q.value = 0.6;
  padBus = ctx.createGain(); padBus.gain.value = PAD_GAIN;
  padBus.connect(lp);
  lp.connect(master); lp.connect(fxIn);
}

function padChord(notes) {
  const t = ctx.currentTime, dur = CHORD_SECONDS + 4;
  for (const m of notes) {
    for (const [type, cents, pan] of [["sine", -7, -0.4], ["triangle", 6, 0.4]]) {
      const o = ctx.createOscillator(), g = ctx.createGain(), p = ctx.createStereoPanner();
      o.type = type; o.frequency.value = mtof(m); o.detune.value = cents;
      p.pan.value = pan;
      g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(0.22, t + 3.2);           // slow swell
      g.gain.setValueAtTime(0.22, t + CHORD_SECONDS);
      g.gain.linearRampToValueAtTime(0, t + dur);               // overlaps the next chord
      o.connect(g).connect(p).connect(padBus);
      o.start(t); o.stop(t + dur + 0.1);
    }
  }
}

// soft FM bell
function bell(midi, when = 0, level = 0.05, decay = 1.8) {
  const t = ctx.currentTime + when, f = mtof(midi);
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

function scheduleChords() {
  padChord(CHORDS[chordIdx]);
  chordIdx = (chordIdx + 1) % CHORDS.length;
  chordTimer = setTimeout(scheduleChords, CHORD_SECONDS * 1000);
}
function scheduleMelody() {
  if (Math.random() < 0.8) {
    const a = MELODY[Math.floor(Math.random() * MELODY.length)];
    bell(a, 0, 0.045);
    if (Math.random() < 0.45) bell(MELODY[Math.floor(Math.random() * MELODY.length)], 0.42, 0.035);
  }
  melodyTimer = setTimeout(scheduleMelody, 3000 + Math.random() * 4000);
}

async function start() {
  if (!ctx) build();
  if (ctx.state === "suspended") { try { await ctx.resume(); } catch (e) { /* needs a gesture */ } }
  if (ctx.state !== "running") { render(); return; }
  if (!running) { running = true; scheduleChords(); scheduleMelody(); }
  master.gain.cancelScheduledValues(ctx.currentTime);
  master.gain.linearRampToValueAtTime(1, ctx.currentTime + 2);
  render();
}
function stop() {
  if (ctx && master) {
    master.gain.cancelScheduledValues(ctx.currentTime);
    master.gain.linearRampToValueAtTime(0, ctx.currentTime + 0.4);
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

export function chime(kind = "slide") {
  if (!enabled || !ctx || ctx.state !== "running") return;
  if (kind === "superchat") { bell(79, 0, 0.11, 2.4); bell(84, 0.28, 0.1, 2.8); }   // G5 -> C6, brighter
  else { bell(76, 0, 0.07, 1.6); bell(72, 0.32, 0.06, 2.0); }                       // E5 -> C5 "bing-bong"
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
