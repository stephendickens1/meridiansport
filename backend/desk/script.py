"""Desk script engine: turns the current slide's live data into lines for the four AI presenters.

Claude Haiku 5.5 writes original broadcast lines from the facts in the slide (scores, clocks, tables, dossier
facts) and nothing else. A number-grounding check drops any line quoting a figure that isn't in the data, and a
template writer covers missing credentials, API errors and timeouts so the desk never goes silent.
"""
from __future__ import annotations

import asyncio
import itertools
import time
import json
import logging
import os
import random
import re
from collections import OrderedDict, deque
from typing import Literal, Optional

from pydantic import BaseModel, Field

from .presenters import BY_ID, PRESENTERS, specialist_for

log = logging.getLogger("sports_desk.desk")

MODEL = os.environ.get("DESK_MODEL", "claude-haiku-5-5")
TALK_RATIO = float(os.environ.get("DESK_TALK_RATIO", "0.5"))      # share of airtime spent talking
WORDS_PER_SEC = 2.5
TIMEOUT = float(os.environ.get("DESK_SCRIPT_TIMEOUT", "15"))

SpeakerId = Literal["ava", "maya", "jess", "sofia", "lena"]


class Line(BaseModel):
    speaker: SpeakerId
    text: str = Field(description="One spoken line, under 35 words, plain text, no emojis or stage directions")
    cue: Literal["none", "fly"] = Field(description="'fly' only on the anchor's hand-off line naming the place we go to")


class Segment(BaseModel):
    lines: list[Line]


SYSTEM = """You write live scripts for Meridian Sport, a 24/7 sports studio with an AI presenter (Ava) and a panel of four AI pundits:
{roster}

Each request gives you DATA for the next story on air, as JSON. Write the lines the presenters say about it.

Hard rules:
- Use only facts in DATA. Never invent or guess scores, scorers, minutes, statistics, injuries, transfers or quotes.
  If DATA doesn't say who scored, don't say who scored. Every number you say must appear in DATA.
- Line 1 is Ava, handing over to the next story by naming the place, e.g. "And now to Italy, where..." or
  "Over to Japan...". Mark that line cue "fly". No other line has a cue.
- Then the specialist named in DATA.specialist carries the story. Ava may come back for a short closing line.
  The panel may react to each other briefly, like a real studio, but keep it about the sport on now.
- Live games come first: current score and clock. Then results, then the table or upcoming kick-offs.
- Speak naturally for TV: "two-one", "in the sixty-seventh minute" is fine, but keep team names exactly as in DATA.
- British English. Warm, quick, professional. Vary the openings; don't repeat phrasing from RECENT LINES.
- No betting, odds or gambling talk. No emojis, hashtags, stage directions or speaker names inside the text.
- Total length about {words} words across all lines."""


def _roster() -> str:
    return "\n".join(f"- {p['id']}: {p['name']}, {p['role']} ({p['beat']})" for p in PRESENTERS)


def _place(lg_name: str, region: str) -> str:
    return region or lg_name


def story_facts(slide: dict, region: str) -> dict:
    """The facts the presenters may use, trimmed to what matters on air."""
    p, kind = slide["payload"], slide["slide_type"]
    if kind == "league":
        lg = p["league"]
        fx = p["fixtures"]
        order = {"live": 0, "final": 1, "scheduled": 2}
        fx = sorted(fx, key=lambda f: (order.get(f["status"], 3), -(f.get("progress") or 0)))[:8]
        return {"story": "league round-up", "league": lg["name"], "sport": lg["sport"], "place": _place(lg["name"], region),
                "specialist": specialist_for(lg["sport"], lg["country_codes"]),
                "games": [{k: f[k] for k in ("home", "away", "home_score", "away_score", "status", "clock", "kickoff_utc") if k in f}
                          for f in fx],
                "table_top": [{k: r.get(k) for k in ("rank", "team", "played", "points", "wins", "losses") if r.get(k) is not None}
                              for r in p.get("standings_top", [])[:4]]}
    if kind == "team_deep_dive":
        t = p["team"]
        lg = p.get("league") or {}
        fx = p.get("live_fixture") or p.get("last_fixture") or p.get("next_fixture")
        return {"story": "club spotlight", "club": t["name"], "league": lg.get("name"), "sport": p.get("sport"),
                "place": t.get("stadium_name"), "specialist": specialist_for(p.get("sport") or "soccer", lg.get("country_codes") or []),
                "history": t.get("history_summary"), "honours": t.get("key_achievements"), "moments": t.get("best_moments"),
                "fixture": fx, "table_rank": p.get("rank"), "form": p.get("form"),
                "requested_by_superchat": bool(p.get("superchat"))}
    pl = p["player"]
    return {"story": "player spotlight", "player": pl["name"], "sport": p.get("sport"),
            "place": p.get("current_team") or p.get("best_known_for"),
            "specialist": "jess" if p.get("sport") in {"nfl", "nba", "mlb", "nhl"} else "maya",
            "summary": pl.get("summary"), "honours": pl.get("honours"), "retired": bool(pl.get("is_retired")),
            "clubs": [f"{c['name']} {c.get('from') or ''}-{c.get('to') or ''}".strip() for c in pl.get("career_clubs", [])],
            "requested_by_superchat": bool(p.get("superchat"))}


