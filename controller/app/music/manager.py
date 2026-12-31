"""Software music player manager.

The Pi runs three source services whose audio-out is wired to one HTD input:
  * Spotify Connect (raspotify/librespot) -- controlled from the Spotify app;
  * AirPlay (shairport-sync)             -- controlled from the sender;
  * Local library (MPD)                  -- controlled here via python-mpd2.

We can only *control* MPD directly; for Spotify/AirPlay we surface now-playing
and which source is currently producing audio. ``now_playing`` returns the best
available metadata.
"""

from __future__ import annotations

import logging
from typing import Optional

from ..config import Settings
from ..state.models import NowPlaying

log = logging.getLogger("lync6.music")

TRANSPORT = {"play", "pause", "stop", "next", "previous", "repeat"}


class MusicManager:
    def __init__(self, settings: Settings):
        self._s = settings
        self._active_source: Optional[str] = None  # "spotify"|"airplay"|"library"

    @property
    def music_input_id(self) -> str:
        return self._s.music_input_id

    async def _mpd(self):
        from mpd.asyncio import MPDClient  # python-mpd2

        client = MPDClient()
        await client.connect(self._s.mpd_host, self._s.mpd_port)
        return client

    async def select_source(self, source: str) -> None:
        if source not in ("spotify", "airplay", "library"):
            raise ValueError(f"Unknown music source: {source}")
        self._active_source = source

    async def transport(self, action: str) -> None:
        """Transport controls apply to the local library (MPD)."""
        if action not in TRANSPORT:
            raise ValueError(f"Unknown transport action: {action}")
        try:
            client = await self._mpd()
            try:
                if action == "play":
                    await client.play()
                elif action == "pause":
                    await client.pause(1)
                elif action == "stop":
                    await client.stop()
                elif action == "next":
                    await client.next()
                elif action == "previous":
                    await client.previous()
                elif action == "repeat":
                    # Toggle repeat based on current MPD state.
                    status = await client.status()
                    on = status.get("repeat") == "1"
                    await client.repeat(0 if on else 1)
            finally:
                client.disconnect()
        except Exception as exc:  # noqa: BLE001
            log.warning("MPD transport %s failed: %s", action, exc)
            raise

    async def now_playing(self) -> NowPlaying:
        # Try MPD metadata; it is the only source we can introspect locally.
        try:
            client = await self._mpd()
            try:
                status = await client.status()
                song = await client.currentsong()
            finally:
                client.disconnect()
            state = status.get("state")  # play/pause/stop
            repeat = status.get("repeat") == "1"
            if song:
                return NowPlaying(
                    source=self._active_source or "library",
                    title=song.get("title"),
                    artist=song.get("artist"),
                    album=song.get("album"),
                    state=state,
                    repeat=repeat,
                )
        except Exception as exc:  # noqa: BLE001
            log.debug("MPD now_playing unavailable: %s", exc)
        return NowPlaying(source=self._active_source)
