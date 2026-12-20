"""SPORTS_DESK FastAPI app: run with `uvicorn backend.app:app --host 0.0.0.0 --port 8000`."""
from __future__ import annotations

import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from . import config  # noqa: F401  (loads .env before anything reads the environment)
from fastapi import FastAPI, HTTPException, Response, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .chat import ChatEngine, ChatMessage, EntityMatcher, FXConverter, MockChatProvider, YouTubeAPIProvider
from .db import Repo
from .desk import PRESENTERS, DeskEngine, Voices, region_name
from .hub import Hub
from .providers import MockLiveProvider, make_provider
from .scheduler import Scheduler

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)   # one line per poll is too noisy for a 24/7 log
FRONTEND = Path(__file__).resolve().parent.parent / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    repo = await Repo.open()
    leagues, teams, players = await repo.leagues(), await repo.teams(), await repo.players()
    provider = make_provider(leagues, teams)
    await provider.start()
    hub = Hub()
    scheduler = Scheduler(repo, provider, hub)
    fx = FXConverter()
    engine = ChatEngine(repo, EntityMatcher(teams, players), fx, scheduler)
    mock_chat = MockChatProvider(engine.handle)   # REST test endpoints always stay available
    youtube = YouTubeAPIProvider(engine.handle)
    chat = youtube if youtube.configured else mock_chat
    desk, voices = DeskEngine(hub, region_name), Voices()
    scheduler.on_new_slide = desk.on_slide
    scheduler.on_moment = desk.on_moment
    await scheduler.start()
    await chat.start()
    app.state.__dict__.update(repo=repo, provider=provider, hub=hub, scheduler=scheduler, engine=engine,
                              mock_chat=mock_chat, chat=chat, fx=fx, desk=desk, voices=voices, started_at=time.time())
    yield
    await voices.close()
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
        seg = app.state.desk.fresh_segment()       # never replay an old script: its scores may have moved on
        if seg:
            await ws.send_json(seg)
        while True:
            await ws.receive_text()   # keepalive / ignore client messages
    except WebSocketDisconnect:
        pass
    finally:
        await hub.remove(ws)


@app.get("/api/health")
async def health():
    s = app.state
    sched = s.scheduler
    return {
        "ok": True,
        "uptime_sec": round(time.time() - s.started_at),
        "use_mock_data": isinstance(s.provider, MockLiveProvider),
        "provider": s.provider.debug_status(),
        "chat": s.chat.status(),
        "fx": s.fx.status(),
        "scheduler": {"slide_index": sched.slide_index,
                      "current": sched.current.slide_type if sched.current else None,
                      "queue": {"superchat": len(sched.super_queue), "free": len(sched.free_queue)},
                      "active_leagues": len(s.provider.active_league_ids())},
        "desk": s.desk.status,
        "voices": s.voices.status,
        "websocket_clients": len(s.hub.clients),
        "database": await s.repo.counts(),
    }


@app.get("/api/desk")
async def desk_info():
    return {"presenters": [{k: p[k] for k in ("id", "name", "role")} for p in PRESENTERS],
            "voices": "premium" if app.state.voices.configured else "browser", "current": app.state.desk.current}


@app.get("/api/desk/tts/{line_id}")
async def desk_tts(line_id: str):
    line = app.state.desk.lines.get(line_id)
    if not line:
        raise HTTPException(404, "unknown line")
    audio = await app.state.voices.audio(line_id, line["speaker"], line["text"])
    if audio is None:
        return Response(status_code=204)     # no premium voice: the page uses browser speech
    return Response(audio, media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=3600"})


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
    if isinstance(p, MockLiveProvider):
        return p
    raise HTTPException(400, "simulate-live requires USE_MOCK_DATA=true")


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
