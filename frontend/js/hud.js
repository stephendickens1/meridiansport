// Dashboard renderer. All text goes through textContent (never innerHTML) so chat-originated strings can't inject markup.
import { regionName } from "./map.js";

const $ = (id) => document.getElementById(id);

export function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "style") el.style.cssText = v;
    else el.setAttribute(k, v);
  }
  for (const kid of kids.flat()) {
    if (kid == null || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

const SPORT = { soccer: "Soccer", nfl: "NFL", cfl: "CFL", nba: "NBA", mlb: "MLB", nhl: "NHL", rugby: "Rugby", cricket: "Cricket" };
const REASON = { priority: "Global Rotation", tier4_wildcard: "Wildcard Spotlight", chat_request: "Viewer Request",
  superchat: "Super Chat Request", auto_deep_dive: "Auto Deep Dive", fallback_deep_dive: "Auto Deep Dive" };
const ord = (n) => { const s = ["th", "st", "nd", "rd"], v = n % 100; return n + (s[(v - 20) % 10] || s[v] || s[0]); };
const ko = (iso) => (iso || "").slice(11, 16) || "TBD";
const scoreTxt = (f) => (f.status === "scheduled" ? "vs" : `${f.home_score}-${f.away_score}`);
const tagTime = (f) => (f.status === "scheduled" ? ko(f.kickoff_utc) : f.clock);

// ------------------------------------------------------------ mini charts
const NS = "http://www.w3.org/2000/svg";
function svg(w, hgt, ...kids) {
  const s = document.createElementNS(NS, "svg");
  s.setAttribute("width", w); s.setAttribute("height", hgt); s.setAttribute("viewBox", `0 0 ${w} ${hgt}`);
  kids.forEach((k) => s.append(k));
  return s;
}
function sv(tag, attrs) { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); return e; }

function sparkline(data, color, smooth = false, w = 96, hgt = 34) {
  const d = (data && data.length > 1) ? data : [0, ...(data || [0])];
  const max = Math.max(...d), min = Math.min(...d), span = max - min || 1;
  const pts = d.map((v, i) => [(i / (d.length - 1)) * w, hgt - 3 - ((v - min) / span) * (hgt - 6)]);
  let path = `M${pts[0][0]},${pts[0][1]}`;
  for (let i = 1; i < pts.length; i++) {
    if (smooth) { const [x0, y0] = pts[i - 1], [x1, y1] = pts[i], mx = (x0 + x1) / 2; path += ` C${mx},${y0} ${mx},${y1} ${x1},${y1}`; }
    else path += ` L${pts[i][0]},${pts[i][1]}`;
  }
  const gid = `g${Math.random().toString(36).slice(2, 8)}`;
  const grad = sv("linearGradient", { id: gid, x1: 0, y1: 0, x2: 0, y2: 1 });
  grad.append(sv("stop", { offset: "0", "stop-color": color, "stop-opacity": "0.35" }), sv("stop", { offset: "1", "stop-color": color, "stop-opacity": "0" }));
  const defs = sv("defs", {}); defs.append(grad);
  return svg(w, hgt, defs, sv("path", { d: `${path} L${w},${hgt} L0,${hgt} Z`, fill: `url(#${gid})` }),
    sv("path", { d: path, fill: "none", stroke: color, "stroke-width": 2, "stroke-linecap": "round" }),
    sv("circle", { cx: pts.at(-1)[0], cy: pts.at(-1)[1], r: 2.8, fill: color }));
}
function bars(data, color, n = 8, w = 96, hgt = 34) {
  const d = (data || []).slice(-n);
  while (d.length < n) d.unshift(0);
  const max = Math.max(...d, 1), bw = w / n;
  return svg(w, hgt, ...d.map((v, i) => sv("rect", { x: i * bw + 1.5, y: hgt - Math.max(2, (v / max) * hgt), width: bw - 3,
    height: Math.max(2, (v / max) * hgt), rx: 1.5, fill: color, opacity: i === n - 1 ? 1 : 0.55 })));
}

function kpi(id, value, chart, sub) {
  const el = $(id);
  el.querySelector(".k-val").textContent = value;
  el.querySelector(".k-chart").replaceChildren(chart);
  el.querySelector(".k-sub").textContent = sub;
}

export function renderTelemetry(t) {
  if (!t) return;
  const split = Object.entries(t.live_by_sport || {}).slice(0, 4).map(([s, n]) => `${SPORT[s] || s} ${n}`).join(" · ");
  kpi("kpi-live", t.live_total, sparkline(t.hist_live, "#22D3EE"), split || "No live games");
  kpi("kpi-leagues", t.active_leagues, sparkline(t.hist_active, "#FB7A4B", true), `across ${t.countries} countries`);
  const top = t.top_superchat;
  kpi("kpi-sc", top ? `£${Number(top.total_amount_gbp).toFixed(2)}` : "£0", bars(t.recent_superchats, "#10B981"),
    top ? `${top.name} · ${top.superchat_count} Super Chat${top.superchat_count === 1 ? "" : "s"}` : "No Super Chats yet");
  kpi("kpi-queue", t.queue_len, bars(t.hist_queue, "#F59E0B"),
    t.queue_next ? `Next: ${t.queue_next} · ${t.slide_remaining}s remaining` : `Rotation · ${t.slide_remaining}s remaining`);
  const tk = $("ticker");
  if (t.busiest) {
    tk.replaceChildren("Busiest league right now: ", h("b", {}, t.busiest.league),
      `, with ${t.busiest.live} match${t.busiest.live === 1 ? "" : "es"} live`);
  } else tk.textContent = "Quiet spell — rotating through today's results and deep dives";
}

// ------------------------------------------------------------ header + glass
export function renderChrome(slide) {
  const p = slide.payload;
  const mode = slide.slide_type === "league" ? "league" : slide.slide_type === "team_deep_dive" ? "club" : "player";
  document.querySelectorAll(".mode").forEach((m) => m.classList.toggle("active", m.dataset.mode === mode));
  const reason = REASON[slide.meta?.reason] || "Global Rotation";
  let status, title, l1, l2;
  if (mode === "league") {
    const lg = p.league, region = regionName(lg.country_codes);
    const active = p.fixtures.filter((f) => f.status !== "final").length;
    status = `Following ${lg.name} • ${region}`;
    title = lg.name;
    l1 = `${active} fixture${active === 1 ? "" : "s"} active across ${region}` + (p.live_count ? ` · ${p.live_count} live` : "");
    l2 = `${reason} • ${p.live_count ? "Live Coverage" : SPORT[lg.sport] || lg.sport}`;
  } else if (mode === "club") {
    status = `Deep Dive • ${p.team.name}`;
    title = p.team.name;
    l1 = `${p.team.stadium_name} · ${p.league.name}`;
    l2 = `${SPORT[p.sport] || p.sport} • ${reason}`;
  } else {
    status = `Deep Dive • ${p.player.name}`;
    title = p.player.name;
    l1 = `${(p.player.career_clubs || []).length} career clubs · ${p.player.is_retired ? "Retired" : "Active"}`;
    l2 = `${SPORT[p.sport] || p.sport} • ${reason}`;
  }
  $("status-line").textContent = status;
  $("glass-title").textContent = title;
  $("glass-line1").textContent = l1;
  $("glass-line2").textContent = l2;
}

// ------------------------------------------------------------ sidebar
function stBadge(f) { return h("span", { class: `st ${f.status}` }, f.status === "live" ? f.clock || "LIVE" : f.status === "final" ? f.clock || "FT" : `KO ${ko(f.kickoff_utc)}`); }

function matchCard(f, label) {
  return h("div", { class: `feat ${f.status === "live" ? "live" : f.status === "final" ? "final" : "dive"}` },
    h("div", { class: "feat-top" }, h("span", {}, label), stBadge(f)),
    h("div", { class: "match" }, h("div", { class: "t h" }, f.home),
      h("div", { class: `sc ${f.status === "scheduled" ? "vs" : ""}` }, f.status === "scheduled" ? "vs" : `${f.home_score} – ${f.away_score}`),
      h("div", { class: "t" }, f.away)));
}

function fixtureTag(f) {
  return h("div", { class: `tag ${f.status}` }, h("i"), h("span", {}, `${f.home} ${scoreTxt(f)} ${f.away}`), h("em", {}, tagTime(f)));
}

function scRibbon(p) {
  return p.superchat ? h("span", { class: "sc-ribbon" }, `★ £${p.superchat.amount_gbp.toFixed(2)} · ${p.superchat.author}`) : null;
}

function standingsTable(top, bottom) {
  const row = (r, cls = "") => h("tr", { class: `${cls} ${r.team_id ? "feat-row" : ""}` },
    h("td", { class: "p" }, r.pos), h("td", { class: "n" }, r.team), h("td", { class: "r" }, `${r.played} GP`), h("td", { class: "v" }, r.points));
  return h("table", { class: "tbl" }, top.map((r) => row(r)),
    bottom.length ? h("tr", { class: "gap" }, h("td", { colspan: 4 }, "· · ·")) : null, bottom.map((r) => row(r, "bottom")));
}

function leaderboardTable(rows) {
  if (!rows?.length) return h("div", { class: "empty" }, "No Super Chats yet. Super Chat with !team [club] to put your club on the board.");
  return h("table", { class: "tbl" }, rows.map((r) => h("tr", {},
    h("td", { class: "p" }, r.rank), h("td", { class: "n" }, h("span", { class: "sw", style: `background:${r.primary_color}` }), r.name),
    h("td", { class: "r" }, `×${r.superchat_count}`), h("td", { class: "v" }, `£${Number(r.total_amount_gbp).toFixed(2)}`))));
}

let lastLeaderboard = [];
let current = null;

function renderLeagueSide(p) {
  $("featured-title").textContent = "Live & Latest";
  $("featured-meta").textContent = `${p.fixtures.length} fixtures today`;
  const lead = p.fixtures.find((f) => f.status === "live") || p.fixtures.find((f) => f.status === "final") || p.fixtures[0];
  $("featured").replaceChildren(lead ? matchCard(lead, lead.status === "live" ? "Headline match" : lead.status === "final" ? "Latest result" : "Up next")
    : h("div", { class: "empty" }, "No fixtures today."));
  $("tags").replaceChildren(...p.fixtures.filter((f) => f !== lead).slice(0, 12).map(fixtureTag));
  $("bottom-title").textContent = "Standings";
  $("bottom-meta").textContent = p.standings_bottom.length ? "Top 5 · Bottom 3" : "Top 5";
  $("bottom").replaceChildren(p.standings_top.length ? standingsTable(p.standings_top, p.standings_bottom)
    : h("div", { class: "empty" }, "Standings unavailable."));
}

function renderTeamSide(p) {
  const t = p.team, f = p.live_fixture || p.next_fixture || p.last_fixture;
  $("featured-title").textContent = "Deep Dive Dossier";
  $("featured-meta").textContent = p.league.name;
  $("featured").replaceChildren(h("div", { class: "feat dive" },
    h("div", { class: "feat-top" }, h("span", {}, "Club profile"), scRibbon(p)),
    h("div", { class: "dive-name" }, t.name),
    h("div", { class: "dive-sub" }, t.stadium_name),
    h("div", { class: "dive-stats" },
      p.rank ? h("span", { class: "mini" }, h("b", {}, ord(p.rank)), `of ${p.league_size}`) : null,
      f ? h("span", { class: "mini" }, h("b", {}, scoreTxt(f)), `${f.home === t.name ? "v " + f.away : "at " + f.home} · ${tagTime(f)}`) : null,
      p.form.length ? h("span", { class: "form" }, p.form.map((r) => h("span", { class: `fp ${r}` }, r))) : null),
    h("p", { class: "dive-body" }, t.history_summary || ""),
    h("ol", { class: "moments" }, t.best_moments.slice(0, 3).map((m, i) => h("li", {}, h("b", {}, `0${i + 1}`), m)))));
  $("tags").replaceChildren(...t.key_achievements.map((a) => h("div", { class: "tag honour" }, h("i"), h("span", {}, a))));
  renderLeaderboardBlock();
}

function renderPlayerSide(p) {
  const pl = p.player;
  $("featured-title").textContent = "Deep Dive Dossier";
  $("featured-meta").textContent = SPORT[p.sport] || p.sport;
  $("featured").replaceChildren(h("div", { class: "feat dive" },
    h("div", { class: "feat-top" }, h("span", { class: `badge ${pl.is_retired ? "retired" : "active"}` }, pl.is_retired ? "RETIRED" : "ACTIVE"), scRibbon(p)),
    h("div", { class: "dive-name" }, pl.name),
    h("div", { class: "dive-stats" },
      p.current_team ? h("span", { class: "mini" }, h("b", {}, p.current_team), "current") : null,
      p.best_known_for ? h("span", { class: "mini" }, h("b", {}, p.best_known_for), "best known for") : null,
      p.live_fixture ? h("span", { class: "mini" }, h("b", {}, scoreTxt(p.live_fixture)), tagTime(p.live_fixture)) : null),
    h("p", { class: "dive-body" }, pl.summary || ""),
    h("ol", { class: "moments" }, pl.career_clubs.slice(-3).map((c) => h("li", {}, h("b", {}, c.from), `${c.name}${c.to ? " → " + c.to : " → present"}`)))));
  $("tags").replaceChildren(...pl.honours.map((a) => h("div", { class: "tag honour" }, h("i"), h("span", {}, a))));
  renderLeaderboardBlock();
}

function renderLeaderboardBlock() {
  $("bottom-title").textContent = "Super Chat Leaderboard";
  $("bottom-meta").textContent = "Top funded clubs";
  $("bottom").replaceChildren(leaderboardTable(lastLeaderboard));
}

export function renderSlide(slide) {
  current = slide;
  renderChrome(slide);
  const p = slide.payload;
  if (slide.slide_type === "league") renderLeagueSide(p);
  else if (slide.slide_type === "team_deep_dive") renderTeamSide(p);
  else renderPlayerSide(p);
}

export function setLeaderboard(rows) {
  lastLeaderboard = rows || [];
  if (current && current.slide_type !== "league") renderLeaderboardBlock();
}

// ------------------------------------------------------------ banner
let bannerTimer = null;
export function showBanner(b, kind = "incoming") {
  const el = $("banner");
  clearTimeout(bannerTimer);
  if (!b) { el.classList.add("hidden"); return; }
  el.replaceChildren(
    h("div", { class: "b-k" }, kind === "incoming" ? `★ Super Chat · £${b.amount_gbp.toFixed(2)}` : "★ Super Chat"),
    h("div", { class: "b-m" }, kind === "incoming" ? `Incoming: ${b.entity_name}` : `Thank you, ${b.author}!`),
    h("div", { class: "b-s" }, kind === "incoming" ? `from ${b.author} · ${b.entity_type === "player" ? "player" : "club"} deep dive in moments`
      : `£${b.amount_gbp.toFixed(2)}`));
  el.classList.remove("hidden");
  el.style.animation = "none"; void el.offsetWidth; el.style.animation = "";
  bannerTimer = setTimeout(() => el.classList.add("hidden"), kind === "incoming" ? 7000 : 6000);
}
