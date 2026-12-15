"""Async SQLite repository."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import aiosqlite

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("SPORTS_DESK_DB", ROOT / "sports_desk.db"))

_JSON_COLS = {"country_codes", "aliases", "key_achievements", "best_moments", "career_clubs", "honours"}


def _row(r: aiosqlite.Row | None) -> dict[str, Any] | None:
    if r is None:
        return None
    d = dict(r)
    for k in _JSON_COLS & d.keys():
        d[k] = json.loads(d[k] or "[]")
    return d


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class Repo:
    def __init__(self, conn: aiosqlite.Connection):
        self.conn = conn

    @classmethod
    async def open(cls, path: Path = DB_PATH) -> "Repo":
        if not path.exists():
            import seed  # first-run convenience
            seed.seed(db_path=path)
        conn = await aiosqlite.connect(path)
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA journal_mode=WAL")
        await conn.execute("PRAGMA foreign_keys=ON")
        return cls(conn)

    async def close(self) -> None:
        await self.conn.close()

    async def _all(self, sql: str, args: tuple = ()) -> list[dict]:
        async with self.conn.execute(sql, args) as cur:
            return [_row(r) for r in await cur.fetchall()]

    async def _one(self, sql: str, args: tuple = ()) -> dict | None:
        async with self.conn.execute(sql, args) as cur:
            return _row(await cur.fetchone())

    # ---- reference data ----
    async def leagues(self) -> list[dict]:
        return await self._all("SELECT * FROM leagues WHERE is_mens_verified = 1 ORDER BY id")

    async def league(self, league_id: int) -> dict | None:
        return await self._one("SELECT * FROM leagues WHERE id=?", (league_id,))

    async def teams(self) -> list[dict]:
        return await self._all("SELECT * FROM teams ORDER BY id")

    async def teams_in_league(self, league_id: int) -> list[dict]:
        return await self._all("SELECT * FROM teams WHERE league_id=? ORDER BY id", (league_id,))

    async def team(self, team_id: int) -> dict | None:
        return await self._one("SELECT * FROM teams WHERE id=?", (team_id,))

    async def players(self) -> list[dict]:
        return await self._all("SELECT * FROM players ORDER BY id")

    async def player(self, player_id: int) -> dict | None:
        return await self._one("SELECT * FROM players WHERE id=?", (player_id,))

    # ---- super chats ----
    async def record_superchat(self, entity_type: str | None, entity_id: int | None, author: str, raw_amount: float,
                               currency: str, amount_gbp: float, message: str, ledger_team_id: int | None) -> int:
        now = utcnow_iso()
        cur = await self.conn.execute(
            """INSERT INTO superchat_events (entity_type, entity_id, author_name, raw_amount, currency, amount_gbp, message, created_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (entity_type, entity_id, author, raw_amount, currency, amount_gbp, message, now))
        if ledger_team_id is not None:
            await self.conn.execute(
                """INSERT INTO superchat_ledger (team_id, total_amount_gbp, superchat_count, last_triggered_at)
                   VALUES (?, ?, 1, ?)
                   ON CONFLICT(team_id) DO UPDATE SET
                     total_amount_gbp = total_amount_gbp + excluded.total_amount_gbp,
                     superchat_count  = superchat_count + 1,
                     last_triggered_at = excluded.last_triggered_at""",
                (ledger_team_id, round(amount_gbp, 2), now))
        await self.conn.commit()
        return cur.lastrowid

    async def leaderboard(self, limit: int = 5) -> list[dict]:
        rows = await self._all(
            """SELECT l.team_id, t.name, t.short_code, t.primary_color, l.total_amount_gbp, l.superchat_count
               FROM superchat_ledger l JOIN teams t ON t.id = l.team_id
               ORDER BY l.total_amount_gbp DESC, l.superchat_count DESC, l.last_triggered_at ASC LIMIT ?""", (limit,))
        return [dict(r, rank=i + 1, total_amount_gbp=round(r["total_amount_gbp"], 2)) for i, r in enumerate(rows)]

    async def recent_superchats(self, limit: int = 10) -> list[float]:
        rows = await self._all("SELECT amount_gbp FROM superchat_events ORDER BY id DESC LIMIT ?", (limit,))
        return [round(r["amount_gbp"], 2) for r in reversed(rows)]

    async def counts(self) -> dict:
        out = {}
        for table in ("leagues", "teams", "players", "superchat_events", "superchat_ledger"):
            async with self.conn.execute(f"SELECT COUNT(*) FROM {table}") as cur:
                out[table] = (await cur.fetchone())[0]
        async with self.conn.execute("SELECT COUNT(*) FROM leagues WHERE is_mens_verified = 1") as cur:
            out["mens_verified_leagues"] = (await cur.fetchone())[0]
        return out
