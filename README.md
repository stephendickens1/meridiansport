# SPORTS_DESK — 24/7 Automated Global Sports Live-Stream Engine

A FastAPI backend and a vanilla JS + MapLibre 1920×1080 broadcast page for a 24/7 YouTube Live stream.
**Phase 1 is mock-first:** the slide loop, live-game scheduler, map fly-tos, ball timer, deep dives and
Super Chat leaderboard all work with no API keys. Real ESPN data and YouTube chat sit behind the same interfaces.

```
├── schema.sql              SQLite schema
├── seed.py                 seeds 200 men's leagues, 30 team dossiers, 15 players
├── seed_data/              league allowlist + dossiers
├── backend/
│   ├── app.py              FastAPI app, REST + /ws/stream
│   ├── scheduler.py        priority-decay slide scheduler
│   ├── deepdive.py         team/player payload builders
│   ├── hub.py              WebSocket fan-out
│   ├── db.py               aiosqlite repository
│   ├── providers/          LiveProvider: MockLiveProvider, ESPNProvider, HybridProvider
│   └── chat/               ChatProvider: MockChatProvider, YouTubeAPIProvider; rapidfuzz matcher, FX, engine
├── frontend/               index.html, css/, js/ (map.js, hud.js, balls.js, app.js), geo/
└── scripts/fetch_geo.sh    downloads Natural Earth Admin-0/Admin-1 GeoJSON
```

## Run locally

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

```bash
.venv/bin/python seed.py --reset
```

```bash
bash scripts/fetch_geo.sh
```

```bash
.venv/bin/uvicorn backend.app:app --host 0.0.0.0 --port 8000
```

Open <http://localhost:8000>. Seeding is optional: the app seeds on its first start if `sports_desk.db` is missing.
Fetching the GeoJSON is also optional: without it the page loads the same files from GitHub.

### Docker

```bash
docker compose up --build
```

### Environment

| Variable | Default | Meaning |
|---|---|---|
| `SPORTS_DESK_PROVIDER` | `mock` | `mock`, `espn` (real ESPN, allowlisted leagues only) or `hybrid` (ESPN where it has games today, mock for the rest) |
| `CHAT_PROVIDER` | `mock` | `mock` or `youtube` |
| `YOUTUBE_API_KEY` / `YOUTUBE_OAUTH_TOKEN`, `YOUTUBE_LIVE_CHAT_ID` | — | needed for `youtube` chat |
| `FX_LIVE` | `0` | `1` refreshes GBP rates from open.er-api.com every 6h; otherwise it uses the static fallback rates |
| `SIM_GAME_SECONDS` | `1200` | real seconds a mock game takes from start to finish |
| `SIM_MIN_LIVE` | `14` | the mock keeps at least this many live or upcoming games |
| `LEAGUE_SLIDE_SECONDS` / `DEEP_DIVE_SECONDS` | `60` / `60` | slide lengths (Super Chat deep dives are always 90s) |
| `SPORTS_DESK_DB` | `./sports_desk.db` | database path |

The map uses a custom dark radar style on OpenFreeMap vector tiles (`frontend/js/map_style.js`); `?style=<style.json URL>` overrides it and `?style=fallback` draws Natural Earth outlines only.
If no style loads, the page draws plain dark country outlines from the Natural Earth data.

## OBS Browser Source

- URL: `http://localhost:8000/`
- Width **1920**, Height **1080**, FPS **60** (tick "Use custom frame rate")
- Untick "Shutdown source when not visible" and "Refresh browser when scene becomes active", so the WebSocket stays open
- Custom CSS: leave empty
- Headless alternative: `chromium --headless=new --window-size=1920,1080 --autoplay-policy=no-user-gesture-required http://localhost:8000`, captured with FFmpeg (x11grab, or a Puppeteer screencast) and sent to the YouTube RTMP ingest.

## How the scheduler decides

`score = base_weight × live_multiplier × drama_multiplier × recency_decay`

