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

from .api import music, power, scenes, zones
from .config import settings
from .deps import AppContext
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
    # Graceful shutdown: power every zone off before mains is cut.
    guard.set_graceful_hook(lambda: controller.command("poweroff", "all"))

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


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}
