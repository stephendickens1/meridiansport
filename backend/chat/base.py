"""Chat provider interface."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Awaitable, Callable, Optional


@dataclass
class ChatMessage:
    author: str
    text: str
    is_superchat: bool = False
    amount: float = 0.0          # major units (e.g. 5.00)
    currency: str = "GBP"
    message_id: Optional[str] = None


Handler = Callable[[ChatMessage], Awaitable[dict]]


class ChatProvider(ABC):
    name = "base"

    def __init__(self, handler: Handler):
        self.handler = handler

    @abstractmethod
    async def start(self) -> None: ...

    @abstractmethod
    async def stop(self) -> None: ...
