"""Verify TheSportsDB league IDs and build / audit the team & player dossier library.

    python scripts/build_dossiers.py leagues     # verify + discover tsdb_league_id in seed_data/leagues.json
    python scripts/build_dossiers.py dossiers    # audit the 45 originals, expand to 150 clubs / 100 players
    python scripts/build_dossiers.py all

Sources
- TheSportsDB v1 (THESPORTSDB_API_KEY if set, else the public test key "123", whose list/search results are capped).
- Wikidata SPARQL (venues + coordinates, colours, aliases, title-winning seasons, career stints, awards).
- Wikipedia REST page summaries (QID resolution + 2-sentence history/summary text, CC BY-SA 4.0).

Responses are cached in .cache/dossiers/ so re-runs are cheap and polite. Discrepancies go to dossier_audit.log.
Hand-written text of the original 30 clubs / 15 players is kept; only verified coordinates are corrected.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import httpx
from rapidfuzz import fuzz

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.dossier_targets import CLUBS, PLAYERS  # noqa: E402
from backend.config import load_env  # noqa: E402

load_env()

SEED = ROOT / "seed_data"
CACHE = ROOT / ".cache" / "dossiers"
AUDIT = ROOT / "dossier_audit.log"
# Wikimedia's robot policy (https://w.wiki/4wJS) requires a contact (email or URL) in the User-Agent.
WIKIMEDIA_CONTACT = os.environ.get("WIKIMEDIA_CONTACT", "").strip()
UA = {"User-Agent": f"MeridianSport-DossierBuilder/1.0 ({WIKIMEDIA_CONTACT or 'no contact set'})"}
TSDB_KEY = (os.environ.get("THESPORTSDB_API_KEY") or "").strip() or "123"
FREE_KEY = TSDB_KEY == "123"
TSDB = f"https://www.thesportsdb.com/api/v1/json/{TSDB_KEY}"
SPARQL = "https://query.wikidata.org/sparql"
SUMMARY = "https://en.wikipedia.org/api/rest_v1/page/summary/"
EXCLUDE_LEAGUE = re.compile(r"\b(women|womens|female|feminin\w*|femenin\w*|frauen|ladies|girls|nwsl|wsl|cup|trophy|copa|coupe|pokal|"
                            r"play-?offs?|youth|u\d\d|under|reserve|friendl\w*|super ?cup|shield|charity)\b", re.I)
NOT_A_CLUB = re.compile(r"national|under-?\d\d|\bu-?\d\d\b|olympic|reserves?\b|\bII\b|\bB\b$|youth|academy|juniors? team|"
                        r"all-stars?|\bxi\b", re.I)
SPORT_TSDB = {"soccer": "Soccer", "nfl": "American Football", "cfl": "American Football", "nba": "Basketball",
              "mlb": "Baseball", "nhl": "Ice Hockey", "rugby": "Rugby", "cricket": "Cricket"}
COUNTRY_FIX = {"United States of America": "United States", "Czechia": "Czech Republic", "Korea": "South Korea",
               "Republic of Serbia": "Serbia", "Bosnia and Herz.": "Bosnia-Herzegovina", "N. Macedonia": "North Macedonia",
               "Côte d'Ivoire": "Ivory Coast", "Taiwan": "Chinese Taipei", "Fr. Polynesia": "Tahiti",
               "Faeroe Is.": "Faroe Islands", "Dominican Rep.": "Dominican Republic", "S. Sudan": "South Sudan",
               "Timor-Leste": "East Timor", "Solomon Is.": "Solomon Islands", "eSwatini": "Eswatini"}

audit_lines: list[str] = []
_client = httpx.Client(timeout=40, headers=UA, follow_redirects=True)
_last_call: dict[str, float] = {}


def log(section: str, msg: str) -> None:
    line = f"[{section}] {msg}"
    audit_lines.append(line)
    print(line)


def _cached(kind: str, key: str, fetch, min_gap: float):
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{kind}-{hashlib.sha1(key.encode()).hexdigest()[:16]}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    for attempt in range(7):
        wait = _last_call.get(kind, 0) + min_gap - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_call[kind] = time.monotonic()
        r = fetch()
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(min(120, 5 * 2 ** attempt))
            continue
        if r.status_code == 404:
            data = None
        else:
            r.raise_for_status()
            data = r.json()
        path.write_text(json.dumps(data), encoding="utf-8")
        return data
    raise RuntimeError(f"{kind} failed after retries: {key[:120]}")


def tsdb(endpoint: str, **params):
    return _cached("tsdb", endpoint + json.dumps(params, sort_keys=True),
                   lambda: _client.get(f"{TSDB}/{endpoint}", params=params), 3.0 if TSDB_KEY == "123" else 0.8)


def sparql(query: str):
    data = _cached("sparql", query, lambda: _client.post(SPARQL, data={"query": query, "format": "json"}), 1.5)
    return data["results"]["bindings"]


def summary(title: str):
    return _cached("wiki", title, lambda: _client.get(SUMMARY + title.replace(" ", "_").replace("/", "%2F")), 0.25)


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def km(a, b) -> float:
    (lat1, lng1), (lat2, lng2) = a, b
    r = math.pi / 180
    h = math.sin((lat2 - lat1) * r / 2) ** 2 + math.cos(lat1 * r) * math.cos(lat2 * r) * math.sin((lng2 - lng1) * r / 2) ** 2
    return 2 * 6371 * math.asin(min(1, math.sqrt(h)))


def point(wkt: str):
    m = re.match(r"Point\(([-\d.eE]+) ([-\d.eE]+)\)", wkt or "")
    return (round(float(m.group(2)), 5), round(float(m.group(1)), 5)) if m else None   # (lat, lng)


def val(b, k):
    return b[k]["value"] if k in b else None


def qid(uri):
    return uri.rsplit("/", 1)[-1] if uri else None


def year(s):
    m = re.search(r"(\d{4})", s or "")
    return int(m.group(1)) if m else None


def sentences(text: str, n: int = 2, limit: int = 340) -> str:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", (text or "").strip())
    out = " ".join(parts[:n])
    return out if len(out) <= limit else out[:limit].rsplit(" ", 1)[0] + "…"


# =================================================================== leagues
def country_names() -> dict:
    geo = json.loads((ROOT / "frontend" / "geo" / "admin0.geojson").read_text(encoding="utf-8"))
    out = {}
    for f in geo["features"]:
        p = f["properties"]
        name = COUNTRY_FIX.get(p.get("NAME"), p.get("NAME"))
        for code in (p.get("GU_A3"), p.get("ADM0_A3")):
            if code and code not in out:
                out[code] = name
    return out


def verify_leagues() -> None:
    leagues = json.loads((SEED / "leagues.json").read_text(encoding="utf-8"))
    names = country_names()
    capped = TSDB_KEY == "123"
    log("leagues", f"TheSportsDB key: {'public test key (search results capped at 5 per country)' if capped else 'premium'}")

    # 1) verify every mapped id
    for lg in leagues:
        tid = lg.get("tsdb_league_id")
        if not tid:
            continue
        try:
            info = ((tsdb("lookupleague.php", id=tid) or {}).get("leagues") or [None])[0]
        except RuntimeError as e:
            log("leagues", f"UNVERIFIED {lg['name']} = {tid}: {e} (kept; re-run to verify)")
            continue
        if not info:
            log("leagues", f"REMOVED {lg['name']}: id {tid} not found")
            lg["tsdb_league_id"] = None
            continue
        gender, sport = info.get("strGender"), info.get("strSport")
        score = max(fuzz.token_set_ratio(norm(lg["name"]), norm(info.get("strLeague"))),
                    fuzz.token_set_ratio(norm(lg["name"]), norm(info.get("strLeagueAlternate") or "")))
        if gender != "Male" or sport != SPORT_TSDB[lg["sport"]] or score < 70:
            log("leagues", f"REMOVED {lg['name']}: id {tid} is '{info.get('strLeague')}' ({sport}, {gender}, match {score:.0f})")
            lg["tsdb_league_id"] = None
        else:
            log("leagues", f"ok {lg['name']} = {tid} '{info.get('strLeague')}' ({gender})")

    # 2) discover ids for the rest via country + sport search (men's only) - premium key only:
    #    the free test key caps list/search results, so a bulk scrape would mostly miss and burn the rate limit.
    if FREE_KEY:
        log("leagues", "free test key: skipping bulk discovery, keeping verified IDs")
        (SEED / "leagues.json").write_text(json.dumps(leagues, ensure_ascii=False, indent=1), encoding="utf-8")
        log("leagues", f"{sum(1 for l in leagues if l.get('tsdb_league_id'))} of {len(leagues)} leagues mapped to TheSportsDB")
        return
    seen_pairs: dict[tuple, list] = {}
    taken = {lg["tsdb_league_id"] for lg in leagues if lg.get("tsdb_league_id")}
    for lg in leagues:
        if lg.get("tsdb_league_id"):
            continue
        code = lg["country_codes"][0].split("-")[0]
        country = names.get(code)
        if not country or len(lg["country_codes"]) > 2:      # continental competitions: skip country search
            continue
        pair = (country, SPORT_TSDB[lg["sport"]])
        if pair not in seen_pairs:
            try:
                res = tsdb("search_all_leagues.php", c=country, s=pair[1]) or {}
            except RuntimeError as e:
                log("leagues", f"search failed for {country}/{pair[1]}: {e}")
                res = {}
            seen_pairs[pair] = next((v for v in res.values() if v), []) or []
        best, best_score = None, 0.0
        for cand in seen_pairs[pair]:
            if cand.get("strGender") != "Male" or EXCLUDE_LEAGUE.search(cand.get("strLeague") or "") or cand["idLeague"] in taken:
                continue
            s = max(fuzz.token_set_ratio(norm(lg["name"]), norm(cand["strLeague"])),
                    fuzz.token_set_ratio(norm(lg["name"]), norm(cand.get("strLeagueAlternate") or "")))
            s += fuzz.ratio(norm(lg["name"]), norm(cand["strLeague"])) / 100   # tie-break toward closer names
            if s > best_score:
                best, best_score = cand, s
        if best and best_score >= 92:
            lg["tsdb_league_id"] = best["idLeague"]
            taken.add(best["idLeague"])
            log("leagues", f"ADDED {lg['name']} = {best['idLeague']} '{best['strLeague']}' (match {best_score:.0f})")
    (SEED / "leagues.json").write_text(json.dumps(leagues, ensure_ascii=False, indent=1), encoding="utf-8")
    log("leagues", f"{sum(1 for l in leagues if l.get('tsdb_league_id'))} of {len(leagues)} leagues mapped to TheSportsDB")


# ================================================================== dossiers
def resolve(titles: list[str]) -> dict:
    out = {}
    for t in titles:
        s = summary(t)
        if not s or not s.get("wikibase_item"):
            log("resolve", f"MISSING Wikipedia page '{t}'")
            continue
        out[t] = {"qid": s["wikibase_item"], "extract": s.get("extract", ""), "title": s.get("title", t)}
    return out


def values(qids) -> str:
    return " ".join(f"wd:{q}" for q in qids)


def club_facts(qids: list[str]) -> dict:
    facts = {q: {"venues": [], "colors": [], "aliases": set(), "short": set(), "titles": [], "label": None,
                 "inception": None, "coord": None} for q in qids}
    for chunk in [qids[i:i + 60] for i in range(0, len(qids), 60)]:
        for b in sparql(f"""SELECT ?c ?cLabel ?venue ?venueLabel ?vcoord ?vend ?ccoord ?hq ?inception WHERE {{
            VALUES ?c {{ {values(chunk)} }}
            OPTIONAL {{ ?c p:P115 ?vs. ?vs ps:P115 ?venue. OPTIONAL {{ ?vs pq:P582 ?vend }} OPTIONAL {{ ?venue wdt:P625 ?vcoord }} }}
            OPTIONAL {{ ?c wdt:P625 ?ccoord }}
            OPTIONAL {{ ?c wdt:P159 ?h. ?h wdt:P625 ?hq }}
            OPTIONAL {{ ?c wdt:P571 ?inception }}
            SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }} }}"""):
            f = facts[qid(val(b, "c"))]
            f["label"] = val(b, "cLabel")
            f["inception"] = f["inception"] or year(val(b, "inception"))
            f["coord"] = f["coord"] or point(val(b, "ccoord")) or point(val(b, "hq"))
            if val(b, "venue"):
                v = {"name": val(b, "venueLabel"), "coord": point(val(b, "vcoord")), "ended": bool(val(b, "vend"))}
                if v not in f["venues"]:
                    f["venues"].append(v)
        for b in sparql(f"""SELECT ?c ?hex WHERE {{ VALUES ?c {{ {values(chunk)} }}
            ?c wdt:P6364 ?col. ?col wdt:P465 ?hex }}"""):
            hexv = "#" + val(b, "hex").lstrip("#").upper()
            f = facts[qid(val(b, "c"))]
            if hexv not in f["colors"]:
                f["colors"].append(hexv)
        for b in sparql(f"""SELECT ?c ?alias WHERE {{ VALUES ?c {{ {values(chunk)} }}
            {{ ?c skos:altLabel ?alias FILTER(lang(?alias)="en") }} UNION {{ ?c wdt:P1813 ?alias FILTER(lang(?alias)="en") }} }}"""):
            facts[qid(val(b, "c"))]["aliases"].add(val(b, "alias"))
        for b in sparql(f"""SELECT ?c ?season ?seasonLabel ?comp ?compLabel WHERE {{ VALUES ?c {{ {values(chunk)} }}
            ?season wdt:P1346 ?c. ?season wdt:P3450 ?comp.
            SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }} }}"""):
            t = {"season": val(b, "seasonLabel"), "comp": val(b, "compLabel"), "year": year(val(b, "seasonLabel"))}
            f = facts[qid(val(b, "c"))]
            if t not in f["titles"]:
                f["titles"].append(t)
    return facts


def player_facts(qids: list[str]) -> dict:
    facts = {q: {"stints": [], "awards": set(), "died": None, "label": None} for q in qids}
    for chunk in [qids[i:i + 40] for i in range(0, len(qids), 40)]:
        for b in sparql(f"""SELECT ?p ?pLabel ?team ?teamLabel ?start ?end ?vcoord ?tcoord ?hq ?died ?nat WHERE {{
            VALUES ?p {{ {values(chunk)} }}
            ?p p:P54 ?st. ?st ps:P54 ?team.
            OPTIONAL {{ ?st pq:P580 ?start }} OPTIONAL {{ ?st pq:P582 ?end }}
            OPTIONAL {{ ?team wdt:P115 ?v. ?v wdt:P625 ?vcoord }}
            OPTIONAL {{ ?team wdt:P625 ?tcoord }}
            OPTIONAL {{ ?team wdt:P159 ?h. ?h wdt:P625 ?hq }}
            OPTIONAL {{ ?p wdt:P570 ?died }}
            BIND(EXISTS {{ ?team wdt:P31/wdt:P279* wd:Q1194951 }} AS ?nat)
            SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }} }}"""):
            f = facts[qid(val(b, "p"))]
            f["label"] = val(b, "pLabel")
            f["died"] = f["died"] or year(val(b, "died"))
            name = val(b, "teamLabel") or ""
            if val(b, "nat") == "true" or NOT_A_CLUB.search(name):
                continue
            s = {"qid": qid(val(b, "team")), "name": name, "from": year(val(b, "start")), "to": year(val(b, "end")),
                 "coord": point(val(b, "vcoord")) or point(val(b, "tcoord")) or point(val(b, "hq"))}
            if not any(x["qid"] == s["qid"] and x["from"] == s["from"] for x in f["stints"]):
                f["stints"].append(s)
        for b in sparql(f"""SELECT ?p ?awardLabel WHERE {{ VALUES ?p {{ {values(chunk)} }} ?p wdt:P166 ?award.
            SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }} }}"""):
            facts[qid(val(b, "p"))]["awards"].add(val(b, "awardLabel"))
    return facts


AWARD_PRIORITY = re.compile(r"ballon d'or|world player|the best|golden (boot|ball|shoe)|most valuable|mvp|hall of fame|"
                            r"player of the (year|century)|world rugby|hart|conn smythe|art ross|rookie of the year|cy young", re.I)


def pick_awards(awards: set, n: int = 4) -> list[str]:
    ranked = sorted((a for a in awards if a and not re.match(r"^Q\d+$", a)),
                    key=lambda a: (not AWARD_PRIORITY.search(a), len(a)))
    return ranked[:n]


def clean_name(label: str) -> str:
    return re.sub(r"\s*\((association )?football( club)?\)|\s*\(rugby union\)", "", label or "").strip()


def short_code(name: str, aliases: set) -> str:
    for a in sorted(aliases, key=len):
        if re.fullmatch(r"[A-Z0-9]{2,4}", a):
            return a
    words = [w for w in re.findall(r"[A-Za-zÀ-ÿ]+", name) if w.lower() not in {"fc", "cf", "sc", "ac", "club", "de", "the", "f", "c"}]
    return ("".join(w[0] for w in words[:3]) if len(words) > 1 else (words[0][:3] if words else "CLB")).upper()


def current_venue(f):
    live = [v for v in f["venues"] if not v["ended"] and v["coord"]]
    return (live or [v for v in f["venues"] if v["coord"]] or [None])[0]


def build_dossiers() -> None:
    if not WIKIMEDIA_CONTACT:
        raise SystemExit("Set WIKIMEDIA_CONTACT (an email address or URL you control) - Wikimedia's robot policy "
                         "requires contact details in the User-Agent and blocks requests without them.")
    old_teams = {t["name"]: t for t in json.loads((SEED / "teams.json").read_text(encoding="utf-8"))}
    old_players = {p["name"]: p for p in json.loads((SEED / "players.json").read_text(encoding="utf-8"))}
    leagues = {l["name"]: l for l in json.loads((SEED / "leagues.json").read_text(encoding="utf-8"))}
    original_team_names = list(old_teams)[:30]
    original_player_names = list(old_players)[:15]

    clubs = resolve([t for t, _ in CLUBS])
    cf = club_facts(sorted({c["qid"] for c in clubs.values()}))
    teams_out, team_by_qid = [], {}
    for i, (title, league) in enumerate(CLUBS):
        if title not in clubs:
            continue
        if league not in leagues:
            log("teams", f"SKIP {title}: league '{league}' not in allowlist")
            continue
        q = clubs[title]["qid"]
        f = cf[q]
        venue = current_venue(f)
        coord = venue["coord"] if venue else f["coord"]
        if not coord:
            log("teams", f"SKIP {title}: no venue/club coordinates in Wikidata")
            continue
        titles = sorted([t for t in f["titles"] if t["year"]], key=lambda t: -t["year"])
        counts: dict[str, int] = {}
        for t in f["titles"]:
            counts[t["comp"]] = counts.get(t["comp"], 0) + 1
        if i < 30:                                    # ---- original dossier: keep text, audit facts
            old = old_teams[original_team_names[i]]
            team = dict(old)
            d = km((old["stadium_lat"], old["stadium_lng"]), coord)
            if d > 0.5:
                log("audit-team", f"{old['name']}: stadium coords off by {d:.1f} km -> corrected to Wikidata "
                                  f"{coord} ({venue['name'] if venue else 'club location'})")
                team["stadium_lat"], team["stadium_lng"] = coord
            if venue and fuzz.token_set_ratio(norm(old["stadium_name"]), norm(venue["name"])) < 70:
                log("audit-team", f"{old['name']}: stadium name '{old['stadium_name']}' vs Wikidata current venue '{venue['name']}'")
            top = ", ".join(f"{c} ×{n}" for c, n in sorted(counts.items(), key=lambda kv: -kv[1])[:4])
            log("audit-team", f"{old['name']}: dossier honours {old['key_achievements']} | Wikidata title seasons: {top or 'none recorded'}")
            recent = [t["season"] for t in titles if t["year"] >= 2024]
            mentioned = " ".join(old["key_achievements"] + old["best_moments"])
            for s in recent:
                if str(year(s)) not in mentioned and str(year(s) + 1) not in mentioned:
                    log("audit-team", f"{old['name']}: recent title '{s}' (Wikidata) not mentioned in dossier")
        else:                                         # ---- new dossier from Wikidata + Wikipedia
            name = clean_name(f["label"] or clubs[title]["title"])
            colors = f["colors"] + ["#FFFFFF", "#0B1017"]
            moments = [f"Won the {t['season']}" for t in titles[:3]]
            if len(moments) < 3 and f["inception"]:
                moments.append(f"Founded in {f['inception']}")
            if len(moments) < 3 and venue:
                moments.append(f"Plays home games at {venue['name']}")
            achievements = [f"{n}× {c}" for c, n in sorted(counts.items(), key=lambda kv: -kv[1])[:3]]
            aliases = sorted({a for a in f["aliases"] | {name, clubs[title]["title"]} if a and len(a) <= 40}, key=str.lower)
            team = {"league": league, "name": name, "short_code": short_code(name, f["aliases"]),
                    "aliases": [a.lower() for a in aliases], "primary_color": colors[0], "secondary_color": colors[1],
                    "stadium_name": venue["name"] if venue else name, "stadium_lat": coord[0], "stadium_lng": coord[1],
                    "history_summary": sentences(clubs[title]["extract"]),
                    "key_achievements": achievements or ([f"Founded in {f['inception']}"] if f["inception"] else []),
                    "best_moments": moments[:3], "source": f"Wikidata {q}; Wikipedia (CC BY-SA 4.0)"}
            if len(team["best_moments"]) < 3:
                log("teams", f"{name}: only {len(team['best_moments'])} moments available from Wikidata")
        team["wikidata"] = q
        teams_out.append(team)
        team_by_qid[q] = team["name"]

    people = resolve([t for t, _ in PLAYERS])
    pf = player_facts(sorted({p["qid"] for p in people.values()}))
    players_out = []
    this_year = datetime.now(timezone.utc).year
    for i, (title, sport) in enumerate(PLAYERS):
        if title not in people:
            continue
        q = people[title]["qid"]
        f = pf[q]
        # undated stints (common for NFL/NHL/MLB in Wikidata) are kept, ordered after dated ones by end year
        stints = sorted(f["stints"], key=lambda s: (s["from"] or s["to"] or 9999, s["to"] or 9999))
        open_stints = [s for s in stints if s["to"] is None and s["from"]]
        ext = people[title]["extract"]
        lead = ext[:ext.find(". ", ext.find(" is ") + 1) + 1 if " is " in ext else 400].lower()   # the first sentence
        if f["died"] or re.search(r"\bwas an? \b|\bformer\b|\bretired\b", lead):
            retired = True
        elif re.search(r"\bis an? [^.]*\b(player|footballer|quarterback|pitcher|outfielder|centre|center|forward|"
                       r"guard|winger|scrum-half|fly-half|flanker|tight end|cornerback|shortstop|hooker)\b", lead):
            retired = False                    # Wikipedia lead in present tense: still playing
        else:
            retired = not open_stints
        if not retired and not open_stints:     # active but undated in Wikidata: latest listed club is current
            open_stints = [s for s in f["stints"] if s["to"] is None][-1:]
        clubs_out = []
        for s in stints:
            if not s["coord"]:
                log("players", f"{title}: no coordinates for club '{s['name']}' (left off the map arc)")
                continue
            if any(c["name"] == clean_name(s["name"]) and not s["from"] for c in clubs_out):
                continue
            if clubs_out and clubs_out[-1]["name"] == clean_name(s["name"]):
                clubs_out[-1]["to"] = s["to"]
                continue
            clubs_out.append({"name": clean_name(s["name"]), "from": s["from"], "to": s["to"],
                              "lat": s["coord"][0], "lng": s["coord"][1]})
        ours = [s for s in stints if s["qid"] in team_by_qid]
        current = next((team_by_qid[s["qid"]] for s in reversed(open_stints) if s["qid"] in team_by_qid), None)
        best = (max(ours, key=lambda s: (s["to"] or this_year) - (s["from"] or this_year)) if ours else None)
        best_name = team_by_qid[best["qid"]] if best else None
        if i < 15:
            old = old_players[original_player_names[i]]
            p = dict(old)
            if bool(old["is_retired"]) != retired:
                log("audit-player", f"{old['name']}: dossier is_retired={bool(old['is_retired'])} but Wikidata stints say {retired}")
            ours_names = {norm(c["name"]) for c in old["career_clubs"]}
            wd_names = {norm(c["name"]) for c in clubs_out}
            missing = [c["name"] for c in clubs_out
                       if not any(fuzz.token_set_ratio(norm(c["name"]), o) >= 85 for o in ours_names)]
            extra = [c["name"] for c in old["career_clubs"]
                     if not any(fuzz.token_set_ratio(norm(c["name"]), w) >= 85 for w in wd_names)]
            if missing:
                log("audit-player", f"{old['name']}: clubs in Wikidata but not in dossier: {missing}")
            if extra:
                log("audit-player", f"{old['name']}: clubs in dossier but not in Wikidata: {extra}")
            if current and old.get("current_team") and current != old["current_team"]:
                log("audit-player", f"{old['name']}: dossier current team '{old['current_team']}' vs Wikidata '{current}'")
            for c in p["career_clubs"]:                    # correct coordinates of matching clubs
                m = next((w for w in clubs_out if fuzz.token_set_ratio(norm(w["name"]), norm(c["name"])) >= 85), None)
                if m and km((c["lat"], c["lng"]), (m["lat"], m["lng"])) > 1:
                    log("audit-player", f"{old['name']}: {c['name']} coords corrected by "
                                        f"{km((c['lat'], c['lng']), (m['lat'], m['lng'])):.1f} km")
                    c["lat"], c["lng"] = m["lat"], m["lng"]
        else:
            label = f["label"] if f["label"] and not re.fullmatch(r"Q\d+", f["label"]) else \
                re.sub(r"\s*\(.*\)$", "", people[title]["title"])
            p = {"name": label, "aliases": sorted({norm(label), norm(label.split()[-1]), norm(people[title]["title"])}),
                 "sport": sport, "is_retired": int(retired), "current_team": current if not retired else None,
                 "best_known_for": best_name, "career_clubs": clubs_out,
                 "honours": pick_awards(f["awards"]) or [f"{len(clubs_out)}-club career"],
                 "summary": sentences(people[title]["extract"]), "source": f"Wikidata {q}; Wikipedia (CC BY-SA 4.0)"}
            if len(clubs_out) == 0:
                log("players", f"SKIP {label}: no club coordinates for a map arc")
                continue
        p["wikidata"] = q
        players_out.append(p)

    (SEED / "teams.json").write_text(json.dumps(teams_out, ensure_ascii=False, indent=1), encoding="utf-8")
    (SEED / "players.json").write_text(json.dumps(players_out, ensure_ascii=False, indent=1), encoding="utf-8")
    log("summary", f"{len(teams_out)} teams, {len(players_out)} players written")


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if cmd in ("leagues", "all"):
        verify_leagues()
    if cmd in ("dossiers", "all"):
        build_dossiers()
    with AUDIT.open("a", encoding="utf-8") as fh:
        fh.write(f"\n===== {stamp} build_dossiers.py {cmd} =====\n" + "\n".join(audit_lines) + "\n")


if __name__ == "__main__":
    main()
