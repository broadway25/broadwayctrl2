"""Async RS232 controller for the HTD Lync 6.

Single global write lock (the Scala version used ``this.synchronized``): drain
any pending input, write the frame bytes + CR, then read the reply. A mock
transport allows running the whole stack on a laptop without hardware.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional, Protocol

from ..config import Settings
from . import protocol
from .feedback import parse_stream
from ..state.models import ZoneState

log = logging.getLogger("lync6.htd")

CR = b"\r"


class SerialTransport(Protocol):
    async def open(self) -> None: ...
    async def write(self, data: bytes) -> None: ...
    async def read_available(self, wait: float) -> bytes: ...
    async def close(self) -> None: ...


class PySerialTransport:
    """Real transport backed by pyserial-asyncio."""

    def __init__(self, port: str, baud: int):
        self._port = port
        self._baud = baud
        self._reader: Optional[asyncio.StreamReader] = None
        self._writer: Optional[asyncio.StreamWriter] = None

    async def open(self) -> None:
        import serial_asyncio  # lazy import; not needed in mock mode

        self._reader, self._writer = await serial_asyncio.open_serial_connection(
            url=self._port, baudrate=self._baud
        )
        log.info("Opened serial port %s @ %d", self._port, self._baud)

    async def write(self, data: bytes) -> None:
        assert self._writer is not None
        self._writer.write(data)
        await self._writer.drain()

    async def read_available(self, wait: float) -> bytes:
        assert self._reader is not None
        buf = b""
        try:
            # Wait up to `wait` for the first bytes of a reply to arrive.
            buf += await asyncio.wait_for(self._reader.read(512), timeout=wait)
            # Then keep draining until an inter-byte idle gap, so a multi-record
            # reply (e.g. the 98-byte query-all status dump) is read whole rather
            # than as the first fragment the OS happens to have buffered. At
            # 38400 baud the amp streams the dump back-to-back (~26 ms for 98
            # bytes), so a 60 ms idle reliably marks end-of-message.
            while True:
                chunk = await asyncio.wait_for(self._reader.read(512), timeout=0.06)
                if not chunk:  # EOF
                    break
                buf += chunk
        except asyncio.TimeoutError:
            pass
        return buf

    async def close(self) -> None:
        if self._writer is not None:
            self._writer.close()


class MockTransport:
    """In-memory transport that fabricates plausible feedback for development."""

    def __init__(self, zone_names: dict[str, str]):
        self._names = zone_names
        # Seed a default state for 6 zones.
        self._zones = {
            str(z): ZoneState(zone_id=str(z), name=zone_names.get(str(z), ""),
                              power=False, source="1", volume=20)
            for z in range(1, 7)
        }
        self._last_write: list[int] = []

    async def open(self) -> None:
        log.warning("Using MOCK serial transport (no hardware)")

    async def write(self, data: bytes) -> None:
        self._last_write = [b for b in data if b != 0x0D]

    async def read_available(self, wait: float) -> bytes:
        await asyncio.sleep(min(wait, 0.02))
        # Return synthetic status records for all zones.
        from .feedback import (
            RECORD_LENGTH, OFF_ZONE, OFF_STATE, OFF_SOURCE, OFF_VOLUME,
            MASK_POWER, MASK_MUTE, MASK_DND, SYNC_BYTE, encode_volume,
        )
        out: list[int] = []
        for zid, zs in self._zones.items():
            rec = [0] * RECORD_LENGTH
            rec[0] = SYNC_BYTE
            rec[OFF_ZONE] = int(zid)
            state = 0
            if zs.power:
                state |= MASK_POWER
            if zs.mute:
                state |= MASK_MUTE
            if zs.dnd:
                state |= MASK_DND
            rec[OFF_STATE] = state
            rec[OFF_SOURCE] = max(0, int(zs.source or "1") - 1)
            rec[OFF_VOLUME] = encode_volume(zs.volume or 0)
            rec[RECORD_LENGTH - 1] = protocol.checksum(rec[: RECORD_LENGTH - 1])
            out.extend(rec)
        return bytes(out)

    async def close(self) -> None:
        pass

    # Let commands mutate the mock state so the UI reflects them.
    def apply(self, command: str, zone: str, data: protocol.CommandData) -> None:
        targets = (
            [str(z) for z in range(1, 7)] if zone == "all" else [zone]
        )
        for zid in targets:
            if zid not in self._zones:
                continue
            zs = self._zones[zid]
            if command == "poweron":
                zs.power = True
            elif command == "poweroff":
                zs.power = False
            elif command == "muteon":
                zs.mute = True
            elif command == "muteoff":
                zs.mute = False
            elif command == "dndon":
                zs.dnd = True
            elif command == "dndoff":
                zs.dnd = False
            elif command == "volume" and data.volume:
                zs.volume = int(data.volume)
            elif command == "input" and data.input:
                zs.source = data.input


class HTDController:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._lock = asyncio.Lock()
        self._zone_names = settings.zone_names
        if settings.serial_mock:
            self._transport: SerialTransport = MockTransport(self._zone_names)
        else:
            self._transport = PySerialTransport(settings.serial_port, settings.serial_baud)

    @property
    def transport(self) -> SerialTransport:
        return self._transport

    async def start(self) -> None:
        await self._transport.open()

    async def stop(self) -> None:
        await self._transport.close()

    async def _send_frames(self, frames: list[list[int]], debug: str) -> bytes:
        """Write frames under the global lock; return any reply bytes."""
        async with self._lock:
            # Drain stale input.
            await self._transport.read_available(wait=0.05)
            reply = b""
            for frame in frames:
                log.debug("%s -> %s", debug, protocol.to_hex(frame))
                await self._transport.write(bytes(b & 0xFF for b in frame) + CR)
                reply += await self._transport.read_available(wait=0.2)
            return reply

    async def command(
        self, command: str, zone: str, data: Optional[protocol.CommandData] = None
    ) -> None:
        data = data or protocol.CommandData()
        frames = protocol.build_frames(command, zone, data)
        if isinstance(self._transport, MockTransport):
            self._transport.apply(command, zone, data)
        await self._send_frames(frames, f"{command}/{zone}")

    async def query_all(self) -> list[ZoneState]:
        """Query every zone and return parsed ZoneStates."""
        frame = protocol.query_zone_frame("all")
        reply = await self._send_frames([frame], "query/all")
        return parse_stream(reply, self._zone_names)
