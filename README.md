# Lync6 — HTD Lync 6 whole-house audio controller

Rebuild of the old Scala `broadwayctrl` system: a Raspberry Pi drives an **HTD
Lync 6** (6 zones / 6 sources) over RS232 and exposes a clean REST + WebSocket API
for phone apps and (later) Alexa. Adds live per-zone state, a software music
player, debounced mains-power control, and a cross-platform app.

```
Flutter app (Android/iOS) ─┐
   (future Alexa)          ├─▶ FastAPI controller on the Pi ──RS232──▶ HTD Lync 6
                           │        ├─ live state (SQLite + WebSocket push)
                           │        ├─ music player (Spotify/AirPlay/MPD) ─▶ HTD input
                           │        └─ PowerGuard ─▶ TP-Link Kasa switch (debounced)
```

## Layout
- **`controller/`** — Python 3.11 + FastAPI service that runs on the Pi.
  - `app/htd/` — ported RS232 protocol + feedback parser + async serial controller
  - `app/state/` — in-memory state + SQLite, scenes
  - `app/api/` — REST routers + WebSocket feed
  - `app/music/`, `app/power/`, `app/kasa/` — music, debounced power, Kasa client
  - `tests/` — protocol, feedback, power-debounce, and full API tests (mock serial)
  - `deploy/`, `tools/sniff.py`
- **`app_flutter/`** — Flutter app (one codebase → Android + iPhone).
- **`docs/`** — `protocol.md`, `setup-pi.md`.

## Quick start (no hardware)
```bash
cd controller
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest -q                                   # 28 tests, mock serial
LYNC6_SERIAL_MOCK=true uvicorn app.main:app --reload
# → http://localhost:5000/docs  (OpenAPI), /api/state, ws://.../api/ws
```

See `docs/setup-pi.md` for the real Pi deployment.

## API surface (Alexa-ready verbs)
| Method | Path | Purpose |
|--------|------|---------|
| GET  | `/api/state` | full live snapshot |
| GET  | `/api/config` | zone + input names |
| PUT  | `/api/zones/{z}/power` `{on}` | zone power |
| PUT  | `/api/zones/{z}/source` `{source}` | select input |
| PUT  | `/api/zones/{z}/volume` `{volume}` | 1–60 |
| PUT  | `/api/zones/{z}/mute` `{on}` | mute |
| GET/POST/DELETE | `/api/scenes...` | manage scenes |
| POST | `/api/scenes/{id}/apply` | apply a scene |
| PUT/POST | `/api/music/source`, `/api/music/transport/{action}`, `/api/music/listen` | music |
| GET/PUT | `/api/power` `{on}` | debounced amp mains (429 + Retry-After when locked) |
| WS | `/api/ws` | live state push |

## Status
- ✅ Phases 1–4 backend implemented and tested against a mock transport.
- ⏳ Open items: validate the `0x05` feedback byte layout on the live unit
  (`tools/sniff.py`); confirm the Kasa host and which HTD input the Pi feeds.
- ⏳ Phase 5 Flutter app: scaffold in `app_flutter/`.
- ⏳ Phase 6 Alexa: deferred; the API verbs/IDs above are kept Alexa-friendly.
