"""MockLiveProvider: a self-running simulated sports world (no API keys needed).

- Picks a deterministic-per-day set of "active" leagues across all tiers.
- Seeded dossier teams are always scheduled so deep dives show live scores.
- Clocks and scores advance in real time (SIM_GAME_SECONDS per full game, default 1200s).
- New kickoffs are spawned continuously so the 24/7 loop never runs dry.
"""
from __future__ import annotations

import asyncio
import logging
import os
import random
from datetime import datetime, timedelta, timezone
from typing import Optional

from .base import Fixture, LeagueSnapshot, LiveProvider, StandingRow, TeamContext

log = logging.getLogger("sports_desk.mock")

SIM_GAME_SECONDS = float(os.environ.get("SIM_GAME_SECONDS", "1200"))
MIN_LIVE_GAMES = int(os.environ.get("SIM_MIN_LIVE", "14"))

# expected points per team per game, scoring steps, "close game" margin, roster size
PROFILE = {
    "soccer":  dict(exp=1.4, steps=[1], close=1, roster=18),
    "nfl":     dict(exp=23, steps=[3, 7, 7, 6], close=8, roster=14),
    "cfl":     dict(exp=25, steps=[3, 7, 7, 1, 2], close=8, roster=9),
    "nba":     dict(exp=112, steps=[2, 2, 3, 1], close=6, roster=14),
    "mlb":     dict(exp=4.5, steps=[1, 1, 2, 3], close=2, roster=14),
    "nhl":     dict(exp=3.0, steps=[1], close=1, roster=14),
    "rugby":   dict(exp=24, steps=[3, 5, 7], close=7, roster=12),
    "cricket": dict(exp=165, steps=[1, 1, 1, 2, 4, 6], close=15, roster=10),
}

CITIES = ["Northbridge", "Kingsport", "Riverton", "Ashford", "Port Elm", "Westvale", "Eastholm", "Highcliff", "Lakemoor",
          "Stonebury", "Redhaven", "Brookfield", "Fairmont", "Oakridge", "Silverton", "Marlow", "Granite Bay", "Sunport",
          "Hollowmere", "Crestwood", "Bayside", "Millbrook", "Ironvale", "Coldwater", "Greenhill", "Seabrook", "Windmere",
          "Thornbury", "Larkspur", "Wolfden", "Elmstead", "Falkirk Vale", "Copperton", "Harbourne", "Pinecrest", "Dunmore"]
SUFFIX = {
    "soccer": ["United", "FC", "City", "Athletic", "Rovers", "Wanderers", "Sporting", "Albion"],
    "nfl": ["Titans", "Hawks", "Rangers", "Stallions", "Express"], "cfl": ["Rough Riders", "Blue Bombers", "Lions"],
    "nba": ["Kings", "Storm", "Flyers", "Comets"], "mlb": ["Mariners", "Pirates", "Sox", "Aces"],
    "nhl": ["Wolves", "Blades", "Bears", "Frost"], "rugby": ["Warriors", "Saracens", "Knights", "Chiefs"],
    "cricket": ["Strikers", "Royals", "Sixers", "Gladiators"],
}


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def clock_for(sport: str, p: float, status: str) -> str:
    if status == "final":
        return "FT" if sport in ("soccer", "rugby") else "FINAL"
    if status == "scheduled":
        return ""
    p = min(max(p, 0.0), 0.9999)
    if sport == "soccer":
        return f"{min(int(p * 90) + 1, 90)}'"
    if sport == "rugby":
        return f"{min(int(p * 80) + 1, 80)}'"
    if sport in ("nfl", "cfl", "nba", "nhl"):
        periods, plen, lab = {"nfl": (4, 15, "Q"), "cfl": (4, 15, "Q"), "nba": (4, 12, "Q"), "nhl": (3, 20, "P")}[sport]
        q = int(p * periods)
        rem = plen * 60 * (1 - (p * periods - q))
        return f"{lab}{q + 1} {int(rem // 60):02d}:{int(rem % 60):02d}"
    if sport == "mlb":
        half = int(p * 18)
        return f"{'▲' if half % 2 == 0 else '▼'} {_ordinal(half // 2 + 1)}"
    if sport == "cricket":
        inns = 1 if p < 0.5 else 2
        balls = int(((p % 0.5) / 0.5) * 120)
        return f"Inns {inns} · {balls // 6}.{balls % 6} ov"
    return ""


