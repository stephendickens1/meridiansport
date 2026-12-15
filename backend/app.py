"""SPORTS_DESK FastAPI app: run with `uvicorn backend.app:app --host 0.0.0.0 --port 8000`."""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .chat import ChatEngine, ChatMessage, EntityMatcher, FXConverter, MockChatProvider, YouTubeAPIProvider
from .db import Repo
from .hub import Hub
from .providers import HybridProvider, MockLiveProvider, make_provider
from .scheduler import Scheduler

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
FRONTEND = Path(__file__).resolve().parent.parent / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    repo = await Repo.open()
    leagues, teams, players = await repo.leagues(), await repo.teams(), await repo.players()
    provider = make_provider(leagues, teams)
    await provider.start()
    hub = Hub()
    scheduler = Scheduler(repo, provider, hub)
    engine = ChatEngine(repo, EntityMatcher(teams, players), FXConverter(), scheduler)
    mock_chat = MockChatProvider(engine.handle)
    chat = YouTubeAPIProvider(engine.handle) if os.environ.get("CHAT_PROVIDER", "mock") == "youtube" else mock_chat
    await scheduler.start()
    await chat.start()
    app.state.__dict__.update(repo=repo, provider=provider, hub=hub, scheduler=scheduler, engine=engine,
                              mock_chat=mock_chat, chat=chat)
    yield
    await chat.stop()
    await scheduler.stop()
    await provider.stop()
    await repo.close()


app = FastAPI(title="SPORTS_DESK", lifespan=lifespan)


# ------------------------------------------------------------------ models
class ChatIn(BaseModel):
    author: str = Field("Viewer", max_length=100)
    message: str = Field(..., max_length=200)


class SuperChatIn(ChatIn):
    amount: float = Field(..., gt=0, le=100000)
    currency: str = Field("GBP", min_length=3, max_length=3)


class SimulateIn(BaseModel):
    enabled: Optional[bool] = None
    league_id: Optional[int] = None
    league_name: Optional[str] = None
    count: int = 3


# ------------------------------------------------------------------ routes
@app.websocket("/ws/stream")
async def ws_stream(ws: WebSocket):
    await ws.accept()
    hub: Hub = app.state.hub
    await hub.add(ws)
    try:
        await ws.send_json(await app.state.scheduler.state_message())
        while True:
            await ws.receive_text()   # keepalive / ignore client messages
    except WebSocketDisconnect:
        pass
    finally:
        await hub.remove(ws)


@app.get("/api/health")
async def health():
    return {"ok": True, "provider": app.state.provider.debug_status()}


@app.get("/api/state")
async def state():
    return await app.state.scheduler.state_message()


@app.get("/api/leaderboard")
async def leaderboard(limit: int = 10):
    return await app.state.repo.leaderboard(min(limit, 50))


@app.get("/api/leagues")
async def leagues():
    return await app.state.repo.leagues()


@app.post("/api/mock/chat")
async def mock_chat(body: ChatIn):
    return await app.state.mock_chat.inject(ChatMessage(author=body.author, text=body.message))


@app.post("/api/mock/superchat")
async def mock_superchat(body: SuperChatIn):
    return await app.state.mock_chat.inject(ChatMessage(author=body.author, text=body.message, is_superchat=True,
                                                        amount=body.amount, currency=body.currency))


def _mock_provider() -> MockLiveProvider:
    p = app.state.provider
    if isinstance(p, HybridProvider):
        return p.mock
    if isinstance(p, MockLiveProvider):
        return p
    raise HTTPException(400, "simulate-live requires SPORTS_DESK_PROVIDER=mock or hybrid")


@app.get("/api/debug/simulate-live")
async def simulate_status():
    return _mock_provider().debug_status()


@app.post("/api/debug/simulate-live")
async def simulate_live(body: SimulateIn):
    league_id = body.league_id
    if body.league_name and league_id is None:
        lg = next((l for l in await app.state.repo.leagues() if l["name"].lower() == body.league_name.lower()), None)
        if not lg:
            raise HTTPException(404, f"unknown league {body.league_name!r}")
        league_id = lg["id"]
    try:
        return _mock_provider().simulate_live(body.enabled, league_id, body.count)
    except KeyError:
        raise HTTPException(404, f"unknown league id {league_id}")


@app.post("/api/debug/skip")
async def skip():
    await app.state.scheduler.skip()
    return {"ok": True}


@app.get("/api/debug/scheduler")
async def scheduler_debug():
    return app.state.scheduler.debug()


app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
