// The presenter desk: plays each script segment line by line, with voices, lip-sync and captions.
// Voices: premium MP3s from /api/desk/tts/<line> when the server has a TTS key, else the browser's own voices.
// The map only flies when a line with cue "fly" starts ("...and now to Italy"), via the onCue callback.
import { audioEnabled, audioLive, connectVoice, duck } from "./audio.js";
import { presenterSVG } from "./presenters.js";
import { loadRig, mountRig, setRigFrame } from "./rig.js";
import { buildStudio, onIdle, onLine, panOut } from "./director.js";

const IDS = ["ava", "maya", "jess", "sofia"];
const ROLES = { ava: "Lead anchor", maya: "European football", jess: "US sports", sofia: "World sport" };
const NAMES = { ava: "Ava Sterling", maya: "Maya Okafor", jess: "Jess Calloway", sofia: "Sofia Reyes" };
// browser-voice fallback: a different pitch/rate per presenter so they don't all sound the same
const BROWSER_VOICE = { ava: [1.02, 1.0], maya: [0.96, 1.04], jess: [1.1, 1.06], sofia: [0.92, 0.98] };

const $ = (id) => document.getElementById(id);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let onCue = () => {};
let playing = null;          // { slideId, token }
let running = false;
const urgent = [];           // big-moment lines, spoken before the next scripted line
let mouthLevel = 0, mouthTarget = 0, speaker = null, analyser = null, buf = null;
let browserVoices = [];
const rigs = {};             // id -> image rig, for presenters that have artwork in /presenters/<id>/
const smiling = {};          // listeners smile now and then

export function initDesk(cueHandler) {
  onCue = cueHandler;
  $("presenters").innerHTML = IDS.map((id) => `<div class="presenter" id="p-${id}" data-id="${id}">${presenterSVG(id)}</div>`).join("");
  $("plates").innerHTML = IDS.map((id) => `<div class="plate" id="plate-${id}" data-id="${id}"><b>${NAMES[id]}</b><span>${ROLES[id]}</span></div>`).join("");
  buildStudio();
  if ("speechSynthesis" in window) {
    const load = () => { browserVoices = speechSynthesis.getVoices().filter((v) => /^en(-|_)/i.test(v.lang)); };
    load(); speechSynthesis.onvoiceschanged = load;
  }
  scheduleBlinks();
  scheduleSmiles();
  // swap in real artwork where it exists (see frontend/presenters/README.md)
  IDS.forEach(async (id) => {
    const rig = await loadRig(id);
    if (!rig) return;
    const card = $(`p-${id}`);
    card.querySelector("svg.avatar")?.remove();
    card.classList.add("has-rig");
    mountRig(rig, card);
    rigs[id] = rig;
  });
  requestAnimationFrame(animate);
}

function scheduleSmiles() {
  for (const id of IDS) {
    const tick = () => {
      smiling[id] = speaker && speaker !== id && Math.random() < 0.35;
      setTimeout(tick, 2500 + Math.random() * 4000);
    };
    setTimeout(tick, 1500 + Math.random() * 3000);
  }
}

/** A new script for a slide: interrupt whatever is being said and start this story. */
export function playSegment(seg) {
  const token = Symbol(seg.slide_id);
  playing = { slideId: seg.slide_id, token };
  stopSpeech();
  run(seg, token);
}

async function run(seg, token) {
  running = true;
  const lines = seg.lines || [];
  let next = lines[0] ? fetchAudio(lines[0]) : null;
  for (let i = 0; i < lines.length; i++) {
    if (playing?.token !== token) return;
    await speakUrgent(token);
    const line = lines[i];
    const audio = await next;
    next = lines[i + 1] ? fetchAudio(lines[i + 1]) : null;        // prefetch while this one plays
    if (playing?.token !== token) return;
    await say(line, audio, token, seg.slide_id);
    await sleep(320);
  }
  await speakUrgent(token);
  if (playing?.token === token) { caption(null); running = false; onIdle(); }
}

async function say(line, audio, token, slideId) {
  if (line.cue === "fly") onCue(slideId);
  onLine(line);
  setSpeaker(line.speaker, line.text);
  await speak(line, audio, token);
  setSpeaker(null);
}

async function speakUrgent(token) {
  while (urgent.length && playing?.token === token) {
    const line = urgent.shift();
    await say(line, await fetchAudio(line), token, null);
    await sleep(250);
  }
}

/** A goal on air or a Super Chat: pan out to all four and get the line in at the next gap. */
export function playMoment(msg) {
  panOut();
  if (!msg.line) return;
  urgent.push(msg.line);
  if (!running) {                       // nothing being said right now: speak it straight away
    const token = Symbol("moment");
    playing = { slideId: null, token };
    running = true;
    speakUrgent(token).then(() => { if (playing?.token === token) { caption(null); running = false; onIdle(); } });
  }
}

async function fetchAudio(line) {
  try {
    const r = await fetch(`/api/desk/tts/${line.id}`);
    if (r.status !== 200) return null;
    return URL.createObjectURL(await r.blob());
  } catch { return null; }
}

function estimateMs(text) { return Math.max(1400, text.split(/\s+/).length / 2.6 * 1000); }

