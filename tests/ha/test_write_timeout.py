"""Issue #585: a limit command without an answer is ZEPHYR's own (uncertain), sent once more, and
a set that carried it out is no second controller."""

from __future__ import annotations

import time
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.zephyr.const import DOMAIN
from custom_components.zephyr.core.client import ZendureTimeout
from custom_components.zephyr.writer import SetWriter

from .conftest import FakeSets
from .test_restart_not_second_controller import _report, _running

OLD = {"smartMode": 1, "inputLimit": 0, "outputLimit": 460}
NEW = {"smartMode": 1, "inputLimit": 0, "outputLimit": 430}


def _writer(hass: HomeAssistant, answers: list[Exception | None]) -> tuple[SetWriter, list[dict[str, int]]]:
    written: list[dict[str, int]] = []

    async def write(serial: str, props: dict[str, int]) -> None:
        written.append(dict(props))
        answer = answers.pop(0) if answers else None
        if answer is not None:
            raise answer

    coordinator = SimpleNamespace(data=None, client=SimpleNamespace(write=write), serial="x", number=1)
    return SetWriter(hass, coordinator), written  # type: ignore[arg-type]


async def _later(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float) -> None:
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_an_unanswered_limit_command_is_uncertain_and_sent_again(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    writer, written = _writer(hass, [None, ZendureTimeout("no answer within the time limit")])
    writer.send(OLD)
    await hass.async_block_till_done()
    writer.send(NEW)
    await hass.async_block_till_done()
    assert writer.last_limits == OLD  # not confirmed
    assert [(a, b) for _, a, b in writer.uncertain] == [(0, 430)]
    assert [(a, b) for _, a, b in writer.own_limits()] == [(0, 460), (0, 430)]
    assert writer.stats.snapshot(time.monotonic())["timeouts_24h"] == 1
    await _later(hass, freezer, 3)
    assert written == [OLD, NEW, NEW]  # once more
    assert writer.last_limits == NEW  # unambiguous again


async def test_a_newer_command_replaces_the_retry(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    writer, written = _writer(hass, [ZendureTimeout("no answer within the time limit")])
    writer.send(NEW)
    await hass.async_block_till_done()
    writer.send(OLD)
    await hass.async_block_till_done()
    await _later(hass, freezer, 3)
    assert written == [NEW, OLD]


async def test_an_unanswered_retry_is_not_repeated_and_a_refusal_is_not_uncertain(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    writer, written = _writer(hass, [ZendureTimeout("t"), ZendureTimeout("t"), ValueError("refused")])
    writer.send(NEW)
    await hass.async_block_till_done()
    await _later(hass, freezer, 3)
    await _later(hass, freezer, 3)
    assert written == [NEW, NEW] and len(writer.uncertain) == 2
    writer.send(OLD)
    await hass.async_block_till_done()
    await _later(hass, freezer, 3)
    assert written == [NEW, NEW, OLD] and len(writer.uncertain) == 2  # a refusal: not done, no retry


def _control(hass: HomeAssistant) -> tuple[Any, Any]:
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    control = entry.runtime_data.control
    key = next(iter(entry.runtime_data.coordinators))
    return control, control.writers[key]


async def test_a_set_that_carried_out_an_unanswered_command_is_no_second_controller(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    answer = await _running(hass, fake_sets, freezer)
    control, writer = _control(hass)
    writer.uncertain.append((time.monotonic(), 0, 1234))  # sent, no answer; the set applied it
    for n in range(2):
        await _report(hass, freezer, answer, 1797000000 + n, n + 1, inputLimit=0, outputLimit=1234)
    assert not [e for e in control.log if e.get("event") == "foreign_report"]
    assert [e for e in control.log if e.get("event") == "uncertain_applied"]
    assert writer.stats.snapshot(time.monotonic())["uncertain_matches_24h"] >= 1
    assert hass.states.get("switch.zephyr_control").state == "on"


async def test_another_value_after_an_unanswered_command_still_counts(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    answer = await _running(hass, fake_sets, freezer)
    control, writer = _control(hass)
    writer.uncertain.append((time.monotonic(), 0, 1234))
    for n in range(4):  # 10 s apart: the first falls in the hold, the next count
        await _report(hass, freezer, answer, 1797100000 + n, n + 1, inputLimit=0, outputLimit=1777)
    await hass.async_block_till_done()
    seen = [e for e in control.log if e.get("event") == "foreign_report"]
    assert seen and seen[0]["uncertain"]
    assert hass.states.get("switch.zephyr_control").state == "off"


async def test_an_old_unanswered_command_no_longer_counts(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    answer = await _running(hass, fake_sets, freezer)
    control, writer = _control(hass)
    writer.uncertain.append((time.monotonic() - 31, 0, 1234))
    for n in range(3):
        await _report(hass, freezer, answer, 1797200000 + n, n + 1, inputLimit=0, outputLimit=1234)
    await hass.async_block_till_done()
    assert [e for e in control.log if e.get("event") == "foreign_report"]
    assert hass.states.get("switch.zephyr_control").state == "off"
