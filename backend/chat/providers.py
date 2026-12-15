"""MockChatProvider (REST-driven). The YouTube poller lives in youtube_provider.py."""
from __future__ import annotations

from .base import ChatMessage, ChatProvider

class MockChatProvider(ChatProvider):
    """Messages arrive via POST /api/mock/chat and POST /api/mock/superchat."""
    name = "mock"

    async def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass

    async def inject(self, msg: ChatMessage) -> dict:
        return await self.handler(msg)

    def status(self) -> dict:
        return {"provider": self.name, "configured": True}