let currentEl = null;
function speak(line, url, token) {
  return new Promise((resolve) => {
    const done = () => { duck(false); mouthTarget = 0; analyser = null; resolve(); };
    if (url && audioLive()) {                                            // premium voice through the mixer
      const el = new Audio(url);
      el.crossOrigin = "anonymous";
      currentEl = el;
      analyser = connectVoice(el);
      buf = analyser ? new Uint8Array(analyser.fftSize) : null;
      duck(true);
      el.onended = () => { URL.revokeObjectURL(url); done(); };
      el.onerror = done;
      el.play().catch(done);
      return;
    }
    if (url) URL.revokeObjectURL(url);
    if (audioEnabled() && "speechSynthesis" in window && audioLive()) {  // browser voice (development)
      const u = new SpeechSynthesisUtterance(line.text);
      const [pitch, rate] = BROWSER_VOICE[line.speaker];
      u.pitch = pitch; u.rate = rate;
      const female = browserVoices.filter((v) => /female|woman|sonia|libby|hazel|susan|zira|samantha|karen|moira|tessa|serena|kate/i.test(v.name));
      const pool = female.length ? female : browserVoices;
      if (pool.length) u.voice = pool[IDS.indexOf(line.speaker) % pool.length];
      u.onend = u.onerror = done;
      duck(true);
      speechSynthesis.speak(u);
      return;
    }
    setTimeout(done, estimateMs(line.text));                             // muted: captions keep time
  });
}

function stopSpeech() {
  if (currentEl) { currentEl.pause(); currentEl.onended?.(); currentEl = null; }
  if ("speechSynthesis" in window) speechSynthesis.cancel();
  setSpeaker(null);
}

function setSpeaker(id, text) {
  speaker = id;
  IDS.forEach((p) => {
    $(`p-${p}`)?.classList.toggle("speaking", p === id);
    $(`plate-${p}`)?.classList.toggle("on", p === id);
  });
  if (id) caption(id, text);
}

function caption(id, text) {
  const el = $("caption");
  if (!id) { el.classList.add("idle"); return; }
  el.classList.remove("idle");
  el.dataset.speaker = id;
  $("caption-name").textContent = NAMES[id];
  $("caption-text").textContent = text;
}

// ------------------------------------------------------------------ animation
function animate(t) {
  if (speaker) {
    if (analyser && buf) {                                // real lip-sync from the voice's loudness
      analyser.getByteTimeDomainData(buf);
      let sum = 0;
      for (const v of buf) sum += ((v - 128) / 128) ** 2;
      mouthTarget = Math.min(1, Math.sqrt(sum / buf.length) * 5.5);
    } else {                                               // browser voice / muted: a natural-looking flap
      const w = Math.sin(t / 95) * 0.5 + Math.sin(t / 53) * 0.3 + Math.sin(t / 211) * 0.2;
      mouthTarget = Math.max(0, w) * 0.9;
    }
  } else mouthTarget = 0;
  mouthLevel += (mouthTarget - mouthLevel) * 0.45;
  for (const id of IDS) {
    const card = $(`p-${id}`);
    if (!card) continue;
    const open = id === speaker ? mouthLevel : 0;
    const rig = rigs[id];
    if (rig) {                                             // image rig: frame swap + gentle body motion
      setRigFrame(rig, open, card.classList.contains("blink"), smiling[id]);
      const k = IDS.indexOf(id);
      const breath = 1 + Math.sin(t / 1900 + k) * 0.004;
      const sway = Math.sin(t / 2300 + k * 1.7) * (id === speaker ? 0.7 : 0.35);
      const lean = speaker && id !== speaker ? (IDS.indexOf(speaker) > k ? 3 : -3) : 0;   // turn towards the speaker
      const nod = id === speaker ? Math.sin(t / 360) * 1.6 * mouthLevel : 0;
      rig.el.style.transform = `translate(${lean}px, ${nod.toFixed(2)}px) rotate(${sway.toFixed(2)}deg) scale(${breath.toFixed(4)})`;
      continue;
    }
    card.querySelector(".mouth")?.setAttribute("ry", (0.6 + open * 5.2).toFixed(2));
    card.querySelector(".lip-low")?.setAttribute("transform", `translate(0 ${(open * 4.2).toFixed(2)})`);
    const head = card.querySelector(".head");
    if (head) {                                            // speaker gestures; the others listen and turn slightly
      const s = id === speaker ? 1 : 0.35;
      const tilt = Math.sin(t / 1300 + IDS.indexOf(id)) * 2.2 * s + (speaker && id !== speaker ? (IDS.indexOf(speaker) > IDS.indexOf(id) ? 2.5 : -2.5) : 0);
      const nod = id === speaker ? Math.sin(t / 380) * 1.2 * mouthLevel : 0;
      head.setAttribute("transform", `rotate(${tilt.toFixed(2)} 100 130) translate(0 ${nod.toFixed(2)})`);
    }
  }
  requestAnimationFrame(animate);
}

function scheduleBlinks() {
  for (const id of IDS) {
    const blink = () => {
      const card = $(`p-${id}`);
      card?.classList.add("blink");
      setTimeout(() => card?.classList.remove("blink"), 140);
      setTimeout(blink, 2200 + Math.random() * 4200);
    };
    setTimeout(blink, 600 + Math.random() * 3000);
  }
}
