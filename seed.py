"""Seed sports_desk.db with the 200-league allowlist, 30 team dossiers and 15 players.

Usage:  python seed.py [--reset]
"""
import argparse
import json
import os
import sqlite3
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("SPORTS_DESK_DB", ROOT / "sports_desk.db"))
EXPECTED_LEAGUES = 200
SEED = ROOT / "seed_data"


def load(name: str):
    return json.loads((SEED / name).read_text(encoding="utf-8"))


def seed(reset: bool = False, db_path: Path = DB_PATH) -> None:
    if reset and db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
    cols = {r[1] for r in conn.execute("PRAGMA table_info(leagues)")}
    if "tsdb_league_id" not in cols:   # migrate databases created before the column existed
        conn.execute("ALTER TABLE leagues ADD COLUMN tsdb_league_id TEXT")

    leagues, TEAMS, PLAYERS = load("leagues.json"), load("teams.json"), load("players.json")
    if len(leagues) != EXPECTED_LEAGUES:
        raise SystemExit(f"League allowlist has {len(leagues)} entries, expected {EXPECTED_LEAGUES}")
    names = [lg["name"] for lg in leagues]
    if len(set(names)) != len(names):
        raise SystemExit("Duplicate league names in allowlist")

    for lg in leagues:
        conn.execute(
            """INSERT INTO leagues (name, sport, tier, base_weight, country_codes, center_lat, center_lng, zoom,
                                    provider, provider_league_id, tsdb_league_id, is_mens_verified)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,1)
               ON CONFLICT(name) DO UPDATE SET sport=excluded.sport, tier=excluded.tier, base_weight=excluded.base_weight,
                 country_codes=excluded.country_codes, center_lat=excluded.center_lat, center_lng=excluded.center_lng,
                 zoom=excluded.zoom, provider=excluded.provider, provider_league_id=excluded.provider_league_id,
                 tsdb_league_id=excluded.tsdb_league_id""",
            (lg["name"], lg["sport"], lg["tier"], lg["base_weight"], json.dumps(lg["country_codes"]),
             lg["center_lat"], lg["center_lng"], lg["zoom"], lg["provider"], lg["provider_league_id"],
             lg.get("tsdb_league_id")),
        )
    league_ids = {r[0]: r[1] for r in conn.execute("SELECT name, id FROM leagues")}

    team_ids = {}
    for t in TEAMS:
        lid = league_ids[t["league"]]
        row = conn.execute("SELECT id FROM teams WHERE name=? AND league_id=?", (t["name"], lid)).fetchone()
        vals = (lid, t["name"], t["short_code"], json.dumps(t["aliases"]), t["primary_color"], t["secondary_color"],
                t["stadium_name"], t["stadium_lat"], t["stadium_lng"], t["history_summary"],
                json.dumps(t["key_achievements"]), json.dumps(t["best_moments"]))
        if row:
            conn.execute("""UPDATE teams SET league_id=?, name=?, short_code=?, aliases=?, primary_color=?, secondary_color=?,
                            stadium_name=?, stadium_lat=?, stadium_lng=?, history_summary=?, key_achievements=?, best_moments=?
                            WHERE id=?""", vals + (row[0],))
            team_ids[t["name"]] = row[0]
        else:
            cur = conn.execute("""INSERT INTO teams (league_id, name, short_code, aliases, primary_color, secondary_color,
                                  stadium_name, stadium_lat, stadium_lng, history_summary, key_achievements, best_moments)
                                  VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", vals)
            team_ids[t["name"]] = cur.lastrowid

    for p in PLAYERS:
        cur_id = team_ids.get(p["current_team"]) if p.get("current_team") else None
        best_id = team_ids.get(p["best_known_for"]) if p.get("best_known_for") else None
        vals = (p["name"], json.dumps(p["aliases"]), p["sport"], p["is_retired"], cur_id, best_id,
                json.dumps(p["career_clubs"]), json.dumps(p["honours"]), p["summary"])
        row = conn.execute("SELECT id FROM players WHERE name=?", (p["name"],)).fetchone()
        if row:
            conn.execute("""UPDATE players SET name=?, aliases=?, sport=?, is_retired=?, current_team_id=?,
                            best_known_for_team_id=?, career_clubs=?, honours=?, summary=? WHERE id=?""", vals + (row[0],))
        else:
            conn.execute("""INSERT INTO players (name, aliases, sport, is_retired, current_team_id, best_known_for_team_id,
                            career_clubs, honours, summary) VALUES (?,?,?,?,?,?,?,?,?)""", vals)

    conn.commit()
    counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("leagues", "teams", "players")}
    tiers = dict(conn.execute("SELECT tier, COUNT(*) FROM leagues GROUP BY tier").fetchall())
    conn.close()
    print(f"Seeded {db_path}: {counts} tiers={tiers}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="delete the DB file first")
    seed(reset=ap.parse_args().reset)
