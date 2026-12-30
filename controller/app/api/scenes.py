"""Scene endpoints: list, save, delete, and apply a stored scene.

Applying a scene mirrors the old ``HTDRepository.toCommandList`` ordering:
mute all -> power on -> (party input) -> unmute -> per-zone source+volume ->
mp3 play.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..deps import AppContext, get_ctx
from ..htd import protocol
from ..state.models import Scene

router = APIRouter(prefix="/api/scenes", tags=["scenes"])


@router.get("", response_model=list[Scene])
async def list_scenes(ctx: AppContext = Depends(get_ctx)) -> list[Scene]:
    return await ctx.store.list_scenes()


@router.post("", response_model=Scene)
async def save_scene(scene: Scene, ctx: AppContext = Depends(get_ctx)) -> Scene:
    return await ctx.store.save_scene(scene)


@router.delete("/{scene_id}")
async def delete_scene(scene_id: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    await ctx.store.delete_scene(scene_id)
    return {"status": "ok"}


@router.post("/{scene_id}/apply")
async def apply_scene(scene_id: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    scene = await ctx.store.get_scene(scene_id)
    if scene is None:
        raise HTTPException(404, "Scene not found")
    c = ctx.controller

    if scene.mute_while_applying:
        await c.command("muteon", "all")
    await c.command("poweron", "all")
    await c.command("mp3stop", "1")

    if scene.party_mode and scene.party_input:
        await c.command("partyinput", "1", protocol.CommandData(input=scene.party_input))

    if scene.mute_while_applying:
        await c.command("muteoff", "all")

    for sz in scene.zones:
        if sz.volume is not None:
            await c.command("volume", sz.zone_id, protocol.CommandData(volume=str(sz.volume)))
        if sz.source is not None:
            await c.command("input", sz.zone_id, protocol.CommandData(input=sz.source))
        if not sz.power:
            await c.command("poweroff", sz.zone_id)

    if scene.mp3_play:
        await c.command("mp3play", "1")

    # Refresh state after the batch.
    try:
        zones = await c.query_all()
        await ctx.store.update_zones(zones)
    except Exception:  # noqa: BLE001
        pass
    return {"status": "applied", "scene": scene.name}
