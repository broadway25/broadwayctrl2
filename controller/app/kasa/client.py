"""Thin async wrapper around python-kasa for the TP-Link mains switch.

Replaces the separate Scala ``kasa-akka-rest-api`` service. If no host is
configured the client reports itself unavailable instead of raising.
"""

from __future__ import annotations

import logging
from typing import Optional

log = logging.getLogger("lync6.kasa")


class KasaClient:
    def __init__(self, host: Optional[str]):
        self._host = host

    @property
    def configured(self) -> bool:
        return bool(self._host)

    async def _device(self):
        from kasa import Device  # lazy import

        dev = await Device.connect(host=self._host)
        return dev

    async def status(self) -> dict:
        """Return {'available', 'on', 'on_time_seconds'}."""
        if not self._host:
            return {"available": False, "on": None, "on_time_seconds": None}
        try:
            dev = await self._device()
            await dev.update()
            on_time = None
            # python-kasa exposes on_since on many plugs/switches.
            on_since = getattr(dev, "on_since", None)
            if on_since is not None:
                from datetime import datetime, timezone

                on_time = int((datetime.now(timezone.utc) - on_since).total_seconds())
            result = {"available": True, "on": bool(dev.is_on), "on_time_seconds": on_time}
            await dev.disconnect()
            return result
        except Exception as exc:  # noqa: BLE001
            log.warning("Kasa status failed: %s", exc)
            return {"available": False, "on": None, "on_time_seconds": None}

    async def set(self, on: bool) -> bool:
        if not self._host:
            return False
        try:
            dev = await self._device()
            await dev.update()
            if on:
                await dev.turn_on()
            else:
                await dev.turn_off()
            await dev.disconnect()
            return True
        except Exception as exc:  # noqa: BLE001
            log.error("Kasa set(%s) failed: %s", on, exc)
            return False
