"""Voice-intent endpoints (the Alexa interface).

These wrap the lower-level zone/music/power actions into the exact high-level
commands a voice assistant issues, so the Alexa Lambda stays trivial:

  POST /api/voice/play    {folder}            -> power on (restoring zones) + play folder
  POST /api/voice/pause                       -> pause playback
  POST /api/voice/volume  {direction, step?}  -> nudge every ACTIVE zone up/down
  POST /api/voice/off                         -> zero all zones, wait, cut mains

Long-running actions (cold-start play, the delayed power-off) run in the
background and the endpoint returns immediately, so Alexa gets a fast response.
Set ``voice_api_token`` to require the ``X-Voice-Token`` header.
"""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from ..deps import AppContext, get_ctx
from ..htd import protocol

log = logging.getLogger("lync6.voice")

router = APIRouter(prefix="/api/voice", tags=["voice"])

# Keep references to background tasks so they aren't garbage-collected.
_bg: set[asyncio.Task] = set()


def _spawn(coro) -> None:
    t = asyncio.create_task(coro)
    _bg.add(t)
    t.add_done_callback(_bg.discard)


def _auth(ctx: AppContext, token: str | None) -> None:
    want = ctx.settings.voice_api_token
    if want and token != want:
        raise HTTPException(401, "Bad or missing X-Voice-Token")


class PlayBody(BaseModel):
    # Optional so an empty/absent JSON body doesn't 422 when the folder is
    # supplied via the ?folder= query param instead.
    folder: str | None = None


class VolumeBody(BaseModel):
    direction: str  # "up" | "down"
    step: int | None = None  # defaults to settings.voice_volume_step


# --------------------------------------------------------------------------- #


@router.get("/folders")
async def folders(
    ctx: AppContext = Depends(get_ctx),
    x_voice_token: str | None = Header(default=None),
) -> dict:
    """List the folders exposed as name-free Alexa Smart Home devices, plus the
    amp device name. The Smart Home Lambda calls this at discovery time and
    registers one switch per folder (and one for the amp). Curated via
    ``voice_folders`` in config -- not every folder on disk."""
    _auth(ctx, x_voice_token)
    return {
        "folders": list(ctx.settings.voice_folders),
        "amp_device_name": ctx.settings.voice_amp_device_name,
    }


@router.post("/play")
async def play(
    body: PlayBody | None = None,
    folder: str | None = None,
    ctx: AppContext = Depends(get_ctx),
    x_voice_token: str | None = Header(default=None),
) -> dict:
    """Power the amp on (restoring each zone's saved power/volume) if it's off,
    then queue+play the named folder. Runs in the background.

    The folder may come from a JSON body (``{"folder": "..."}``, used by the Alexa
    Lambda) or a ``?folder=`` query param (used by the local smart-home emulator,
    which avoids sending a request body)."""
    _auth(ctx, x_voice_token)
    name = ((body.folder if body else None) or folder or "").strip()
    if not name:
        raise HTTPException(400, "Empty folder")
    folder = name

    async def _do() -> None:
        try:
            # Ensure the amp has mains power. Turning the Kasa on triggers the
            # power-on restore hook, which replays each zone's saved
            # power/source/volume -- exactly the "restore zone settings" step.
            if ctx.guard._kasa.configured:
                st = await ctx.guard.status()
                if st.on is False:
                    await ctx.guard.set(True)  # blocks through boot + restore
            await ctx.music.play_folder(folder)
        except Exception as exc:  # noqa: BLE001
            log.warning("voice play '%s' failed: %s", folder, exc)

    _spawn(_do())
    return {"status": "ok", "action": "play", "folder": folder}


