"""Debounced power control for the amp's TP-Link mains switch.

Guarantees the amp can never be power-cycled rapidly:
  * a state change is rejected if the switch changed within the last
    ``min_on_seconds`` (when currently on) / ``min_off_seconds`` (when off);
  * repeated requests inside the lockout window are coalesced (no-op), with the
    API told how long until the next change is allowed;
  * optional graceful HTD power-off before mains is cut.

The lockout is derived from the switch's real ``on_time`` where available, so it
holds across controller restarts.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable, Optional

from ..config import Settings
from ..kasa.client import KasaClient
from ..state.models import PowerState

log = logging.getLogger("lync6.power")

GracefulHook = Callable[[], Awaitable[None]]


class PowerDebounceError(RuntimeError):
    def __init__(self, retry_after: int):
        self.retry_after = retry_after
        super().__init__(f"Power change locked out; retry in {retry_after}s")


class PowerGuard:
    def __init__(self, settings: Settings, kasa: KasaClient):
        self._s = settings
        self._kasa = kasa
        self._lock = asyncio.Lock()
        self._last_change: Optional[datetime] = None
        self._graceful: Optional[GracefulHook] = None
        self._restore: Optional[GracefulHook] = None
        # When set, the graceful hook skips capturing a restore snapshot once
        # (the caller has already snapshotted the state it wants restored --
        # e.g. the "turn off" voice action snapshots real levels before zeroing).
        self.skip_graceful_snapshot: bool = False

    def set_graceful_hook(self, fn: GracefulHook) -> None:
        self._graceful = fn

    def set_restore_hook(self, fn: GracefulHook) -> None:
        """Hook run after the amp is powered back ON, to replay zone states."""
        self._restore = fn

    def _now(self) -> datetime:
        return datetime.now(timezone.utc)

    def _required_hold(self, currently_on: Optional[bool]) -> int:
        if currently_on:
            return self._s.power_min_on_seconds
        return self._s.power_min_off_seconds

    async def status(self) -> PowerState:
        raw = await self._kasa.status()
        on = raw.get("on")
        on_time = raw.get("on_time_seconds")
        locked_until = None
        # Prefer the device's real elapsed time; fall back to our last change.
        elapsed = on_time
        anchor = None
        if elapsed is not None:
            anchor = self._now() - timedelta(seconds=elapsed)
        elif self._last_change is not None:
            anchor = self._last_change
            elapsed = int((self._now() - anchor).total_seconds())
        if anchor is not None:
            hold = self._required_hold(on)
            lu = anchor + timedelta(seconds=hold)
            if lu > self._now():
                locked_until = lu
        return PowerState(
            available=raw.get("available", False),
            on=on,
            on_time_seconds=on_time,
            locked_until=locked_until,
            last_change=self._last_change,
        )

    def _retry_after(self, state: PowerState) -> int:
        if state.locked_until is None:
            return 0
        return max(0, int((state.locked_until - self._now()).total_seconds()))

    async def set(self, on: bool, *, force: bool = False) -> PowerState:
        """Change the switch, respecting the debounce window.

        Raises :class:`PowerDebounceError` if locked out (unless ``force``).
        A request for the state the switch is already in is a silent no-op.
        """
        async with self._lock:
            if not self._kasa.configured:
                raise RuntimeError("No Kasa switch configured")
            state = await self.status()

            if state.on == on:
                return state  # already in requested state -> no-op

            retry = self._retry_after(state)
            if retry > 0 and not force:
                raise PowerDebounceError(retry)

            # Graceful HTD shutdown before cutting mains: mute + power-off the
            # zones, then let the output stage settle, so the speakers don't
            # "thump" when the rails collapse. If the hook fails we log loudly
            # but still honour the user's power-off request.
            if not on and self._s.power_graceful_shutdown and self._graceful is not None:
                try:
                    await self._graceful()
                    await asyncio.sleep(self._s.power_graceful_delay_seconds)
                except Exception as exc:  # noqa: BLE001
                    log.warning(
                        "Graceful shutdown hook failed (mains will still be cut, "
                        "expect a speaker thump): %s",
                        exc,
                    )

            ok = await self._kasa.set(on)
            if ok:
                self._last_change = self._now()
                # Replay saved zone states once the amp has powered back on.
                if on and self._s.power_restore_on_boot and self._restore is not None:
                    try:
                        await self._restore()
                    except Exception as exc:  # noqa: BLE001
                        log.warning("Zone-state restore hook failed: %s", exc)
            return await self.status()
