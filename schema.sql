-- SPORTS_DESK schema (SQLite)
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS leagues (
    id                  INTEGER PRIMARY KEY,
    name                TEXT    NOT NULL UNIQUE,
    sport               TEXT    NOT NULL CHECK (sport IN ('soccer','nfl','nba','mlb','nhl','cfl','rugby','cricket')),
    tier                TEXT    NOT NULL CHECK (tier IN ('1','1.5','2','3','4')),
    base_weight         REAL    NOT NULL,
    country_codes       TEXT    NOT NULL DEFAULT '[]',   -- JSON: Admin-0 A3 / map-unit codes (ENG, ESP) or Admin-1 ISO 3166-2 (CA-ON)
    center_lat          REAL    NOT NULL,
    center_lng          REAL    NOT NULL,
    zoom                REAL    NOT NULL DEFAULT 4,
    provider            TEXT    NOT NULL DEFAULT 'mock',  -- mock | espn
    provider_league_id  TEXT,                              -- ESPN path, e.g. soccer/eng.1
    tsdb_league_id      TEXT,                              -- TheSportsDB idLeague (verified men's competition)
    is_mens_verified    INTEGER NOT NULL DEFAULT 1 CHECK (is_mens_verified = 1)
);

CREATE TABLE IF NOT EXISTS teams (
    id                INTEGER PRIMARY KEY,
    league_id         INTEGER NOT NULL REFERENCES leagues(id),
    name              TEXT    NOT NULL,
    short_code        TEXT    NOT NULL,
    aliases           TEXT    NOT NULL DEFAULT '[]',
    primary_color     TEXT    NOT NULL DEFAULT '#ffffff',
    secondary_color   TEXT    NOT NULL DEFAULT '#000000',
    stadium_name      TEXT,
    stadium_lat       REAL,
    stadium_lng       REAL,
    history_summary   TEXT,
    key_achievements  TEXT    NOT NULL DEFAULT '[]',
    best_moments      TEXT    NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS idx_teams_league ON teams(league_id);

CREATE TABLE IF NOT EXISTS players (
    id                      INTEGER PRIMARY KEY,
    name                    TEXT    NOT NULL,
    aliases                 TEXT    NOT NULL DEFAULT '[]',
    sport                   TEXT    NOT NULL,
    is_retired              INTEGER NOT NULL DEFAULT 0,
    current_team_id         INTEGER REFERENCES teams(id),
    best_known_for_team_id  INTEGER REFERENCES teams(id),
    career_clubs            TEXT    NOT NULL DEFAULT '[]',  -- [{name, from, to, lat, lng}]
    honours                 TEXT    NOT NULL DEFAULT '[]',
    summary                 TEXT
);

CREATE TABLE IF NOT EXISTS superchat_events (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type  TEXT CHECK (entity_type IN ('team','player')),
    entity_id    INTEGER,
    author_name  TEXT    NOT NULL,
    raw_amount   REAL    NOT NULL,
    currency     TEXT    NOT NULL,
    amount_gbp   REAL    NOT NULL,
    message      TEXT,
    created_at   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE IF NOT EXISTS superchat_ledger (
    team_id            INTEGER PRIMARY KEY REFERENCES teams(id),
    total_amount_gbp   REAL    NOT NULL DEFAULT 0,
    superchat_count    INTEGER NOT NULL DEFAULT 0,
    last_triggered_at  TEXT
);
