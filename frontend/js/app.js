import { ballFor } from "./balls.js";
import { mapCaption, renderLeaderboard, renderSlide, showBanner } from "./hud.js";
import { initMap, showSlide } from "./map.js";

const state = { slide: null, offsetMs: 0, sport: null };

// ---------------------------------------------------------- progress bar
const fill = document.getElementById("progress-fill");
const ball = document.getElementById("progress-ball");
const label = document.getElementById("progress-label");
const bar = document.getElementById("progress");
const TRACK_LEFT = 40, TRACK_WIDTH = 1920 - 80;

function tick() {
  const s = state.slide;
  if (s) {
    const start = Date.parse(s.started_at_utc), end = Date.parse(s.ends_at_utc);
    const now = Date.now() + state.offsetMs;
    const frac = Math.min(1, Math.max(0, (now - start) / Math.max(1, end - start)));
    fill.style.width = `${frac * 100}%`;
    const elapsed = (now - start) / 1000;
    ball.style.transform = `translateX(${frac * TRACK_WIDTH}px) rotate(${elapsed * 240}deg)`;
    const remain = Math.max(0, Math.ceil((end - now) / 1000));
    label.textContent = `${s.slide_type.replace(/_/g, " ")} · ${remain}s`;
  }
  requestAnimationFrame(tick);
}

function setSport(sport) {
  if (sport === state.sport) return;
  state.sport = sport;
  ball.innerHTML = ballFor(sport); // static trusted SVG
}

// ---------------------------------------------------------------- socket
function applySlide(slide) {
  const isNew = !state.slide || state.slide.slide_id !== slide.slide_id;
  state.slide = slide;
  setSport(slide.payload.sport || slide.payload.league?.sport);
  bar.classList.toggle("superchat", !!slide.payload.superchat);
  if (isNew) {
    if (slide.payload.superchat) showBanner(null);
    renderSlide(slide);
    showSlide(slide);
    mapCaption(slide);
  }
}

function connect() {
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/stream`);
  const conn = document.getElementById("conn");
  let ping;
  ws.onopen = () => { conn.classList.add("hidden"); ping = setInterval(() => ws.readyState === 1 && ws.send("ping"), 20000); };
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.server_now_utc) state.offsetMs = Date.parse(msg.server_now_utc) - Date.now();
    switch (msg.type) {
      case "slide":
        if (msg.slide) applySlide(msg.slide);
        renderLeaderboard(msg.leaderboard);
        break;
      case "slide_update":
        if (state.slide && msg.slide_id === state.slide.slide_id) {
          state.slide = { ...state.slide, payload: msg.payload };
          renderSlide(state.slide, true);
        }
        break;
      case "superchat_incoming":
        showBanner(msg.banner, "incoming");
        if (state.slide && msg.ends_at_utc) state.slide = { ...state.slide, ends_at_utc: msg.ends_at_utc };
        break;
      case "superchat_thanks":
        showBanner(msg.banner, "thanks");
        break;
    }
  };
  ws.onclose = () => { clearInterval(ping); conn.classList.remove("hidden"); setTimeout(connect, 2000); };
}

initMap();
renderLeaderboard([]);
connect();
requestAnimationFrame(tick);
