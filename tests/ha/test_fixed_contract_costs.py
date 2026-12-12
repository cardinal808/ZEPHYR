"""OPDRACHT-vast-contract-zonder-prijssensor: a fixed contract without a price sensor has costs,
no plan (with the reason), and the quarters from before get their costs."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import MagicMock

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .conftest import FakeSets
from .test_costs import _run
from .test_shadow import P1, _install_with_p1

FIXED = {
    "tariff_supplier": "fixed",
    "tariff_fixed_supply": 0.1538,
    "tariff_fixed_supply_offpeak": 0.1659,
    "tariff_fixed_feed_in": 0.15,
    "tariff_fixed_feed_in_cost": 0.1125,
}


def _plan_error(hass: HomeAssistant) -> str:
    """The error code of ``zephyr/plan`` (called directly: the frozen clock and an auth token disagree)."""
    from custom_components.zephyr.ws_now import ws_plan

    connection = MagicMock()
    ws_plan(hass, connection, {"id": 1})
    connection.send_result.assert_not_called()
    return str(connection.send_error.call_args.args[1])


async def _setup(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, **options: object):  # type: ignore[no-untyped-def]
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(datetime(2026, 12, 10, 11, 59, 50, tzinfo=dt_util.get_default_time_zone()))
    entry = await _install_with_p1(hass, fake_sets)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(result["flow_id"], {"p1_entity": P1, **options})
    await hass.async_block_till_done()
    return entry


async def test_fixed_contract_without_price_sensor_has_costs(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    entry = await _setup(hass, fake_sets, freezer, **FIXED)
    await _run(hass, freezer, 15 * 60 + 20, watts=1000.0)
    costs = entry.runtime_data.costs
    record = costs.current[-1]
    assert record["market"] is None and record["price_source"] == "fixed"
    rates = entry.runtime_data.tariffs.tariffs_for(dt_util.now().date())
    start = datetime.fromisoformat(record["start"])
    assert record["buy"] == pytest.approx(rates.buy(0.0, start), abs=1e-4) and record["cost"] is not None
    day = costs.days[dt_util.as_local(start).date().isoformat()]
    assert day.get("no_price", 0) == 0 and day["priced"] >= 1
    # F2-A: no planner; the panel hears why.
    assert entry.runtime_data.planner is None
    assert _plan_error(hass) == "fixed_contract"


async def test_quarters_from_before_the_fixed_contract_get_costs(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    entry = await _setup(hass, fake_sets, freezer, tariff_supplier="own")
    await _run(hass, freezer, 30 * 60 + 20, watts=800.0)
    costs = entry.runtime_data.costs
    without = [r for r in costs.current if r.get("cost") is None]
    assert without  # no price sensor, no fixed contract: no costs
    assert _plan_error(hass) == "no_price_source"
    entry.runtime_data.tariffs.apply_options({**entry.options, **FIXED})
    assert await costs.async_fill_fixed() == len(without)
    assert all(r["cost"] is not None and r["price_source"] == "fixed" for r in costs.current)
    assert all(d.get("no_price", 0) == 0 for d in costs.days.values())
    assert await costs.async_fill_fixed() == 0  # once per contract
