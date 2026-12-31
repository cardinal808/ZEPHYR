"""SetWriter: a waiting setting is not replaced by a power command (audit #1)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

from homeassistant.core import HomeAssistant

from custom_components.zephyr.writer import SetWriter

LIMITS = {"minSoc": 100, "socSet": 1000, "smartMode": 0}
POWER_1 = {"inputLimit": 0, "outputLimit": 300, "smartMode": 1}
POWER_2 = {"inputLimit": 0, "outputLimit": 0, "smartMode": 1}


class _Client:
    def __init__(self) -> None:
        self.writes: list[dict[str, int]] = []
        self.gate = asyncio.Event()
        self.gate.set()

    async def write(self, serial: str, props: dict[str, int]) -> None:
        await self.gate.wait()
        self.writes.append(dict(props))


def _writer(hass: HomeAssistant) -> tuple[SetWriter, _Client, list[list[str]]]:
    client = _Client()
    coordinator: Any = SimpleNamespace(client=client, serial="x", number=1, data=None)
    writer = SetWriter(hass, coordinator)
    superseded: list[list[str]] = []
    writer.on_superseded = superseded.append
    return writer, client, superseded


async def test_soc_limits_and_power_in_one_step_are_both_written(hass: HomeAssistant) -> None:
    writer, client, superseded = _writer(hass)
    writer.send(LIMITS, ["startup"])
    writer.send(POWER_1, ["power"])
    await hass.async_block_till_done()
    assert client.writes == [LIMITS, POWER_1]
    assert superseded == []


async def test_a_newer_power_command_still_replaces_a_waiting_one(hass: HomeAssistant) -> None:
    writer, client, superseded = _writer(hass)
    client.gate.clear()
    writer.send(POWER_1, ["power"])  # in flight
    await asyncio.sleep(0)
    writer.send(LIMITS, ["soc_limits"])
    writer.send(POWER_1, ["power"])
    writer.send(POWER_2, ["power"])  # replaces the waiting power command, keeps the limits
    assert writer.pending == [LIMITS, POWER_2]
    client.gate.set()
    await hass.async_block_till_done()
    assert client.writes == [POWER_1, LIMITS, POWER_2]
    assert superseded == [["power"]]


async def test_send_now_drops_everything_waiting(hass: HomeAssistant) -> None:
    writer, client, _ = _writer(hass)
    client.gate.clear()
    writer.send(POWER_1, ["power"])
    await asyncio.sleep(0)
    writer.send(LIMITS, ["soc_limits"])
    client.gate.set()
    assert await writer.send_now(POWER_2)
    assert client.writes == [POWER_1, POWER_2]


async def test_write_counts_older_than_a_day_go_without_the_diagnostics(hass: HomeAssistant) -> None:
    """Audit: the 24 h counts were only trimmed when the diagnostics were read: a slow leak."""
    writer, _client, _ = _writer(hass)
    for at in (0.0, 1.0, 2.0):
        writer.stats.add(writer.stats.ok, at)
    writer.stats.add(writer.stats.ok, 2.0 + 24 * 3600)
    assert list(writer.stats.ok) == [2.0, 2.0 + 24 * 3600]
