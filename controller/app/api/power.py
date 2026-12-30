"""Amp mains-power endpoints (debounced TP-Link Kasa control)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..deps import AppContext, get_ctx
from ..state.models import BoolBody, PowerState

router = APIRouter(prefix="/api/power", tags=["power"])


@router.get("", response_model=PowerState)
async def power_status(ctx: AppContext = Depends(get_ctx)) -> PowerState:
    state = await ctx.guard.status()
    await ctx.store.set_power(state)
    return state


@router.put("")
async def set_power(body: BoolBody, ctx: AppContext = Depends(get_ctx)) -> PowerState:
    from ..power.guard import PowerDebounceError

    try:
        state = await ctx.guard.set(body.on)
    except PowerDebounceError as exc:
        # 429 + Retry-After semantics so clients can show a countdown.
        raise HTTPException(
            status_code=429,
            detail={"error": "power_locked", "retry_after": exc.retry_after},
            headers={"Retry-After": str(exc.retry_after)},
        )
    except RuntimeError as exc:
        raise HTTPException(503, str(exc))
    await ctx.store.set_power(state)
    return state
