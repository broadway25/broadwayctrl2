"""PowerGuard debounce behaviour (requirement #5): the amp must never be
power-cycled rapidly. Uses a fake Kasa client with controllable on-time.
"""

import pytest

from app.config import Settings
from app.power.guard import PowerDebounceError, PowerGuard


class FakeKasa:
    def __init__(self):
        self.on = False
        self.on_time = 0  # seconds the current state has held
        self.configured = True
        self.calls = []

    async def status(self):
        return {"available": True, "on": self.on, "on_time_seconds": self.on_time}

    async def set(self, on: bool) -> bool:
        self.on = on
        self.on_time = 0  # just changed
        self.calls.append(on)
        return True


def _settings(**kw):
    return Settings(
        serial_mock=True,
        power_min_on_seconds=60,
        power_min_off_seconds=60,
        kasa_host="1.2.3.4",
        **kw,
    )


async def test_turn_on_from_off_allowed_when_held_long_enough():
    kasa = FakeKasa()
    kasa.on = False
    kasa.on_time = 120  # off for 2 min -> past the min-off window
    guard = PowerGuard(_settings(), kasa)
    state = await guard.set(True)
    assert kasa.calls == [True]
    assert state.on is True


async def test_rapid_toggle_blocked_within_window():
    kasa = FakeKasa()
    kasa.on = True
    kasa.on_time = 5  # only on for 5s; min-on is 60s
    guard = PowerGuard(_settings(), kasa)
    with pytest.raises(PowerDebounceError) as exc:
        await guard.set(False)
    assert exc.value.retry_after > 0
    assert kasa.calls == []  # switch was NOT toggled


async def test_noop_when_already_in_requested_state():
    kasa = FakeKasa()
    kasa.on = True
    kasa.on_time = 2  # within window, but request matches current state
    guard = PowerGuard(_settings(), kasa)
    state = await guard.set(True)  # already on -> silent no-op, no lockout error
    assert kasa.calls == []
    assert state.on is True


async def test_force_overrides_lockout():
    kasa = FakeKasa()
    kasa.on = True
    kasa.on_time = 1
    guard = PowerGuard(_settings(power_graceful_shutdown=False), kasa)
    state = await guard.set(False, force=True)
    assert kasa.calls == [False]
    assert state.on is False


async def test_graceful_hook_runs_before_poweroff():
    kasa = FakeKasa()
    kasa.on = True
    kasa.on_time = 120  # past window so the change is allowed
    guard = PowerGuard(_settings(power_graceful_shutdown=True), kasa)
    ran = {"v": False}

    async def hook():
        ran["v"] = True

    guard.set_graceful_hook(hook)
    await guard.set(False)
    assert ran["v"] is True
    assert kasa.calls == [False]


async def test_restore_hook_runs_after_poweron():
    kasa = FakeKasa()
    kasa.on = False
    kasa.on_time = 120  # off long enough that turning on is allowed
    guard = PowerGuard(_settings(power_restore_on_boot=True), kasa)
    order = []

    async def graceful():
        order.append("graceful")

    async def restore():
        order.append("restore")

    guard.set_graceful_hook(graceful)
    guard.set_restore_hook(restore)
    await guard.set(True)  # power ON
    assert kasa.calls == [True]
    assert order == ["restore"]  # restore ran, graceful did NOT (that's for off)


async def test_restore_hook_not_run_on_poweroff():
    kasa = FakeKasa()
    kasa.on = True
    kasa.on_time = 120
    guard = PowerGuard(_settings(power_graceful_shutdown=False), kasa)
    ran = {"restore": False}

    async def restore():
        ran["restore"] = True

    guard.set_restore_hook(restore)
    await guard.set(False)  # power OFF -> restore must NOT fire
    assert ran["restore"] is False


async def test_restore_hook_skipped_when_disabled():
    kasa = FakeKasa()
    kasa.on = False
    kasa.on_time = 120
    guard = PowerGuard(_settings(power_restore_on_boot=False), kasa)
    ran = {"restore": False}

    async def restore():
        ran["restore"] = True

    guard.set_restore_hook(restore)
    await guard.set(True)
    assert ran["restore"] is False
