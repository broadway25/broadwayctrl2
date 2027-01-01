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

TRANSPORT = {"play", "pause", "resume", "stop", "next", "previous", "repeat"}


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

    async def rescan(self) -> dict:
        """Trigger an MPD database update (``mpc update``) so newly added
        folders/files show up. Returns the update job id."""
        client = await self._mpd()
        try:
            job = await client.update()
        finally:
            client.disconnect()
        return {"updating": job}

    async def list_folders(self, path: str = "") -> dict:
        """List subfolders (and track count) under ``path`` in the MPD library.

        ``path`` is relative to music_directory (""/root lists the top level).
        """
        client = await self._mpd()
        try:
            entries = await client.lsinfo(path) if path else await client.lsinfo()
            folders: list[dict] = []
            file_count = 0
            for e in entries:
                if "directory" in e:
                    full = e["directory"]
                    name = full.rsplit("/", 1)[-1]
                    folders.append({"name": name, "path": full})
                elif "file" in e:
                    file_count += 1
        finally:
            client.disconnect()
        folders.sort(key=lambda f: f["name"].lower())
        return {"path": path, "folders": folders, "file_count": file_count}

    async def play_folder(
        self, folder: str, replace: bool = True, start: bool = True
    ) -> dict:
        """Queue every track under ``folder`` (relative to music_directory) and
        play. Alexa-ready: a later skill maps 'play <folder>' to this call."""
        folder = folder.strip().strip("/")
        if not folder:
            raise ValueError("Empty folder")
        client = await self._mpd()
        try:
            # Validate the folder exists (raises if not), then queue it.
            await client.lsinfo(folder)
            if replace:
                await client.clear()
            await client.add(folder)
            status = await client.status()
            added = int(status.get("playlistlength", 0))
            if start and added:
                await client.play()
        finally:
            client.disconnect()
        return {"folder": folder, "queued": added, "playing": start}

    async def transport(self, action: str) -> None:
        """Transport controls apply to the local library (MPD)."""
        if action not in TRANSPORT:
            raise ValueError(f"Unknown transport action: {action}")
        try:
            client = await self._mpd()
            try:
                if action == "play":
                    await client.play()  # resumes a paused track (no restart)
                elif action == "pause":
                    await client.pause(1)
                elif action == "resume":
                    await client.pause(0)  # explicit unpause -> continue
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
        # Mirrors the fields shown by `mpc status`.
        try:
            client = await self._mpd()
            try:
                status = await client.status()
                song = await client.currentsong()
            finally:
                client.disconnect()
            song = song or {}

            def _f(*keys) -> Optional[float]:
                for src in (status, song):
                    for k in keys:
                        v = src.get(k)
                        if v is not None:
                            try:
                                return float(v)
                            except (TypeError, ValueError):
                                pass
                return None

            def _i(key) -> Optional[int]:
                v = status.get(key)
                try:
                    return int(v)
                except (TypeError, ValueError):
                    return None

            title = song.get("title")
            file = song.get("file")
            if not title and file:  # untagged track -> show the filename
                title = file.rsplit("/", 1)[-1]

            song_idx = status.get("song")  # 0-based queue position
            try:
                song_pos = int(song_idx) + 1 if song_idx is not None else None
            except (TypeError, ValueError):
                song_pos = None

            return NowPlaying(
                source=self._active_source or "library",
                title=title,
                artist=song.get("artist"),
                album=song.get("album"),
                state=status.get("state"),  # play/pause/stop
                repeat=status.get("repeat") == "1",
                random=status.get("random") == "1",
                single=status.get("single") not in (None, "0"),
                consume=status.get("consume") == "1",
                elapsed=_f("elapsed"),
                duration=_f("duration"),
                song_pos=song_pos,
                playlist_length=_i("playlistlength"),
                volume=_i("volume"),
                bitrate=status.get("bitrate"),
                file=file,
            )
        except Exception as exc:  # noqa: BLE001
            log.debug("MPD now_playing unavailable: %s", exc)
        return NowPlaying(source=self._active_source)
