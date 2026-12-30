"""Zone + system-state REST endpoints, plus the WebSocket state feed."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect

from ..deps import AppContext, get_ctx
from ..htd import protocol
from ..state.models import BoolBody, SourceBody, SystemState, VolumeBody

router = APIRouter(prefix="/api", tags=["zones"])


def _validate_zone(zone: str) -> None:
    if zone not in protocol.ZONES:
        raise HTTPException(404, f"Unknown zone: {zone}")


@router.get("/state", response_model=SystemState)
async def get_state(ctx: AppContext = Depends(get_ctx)) -> SystemState:
    return ctx.store.snapshot


@router.get("/config")
async def get_config(ctx: AppContext = Depends(get_ctx)) -> dict:
    """Zone + input names so clients never hardcode them."""
    return {
        "zones": ctx.settings.zone_names,
        "inputs": ctx.settings.input_names,
        "music_input_id": ctx.settings.music_input_id,
    }


@router.put("/zones/{zone}/power")
async def set_power(zone: str, body: BoolBody, ctx: AppContext = Depends(get_ctx)) -> dict:
    _validate_zone(zone)
    await ctx.controller.command("poweron" if body.on else "poweroff", zone)
    await _refresh(ctx)
    return {"status": "ok"}


@router.put("/zones/{zone}/source")
async def set_source(zone: str, body: SourceBody, ctx: AppContext = Depends(get_ctx)) -> dict:
    _validate_zone(zone)
    if body.source not in protocol.INPUT_IDS:
        raise HTTPException(400, f"Invalid source: {body.source}")
    await ctx.controller.command("input", zone, protocol.CommandData(input=body.source))
    await _refresh(ctx)
    return {"status": "ok"}


@router.put("/zones/{zone}/volume")
async def set_volume(zone: str, body: VolumeBody, ctx: AppContext = Depends(get_ctx)) -> dict:
    _validate_zone(zone)
    level = str(body.volume)
    if level not in protocol.VOLUME_NOS:
        raise HTTPException(400, "Volume must be 1..60")
    await ctx.controller.command("volume", zone, protocol.CommandData(volume=level))
    await _refresh(ctx)
    return {"status": "ok"}


@router.put("/zones/{zone}/mute")
async def set_mute(zone: str, body: BoolBody, ctx: AppContext = Depends(get_ctx)) -> dict:
    _validate_zone(zone)
    await ctx.controller.command("muteon" if body.on else "muteoff", zone)
    await _refresh(ctx)
    return {"status": "ok"}


async def _refresh(ctx: AppContext) -> None:
    """Query the amp after a command and push updated state."""
    try:
        zones = await ctx.controller.query_all()
        await ctx.store.update_zones(zones)
    except Exception:  # noqa: BLE001
        pass


@router.websocket("/ws")
async def ws_state(websocket: WebSocket) -> None:
    ctx: AppContext = websocket.app.state.ctx
    await ctx.ws.connect(websocket)
    # Send the current snapshot immediately on connect.
    await websocket.send_json({"type": "state", "data": ctx.store.snapshot.model_dump(mode="json")})
    try:
        while True:
            await websocket.receive_text()  # keepalive / ignore client msgs
    except WebSocketDisconnect:
        await ctx.ws.disconnect(websocket)
