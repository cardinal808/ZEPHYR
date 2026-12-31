"""#886: a fixed contract to compare with on Besparing and the bill."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from unittest.mock import patch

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
    # A supply rate from before the choice existed: own amounts.
    assert view["compare"] == {"on": True, "complete": True, "source": "own", "month": None, "provisional": None}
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
    source = fields["compare_fixed_source"]
    assert source["show_if"]["key"] == "tariff_supplier"
    assert "fixed" not in source["show_if"]["values"] and "own" in source["show_if"]["values"]
    assert source["options"] == ["cbs", "own", "off"] and source["default"] == "cbs"
    for key in ("compare_fixed_supply", "compare_fixed_month"):
        assert fields[key]["show_if"] == {"key": "compare_fixed_source", "values": ["own"]}
    assert view["compare_cbs"] is None  # the shipped table has no CBS months yet


CBS = {
    "nl_cbs": {
        "source": "https://opendata.cbs.nl/statline/#/CBS/nl/dataset/85592NED",
        "months": {
            "2026-10": {"supply": 0.12, "fixed_year": 72.0, "provisional": False},
            "2026-11": {"supply": 0.13, "fixed_year": 84.0, "provisional": True},
        },
    }
}


async def test_the_cbs_average_by_default_and_again_when_a_month_comes_in(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: WebSocketGenerator
) -> None:
    """OPDRACHT-vergelijk-vast-contract-cbs-standaard: without a choice the CBS month's supply rate
    (excl. energy tax and VAT in the table), no off-peak, no feed-in; the own fixed costs. A month
    without figures uses the last one, provisional. A new table works the quarters out again."""
    client = await hass_ws_client(hass)
    entry = await _setup(hass, fake_sets, freezer)  # 25-11-2026
    tariffs = entry.runtime_data.tariffs
    tariffs.table.data["reference"] = CBS
    tariffs._cache.clear()
    await _run(hass, freezer, 10)
    await _run(hass, freezer, 900)
    costs = entry.runtime_data.costs
    await costs.async_fill_compare()  # the new quarters have it already from the recorder
    assert any(r.get("cost_compare") is not None for r in costs.current)
    rates = tariffs.tariffs_for(dt_util.now().date())
    assert rates.compare is not None
    assert rates.compare.supply == pytest.approx(0.13, abs=1e-6)  # November, excl. VAT
    assert rates.compare.supply_offpeak is None and rates.compare.feed_in == 0.0 and rates.compare.feed_in_cost == 0.0
    assert rates.compare_fixed_month is None and rates.compare_tariffs().fixed_month == 30.0  # the own fixed costs
    assert tariffs.compare_cbs(dt_util.now().date().replace(month=12)) == {
        "month": "2026-11",
        "supply": 0.13,
        "fixed_month": 7.0,
        "provisional": True,
    }
    await client.send_json_auto_id({"type": "zephyr/savings"})
    view = (await client.receive_json())["result"]
    assert view["compare"] == {"on": True, "complete": True, "source": "cbs", "month": "2026-11", "provisional": True}
    assert view["periods"]["today"]["cost_compare"] is not None

    # November final with another rate: a new table, the quarters again.
    record = next(r for r in costs.current if r.get("cost_compare") is not None)
    before = record["cost_compare"]
    months = CBS["nl_cbs"]["months"]
    tariffs.table.data["reference"] = {"nl_cbs": {"months": {**months, "2026-11": {"supply": 0.20, "fixed_year": 84.0}}}}
    tariffs._cache.clear()
    for listener in tariffs.table_listeners:
        listener()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert costs.price_check["compare"] == tariffs.compare_mark
    assert record["import_no_battery_kwh"] > 0 and record["cost_compare"] > before

    # Off: no comparison.
    tariffs.apply_options({**entry.options, "compare_fixed_source": "off"})
    assert tariffs.compare_mark is None and tariffs.tariffs_for(dt_util.now().date()).compare is None


async def test_the_comparison_is_worked_out_off_the_event_loop(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    """Review: the quarters of a month are worked out in the executor."""
    import threading

    import custom_components.zephyr.cost_prices as prices

    threads: list[str] = []
    real = prices._compare_records

    def spy(*args: Any) -> Any:
        threads.append(threading.current_thread().name)
        return real(*args)

    entry = await _setup(hass, fake_sets, freezer)
    await _run(hass, freezer, 10)
    await _run(hass, freezer, 900)
    costs = entry.runtime_data.costs
    entry.runtime_data.tariffs.apply_options({**entry.options, **COMPARE})
    with patch.object(prices, "_compare_records", spy):
        assert await costs.async_fill_compare() > 0
    assert threads and threading.main_thread().name not in threads


async def test_reevaluating_runs_off_the_event_loop_and_keeps_quarters_added_meanwhile(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    """Review: ``reevaluate`` runs in the executor on a copy; a quarter the recorder adds to the
    current month meanwhile stays."""
    import threading

    import custom_components.zephyr.cost_offloop as offloop

    entry = await _setup(hass, fake_sets, freezer)
    await _run(hass, freezer, 10)
    await _run(hass, freezer, 900)
    costs = entry.runtime_data.costs
    records = costs.current
    first = next(r for r in records if "pools" in r)
    threads: list[str] = []
    real = offloop.reevaluate

    def spy(work: list, *args: Any) -> Any:
        threads.append(threading.current_thread().name)
        if len(threads) == 1:
            # The recorder adds one meanwhile (with the pools from before the correction).
            records.append({**records[-1], "start": "2099-01-01T00:00:00+00:00", "pools": {"solar_kwh": 9.0}})
        return real(work, *args)

    with patch.object(offloop, "reevaluate", spy):
        result = await offloop.async_reevaluate(
            hass,
            records,
            {first["start"]: {"market": 0.5}},
            costs.tariffs.tariffs_for,
            lambda _d: 31,
            dt_util.get_default_time_zone(),
            "now",
        )
    # The month in the executor; only the quarter added meanwhile on the loop.
    assert result is not None and threads[0] != threading.main_thread().name and len(threads) == 2
    assert next(r for r in records if r["start"] == first["start"])["market"] == 0.5
    assert records[-1]["start"] == "2099-01-01T00:00:00+00:00"
    # Worked out again from the corrected pools, which are also the result's.
    assert records[-1]["pools"] != {"solar_kwh": 9.0}
    assert result[1][-1][1]["start"] == "2099-01-01T00:00:00+00:00"


async def test_gap_corrections_run_off_the_event_loop_one_at_a_time(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    """Review: the correction of the last 48 hours (a gap, a refined quarter, a replaced price)
    runs in the executor too, and two re-evaluations never work on the month at the same time."""
    import asyncio
    import threading

    import custom_components.zephyr.cost_offloop as offloop

    entry = await _setup(hass, fake_sets, freezer)
    await _run(hass, freezer, 10)
    await _run(hass, freezer, 900)
    costs = entry.runtime_data.costs
    first = next(r for r in costs.current if "pools" in r)
    threads: list[str] = []
    running = 0
    overlap = False
    real = offloop.reevaluate

    def spy(*args: Any) -> Any:
        nonlocal running, overlap
        running += 1
        overlap = overlap or running > 1
        threads.append(threading.current_thread().name)
        try:
            import time

            time.sleep(0.05)
            return real(*args)
        finally:
            running -= 1

    with patch.object(offloop, "reevaluate", spy):
        done = await asyncio.gather(
            costs._apply_corrections({first["start"]: {"market": 0.5}}),
            costs._apply_corrections({first["start"]: {"market": 0.6}}),
        )
    assert done == [True, True]
    assert threads and all(t != threading.main_thread().name for t in threads)
    assert not overlap
    assert next(r for r in costs.current if r["start"] == first["start"])["market"] == 0.6


async def test_the_cost_csv_is_made_off_the_event_loop(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    """Review: a CSV over months is thousands of rows: made in the executor."""
    import threading

    import custom_components.zephyr.core.costs as core_costs

    client = await hass_ws_client(hass)
    await _setup(hass, fake_sets, freezer)
    await _run(hass, freezer, 10)
    await _run(hass, freezer, 900)
    threads: list[str] = []
    real = core_costs.to_csv

    def spy(records: Any) -> str:
        threads.append(threading.current_thread().name)
        return real(records)

    with patch.object(core_costs, "to_csv", spy):
        await client.send_json_auto_id({"type": "zephyr/costs/csv"})
        msg = await client.receive_json()
    assert msg["success"] and msg["result"]["csv"].startswith("start")
    assert threads and threads[0] != threading.main_thread().name