class _Game:
    __slots__ = ("fx", "sport", "kickoff")

    def __init__(self, fx: Fixture, sport: str, kickoff: datetime):
        self.fx, self.sport, self.kickoff = fx, sport, kickoff


class MockLiveProvider(LiveProvider):
    name = "mock"

    def __init__(self, leagues: list[dict], teams: list[dict]):
        self.leagues = {lg["id"]: lg for lg in leagues}
        self.seeded_by_league: dict[int, list[dict]] = {}
        for t in teams:
            self.seeded_by_league.setdefault(t["league_id"], []).append(t)
        self.rosters: dict[int, list[dict]] = {}      # league -> [{name, team_id, code}]
        self.games: dict[int, list[_Game]] = {}
        self.table: dict[int, dict[str, dict]] = {}   # league -> team name -> {played, points}
        self.form: dict[str, list[str]] = {}          # team name -> W/D/L list
        self.enabled = True
        self.rng = random.Random()
        self._task: Optional[asyncio.Task] = None
        self._seq = 0

    # ------------------------------------------------------------------ setup
    async def start(self) -> None:
        day_rng = random.Random(datetime.now(timezone.utc).strftime("%Y-%m-%d"))
        by_tier: dict[str, list[int]] = {}
        for lid, lg in self.leagues.items():
            by_tier.setdefault(lg["tier"], []).append(lid)
        active = set(by_tier.get("1", []) + by_tier.get("1.5", [])) | set(self.seeded_by_league)
        active |= set(day_rng.sample(by_tier.get("2", []), min(25, len(by_tier.get("2", [])))))
        active |= set(day_rng.sample(by_tier.get("3", []), min(20, len(by_tier.get("3", [])))))
        active |= set(day_rng.sample(by_tier.get("4", []), min(14, len(by_tier.get("4", [])))))
        for lid in sorted(active):
            self._build_league(lid, day_rng)
        self._task = asyncio.create_task(self._loop())
        log.info("Mock provider started with %d active leagues", len(self.games))

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()

    def _build_league(self, lid: int, rng: random.Random) -> None:
        lg = self.leagues[lid]
        sport = lg["sport"]
        prof = PROFILE[sport]
        roster = [{"name": t["name"], "team_id": t["id"], "code": t["short_code"]} for t in self.seeded_by_league.get(lid, [])]
        used = {r["name"] for r in roster}
        cities = CITIES[:]
        rng.shuffle(cities)
        for c in cities:
            if len(roster) >= prof["roster"]:
                break
            name = f"{c} {rng.choice(SUFFIX[sport])}"
            if name not in used:
                used.add(name)
                roster.append({"name": name, "team_id": None, "code": c.replace(" ", "")[:3].upper()})
        self.rosters[lid] = roster
        played = rng.randint(8, 24)
        self.table[lid] = {}
        for r in roster:
            p = played + rng.randint(-1, 1)
            ppg = rng.uniform(0.6, 2.4) if sport == "soccer" else rng.uniform(0.2, 1.8)
            self.table[lid][r["name"]] = {"played": p, "points": int(p * ppg)}
            self.form.setdefault(r["name"], [rng.choice("WWDLL" if sport == "soccer" else "WWLL") for _ in range(5)])
        # today's fixtures: seeded teams first so they always appear
        seeded = [r for r in roster if r["team_id"]]
        others = [r for r in roster if not r["team_id"]]
        rng.shuffle(others)
        pool = seeded + others
        n_games = min(len(pool) // 2, rng.randint(3, 9) if lg["tier"] in ("1", "1.5") else rng.randint(2, 6))
        n_games = max(n_games, (len(seeded) + 1) // 2) if seeded else n_games
        self.games[lid] = []
        now = datetime.now(timezone.utc)
        for i in range(n_games):
            h, a = pool[2 * i], pool[2 * i + 1]
            roll = rng.random()
            if roll < 0.45:
                prog = rng.uniform(0.05, 0.9)
                self._add_game(lid, h, a, now - timedelta(seconds=prog * SIM_GAME_SECONDS), prog, "live", rng)
            elif roll < 0.7:
                self._add_game(lid, h, a, now - timedelta(seconds=SIM_GAME_SECONDS * rng.uniform(1.1, 3)), 1.0, "final", rng)
            else:
                self._add_game(lid, h, a, now + timedelta(seconds=rng.uniform(60, SIM_GAME_SECONDS * 1.5)), 0.0, "scheduled", rng)

    def _add_game(self, lid, h, a, kickoff, prog, status, rng) -> _Game:
        sport = self.leagues[lid]["sport"]
        self._seq += 1
        fx = Fixture(id=f"mock-{lid}-{self._seq}", league_id=lid, home=h["name"], away=a["name"],
                     home_team_id=h["team_id"], away_team_id=a["team_id"], home_code=h["code"], away_code=a["code"],
                     status=status, progress=prog, kickoff_utc=kickoff.isoformat().replace("+00:00", "Z"))
        g = _Game(fx, sport, kickoff)
        if prog > 0:
            self._simulate(g, 0.0, prog, rng)
        fx.clock = clock_for(sport, prog, status)
        self.games[lid].append(g)
        return g

    # ------------------------------------------------------------- simulation
    def _simulate(self, g: _Game, p0: float, p1: float, rng: random.Random) -> None:
        prof = PROFILE[g.sport]
        steps = prof["steps"]
        avg = sum(steps) / len(steps)
        rate = prof["exp"] / avg  # scoring events per team per game
        dp = p1 - p0
        n = max(1, int(dp * 200))
        for k in range(n):
            pk = p0 + dp * (k + 0.5) / n
            for side in ("home", "away"):
                if g.sport == "cricket" and ((side == "home") != (pk < 0.5)):
                    continue  # only the batting side scores
                lam = rate * (dp / n) * (2 if g.sport == "cricket" else 1)
                if rng.random() < lam:
                    attr = f"{side}_score"
                    setattr(g.fx, attr, getattr(g.fx, attr) + rng.choice(steps))

    def _finish(self, lid: int, g: _Game) -> None:
        fx = g.fx
        if g.sport not in ("soccer", "rugby", "cricket") and fx.home_score == fx.away_score:
            attr = "home_score" if self.rng.random() < 0.5 else "away_score"
            setattr(fx, attr, getattr(fx, attr) + 1)  # no ties outside soccer/rugby/cricket
        fx.status, fx.progress = "final", 1.0
        fx.clock = clock_for(g.sport, 1.0, "final")
        win = 3 if g.sport == "soccer" else 2
        hs, as_ = fx.home_score, fx.away_score
        for team, res in ((fx.home, "W" if hs > as_ else "D" if hs == as_ else "L"),
                          (fx.away, "W" if as_ > hs else "D" if hs == as_ else "L")):
            row = self.table[lid].setdefault(team, {"played": 0, "points": 0})
            row["played"] += 1
            row["points"] += {"W": win, "D": 1, "L": 0}[res]
            self.form[team] = (self.form.get(team, []) + [res])[-5:]

    async def _loop(self) -> None:
        last = datetime.now(timezone.utc)
        spawn_timer = 0.0
        while True:
            await asyncio.sleep(1.0)
            now = datetime.now(timezone.utc)
            dt = (now - last).total_seconds()
            last = now
            if not self.enabled:
                continue
            try:
                self._tick(now, dt)
                spawn_timer += dt
                if spawn_timer >= 20:
                    spawn_timer = 0
                    self._replenish(now)
            except Exception:  # never let the sim die
                log.exception("mock tick failed")

    def _tick(self, now: datetime, dt: float) -> None:
        dp = dt / SIM_GAME_SECONDS
        for lid, games in self.games.items():
            for g in games:
                fx = g.fx
                if fx.status == "scheduled" and now >= g.kickoff:
                    fx.status = "live"
                if fx.status == "live":
                    p1 = min(1.0, fx.progress + dp)
                    self._simulate(g, fx.progress, p1, self.rng)
                    fx.progress = p1
                    if p1 >= 1.0:
                        self._finish(lid, g)
                    else:
                        fx.clock = clock_for(g.sport, p1, "live")
            # prune old finals (keep at most 4 per league)
            finals = [g for g in games if g.fx.status == "final"]
            if len(finals) > 4:
                drop = {id(g) for g in finals[:-4]}
                self.games[lid] = [g for g in games if id(g) not in drop]

    def _replenish(self, now: datetime) -> None:
        live = sum(1 for gs in self.games.values() for g in gs if g.fx.status in ("live", "scheduled"))
        for _ in range(max(0, MIN_LIVE_GAMES - live)):
            self._spawn(self.rng.choice(list(self.games)), now, live_now=False)

    def _spawn(self, lid: int, now: datetime, live_now: bool) -> Optional[_Game]:
        busy = {g.fx.home for g in self.games[lid] if g.fx.status != "final"} | \
               {g.fx.away for g in self.games[lid] if g.fx.status != "final"}
        free = [r for r in self.rosters[lid] if r["name"] not in busy]
        if len(free) < 2:
            return None
        h, a = self.rng.sample(free, 2)
        if live_now:
            return self._add_game(lid, h, a, now, 0.0, "live", self.rng)
        return self._add_game(lid, h, a, now + timedelta(seconds=self.rng.uniform(30, 240)), 0.0, "scheduled", self.rng)

    # --------------------------------------------------------------- public
    def active_league_ids(self) -> list[int]:
        return list(self.games)

    def snapshot(self, league_id: int) -> Optional[LeagueSnapshot]:
        if league_id not in self.games:
            return None
        order = {"live": 0, "scheduled": 1, "final": 2}
        fixtures = sorted((g.fx for g in self.games[league_id]), key=lambda f: (order[f.status], f.kickoff_utc))
        table = self.table[league_id]
        codes = {r["name"]: (r["team_id"], r["code"]) for r in self.rosters[league_id]}
        ranked = sorted(table.items(), key=lambda kv: (-kv[1]["points"], kv[1]["played"], kv[0]))
        standings = [StandingRow(pos=i + 1, team=n, played=v["played"], points=v["points"],
                                 team_id=codes.get(n, (None, ""))[0], code=codes.get(n, (None, ""))[1])
                     for i, (n, v) in enumerate(ranked)]
        return LeagueSnapshot(league_id=league_id, fixtures=[Fixture(**f.to_dict()) for f in fixtures], standings=standings)

    def team_context(self, team_id: int, team_name: str, league_id: int) -> TeamContext:
        ctx = TeamContext(form=list(self.form.get(team_name, [])))
        snap = self.snapshot(league_id)
        if not snap:
            return ctx
        for f in snap.fixtures:
            if team_name in (f.home, f.away):
                if f.status == "live" and not ctx.live_fixture:
                    ctx.live_fixture = f
                elif f.status == "scheduled" and not ctx.next_fixture:
                    ctx.next_fixture = f
                elif f.status == "final":
                    ctx.last_fixture = f
        for row in snap.standings:
            if row.team == team_name:
                ctx.rank = row.pos
        ctx.league_size = len(snap.standings)
        return ctx

    # ---------------------------------------------------------------- debug
    def simulate_live(self, enabled: Optional[bool] = None, league_id: Optional[int] = None, count: int = 3) -> dict:
        if enabled is not None:
            self.enabled = enabled
        spawned = []
        if league_id is not None:
            if league_id not in self.leagues:
                raise KeyError(league_id)
            if league_id not in self.games:
                self._build_league(league_id, self.rng)
            now = datetime.now(timezone.utc)
            for _ in range(max(1, min(count, 10))):
                g = self._spawn(league_id, now, live_now=True)
                if g:
                    spawned.append(g.fx.to_dict())
        return {**self.debug_status(), "spawned": spawned}

    def debug_status(self) -> dict:
        live = sum(1 for gs in self.games.values() for g in gs if g.fx.status == "live")
        return {"provider": self.name, "enabled": self.enabled, "active_leagues": len(self.games), "live_games": live,
                "sim_game_seconds": SIM_GAME_SECONDS}
