"""WebSocket connection manager: pushes live SystemState diffs to all clients."""

from __future__ import annotations

import asyncio
import logging

from fastapi import WebSocket

from ..state.models import SystemState

log = logging.getLogger("lync6.ws")


class WSManager:
    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        async with self._lock:
            self._clients.add(ws)
        log.info("WS client connected (%d total)", len(self._clients))

    async def disconnect(self, ws: WebSocket) -> None:
        async with self._lock:
            self._clients.discard(ws)
        log.info("WS client disconnected (%d total)", len(self._clients))

    async def broadcast(self, state: SystemState) -> None:
        payload = state.model_dump(mode="json")
        async with self._lock:
            dead = []
            for ws in self._clients:
                try:
                    await ws.send_json({"type": "state", "data": payload})
                except Exception:  # noqa: BLE001
                    dead.append(ws)
            for ws in dead:
                self._clients.discard(ws)
