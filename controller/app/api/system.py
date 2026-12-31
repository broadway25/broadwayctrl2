"""System endpoints: report the running version and self-update.

``POST /api/system/update`` fast-forwards the repo and restarts the service by
launching ``deploy/self_update.sh`` DETACHED (its own session), so the update
survives this process being killed during the restart. It runs a fixed script
with no user-supplied input, and is gated by ``self_update_enabled`` plus the
sudoers rule in ``deploy/lync6-sudoers``.
"""

from __future__ import annotations

import asyncio
import os
import subprocess

from fastapi import APIRouter, Depends, HTTPException

from ..config import settings
from ..deps import AppContext, get_ctx

router = APIRouter(prefix="/api/system", tags=["system"])


def _git(args: list[str]) -> str:
    try:
        out = subprocess.run(
            ["git", *args],
            cwd=settings.self_update_dir,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return out.stdout.strip() if out.returncode == 0 else ""
    except Exception:  # noqa: BLE001
        return ""


@router.get("/version")
async def version() -> dict:
    """Current git revision of the deployed controller."""
    return {
        "branch": _git(["rev-parse", "--abbrev-ref", "HEAD"]) or settings.self_update_branch,
        "commit": _git(["rev-parse", "--short", "HEAD"]),
        "subject": _git(["log", "-1", "--pretty=%s"]),
        "update_enabled": settings.self_update_enabled,
    }


@router.post("/update")
async def update(ctx: AppContext = Depends(get_ctx)) -> dict:
    """Pull the latest code and restart the service.

    Returns immediately; the service restarts a few seconds later (the client
    should expect the connection to drop and then reconnect).
    """
    if not settings.self_update_enabled:
        raise HTTPException(403, "Self-update is disabled on this controller")

    script = os.path.join(settings.self_update_dir, "deploy", "self_update.sh")
    if not os.path.isfile(script):
        raise HTTPException(500, f"Updater script not found: {script}")

    try:
        subprocess.Popen(
            [
                "/usr/bin/env",
                "bash",
                script,
                settings.self_update_dir,
                settings.self_update_service,
                settings.self_update_branch,
            ],
            cwd=settings.self_update_dir,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            start_new_session=True,  # detach: survive our own restart/kill
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"Failed to launch updater: {exc}")

    # Give the caller a moment to receive this response before the service dies.
    await asyncio.sleep(0.2)
    return {
        "status": "updating",
        "message": "Pulling latest code and restarting; reconnect in a few seconds.",
        "log": "/tmp/lync6-self-update.log",
    }
