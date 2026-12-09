"""Audit #2/#15: writes outside the engine go through one guarded helper."""

from __future__ import annotations

import time

from homeassistant.core import HomeAssistant

from custom_components.zephyr.core.zensdk import power_command, standby_command

from .conftest import FakeSets
from .test_shadow import _install_with_p1


async def test_direct_standby_is_counted_once_written(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    entry = await _install_with_p1(hass, fake_sets)
    control = entry.runtime_data.control
    key = next(iter(control.writers))
    before = control.engine._sets[key].counters.flash_count(time.monotonic(), 3600) if key in control.engine._sets else 0
    fake_sets.writes.clear()
    assert await control._write_now(key, standby_command(), "standby", flash=True)
    assert len(fake_sets.writes) == 1
    assert control.engine._sets[key].counters.flash_count(time.monotonic(), 3600) == before + 1


async def test_past_the_flash_limit_standby_becomes_zero_in_ram(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    entry = await _install_with_p1(hass, fake_sets)
    control = entry.runtime_data.control
    key = next(iter(control.writers))
    for _ in range(control.engine.settings.flash_limit_hour):
        control.engine.counters_record(key, "standby", time.monotonic())
    fake_sets.writes.clear()
    assert await control._write_now(key, standby_command(), "standby", flash=True)
    assert [props for _, props in fake_sets.writes] == [power_command(0, include_ac_mode=False)]
    # Another flash write (off-grid) is refused, nothing is sent.
    fake_sets.writes.clear()
    assert not await control._write_now(key, {"gridOffMode": 1}, "offgrid", flash=True)
    assert fake_sets.writes == []


async def test_a_failed_write_is_not_counted(hass: HomeAssistant, fake_sets: FakeSets) -> None:
    entry = await _install_with_p1(hass, fake_sets)
    control = entry.runtime_data.control
    key = next(iter(control.writers))

    async def broken(*_: object) -> bool:
        raise RuntimeError("no answer")

    control.writers[key].send_now = broken  # type: ignore[method-assign]
    before = control.engine._sets[key].counters.flash_count(time.monotonic(), 3600) if key in control.engine._sets else 0
    assert not await control._write_now(key, standby_command(), "standby", flash=True)
    after = control.engine._sets[key].counters.flash_count(time.monotonic(), 3600) if key in control.engine._sets else 0
    assert after == before
