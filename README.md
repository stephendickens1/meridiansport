# SPORTS_DESK — 24/7 Automated Global Sports Live-Stream Engine

A FastAPI backend and a vanilla JS + MapLibre 1920×1080 broadcast page for a 24/7 YouTube Live stream.
**Phase 1 is mock-first:** the slide loop, live-game scheduler, map fly-tos, ball timer, deep dives and
Super Chat leaderboard all work with no API keys. Real ESPN data and YouTube chat sit behind the same interfaces.

```
├── schema.sql              SQLite schema
├── seed.py                 seeds 200 men's leagues, 150 club dossiers, 100 players
├── seed_data/              leagues.json, teams.json, players.json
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

### Configuration (`.env`)

Copy `.env.example` to `.env`. Real environment variables override the file.

| Variable | Default | Meaning |
|---|---|---|
| `USE_MOCK_DATA` | `true` | `true` uses the simulated world and needs no keys. `false` uses live data from ESPN and TheSportsDB. |
| `THESPORTSDB_API_KEY` | — | TheSportsDB premium key, used for the V2 bulk live scores and for standings. If blank, live mode uses ESPN only. |
| `YOUTUBE_API_KEY` | — | YouTube Data API v3 key |
| `YOUTUBE_LIVE_CHAT_ID` | — | `liveChatId` of the broadcast. When this and the key are both set, the YouTube poller replaces mock chat. |
| `FX_LIVE` | `1` | Fetches daily GBP rates from Frankfurter. `0` uses the static fallback rates instead. |
| `SIM_GAME_SECONDS` / `SIM_MIN_LIVE` | `1200` / `14` | Mock only: how long a simulated game lasts, and the minimum number of live or upcoming games. |
| `LEAGUE_SLIDE_SECONDS` / `DEEP_DIVE_SECONDS` | `60` / `60` | Slide lengths. Super Chat deep dives are always 90s. |
| `SPORTS_DESK_DB` | `./sports_desk.db` | Database path |

### Live data (`USE_MOCK_DATA=false`)

`backend/providers/live_hybrid.py` decides, league by league, which source to use:

- **ESPN** covers US sports and the major football leagues. At startup and at 04:00 GMT each day it checks which allowlisted leagues have games today, then polls only those: scoreboards every 30s and standings every 15 min. Leagues in their off-season return HTTP 400; these are logged and skipped.
- **TheSportsDB** covers global football and secondary leagues. A single `GET /api/v2/json/livescore/all` request every 120s returns every live match. Standings refresh in the background, one league at a time, spread over 30 minutes. All requests share a token bucket limited to 1.4 requests/second (at most 84 a minute). An HTTP 429 triggers exponential backoff, and `Retry-After` is respected.
- **Men's leagues only:** only leagues in the SQLite allowlist with `is_mens_verified = 1` are used. Feed entries from any other league are dropped, and so is anything whose league or team name indicates a women's competition.
- If ESPN has fixtures for a league but no standings, the TheSportsDB table is used.

### YouTube chat and Super Chats

`backend/chat/youtube_provider.py` polls `liveChatMessages.list` and waits as long as `pollingIntervalMillis` says (never less than 5s) to stay within the daily quota. If the quota runs out it pauses for 10 min. It skips the chat backlog on startup and ignores repeated message ids.

For a Super Chat, `superChatDetails.amountMicros` ÷ 1,000,000 is converted to GBP using that currency's daily rate from Frankfurter (`/latest?from=<CUR>&to=GBP`), which is cached for 24h. The engine then matches the comment against team and player aliases:
- `!team` / `!player` commands are matched with rapidfuzz.
- Free text only matches when an alias appears as a whole word.

A match queues the 90s deep dive and adds the amount to `superchat_ledger`.

### Health

`GET /api/health` returns:
- whether mock data is in use
- the provider's status: ESPN's last manifest and poll times and request counts, and TheSportsDB's last live-score and standings times, its rate-limit headroom (requests in the last 60s, remaining per minute, 429 count, current backoff) and how many unlisted events it dropped
- the chat poller's status and the FX cache
- the scheduler's queues
- the number of WebSocket clients
- database counts, including men's-verified leagues

### Audio

`frontend/js/audio.js` generates the soundtrack live with the Web Audio API. It uses no audio files, so there is nothing for Content ID to match. It has three parts:
- a warm detuned pad (Fmaj7 → Cmaj7 → Am7 → G6) through a 380 Hz low-pass filter, a ping-pong delay and reverb, at a gain of about 0.08
- a sparse pentatonic FM-bell melody
- a two-note chime on each slide change, and a brighter one for Super Chats

The `AUDIO ON` / `MUTE` pill in the header toggles it, and the choice is remembered. Browsers only start audio after the first click or key press. For OBS or headless capture add `?autoplay=1`; headless Chromium also needs `--autoplay-policy=no-user-gesture-required`.

### Tests

```bash
.venv/bin/pip install -r requirements-dev.txt && .venv/bin/python -m pytest -q
```

The map uses a custom dark radar style on OpenFreeMap vector tiles (`frontend/js/map_style.js`); `?style=<style.json URL>` overrides it and `?style=fallback` draws Natural Earth outlines only.
If no style loads, the page draws plain dark country outlines from the Natural Earth data.

## OBS Browser Source

- URL: `http://localhost:8000/?autoplay=1`
- Width **1920**, Height **1080**, FPS **60** (tick "Use custom frame rate")
- Tick "Control audio via OBS" to route the soundtrack. Untick "Shutdown source when not visible" and "Refresh browser when scene becomes active", so the WebSocket stays open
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

