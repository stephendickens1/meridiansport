"""YouTubeAPIProvider: polls YouTube Data API v3 liveChatMessages.list.

Env: YOUTUBE_API_KEY, YOUTUBE_LIVE_CHAT_ID (YOUTUBE_OAUTH_TOKEN optional instead of a key).
- Waits pollingIntervalMillis between calls (never faster than MIN_POLL_SEC) to stay inside the daily quota.
- Skips the backlog on start-up, de-duplicates message ids.
- superChatEvent -> ChatMessage(is_superchat, amountMicros / 1e6, currency, userComment); the ChatEngine then
  converts to GBP (daily cached Frankfurter rate), whole-word matches team/player aliases, queues the
  90-second deep dive and upserts superchat_ledger.
"""
from __future__ import annotations

import asyncio
import logging
import os
from collections import deque
from datetime import datetime, timezone
from typing import Optional

import httpx

from .base import ChatMessage, ChatProvider

log = logging.getLogger("sports_desk.youtube")

URL = "https://www.googleapis.com/youtube/v3/liveChat/messages"
MIN_POLL_SEC = float(os.environ.get("YOUTUBE_MIN_POLL_SEC", "5"))


def parse_item(item: dict) -> Optional[ChatMessage]:
    sn = item.get("snippet", {})
    author = item.get("authorDetails", {}).get("displayName", "Viewer")
    kind = sn.get("type")
    if kind == "superChatEvent":
        d = sn.get("superChatDetails", {})
        return ChatMessage(author=author, text=d.get("userComment", "") or "", is_superchat=True,
                           amount=int(d.get("amountMicros", 0) or 0) / 1_000_000, currency=d.get("currency", "USD"),
                           message_id=item.get("id"))
    if kind == "textMessageEvent":
        return ChatMessage(author=author, text=sn.get("textMessageDetails", {}).get("messageText", ""), message_id=item.get("id"))
    return None


class YouTubeAPIProvider(ChatProvider):
    name = "youtube"

    def __init__(self, handler):
        super().__init__(handler)
        self.api_key = os.environ.get("YOUTUBE_API_KEY")
        self.token = os.environ.get("YOUTUBE_OAUTH_TOKEN")
        self.chat_id = os.environ.get("YOUTUBE_LIVE_CHAT_ID")
        self._task: Optional[asyncio.Task] = None
        self._page: Optional[str] = None
        self._seen: deque[str] = deque(maxlen=5000)
        self._seen_set: set[str] = set()
        self.last_poll_at: Optional[str] = None
        self.polls = 0
        self.interval_sec = MIN_POLL_SEC
        self.superchats = 0
        self.last_error: Optional[str] = None

    @property
    def configured(self) -> bool:
        return bool(self.chat_id and (self.api_key or self.token))

    async def start(self) -> None:
        if not self.configured:
            log.warning("YouTube chat disabled: set YOUTUBE_LIVE_CHAT_ID and YOUTUBE_API_KEY")
            return
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()

    async def _loop(self) -> None:
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        async with httpx.AsyncClient(timeout=10, headers=headers) as client:
            first = True
            while True:
                wait = self.interval_sec
                try:
                    params = {"liveChatId": self.chat_id, "part": "snippet,authorDetails", "maxResults": 2000}
                    if self.api_key and not self.token:
                        params["key"] = self.api_key
                    if self._page:
                        params["pageToken"] = self._page
                    r = await client.get(URL, params=params)
                    if r.status_code == 403 and "quota" in r.text.lower():
                        self.last_error = "quota exceeded"
                        wait = 600
                    else:
                        r.raise_for_status()
                        data = r.json()
                        self._page = data.get("nextPageToken")
                        self.interval_sec = max(MIN_POLL_SEC, data.get("pollingIntervalMillis", 5000) / 1000)
                        wait = self.interval_sec
                        self.polls += 1
                        self.last_poll_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
                        if not first:   # skip backlog on start-up
                            for item in data.get("items", []):
                                await self._dispatch(item)
                        first = False
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    self.last_error = str(e)
                    log.warning("YouTube poll failed: %s", e)
                    wait = 15.0
                await asyncio.sleep(wait)

    async def _dispatch(self, item: dict) -> None:
        mid = item.get("id")
        if not mid or mid in self._seen_set:
            return
        if len(self._seen) == self._seen.maxlen:
            self._seen_set.discard(self._seen[0])
        self._seen.append(mid)
        self._seen_set.add(mid)
        msg = parse_item(item)
        if not msg:
            return
        if msg.is_superchat:
            self.superchats += 1
        try:
            await self.handler(msg)
        except Exception:
            log.exception("chat handler failed")

    def status(self) -> dict:
        return {"provider": self.name, "configured": self.configured, "last_poll_at": self.last_poll_at,
                "polls": self.polls, "poll_interval_sec": self.interval_sec, "superchats_seen": self.superchats,
                "last_error": self.last_error}
