"""SPEC-planner 2.10: the change to 2027 (no net metering) at the turn of the year, end to end.

On 31-12 the planner already prices the quarters of 1-1 without net metering, the cost log
switches at local midnight (23:00 UTC), and the plan made after midnight has no net metering left.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from .conftest import FakeSets
from .test_planner import DAY, PRICE
from .test_shadow import P1, _install_with_p1


def _raw(start: datetime, prices: list[float]) -> list[dict[str, Any]]:
    return [{"start": start + timedelta(hours=h), "end": start + timedelta(hours=h + 1), "value": v} for h, v in enumerate(prices)]


def _set_prices(hass: HomeAssistant, today: datetime) -> None:
    hass.states.async_set(
        PRICE, "0.1", {"raw_today": _raw(today, DAY), "raw_tomorrow": _raw(today + timedelta(days=1), DAY), "unit": "kWh"}
    )


async def _tick(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: int, step: int = 5) -> None:
    for _ in range(seconds // step):
        freezer.tick(timedelta(seconds=step))
        hass.states.async_set(P1, "300", {"device_class": "power", "unit_of_measurement": "W"}, force_update=True)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()


def _by_day(slots: list[Any]) -> dict[str, list[Any]]:
    out: dict[str, list[Any]] = {}
    for slot in slots:
        out.setdefault(dt_util.as_local(slot.start).date().isoformat(), []).append(slot)
    return out


async def test_the_turn_of_the_year_ends_net_metering(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    tz = dt_util.get_default_time_zone()
    new_year = datetime(2027, 1, 1, tzinfo=tz)
    freezer.move_to(datetime(2026, 12, 31, 23, 30, tzinfo=tz))
    _set_prices(hass, datetime(2026, 12, 31, tzinfo=tz))
    entry = await _install_with_p1(hass, fake_sets)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(result["flow_id"], {"p1_entity": P1, "price_entity": PRICE})
    await hass.async_block_till_done()
    await _tick(hass, freezer, 10)

    # On 31-12 the horizon runs into 1-1: export at the buy price until midnight, at the market after.
    planner = entry.runtime_data.planner
    assert planner.outcome is not None
    days = _by_day(planner.outcome.slots)
    assert {"2026-12-31", "2027-01-01"} <= set(days)
    assert all(s.sell == pytest.approx(s.buy) for s in days["2026-12-31"])
    assert all(s.sell < s.buy - 0.05 for s in days["2027-01-01"])

    # Midnight: Nord Pool moves its days on, the cost log and the plan follow.
    await _tick(hass, freezer, 29 * 60 + 50, step=30)
    _set_prices(hass, new_year)
    await _tick(hass, freezer, 20 * 60, step=30)
    costs = entry.runtime_data.costs
    assert costs.current_month == "2027-01"
    december = (await costs._month_store("2026-12").async_load() or {}).get("quarters") or []
    by_start = {dt_util.as_local(datetime.fromisoformat(r["start"])): r for r in [*december, *costs.current]}
    last_2026 = by_start[datetime(2026, 12, 31, 23, 45, tzinfo=tz)]
    first_2027 = by_start[new_year]
    assert last_2026["sell"] == pytest.approx(last_2026["buy"])
    assert first_2027["sell"] < first_2027["buy"] - 0.05
    days = _by_day(planner.outcome.slots)
    assert min(days) == "2027-01-01"
    assert all(s.sell < s.buy - 0.05 for slots in days.values() for s in slots)


async def test_on_the_first_of_a_month_the_last_month_can_still_be_read(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory
) -> None:
    """1-1-2027: the forecast quality (and the 7-day guesses) read the real prices from the cost log
    of the current month only, so on the 1st it had a few quarters left. The month before is read
    too, also after a restart; a quarter to change is still only looked up in the current month."""
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    tz = dt_util.get_default_time_zone()
    freezer.move_to(datetime(2026, 12, 31, 23, 30, tzinfo=tz))
    _set_prices(hass, datetime(2026, 12, 31, tzinfo=tz))
    entry = await _install_with_p1(hass, fake_sets)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(result["flow_id"], {"p1_entity": P1, "price_entity": PRICE})
    await hass.async_block_till_done()
    await _tick(hass, freezer, 29 * 60 + 50, step=30)
    _set_prices(hass, datetime(2027, 1, 1, tzinfo=tz))
    await _tick(hass, freezer, 20 * 60, step=30)
    costs, planner = entry.runtime_data.costs, entry.runtime_data.planner
    assert costs.current_month == "2027-01"
    december = datetime(2026, 12, 31, 23, 15, tzinfo=tz)
    assert costs._record_at(december) is None  # changes only in the current month
    assert planner._actual_market(december) is not None
    # After a restart the month before comes from its store.
    costs.current_month, costs.previous = None, []
    await costs._load_month("2027-01")
    assert planner._actual_market(december) is not None