- **base_weight** comes from the tier: 100 / 75 / 50 / 30 / 15 for tiers 1, 1.5, 2, 3 and 4.
- **live_multiplier** is 3.0 plus 0.15 per live game (counting up to 6) when games are live, 1.2 if the league only has results today, and 0.6 otherwise.
- **drama_multiplier** adds 0.1 for each close live game and another 0.25 if that game is past 80% of its length. It is capped at 2.5.
- **recency_decay** is `1 − e^(−slides_since_shown / 6)`, or 1 if the league has not been shown yet.
- **Cooldown:** a league is not shown again within 5 slides if it has live games, or within 12 if it does not.
- **Slide rules, checked in this order:** a queued Super Chat goes first. Next, a free `!team`/`!player` request plays if 4 or more slides have passed since the last one. Every 12th slide is a Tier 4 wildcard. Every 6th slide is an automatic deep dive when no free requests are waiting. Otherwise the highest-scoring league is shown.
- League slides show at most 6 fixtures per page and change page every 30s.
- The server sends `slide` messages containing `slide_type`, `duration_sec`, `started_at_utc`, `ends_at_utc` and `payload`. It sends `slide_update` every 5s to refresh live scores; this does not restart the timer.

## Chat and Super Chat

- `!team <name>`, `!club <name>` and `!player <name>` are matched with rapidfuzz against the `aliases` in the database. The screen only ever shows the canonical database name, never the text the viewer typed.
- Free requests are limited to one per author per 60s and a queue of 25, with duplicates rejected. At most one is played every 4 slides.
- A Super Chat is converted to GBP and stored in `superchat_events`, and its total is added to `superchat_ledger`. A Super Chat for a player counts towards that player's current or best-known club. The current slide is cut to 5s or less, the "incoming" banner appears, and a 90s deep dive follows, with the live score if the team is playing.
- A Super Chat that doesn't match any team or player still gets an on-screen thank-you and is saved, but triggers no deep dive and is not added to the leaderboard.

## Test with curl

Start a free request:
```bash
curl -s -X POST localhost:8000/api/mock/chat -H 'content-type: application/json' -d '{"author":"Dave","message":"!team gunners"}'
```

```bash
curl -s -X POST localhost:8000/api/mock/chat -H 'content-type: application/json' -d '{"author":"Ana","message":"!player leo messi"}'
```

Send a Super Chat (cuts the current slide to 5s, then plays a 90s deep dive):
```bash
curl -s -X POST localhost:8000/api/mock/superchat -H 'content-type: application/json' -d '{"author":"Mehmet","amount":250,"currency":"TRY","message":"!team cimbom"}'
```

```bash
curl -s -X POST localhost:8000/api/mock/superchat -H 'content-type: application/json' -d '{"author":"Sam","amount":20,"currency":"USD","message":"!player mahomes"}'
```

Force live games in a league (by name or `league_id`):
```bash
curl -s -X POST localhost:8000/api/debug/simulate-live -H 'content-type: application/json' -d '{"league_name":"Süper Lig","count":4}'
```

Pause the simulation, then resume it:
```bash
curl -s -X POST localhost:8000/api/debug/simulate-live -H 'content-type: application/json' -d '{"enabled":false}'
```

```bash
curl -s -X POST localhost:8000/api/debug/simulate-live -H 'content-type: application/json' -d '{"enabled":true}'
```

Inspect state and skip to the next slide:
```bash
curl -s localhost:8000/api/debug/scheduler | python3 -m json.tool
```

```bash
curl -s localhost:8000/api/leaderboard
```

```bash
curl -s -X POST localhost:8000/api/debug/skip
```

## Phase 2 notes

- **ESPN** (`backend/providers/espn.py`) only calls ESPN for leagues with `provider='espn'`. On startup and at 04:00 GMT each day it checks each league's `scoreboard?dates=YYYYMMDD` and polls only the leagues with games that day: scoreboards every 30s, standings every 15 min. A failed request is logged and never stops the stream. Rugby, cricket, CFL and many smaller leagues have no ESPN mapping, so use `hybrid` to keep them on mock data.
- **YouTube** (`backend/chat/providers.py`) reads `liveChatMessages.list`, waits as long as `pollingIntervalMillis` says, skips the backlog on startup, and ignores repeated message ids. `superChatDetails.amountMicros` is converted to GBP through the cached FX table.
- **Dossiers** in `seed_data/dossiers.py` are Phase-1 placeholder content. Have an editor check the facts before going live.
