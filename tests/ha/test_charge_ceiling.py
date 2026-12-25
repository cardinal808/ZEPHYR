"""OPDRACHT-laadmaximum-per-set-leren: the learned charging maximum reaches the planner, the panel and the store."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.zephyr.control_const import CEILING_KEY
from custom_components.zephyr.core.charge_ceiling import ChargeCeiling
from custom_components.zephyr.diagnostics import async_get_config_entry_diagnostics

from .conftest import FakeSets
from .test_shadow import _install_with_p1


async def test_a_learned_maximum_lowers_the_planners_charge_power(
    hass: HomeAssistant, fake_sets: FakeSets, hass_ws_client: WebSocketGenerator
) -> None:
    client = await hass_ws_client(hass)
    entry = await _install_with_p1(hass, fake_sets)
    control = entry.runtime_data.control
    key = next(iter(entry.runtime_data.coordinators))
    before = control.power_limits_kw()[0]
    ceiling = ChargeCeiling()
    for day, w in (("2026-12-06", 540), ("2026-12-07", 567), ("2026-12-08", 548)):
        ceiling.note(day, w, "unknown", 14.0, 0.0)
    control.charge_ceilings[key] = ceiling
    assert control.power_limits_kw()[0] == pytest.approx(min(before, 0.548))
    deliver_before = control.power_limits_kw()[1]
    side = ceiling.deliver_side()
    for day, w in (("2026-12-06", 610), ("2026-12-07", 600), ("2026-12-08", 590)):
        side.note(day, w, "unknown", 20.0, 0.0)
    assert control.power_limits_kw()[1] == pytest.approx(min(deliver_before, 0.6))

    await client.send_json_auto_id({"type": "zephyr/sets"})
    listed = (await client.receive_json())["result"]["sets"][0]
    assert listed["charge_ceiling"]["learned_charge_max_w"] == 548
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["sets"][0]["charge_ceiling"]["learned_charge_max_w"] == 548

    saved: dict = {}

    async def save(data: dict) -> None:
        saved.update(data)

    control._writes_store.async_save = save  # type: ignore[method-assign]
    control._writes_restored = True
    await control._save_writes()
    assert saved[CEILING_KEY][key]["hits"][0] == ["2026-12-06", 540.0]


async def test_the_planners_total_keeps_to_the_sets_own_maximum(
    hass: HomeAssistant, fake_sets: FakeSets, hass_ws_client: WebSocketGenerator
) -> None:
    """The planner's total and *Together* in the panel: within each set's own maximum, 0 for a set not used."""
    from dataclasses import replace

    client = await hass_ws_client(hass)
    entry = await _install_with_p1(hass, fake_sets)
    control = entry.runtime_data.control
    coordinator = next(iter(entry.runtime_data.coordinators.values()))
    before = control.power_limits_kw()
    coordinator.own = replace(coordinator.own, max_charge=600, max_deliver=500)
    assert control.power_limits_kw() == pytest.approx((min(before[0], 0.6), min(before[1], 0.5)))
    await client.send_json_auto_id({"type": "zephyr/sets"})
    assert (await client.receive_json())["result"]["together"] == {"charge_w": 600, "deliver_w": 500}
    coordinator.own = replace(coordinator.own, use=False)
    assert control.power_limits_kw() == (0.0, 0.0)
