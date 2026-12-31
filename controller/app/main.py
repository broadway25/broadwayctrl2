"""FastAPI application entrypoint.

Wires the long-lived singletons (serial controller, state store, power guard,
music manager, WebSocket manager) in the lifespan, runs a background status-poll
loop, and mounts the REST + WebSocket routers.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import music, power, scenes, system, voice, zones
from .config import settings
from .deps import AppContext
from .htd import protocol
from .htd.controller import HTDController
from .kasa.client import KasaClient
from .music.manager import MusicManager
from .power.guard import PowerGuard
from .state.store import StateStore
from .api.ws import WSManager

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
)
log = logging.getLogger("lync6")


async def _poll_loop(ctx: AppContext) -> None:
    """Periodically query the amp so unsolicited state is kept fresh."""
    while True:
        try:
            await asyncio.sleep(ctx.settings.poll_interval)
            zones_ = await ctx.controller.query_all()
            await ctx.store.update_zones(zones_)
            if ctx.guard._kasa.configured:  # cheap power refresh
                await ctx.store.set_power(await ctx.guard.status())
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            log.warning("poll loop error: %s", exc)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    controller = HTDController(settings)
    store = StateStore(settings.db_path, settings.zone_names)
    kasa = KasaClient(settings.kasa_host)
    guard = PowerGuard(settings, kasa)
    music_mgr = MusicManager(settings)
    ws = WSManager()

    store.set_broadcaster(ws.broadcast)

    # Graceful shutdown: quiet the amp before mains is cut, so the speakers
    # don't "thump"/pop when the power-supply rails collapse (the Lync 6 has no
    # output muting relay). Mute all zones, give the output stage a moment to
    # settle, then drop the zones to standby; PowerGuard then waits
    # ``power_graceful_delay_seconds`` before the Kasa relay cuts mains.
    async def _graceful_off() -> None:
        # Capture live zone states FIRST (before mute/off feedback clobbers
        # them) so power-on can replay them -- unless the caller already
        # snapshotted the levels it wants restored (e.g. voice "turn off",
        # which snapshots real levels before zeroing).
        if guard.skip_graceful_snapshot:
            guard.skip_graceful_snapshot = False
        else:
            await store.save_restore_snapshot()
        await controller.command("muteon", "all")
        await asyncio.sleep(0.4)
        await controller.command("poweroff", "all")

    guard.set_graceful_hook(_graceful_off)

    # Power-on restore: wait for the amp firmware to boot, then replay the zone
    # states captured at the last power-off (mute first so re-applying source/
    # volume doesn't thump, then unmute the zones that were live).
    async def _restore_on() -> None:
        saved = await store.load_restore_snapshot()
        if not saved:
            return
        await asyncio.sleep(settings.power_restore_delay_seconds)
        c = controller
        await c.command("muteon", "all")
        for zs in saved:
            if not zs.power:
                continue
            await c.command("poweron", zs.zone_id)
            if zs.source is not None:
                await c.command("input", zs.zone_id, protocol.CommandData(input=zs.source))
            if zs.volume is not None:
                await c.command(
                    "volume", zs.zone_id, protocol.CommandData(volume=str(zs.volume))
                )
        # Unmute only the zones that were live and not muted at shutdown.
        for zs in saved:
            if zs.power and not zs.mute:
                await c.command("muteoff", zs.zone_id)
        with contextlib.suppress(Exception):
            await store.update_zones(await c.query_all())

    guard.set_restore_hook(_restore_on)

    ctx = AppContext(
        settings=settings,
        controller=controller,
        store=store,
        guard=guard,
        music=music_mgr,
        ws=ws,
    )
    app.state.ctx = ctx

    await store.open()
    await controller.start()
    # Initial state read.
    with contextlib.suppress(Exception):
        await store.update_zones(await controller.query_all())
    poll = asyncio.create_task(_poll_loop(ctx))
    log.info("lync6 controller ready on %s:%d", settings.host, settings.port)
    try:
        yield
    finally:
        poll.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await poll
        await controller.stop()
        await store.close()


app = FastAPI(title="HTD Lync 6 Controller", version="1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(zones.router)
app.include_router(scenes.router)
app.include_router(music.router)
app.include_router(power.router)
app.include_router(system.router)
app.include_router(voice.router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}
