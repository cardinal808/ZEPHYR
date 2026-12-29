"""#886: a fixed contract to compare with on Besparing and the bill."""

from __future__ import annotations

from datetime import datetime

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from .conftest import FakeSets
from .test_costs import _run, _setup

COMPARE = {"compare_fixed_supply": 0.30, "compare_fixed_feed_in": 0.05, "compare_fixed_month": 40.0}


async def test_the_stored_quarters_get_the_comparison_and_lose_it_again(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: WebSocketGenerator
) -> None:
    client = await hass_ws_client(hass)
    entry = await _setup(hass, fake_sets, freezer)
    await _run(hass, freezer, 10)
    await _run(hass, freezer, 900)
    costs = entry.runtime_data.costs
    priced = [r for r in costs.current if r.get("cost") is not None]
    assert priced and all("cost_compare" not in r for r in costs.current)
    await client.send_json_auto_id({"type": "zephyr/savings"})
    view = (await client.receive_json())["result"]
    assert view["compare"]["on"] is False and view["periods"]["today"]["cost_compare"] is None

    # Set as a live option: the stored quarters are priced at the fixed contract once.
    tariffs = entry.runtime_data.tariffs
    tariffs.apply_options({**entry.options, **COMPARE})
    assert await costs.async_fill_compare() == len(priced)
    assert await costs.async_fill_compare() == 0  # once per comparison
    rates = tariffs.tariffs_for(dt_util.now().date())
    other = rates.compare_tariffs()
    assert other is not None and other.fixed_month == 40.0
    record = priced[-1]
    start = datetime.fromisoformat(record["start"])
    assert record["cost_compare"] == pytest.approx(
        record["import_no_battery_kwh"] * other.buy(0.0, start) - record["export_no_battery_kwh"] * other.sell(0.0, start)[0], abs=1e-4
    )
    day = costs.days[dt_util.as_local(start).date().isoformat()]
    assert day["compare_priced"] == day["priced"]

    await client.send_json_auto_id({"type": "zephyr/savings"})
    view = (await client.receive_json())["result"]
    today = view["periods"]["today"]
    assert view["compare"] == {"on": True, "complete": True}
    assert today["cost_compare"] == pytest.approx(sum(r["cost_compare"] for r in priced), abs=0.01)
    assert today["compare_quarters_missing"] == 0 and today["compare_difference"] is not None
    assert view["days"][-1]["compare_difference"] == today["compare_difference"]
    assert view["bill"]["fixed_month_compare"] == 40.0

    # With a fixed contract of its own there is nothing to compare; cleared, the fields go.
    tariffs.apply_options({**entry.options, **COMPARE, "tariff_supplier": "fixed", "tariff_fixed_supply": 0.25})
    assert tariffs.tariffs_for(dt_util.now().date()).compare is None
    tariffs.apply_options(dict(entry.options))
    assert await costs.async_fill_compare() == len(priced)
    assert all("cost_compare" not in r for r in costs.current)
    assert "compare_priced" not in costs.days[dt_util.as_local(start).date().isoformat()]


async def test_the_settings_show_the_comparison_except_with_a_fixed_contract(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: WebSocketGenerator
) -> None:
    client = await hass_ws_client(hass)
    await _setup(hass, fake_sets, freezer)
    await client.send_json_auto_id({"type": "zephyr/settings/get"})
    view = (await client.receive_json())["result"]
    fields = {f["key"]: f for g in view["groups"] for f in g["fields"]}
    supply = fields["compare_fixed_supply"]
    assert (
        supply["show_if"]["key"] == "tariff_supplier"
        and "fixed" not in supply["show_if"]["values"]
        and "own" in supply["show_if"]["values"]
    )
    assert fields["compare_fixed_month"]["show_if"] == supply["show_if"]