NUM = re.compile(r"\d+")


def grounded(text: str, facts_json: str) -> bool:
    """Every figure written as digits must appear somewhere in the data."""
    return all(n in facts_json for n in NUM.findall(text))


def say_clock(clock: str) -> str:
    """Broadcast phrasing for a display clock: 81' -> 'after 81 minutes', HT -> 'at half-time'."""
    c = (clock or "").strip()
    m = re.fullmatch(r"(\d+)(?:\+(\d+))?'", c)
    if m:
        return f"after {m.group(1)} minutes" + (f" plus {m.group(2)} added" if m.group(2) else "")
    return {"HT": "at half-time", "FT": "at full time", "": "in play"}.get(c.upper(), c)


class TemplateWriter:
    """Offline fallback: short, factual, a little varied."""

    OPEN = ["And now to {place}.", "Let's head to {place}.", "Over to {place} now.", "Next stop, {place}."]

    def write(self, facts: dict) -> list[dict]:
        spec = facts.get("specialist", "maya")
        place = facts.get("place") or "the next game"
        if facts.get("league") and place == facts["league"] and not place.lower().startswith("the "):
            place = "the " + place
        lines = [{"speaker": "ava", "text": random.choice(self.OPEN).format(place=place) +
                  (f" The {facts['league']}." if facts.get("league") and facts["league"] not in place else ""), "cue": "fly"}]
        if facts["story"] == "league round-up":
            live = [g for g in facts["games"] if g.get("status") == "live"]
            done = [g for g in facts["games"] if g.get("status") == "final"]
            for g in live[:3]:
                lines.append({"speaker": spec, "text": f"{g['home']} {g['home_score']}, {g['away']} {g['away_score']}, "
                                                        f"{say_clock(g.get('clock'))}.", "cue": "none"})
            for g in done[: max(0, 2 - len(live))]:
                lines.append({"speaker": spec, "text": f"Full time: {g['home']} {g['home_score']}, {g['away']} {g['away_score']}.",
                              "cue": "none"})
            if facts.get("table_top"):
                r = facts["table_top"][0]
                lines.append({"speaker": spec, "text": f"{r['team']} lead the way at the top of the table.", "cue": "none"})
            if len(lines) == 1:
                lines.append({"speaker": spec, "text": f"No games under way in the {facts['league']} right now.", "cue": "none"})
        else:
            name = facts.get("club") or facts.get("player")
            lines.append({"speaker": spec, "text": f"A closer look at {name}.", "cue": "none"})
            for h in (facts.get("honours") or [])[:2]:
                lines.append({"speaker": spec, "text": f"{h}.", "cue": "none"})
        return lines


def _is_auth_error(e: Exception) -> bool:
    import anthropic
    return isinstance(e, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)) or \
        "authentication" in str(e).lower() or "api_key" in str(e).lower()