## Notes

- Rugby, cricket, CFL and many smaller leagues are not covered by ESPN or TheSportsDB's league-ID map. In live mode they appear only if TheSportsDB's live feed names them exactly as the allowlist does. To add a league, add its TheSportsDB `idLeague` to `TSDB_LEAGUE_IDS` in `backend/providers/thesportsdb.py`, and check the existing IDs against your account's league list.
- **Dossiers** live in `seed_data/teams.json` (150 clubs) and `seed_data/players.json` (100 players). The original 30 clubs and 15 players keep their hand-written text; every other entry is built from Wikidata and Wikipedia.
- **Reactive music:** the generative score follows the stream. Tempo glides from 68 BPM when quiet to 92 BPM with many live games, deep dives or recent Super Chats. It rotates between four warm chord progressions every 4–8 bars, and the pad's low-pass breathes between 280 and 520 Hz with a slow stereo drift. The bell melody goes from sparse single notes to syncopated pentatonic phrases as activity rises, and a soft sub-bass pulse comes in when things are busy. A Super Chat swells the filter to about 750 Hz and plays a rising arpeggio.
- **Map whooshes:** every camera move plays a procedural air-sweep scaled by the distance travelled: a short hop (<500 km), a regional leap (500–3,000 km), or a long intercontinental leap (>3,000 km) with a sub-bass drop. The filter Q, centre frequency and envelope vary slightly each time, and the `AUDIO ON` / `MUTE` pill controls it.

## Rebuilding league IDs and dossiers

```bash
.venv/bin/python scripts/build_dossiers.py all
```

```bash
.venv/bin/python seed.py --reset
```

- `leagues`: looks up every `tsdb_league_id` in `seed_data/leagues.json` with TheSportsDB and keeps it only if the league is a men's competition in the right sport with a matching name. It then searches TheSportsDB by country and sport for the leagues that have no ID yet, ignoring women's competitions and cups. Without `THESPORTSDB_API_KEY` it uses the public test key `123`, which returns at most 5 leagues per search, so some leagues can only be found with a premium key.
- `dossiers`: looks up each title in `scripts/dossier_targets.py` on Wikipedia and Wikidata. It takes the current venue and its coordinates, club colours, aliases, title-winning seasons, playing career and awards from Wikidata, and two sentences of summary from Wikipedia.
- Discrepancies are added to `dossier_audit.log`. These include original dossiers whose coordinates were corrected, honours compared with Wikidata's title seasons, 2024+ titles the text doesn't mention, and club-history differences.
- Responses are cached in `.cache/dossiers/`. Wikipedia text is CC BY-SA 4.0, so credit "Wikipedia" on stream (each entry has a `source` field). Title counts come from Wikidata's season data, which can be incomplete, so have an editor review `dossier_audit.log` before going live.
- Tiers are internal scheduler weights only. They stay in SQLite and `scheduler.py` and are never sent to the broadcast page.
