"""Chat & Super Chat engine: parses commands, resolves entities, rate-limits, persists, and feeds the scheduler."""
from __future__ import annotations

import logging
import re
import time

from ..db import Repo
from ..scheduler import Request, Scheduler
from .base import ChatMessage
from .fx import FXConverter
from .matcher import EntityMatcher

log = logging.getLogger("sports_desk.chat")

CMD = re.compile(r"^\s*!(team|player|club)\s+(.{2,60})$", re.IGNORECASE)
AUTHOR_COOLDOWN_SEC = 60
MAX_AUTHOR_LEN = 32


def safe_author(name: str) -> str:
    name = re.sub(r"[\x00-\x1f\x7f<>]", "", name or "Anonymous").strip()
    return (name[:MAX_AUTHOR_LEN] or "Anonymous")


class ChatEngine:
    def __init__(self, repo: Repo, matcher: EntityMatcher, fx: FXConverter, scheduler: Scheduler):
        self.repo, self.matcher, self.fx, self.scheduler = repo, matcher, fx, scheduler
        self._author_last: dict[str, float] = {}

    def _parse(self, text: str):
        m = CMD.match(text or "")
        if m:
            kind = "team" if m.group(1).lower() in ("team", "club") else "player"
            return kind, m.group(2)
        return None, text or ""

    async def handle(self, msg: ChatMessage) -> dict:
        author = safe_author(msg.author)
        kind, query = self._parse(msg.text)
        if msg.is_superchat:
            return await self._superchat(msg, author, kind, query)
        if not kind:
            return {"accepted": False, "reason": "not_a_command"}
        now = time.monotonic()
        if now - self._author_last.get(author, -1e9) < AUTHOR_COOLDOWN_SEC:
            return {"accepted": False, "reason": "rate_limited"}
        match = self.matcher.resolve(query, kind)
        if not match:
            return {"accepted": False, "reason": "no_match"}
        self._author_last[author] = now
        res = self.scheduler.enqueue_free(Request(match.entity_type, match.entity_id, match.name))
        return {"accepted": res["queued"], **res, "entity_type": match.entity_type, "entity": match.name,
                "match_score": round(match.score, 1)}

    async def _superchat(self, msg: ChatMessage, author: str, kind, query: str) -> dict:
        amount = max(0.0, float(msg.amount))
        currency = (msg.currency or "GBP").upper()[:3]
        gbp = await self.fx.to_gbp(amount, currency)
        if kind:
            match = self.matcher.resolve(query, kind)
        else:
            match = self.matcher.find_in_text(query) if query else None
        ledger_team = None
        if match:
            if match.entity_type == "team":
                ledger_team = match.entity_id
            else:
                p = await self.repo.player(match.entity_id)
                ledger_team = p["current_team_id"] or p["best_known_for_team_id"]
        await self.repo.record_superchat(match.entity_type if match else None, match.entity_id if match else None,
                                         author, amount, currency, gbp, (msg.text or "")[:200], ledger_team)
        if not match:
            # Still thank the viewer on-screen, but no deep dive and no free-text entity name.
            await self.scheduler.hub.broadcast({"type": "superchat_thanks",
                                                "banner": {"author": author, "amount_gbp": gbp}})
            await self.scheduler.broadcast_slide()
            return {"accepted": True, "entity": None, "amount_gbp": gbp, "reason": "no_entity_match"}
        sc = {"author": author, "amount": amount, "currency": currency, "amount_gbp": gbp}
        res = await self.scheduler.enqueue_superchat(Request(match.entity_type, match.entity_id, match.name, superchat=sc))
        return {"accepted": True, **res, "entity_type": match.entity_type, "entity": match.name, "amount_gbp": gbp}
