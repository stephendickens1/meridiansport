"""Presenter voices: ElevenLabs text-to-speech when ELEVENLABS_API_KEY is set.

Without a key the endpoint answers 204 and the page falls back to the browser's built-in voices (fine for
development, not for broadcast). Audio is cached per line so every viewer page shares one synthesis.
"""
from __future__ import annotations

import asyncio
import logging
import os
from collections import OrderedDict

import httpx

from .presenters import voice_for

log = logging.getLogger("sports_desk.tts")
API = "https://api.elevenlabs.io/v1/text-to-speech/{voice}"
MODEL = os.environ.get("ELEVENLABS_MODEL", "eleven_flash_v2_5")


class Voices:
    def __init__(self) -> None:
        self.key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
        self.cache: "OrderedDict[str, bytes]" = OrderedDict()
        self._inflight: dict[str, asyncio.Future] = {}
        self._client = httpx.AsyncClient(timeout=30)
        self.status = {"provider": "elevenlabs" if self.key else "browser fallback", "model": MODEL,
                       "ok": 0, "failed": 0, "characters": 0, "last_error": None}

    @property
    def configured(self) -> bool:
        return bool(self.key)

    async def audio(self, line_id: str, speaker: str, text: str) -> bytes | None:
        if not self.key:
            return None
        if line_id in self.cache:
            return self.cache[line_id]
        if line_id in self._inflight:                  # several pages asking for the same line at once
            return await self._inflight[line_id]
        fut = asyncio.get_running_loop().create_future()
        self._inflight[line_id] = fut
        data = None
        try:
            r = await self._client.post(API.format(voice=voice_for(speaker)), params={"output_format": "mp3_44100_128"},
                                        headers={"xi-api-key": self.key, "accept": "audio/mpeg"},
                                        json={"text": text, "model_id": MODEL})
            r.raise_for_status()
            data = r.content
            self.cache[line_id] = data
            while len(self.cache) > 200:
                self.cache.popitem(last=False)
            self.status["ok"] += 1
            self.status["characters"] += len(text)
        except Exception as e:
            self.status["failed"] += 1
            self.status["last_error"] = f"{type(e).__name__}: {str(e)[:160]}"
            log.warning("tts failed: %s", self.status["last_error"])
        finally:
            fut.set_result(data)
            self._inflight.pop(line_id, None)
        return data

    async def close(self) -> None:
        await self._client.aclose()
