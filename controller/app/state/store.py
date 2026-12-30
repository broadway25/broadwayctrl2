"""In-memory system state (source of truth for reads) + SQLite persistence.

Every mutation broadcasts the full snapshot to connected WebSocket clients.
Scenes are persisted in SQLite and replace the old hardcoded HTDRepository.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from typing import Awaitable, Callable, Optional

import aiosqlite

from .models import Scene, SystemState, ZoneState, PowerState, NowPlaying

log = logging.getLogger("lync6.state")

Broadcaster = Callable[[SystemState], Awaitable[None]]


class StateStore:
    def __init__(self, db_path: str, zone_names: dict[str, str]):
        self._db_path = db_path
        self._zone_names = zone_names
        self._state = SystemState(
            zones={
                zid: ZoneState(zone_id=zid, name=name)
                for zid, name in zone_names.items()
            }
        )
        self._db: Optional[aiosqlite.Connection] = None
        self._lock = asyncio.Lock()
        self._broadcaster: Optional[Broadcaster] = None

    def set_broadcaster(self, fn: Broadcaster) -> None:
        self._broadcaster = fn

    @property
    def snapshot(self) -> SystemState:
        return self._state

    async def open(self) -> None:
        self._db = await aiosqlite.connect(self._db_path)
        await self._db.executescript(
            """
            CREATE TABLE IF NOT EXISTS scenes (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                body TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS zone_state (
                zone_id TEXT PRIMARY KEY,
                body TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS history (
                ts TEXT NOT NULL,
                kind TEXT NOT NULL,
                detail TEXT
            );
            """
        )
        await self._db.commit()
        # Restore any persisted zone state.
        async with self._db.execute("SELECT zone_id, body FROM zone_state") as cur:
            async for zid, body in cur:
                try:
                    self._state.zones[zid] = ZoneState(**json.loads(body))
                except Exception:  # noqa: BLE001
                    pass

    async def close(self) -> None:
        if self._db is not None:
            await self._db.close()

    async def _persist_zone(self, zs: ZoneState) -> None:
        if self._db is None:
            return
        await self._db.execute(
            "INSERT INTO zone_state(zone_id, body) VALUES(?, ?) "
            "ON CONFLICT(zone_id) DO UPDATE SET body=excluded.body",
            (zs.zone_id, zs.model_dump_json()),
        )
        await self._db.commit()

    async def _broadcast(self) -> None:
        if self._broadcaster is not None:
            await self._broadcaster(self._state)

    # --- state mutations -----------------------------------------------------

    async def update_zones(self, zones: list[ZoneState]) -> None:
        """Merge parsed zone states from amp feedback and broadcast."""
        async with self._lock:
            changed = False
            for zs in zones:
                zs.name = self._zone_names.get(zs.zone_id, zs.name)
                prev = self._state.zones.get(zs.zone_id)
                if prev is None or prev.model_dump(exclude={"updated_at"}) != zs.model_dump(
                    exclude={"updated_at"}
                ):
                    self._state.zones[zs.zone_id] = zs
                    await self._persist_zone(zs)
                    changed = True
            if changed:
                await self._broadcast()

    async def set_power(self, power: PowerState) -> None:
        async with self._lock:
            self._state.power = power
            await self._broadcast()

    async def set_now_playing(self, np: NowPlaying) -> None:
        async with self._lock:
            self._state.now_playing = np
            await self._broadcast()

    # --- scenes --------------------------------------------------------------

    async def list_scenes(self) -> list[Scene]:
        assert self._db is not None
        out: list[Scene] = []
        async with self._db.execute("SELECT body FROM scenes ORDER BY name") as cur:
            async for (body,) in cur:
                out.append(Scene(**json.loads(body)))
        return out

    async def get_scene(self, scene_id: str) -> Optional[Scene]:
        assert self._db is not None
        async with self._db.execute(
            "SELECT body FROM scenes WHERE id=?", (scene_id,)
        ) as cur:
            row = await cur.fetchone()
        return Scene(**json.loads(row[0])) if row else None

    async def save_scene(self, scene: Scene) -> Scene:
        assert self._db is not None
        if not scene.id:
            scene.id = uuid.uuid4().hex[:8]
        await self._db.execute(
            "INSERT INTO scenes(id, name, body) VALUES(?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET name=excluded.name, body=excluded.body",
            (scene.id, scene.name, scene.model_dump_json()),
        )
        await self._db.commit()
        return scene

    async def delete_scene(self, scene_id: str) -> None:
        assert self._db is not None
        await self._db.execute("DELETE FROM scenes WHERE id=?", (scene_id,))
        await self._db.commit()
