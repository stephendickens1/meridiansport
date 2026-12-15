// Right-hand broadcast HUD. All text is set via textContent (never innerHTML) so chat-originated strings can't inject markup.
const root = () => document.getElementById("hud-content");

function h(tag, attrs = {}, ...kids) {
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

const SPORT_LABEL = { soccer: "Football", nfl: "American Football", cfl: "Canadian Football", nba: "Basketball",
  mlb: "Baseball", nhl: "Ice Hockey", rugby: "Rugby", cricket: "Cricket" };

function kickoff(iso) {
  const d = new Date(iso);
  return isNaN(d) ? "TBD" : `${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")} GMT`;
}
function ordinal(n) { const s = ["th", "st", "nd", "rd"], v = n % 100; return n + (s[(v - 20) % 10] || s[v] || s[0]); }

function statusEl(f) {
  if (f.status === "live") return h("span", { class: "live-badge" }, f.clock || "LIVE");
  if (f.status === "final") return h("span", { class: "status-badge" }, f.clock || "FT");
  return h("span", { class: "status-badge" }, kickoff(f.kickoff_utc));
}

function fixtureRow(f, i) {
  const pending = f.status === "scheduled";
  return h("div", { class: `fixture ${f.status === "live" ? "is-live" : ""}`, style: `animation-delay:${i * 60}ms` },
    statusEl(f),
    h("div", { class: `team home ${f.home_team_id ? "featured" : ""}` }, f.home),
    h("div", { class: `score ${pending ? "pending" : ""}` }, pending ? "vs" : `${f.home_score} – ${f.away_score}`),
    h("div", { class: `team ${f.away_team_id ? "featured" : ""}` }, f.away));
}

function table(rows, cls) {
  return h("table", { class: `table ${cls}` }, rows.map((r) =>
    h("tr", { class: r.team_id ? "featured" : "" }, h("td", { class: "pos" }, r.pos), h("td", {}, r.team),
      h("td", { class: "pl" }, r.played), h("td", { class: "pts" }, r.points))));
}

// ---------------------------------------------------------------- league
let pageTimer = null, page = 0, lastLeagueSlide = null;

function renderLeague(slide, keepPage) {
  const p = slide.payload, lg = p.league;
  const pages = Math.max(1, Math.ceil(p.fixtures.length / p.page_size));
  if (!keepPage) {
    page = 0;
    clearInterval(pageTimer);
    if (pages > 1) pageTimer = setInterval(() => { page = (page + 1) % pages; renderLeague(lastLeagueSlide, true); }, p.page_seconds * 1000);
  }
  lastLeagueSlide = slide;
  const shown = p.fixtures.slice(page * p.page_size, (page + 1) * p.page_size);
  const wild = slide.meta?.reason === "tier4_wildcard";
  root().replaceChildren(
    h("div", {},
      h("div", { class: "eyebrow" }, h("span", { class: "chip tier" }, `TIER ${lg.tier}`),
        wild ? h("span", { class: "chip wild" }, "WILDCARD") : null, SPORT_LABEL[lg.sport] || lg.sport,
        p.live_count ? h("span", { class: "chip" }, `${p.live_count} LIVE`) : null),
      h("div", { class: "title", style: "margin-top:14px" }, lg.name)),
    h("div", {},
      h("div", { class: "section-h" }, p.live_count ? "Live & today" : "Today's fixtures",
        pages > 1 ? h("span", { class: "pager" }, `  ·  page ${page + 1}/${pages}`) : null),
      shown.length ? h("div", { class: "fixtures" }, shown.map(fixtureRow)) : h("div", { class: "body" }, "No fixtures today.")),
    p.standings_top.length ? h("div", { class: "standings" },
      h("div", {}, h("div", { class: "section-h" }, "Top 5"), table(p.standings_top, "top")),
      p.standings_bottom.length ? h("div", {}, h("div", { class: "section-h" }, "Bottom 3"), table(p.standings_bottom, "bottom")) : h("div")) : null);
}

// ------------------------------------------------------------- deep dives
function requestedBy(p) {
  if (!p.superchat) return null;
  const sc = p.superchat;
  return h("div", { class: "requested" }, h("span", {}, "★ SUPER CHAT"), h("span", {}, `£${sc.amount_gbp.toFixed(2)}`),
    h("span", {}, "·"), h("span", {}, `requested by ${sc.author}`));
}

function scorecard(f, label) {
  if (!f) return null;
  const live = f.status === "live";
  return h("div", {},
    h("div", { class: "section-h" }, label),
    h("div", { class: `scorecard ${live ? "is-live" : ""}` },
      h("div", { class: "t home" }, f.home),
      h("div", { class: "mid" },
        h("div", { class: "big" }, f.status === "scheduled" ? "vs" : `${f.home_score} – ${f.away_score}`),
        h("div", { style: "margin-top:8px" }, statusEl(f))),
      h("div", { class: "t" }, f.away)));
}

function renderTeam(slide) {
  const p = slide.payload, t = p.team;
  const stage = document.getElementById("stage");
  stage.style.setProperty("--team", t.primary_color === "#FFFFFF" ? t.secondary_color : t.primary_color);
  stage.style.setProperty("--team-2", t.secondary_color);
  const fx = p.live_fixture || p.next_fixture || p.last_fixture;
  const fxLabel = p.live_fixture ? "Live now" : p.next_fixture ? "Next fixture" : "Latest result";
  root().replaceChildren(
    h("div", { class: "dd-head" }, h("div", { class: "dd-stripe" }),
      h("div", {},
        h("div", { class: "eyebrow" }, h("span", { class: "chip tier" }, "TEAM DEEP DIVE"), p.league.name),
        h("div", { class: "title", style: "margin-top:12px" }, t.name),
        h("div", { class: "subtitle" }, t.stadium_name || ""),
        requestedBy(p) ? h("div", { style: "margin-top:12px" }, requestedBy(p)) : null)),
    h("div", { class: "dd-meta" },
      p.rank ? h("div", { class: "stat" }, h("b", {}, ordinal(p.rank)), h("span", {}, `of ${p.league_size} · league rank`)) : null,
      p.form.length ? h("div", { class: "stat" }, h("div", { class: "form", style: "margin-bottom:6px" },
        p.form.map((r) => h("div", { class: `pill ${r}` }, r))), h("span", {}, "Last 5")) : null),
    scorecard(fx, fxLabel),
    h("div", { class: "cols" },
      h("div", {}, h("div", { class: "section-h" }, "Honours"), h("ul", { class: "honours" }, t.key_achievements.map((a) => h("li", {}, a)))),
      h("div", {}, h("div", { class: "section-h" }, "Iconic moments"),
        h("ol", { class: "moments" }, t.best_moments.slice(0, 3).map((m, i) => h("li", {}, h("b", {}, i + 1), m))))),
    h("div", {}, h("div", { class: "section-h" }, "History"), h("p", { class: "body" }, t.history_summary || "")));
}

function renderPlayer(slide) {
  const p = slide.payload, pl = p.player;
  const stage = document.getElementById("stage");
  stage.style.setProperty("--team", p.team_color || "#3fa9f5");
  root().replaceChildren(
    h("div", { class: "dd-head" }, h("div", { class: "dd-stripe" }),
      h("div", {},
        h("div", { class: "eyebrow" }, h("span", { class: "chip tier" }, "PLAYER DEEP DIVE"), SPORT_LABEL[p.sport] || p.sport),
        h("div", { class: "title", style: "margin-top:12px" }, pl.name),
        h("div", { style: "margin-top:12px; display:flex; gap:12px; align-items:center" },
          h("span", { class: `badge ${pl.is_retired ? "retired" : "active"}` }, pl.is_retired ? "RETIRED" : "ACTIVE"),
          requestedBy(p)))),
    h("div", { class: "dd-meta" },
      p.current_team ? h("div", { class: "stat" }, h("b", {}, p.current_team), h("span", {}, "Current team")) : null,
      p.best_known_for ? h("div", { class: "stat" }, h("b", {}, p.best_known_for), h("span", {}, "Best known for")) : null),
    p.live_fixture ? scorecard(p.live_fixture, p.live_fixture.status === "live" ? "Playing now" : "Next fixture") : null,
    h("div", { class: "cols" },
      h("div", {}, h("div", { class: "section-h" }, "Major honours"), h("ul", { class: "honours" }, pl.honours.map((a) => h("li", {}, a)))),
      h("div", {}, h("div", { class: "section-h" }, "Career"), h("p", { class: "body" }, pl.summary || ""))),
    h("div", {}, h("div", { class: "section-h" }, "Career path"),
      h("div", { class: "clubs" }, pl.career_clubs.map((c) => h("span", { class: "chip" }, `${c.name} ${c.from}–${c.to ?? ""}`)))));
}

// ------------------------------------------------------------------ api
export function renderSlide(slide, isUpdate = false) {
  if (!slide) return;
  if (slide.slide_type !== "league") clearInterval(pageTimer);
  const el = root();
  const draw = () => {
    if (slide.slide_type === "league") renderLeague(slide, isUpdate);
    else if (slide.slide_type === "team_deep_dive") renderTeam(slide);
    else renderPlayer(slide);
  };
  if (isUpdate) { draw(); return; }
  el.classList.add("fade");
  setTimeout(() => { draw(); el.classList.remove("fade"); }, 350);
}

export function mapCaption(slide) {
  const el = document.getElementById("map-caption");
  const p = slide.payload;
  let main = "", sub = "";
  if (slide.slide_type === "league") { main = p.league.name; sub = `${p.league.country_codes.join(" · ")}`; }
  else if (slide.slide_type === "team_deep_dive") { main = p.team.stadium_name || p.team.name; sub = p.team.name; }
  else { main = p.player.name; sub = (p.player.career_clubs || []).map((c) => c.name).join(" → "); }
  el.replaceChildren(document.createTextNode(main), h("small", {}, sub));
}

export function renderLeaderboard(rows) {
  const ol = document.getElementById("lb-rows");
  if (!rows || !rows.length) { ol.replaceChildren(h("li", {}, h("span", { class: "empty" }, "Super Chat a club to get it on the board"))); return; }
  ol.replaceChildren(...rows.map((r) => h("li", {},
    h("span", { class: "r" }, r.rank), h("span", { class: "sw", style: `background:${r.primary_color}` }),
    h("span", { class: "n" }, r.name), h("span", { class: "c" }, `×${r.superchat_count}`),
    h("span", { class: "g" }, `£${Number(r.total_amount_gbp).toFixed(0)}`))));
}

let bannerTimer = null;
export function showBanner(b, kind = "incoming") {
  const el = document.getElementById("banner");
  clearTimeout(bannerTimer);
  if (!b) { el.classList.add("hidden"); return; }
  if (kind === "incoming") {
    el.replaceChildren(
      h("div", { class: "k" }, `★ Super Chat · £${b.amount_gbp.toFixed(2)} · ${b.author}`),
      h("div", { class: "m" }, `Incoming: ${b.entity_name}`),
      h("div", { class: "s" }, `${b.entity_type === "player" ? "Player" : "Team"} deep dive starting in a moment…`));
  } else {
    el.replaceChildren(h("div", { class: "k" }, "★ Super Chat"),
      h("div", { class: "m" }, `Thank you, ${b.author}!`), h("div", { class: "s" }, `£${b.amount_gbp.toFixed(2)}`));
  }
  el.classList.remove("hidden");
  el.style.animation = "none"; void el.offsetWidth; el.style.animation = "";
  bannerTimer = setTimeout(() => el.classList.add("hidden"), kind === "incoming" ? 7000 : 6000);
}