@router.post("/on")
async def on(
    ctx: AppContext = Depends(get_ctx),
    x_voice_token: str | None = Header(default=None),
) -> dict:
    """Power the amp on (restoring each zone's saved power/volume) without starting
    playback. Used by the smart-home 'Amp' device. Runs in the background."""
    _auth(ctx, x_voice_token)

    async def _do() -> None:
        try:
            if ctx.guard._kasa.configured:
                st = await ctx.guard.status()
                if st.on is False:
                    await ctx.guard.set(True)  # restore hook replays zones
        except Exception as exc:  # noqa: BLE001
            log.warning("voice on failed: %s", exc)

    _spawn(_do())
    return {"status": "ok", "action": "on"}


@router.post("/pause")
async def pause(
    ctx: AppContext = Depends(get_ctx),
    x_voice_token: str | None = Header(default=None),
) -> dict:
    _auth(ctx, x_voice_token)
    try:
        await ctx.music.transport("pause")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"Pause failed: {exc}")
    return {"status": "ok", "action": "pause"}


@router.post("/resume")
async def resume(
    ctx: AppContext = Depends(get_ctx),
    x_voice_token: str | None = Header(default=None),
) -> dict:
    """Continue playback from where it was paused (does not restart the folder)."""
    _auth(ctx, x_voice_token)
    try:
        await ctx.music.transport("resume")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"Resume failed: {exc}")
    return {"status": "ok", "action": "resume"}


@router.post("/volume")
async def volume(
    body: VolumeBody,
    ctx: AppContext = Depends(get_ctx),
    x_voice_token: str | None = Header(default=None),
) -> dict:
    """Nudge every ACTIVE (powered-on) zone up/down by `step` points from its
    current level, clamped to 0..60."""
    _auth(ctx, x_voice_token)
    if body.direction not in ("up", "down"):
        raise HTTPException(400, "direction must be 'up' or 'down'")
    step = body.step if body.step is not None else ctx.settings.voice_volume_step
    delta = step if body.direction == "up" else -step

    changed: list[dict] = []
    for zone in ctx.store.snapshot.zones.values():
        if not zone.power or zone.volume is None:
            continue  # only active zones with a known level
        new = max(0, min(60, zone.volume + delta))
        if new == zone.volume:
            continue
        await ctx.controller.command(
            "volume", zone.zone_id, protocol.CommandData(volume=str(new))
        )
        changed.append({"zone": zone.zone_id, "from": zone.volume, "to": new})

    # Refresh live state after the batch.
    try:
        await ctx.store.update_zones(await ctx.controller.query_all())
    except Exception:  # noqa: BLE001
        pass
    return {"status": "ok", "action": f"volume_{body.direction}", "changed": changed}


@router.post("/off")
async def off(
    ctx: AppContext = Depends(get_ctx),
    x_voice_token: str | None = Header(default=None),
) -> dict:
    """Reduce EVERY zone to volume 0, wait, then cut mains power. The pre-off
    levels are snapshotted first so power-on restores them (not the zeros)."""
    _auth(ctx, x_voice_token)
    delay = ctx.settings.voice_off_delay_seconds

    async def _do() -> None:
        try:
            # Snapshot real levels BEFORE zeroing, and tell the graceful hook
            # not to overwrite that snapshot when mains is cut.
            await ctx.store.save_restore_snapshot()
            ctx.guard.skip_graceful_snapshot = True

            for zid in protocol.ZONES:
                if zid == "all":
                    continue
                await ctx.controller.command(
                    "volume", zid, protocol.CommandData(volume="0")
                )
            try:
                await ctx.store.update_zones(await ctx.controller.query_all())
            except Exception:  # noqa: BLE001
                pass

            await asyncio.sleep(delay)

            if ctx.guard._kasa.configured:
                # force past the debounce window -- this is an explicit user off.
                await ctx.guard.set(False, force=True)
        except Exception as exc:  # noqa: BLE001
            log.warning("voice off failed: %s", exc)
            ctx.guard.skip_graceful_snapshot = False

    _spawn(_do())
    return {"status": "ok", "action": "off", "power_off_in_seconds": delay}