class DeskEngine:
    def __init__(self, hub, region_name=None) -> None:
        self.hub = hub
        self.region_name = region_name or (lambda codes: "")
        self.current: Optional[dict] = None
        self.current_at = 0.0
        self._last_moment = 0.0
        self.recent: deque[str] = deque(maxlen=12)
        self.lines: "OrderedDict[str, dict]" = OrderedDict()      # line_id -> line (for the TTS endpoint)
        self._ids = itertools.count(1)
        self._task: Optional[asyncio.Task] = None
        self.templates = TemplateWriter()
        self.client = None
        self.status = {"model": MODEL, "writer": "template", "segments": 0, "claude_ok": 0, "claude_failed": 0,
                       "dropped_ungrounded": 0, "last_error": None}
        try:
            import anthropic
            self.client = anthropic.AsyncAnthropic(max_retries=1)
            self.status["writer"] = "claude"
        except Exception as e:  # pragma: no cover - SDK missing
            self.status["last_error"] = f"anthropic SDK unavailable: {e}"

    def fresh_segment(self, max_age: float = 12.0) -> Optional[dict]:
        """The script on air, only if it's new enough that its scores are still current."""
        return self.current if self.current and time.monotonic() - self.current_at <= max_age else None

    # ------------------------------------------------------------------ hooks
    def on_slide(self, slide: dict) -> None:
        """Called by the scheduler when a new slide goes on air."""
        if self._task and not self._task.done():
            self._task.cancel()
        self._task = asyncio.create_task(self._produce(slide))

    async def _produce(self, slide: dict) -> None:
        codes = slide["payload"].get("league", {}).get("country_codes") or []
        facts = story_facts(slide, self.region_name(codes))
        words = max(25, int(slide["duration_sec"] * WORDS_PER_SEC * TALK_RATIO))
        lines = None
        if self.client is not None:
            try:
                lines = await asyncio.wait_for(self._claude(facts, words), TIMEOUT)
                self.status["claude_ok"] += 1
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.status["claude_failed"] += 1
                if _is_auth_error(e):      # no credentials: stop trying until restart
                    self.client = None
                    self.status["writer"] = "template (no Claude credentials)"
                self.status["last_error"] = f"{type(e).__name__}: {str(e)[:200]}"
                log.warning("desk script fell back to templates: %s", self.status["last_error"])
        if not lines:
            lines = self.templates.write(facts)
        await self._publish(slide["slide_id"], lines)

    async def _claude(self, facts: dict, words: int) -> list[dict]:
        facts_json = json.dumps(facts, ensure_ascii=False, default=str)
        user = f"RECENT LINES (don't repeat):\n" + "\n".join(self.recent) + f"\n\nDATA:\n{facts_json}"
        resp = await self.client.messages.parse(
            model=MODEL,
            max_tokens=4000,
            output_config={"effort": "low"},
            system=SYSTEM.format(roster=_roster(), words=words),
            messages=[{"role": "user", "content": user}],
            output_format=Segment,
        )
        if resp.stop_reason == "refusal" or resp.parsed_output is None:
            raise RuntimeError(f"no script (stop_reason={resp.stop_reason})")
        out = []
        for ln in resp.parsed_output.lines:
            if not grounded(ln.text, facts_json):
                self.status["dropped_ungrounded"] += 1
                log.info("dropped ungrounded line: %s", ln.text)
                continue
            out.append(ln.model_dump())
        if not out or out[0]["speaker"] != "ava":
            raise RuntimeError("script did not open with the anchor")
        if not any(ln["cue"] == "fly" for ln in out):
            out[0]["cue"] = "fly"
        return out

    def on_moment(self, kind: str, data: dict) -> None:
        """A big moment: one quick factual line, and the page pans out to all four presenters."""
        asyncio.get_running_loop().create_task(self._moment(kind, data))

    async def _moment(self, kind: str, data: dict) -> None:
        now = time.monotonic()
        if now - self._last_moment < 20:              # don't pan out every few seconds on a goal-fest
            return
        self._last_moment = now
        if kind == "goal":
            f, lg = data["fixture"], data["league"]
            scorer = f["home"] if data["home_scored"] else f["away"]
            spk = specialist_for(lg.get("sport", "soccer"), lg.get("country_codes") or [])
            word = "Goal" if lg.get("sport") == "soccer" else "They've scored"
            text = random.choice([
                f"{word}! {scorer} have scored. It's {f['home']} {f['home_score']}, {f['away']} {f['away_score']}.",
                f"Oh, {word.lower()} for {scorer}! {f['home']} {f['home_score']}, {f['away']} {f['away_score']}.",
                f"{scorer} score! That makes it {f['home']} {f['home_score']}, {f['away']} {f['away_score']}.",
            ])
            line = {"speaker": spk, "text": text, "cue": "none"}
        else:
            who = data.get("author") or "a viewer"
            about = f" for {data['entity']}" if data.get("entity") else ""
            line = {"speaker": "ava", "text": random.choice([
                f"A Super Chat from {who}{about}. Thank you! We'll get to that next.",
                f"Thank you {who} for the Super Chat{about}. Coming up shortly.",
            ]), "cue": "none"}
        line["id"] = f"l{next(self._ids)}"
        line["name"] = BY_ID[line["speaker"]]["name"]
        self.lines[line["id"]] = line
        self.recent.append(f"{line['speaker']}: {line['text']}")
        await self.hub.broadcast({"type": "desk_moment", "kind": kind, "line": line})

    async def _publish(self, slide_id: int, lines: list[dict]) -> None:
        for ln in lines:
            ln["id"] = f"l{next(self._ids)}"
            ln["name"] = BY_ID[ln["speaker"]]["name"]
            self.lines[ln["id"]] = ln
            self.recent.append(f"{ln['speaker']}: {ln['text']}")
        while len(self.lines) > 300:
            self.lines.popitem(last=False)
        self.current = {"type": "desk_segment", "slide_id": slide_id, "lines": lines}
        self.current_at = time.monotonic()
        self.status["segments"] += 1
        await self.hub.broadcast(self.current)
