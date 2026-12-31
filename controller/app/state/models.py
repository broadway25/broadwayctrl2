"""Pydantic data models shared across the API, state store, and feedback parser."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, Field


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ZoneState(BaseModel):
    """Live state of one HTD zone (populated from 0x05 feedback frames)."""

    zone_id: str
    name: str = ""
    power: bool = False
    source: Optional[str] = None  # input id "1".."12"
    volume: Optional[int] = None  # 0..60 user-facing scale
    mute: bool = False
    dnd: bool = False
    updated_at: datetime = Field(default_factory=_now)


class PowerState(BaseModel):
    """State of the TP-Link mains switch feeding the amp."""

    available: bool = False  # kasa configured + reachable
    on: Optional[bool] = None
    on_time_seconds: Optional[int] = None
    locked_until: Optional[datetime] = None  # debounce lockout
    last_change: Optional[datetime] = None


class NowPlaying(BaseModel):
    source: Optional[str] = None  # "spotify" | "airplay" | "library" | None
    title: Optional[str] = None
    artist: Optional[str] = None
    album: Optional[str] = None
    state: Optional[str] = None  # "play" | "pause" | "stop"
    repeat: bool = False
    random: bool = False
    single: bool = False
    consume: bool = False
    elapsed: Optional[float] = None  # seconds into the current track
    duration: Optional[float] = None  # track length in seconds
    song_pos: Optional[int] = None  # 1-based position in the queue
    playlist_length: Optional[int] = None  # tracks in the queue
    volume: Optional[int] = None  # MPD mixer volume 0..100 (-1 => n/a)
    bitrate: Optional[str] = None  # kbps
    file: Optional[str] = None  # source path / stream URL


class SystemState(BaseModel):
    """Full snapshot returned by GET /api/state and pushed over WebSocket."""

    zones: dict[str, ZoneState] = Field(default_factory=dict)
    power: PowerState = Field(default_factory=PowerState)
    now_playing: NowPlaying = Field(default_factory=NowPlaying)
    updated_at: datetime = Field(default_factory=_now)


# --- Scenes (replace the old hardcoded HTDRepository config) -----------------


class SceneZone(BaseModel):
    zone_id: str
    power: bool = True
    source: Optional[str] = None
    volume: Optional[int] = None


class Scene(BaseModel):
    id: Optional[str] = None
    name: str
    mute_while_applying: bool = True
    zones: list[SceneZone] = Field(default_factory=list)
    party_mode: bool = False
    party_input: Optional[str] = None
    mp3_play: bool = False


# --- API request bodies ------------------------------------------------------


class VolumeBody(BaseModel):
    volume: int  # 0..60


class SourceBody(BaseModel):
    source: str  # input id


class BoolBody(BaseModel):
    on: bool
