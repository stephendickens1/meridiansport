import { chime, initAudio, setMusicState } from "./audio.js";
import { ballFor } from "./balls.js";
import { renderSlide, renderTelemetry, setLeaderboard, showBanner } from "./hud.js";
import { initMap, showSlide, updateNodes } from "./map.js";
import { initDesk, playMoment, playSegment } from "./desk.js";

// The map flies when the anchor reaches her hand-off line ("...and now to Italy"); 8 s later regardless.
const FLY_FALLBACK_MS = 8000;
let flyPending = null, flyTimer = null;
function flyNow(slideId) {
  if (!flyPending || flyPending.slide_id !== slideId) return;
  clearTimeout(flyTimer);
  showSlide(flyPending);
  flyPending = null;
}
function expectFly(slide) {
  clearTimeout(flyTimer);
  flyPending = slide;
  flyTimer = setTimeout(() => flyNow(slide.slide_id), FLY_FALLBACK_MS);
}

const state = { slide: null, offsetMs: 0, sport: null };
const $ = (id) => document.getElementById(id);

// ---------------------------------------------------------- British clock (GMT/BST)
const fmtTime = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/London", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const fmtDate = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/London", weekday: "long", day: "numeric", month: "long" });
const fmtZone = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/London", timeZoneName: "short" });
function tickClock() {
  const now = new Date(Date.now() + state.offsetMs);
  const zone = fmtZone.formatToParts(now).find((p) => p.type === "timeZoneName")?.value === "BST" ? "BST" : "GMT";
  $("clock-time").textContent = fmtTime.format(now);
  $("clock-date").textContent = `${fmtDate.format(now).replace(",", "")} ${zone}`;
}

// ---------------------------------------------------------- progress bar
const track = $("progress-track"), fill = $("progress-fill"), ball = $("progress-ball"), label = $("progress-label"), bar = $("progress");
function tick() {
  const s = state.slide;
  if (s) {
    const start = Date.parse(s.started_at_utc), end = Date.parse(s.ends_at_utc);
    const now = Date.now() + state.offsetMs;
    const frac = Math.min(1, Math.max(0, (now - start) / Math.max(1, end - start)));
    fill.style.width = `${frac * 100}%`;
    ball.style.transform = `translateX(${frac * track.clientWidth}px) rotate(${((now - start) / 1000) * 240}deg)`;
    label.textContent = `${Math.max(0, Math.ceil((end - now) / 1000))}s`;
  }
  requestAnimationFrame(tick);
}
function setSport(sport) {
  if (sport === state.sport) return;
  state.sport = sport;
  ball.innerHTML = ballFor(sport); // static trusted SVG
}

// ---------------------------------------------------------- socket
function applySlide(slide) {
  const isNew = !state.slide || state.slide.slide_id !== slide.slide_id;
  state.slide = slide;
  setMusicState({ deepDive: slide.slide_type !== "league" });
  setSport(slide.payload.sport || slide.payload.league?.sport);
  bar.classList.toggle("superchat", !!slide.payload.superchat);
  if (slide.payload.superchat && isNew) showBanner(null);
  renderSlide(slide);
  if (isNew) { expectFly(slide); setScreen(slide); if (!slide.payload.superchat) chime("slide"); }
}

// the big screen behind the presenters shows the story we're on
function setScreen(slide) {
  const p = slide.payload;
  const title = slide.slide_type === "league" ? p.league?.name : slide.slide_type === "team_deep_dive" ? p.team?.name : p.player?.name;
  const sub = slide.slide_type === "league" ? `${p.live_count || 0} live now` : slide.slide_type === "team_deep_dive" ? "Club spotlight" : "Player spotlight";
  $("screen-title").textContent = title || "";
  $("screen-sub").textContent = sub;
}

function connect() {
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/stream`);
  let ping;
  ws.onopen = () => { ping = setInterval(() => ws.readyState === 1 && ws.send("ping"), 20000); };
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.server_now_utc) state.offsetMs = Date.parse(msg.server_now_utc) - Date.now();
    if (msg.leaderboard) setLeaderboard(msg.leaderboard);
    if (msg.telemetry) {
      renderTelemetry(msg.telemetry);
      setMusicState({ liveTotal: msg.telemetry.live_total || 0 });
    }
    switch (msg.type) {
      case "slide":
        if (msg.slide) applySlide(msg.slide);
        if (msg.banner && !msg.slide?.payload?.superchat) showBanner(msg.banner, "incoming");
        break;
      case "slide_update":
        if (state.slide && msg.slide_id === state.slide.slide_id) {
          state.slide = { ...state.slide, payload: msg.payload };
          renderSlide(state.slide);
          updateNodes(state.slide);
        }
        break;
      case "desk_segment":
        playSegment(msg);
        break;
      case "desk_moment":
        playMoment(msg);
        break;
      case "superchat_incoming":
        showBanner(msg.banner, "incoming");
        chime("superchat");
        if (state.slide && msg.ends_at_utc) state.slide = { ...state.slide, ends_at_utc: msg.ends_at_utc };
        break;
      case "superchat_thanks":
        showBanner(msg.banner, "thanks");
        chime("superchat");
        break;
    }
  };
  ws.onclose = () => { clearInterval(ping); $("status-line").textContent = "Reconnecting to stream engine…"; setTimeout(connect, 2000); };
}

initMap();
initAudio();
initDesk(flyNow);
tickClock();
setInterval(tickClock, 1000);
connect();
requestAnimationFrame(tick);
