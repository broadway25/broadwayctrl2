"""Application context: the long-lived singletons, wired in main.py's lifespan
and reached from routers via ``request.app.state.ctx``.
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request

from .config import Settings
from .htd.controller import HTDController
from .music.manager import MusicManager
from .power.guard import PowerGuard
from .state.store import StateStore
from .api.ws import WSManager


@dataclass
class AppContext:
    settings: Settings
    controller: HTDController
    store: StateStore
    guard: PowerGuard
    music: MusicManager
    ws: WSManager


def get_ctx(request: Request) -> AppContext:
    return request.app.state.ctx
