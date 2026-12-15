"""Chat providers: MockChatProvider (REST-driven) and YouTubeAPIProvider (liveChatMessages.list polling)."""
from __future__ import annotations

import asyncio
import logging
import os
from typing import Optional

import httpx

from .base import ChatMessage, ChatProvider

log = logging.getLogger("sports_desk.youtube")


class MockChatProvider(ChatProvider):
    """Messages arrive via POST /api/mock/chat and POST /api/mock/superchat."""
    name = "mock"

    async def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass

    async def inject(self, msg: ChatMessage) -> dict:
        return await self.handler(msg)


class YouTubeAPIProvider(ChatProvider):
    """Polls YouTube Data API v3 liveChatMessages.list.

    Env: YOUTUBE_API_KEY (or YOUTUBE_OAUTH_TOKEN), YOUTUBE_LIVE_CHAT_ID.
    Respects the API's pollingIntervalMillis and pages with nextPageToken.
    """
    name = "youtube"
    URL = "https://www.googleapis.com/youtube/v3/liveChat/messages"

    def __init__(self, handler):
        super().__init__(handler)
        self.api_key = os.environ.get("YOUTUBE_API_KEY")
        self.token = os.environ.get("YOUTUBE_OAUTH_TOKEN")
        self.chat_id = os.environ.get("YOUTUBE_LIVE_CHAT_ID")
        self._task: Optional[asyncio.Task] = None
        self._page: Optional[str] = None
        self._seen: set[str] = set()

    async def start(self) -> None:
        if not self.chat_id or not (self.api_key or self.token):
            log.warning("YouTube chat disabled: set YOUTUBE_LIVE_CHAT_ID and YOUTUBE_API_KEY/YOUTUBE_OAUTH_TOKEN")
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
                wait = 5.0
                try:
                    params = {"liveChatId": self.chat_id, "part": "snippet,authorDetails", "maxResults": 200}
                    if self.api_key:
                        params["key"] = self.api_key
                    if self._page:
                        params["pageToken"] = self._page
                    r = await client.get(self.URL, params=params)
                    r.raise_for_status()
                    data = r.json()
                    self._page = data.get("nextPageToken")
                    wait = max(2.0, data.get("pollingIntervalMillis", 5000) / 1000)
                    if not first:  # skip backlog on start-up
                        for item in data.get("items", []):
                            await self._dispatch(item)
                    first = False
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    log.warning("YouTube poll failed: %s", e)
                    wait = 15.0
                await asyncio.sleep(wait)

    async def _dispatch(self, item: dict) -> None:
        mid = item.get("id")
        if not mid or mid in self._seen:
            return
        self._seen.add(mid)
        if len(self._seen) > 5000:
            self._seen = set(list(self._seen)[-2000:])
        sn = item.get("snippet", {})
        author = item.get("authorDetails", {}).get("displayName", "Viewer")
        if sn.get("type") == "superChatEvent":
            d = sn.get("superChatDetails", {})
            msg = ChatMessage(author=author, text=d.get("userComment", ""), is_superchat=True,
                              amount=int(d.get("amountMicros", 0)) / 1_000_000, currency=d.get("currency", "USD"),
                              message_id=mid)
        elif sn.get("type") == "textMessageEvent":
            msg = ChatMessage(author=author, text=sn.get("textMessageDetails", {}).get("messageText", ""), message_id=mid)
        else:
            return
        try:
            await self.handler(msg)
        except Exception:
            log.exception("chat handler failed")
