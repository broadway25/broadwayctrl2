"""Music player endpoints: source selection, transport, now-playing, and the
convenience 'listen' action that routes the music input to chosen zones.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..deps import AppContext, get_ctx
from ..htd import protocol
from ..state.models import NowPlaying

router = APIRouter(prefix="/api/music", tags=["music"])


class SourceBody(BaseModel):
    source: str  # "spotify" | "airplay" | "library"


class ListenBody(BaseModel):
    zones: list[str]  # zone ids to switch to the music input
    volume: int | None = None
    start_playback: bool = False


class PlayFolderBody(BaseModel):
    folder: str  # path relative to music_directory, e.g. "Playlists/Rock"
    replace: bool = True  # clear the queue first
    start: bool = True  # begin playback after queueing


@router.get("/now-playing", response_model=NowPlaying)
async def now_playing(ctx: AppContext = Depends(get_ctx)) -> NowPlaying:
    np = await ctx.music.now_playing()
    await ctx.store.set_now_playing(np)
    return np


@router.put("/source")
async def select_source(body: SourceBody, ctx: AppContext = Depends(get_ctx)) -> dict:
    try:
        await ctx.music.select_source(body.source)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return {"status": "ok", "source": body.source}


@router.post("/rescan")
async def rescan(ctx: AppContext = Depends(get_ctx)) -> dict:
    """Rescan the music library so newly added folders/files appear."""
    try:
        return await ctx.music.rescan()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"Rescan failed: {exc}")


@router.get("/folders")
async def folders(path: str = "", ctx: AppContext = Depends(get_ctx)) -> dict:
    """List subfolders under `path` (relative to music_directory)."""
    try:
        return await ctx.music.list_folders(path)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"Could not list folders: {exc}")


@router.post("/play-folder")
async def play_folder(body: PlayFolderBody, ctx: AppContext = Depends(get_ctx)) -> dict:
    """Queue and play everything under a folder. Also the Alexa entry point."""
    try:
        return await ctx.music.play_folder(body.folder, body.replace, body.start)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"Play folder failed: {exc}")


@router.post("/transport/{action}")
async def transport(action: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    try:
        await ctx.music.transport(action)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"Transport failed: {exc}")
    return {"status": "ok", "action": action}


@router.post("/listen")
async def listen(body: ListenBody, ctx: AppContext = Depends(get_ctx)) -> dict:
    """Route the music input to the given zones (and optionally start playback)."""
    music_input = ctx.settings.music_input_id
    for zone in body.zones:
        if zone not in protocol.ZONES:
            raise HTTPException(400, f"Unknown zone: {zone}")
        await ctx.controller.command("poweron", zone)
        await ctx.controller.command("input", zone, protocol.CommandData(input=music_input))
        if body.volume is not None:
            await ctx.controller.command(
                "volume", zone, protocol.CommandData(volume=str(body.volume))
            )
    if body.start_playback:
        try:
            await ctx.music.transport("play")
        except Exception:  # noqa: BLE001
            pass
    try:
        zones = await ctx.controller.query_all()
        await ctx.store.update_zones(zones)
    except Exception:  # noqa: BLE001
        pass
    return {"status": "ok", "input": music_input, "zones": body.zones}
