"""OPDRACHT-verbruik-per-apparaat-terugrekenen: calculating consumer use back per hour (made-up data)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.zephyr.consumer_costs import ConsumerCosts
from custom_components.zephyr.core.consumer_costs import REST

WASHER = ("wash", "Wasmachine", "washer", ["sensor.washer_kwh"])
HEAT = ("heat", "Warmtepomp", "heat_pump", ["sensor.heat_kwh"])


class _Costs:
    """The parts of the cost log the back-calculation reads."""

    def __init__(self, records: list[dict[str, Any]]) -> None:
        self.days = {"2026-12-01": {}}
        self.current_month = "2026-12"
        self.current = records


def _quarters(day: str, buy: float = 0.30, house: float | None = 0.5, discharge: float = 0.25) -> list[dict[str, Any]]:
    start = datetime.fromisoformat(f"{day}T00:00:00+01:00").astimezone(UTC)
    return [
        {"start": (start + timedelta(minutes=15 * i)).isoformat(), "buy": buy, "house_kwh": house, "discharge_kwh": discharge}
        for i in range(96)
    ]


def _changes(days: list[str], kwh_per_hour: float) -> dict[datetime, float]:
    out = {}
    for day in days:
        start = datetime.fromisoformat(f"{day}T00:00:00+01:00").astimezone(UTC)
        for h in range(24):
            out[start + timedelta(hours=h)] = kwh_per_hour
    return out


async def _run(hass: HomeAssistant, costs: ConsumerCosts, log: _Costs, consumers: list, changes: dict) -> None:
    with (
        patch.object(ConsumerCosts, "_consumers", lambda self, entry: consumers),
        patch.object(ConsumerCosts, "_hourly_changes", lambda self, entities, start, end: _async(changes)),
    ):
        await costs.async_backfill(None, log)  # type: ignore[arg-type]


async def _async(value: Any) -> Any:
    return value


async def test_missing_days_are_filled_counted_days_stay_and_it_runs_once(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(datetime(2026, 12, 14, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    days = ["2026-12-10", "2026-12-11", "2026-12-12"]
    log = _Costs([q for d in days for q in _quarters(d)])
    costs = ConsumerCosts(hass, "test")
    counted = [0.7, 0.21, 0.0, False, False]
    costs.days["2026-12-12"] = {"wash": list(counted), REST: [10.0, 3.0, 5.0, False, False]}  # counted per quarter
    await _run(hass, costs, log, [WASHER], {"sensor.washer_kwh": _changes(days, 0.1)})
    # Two missing days filled: 24 × 0.1 kWh at 0.30, half from the battery (0.25 of 0.5 per quarter).
    for day in days[:2]:
        kwh, cost, battery, partial, hourly = costs.days[day]["wash"]
        assert kwh == pytest.approx(2.4) and cost == pytest.approx(0.72) and battery == pytest.approx(1.2)
        assert hourly is True and partial is False
        assert costs.days[day][REST][0] == pytest.approx(24 * 2.0 - 2.4)  # house 2 kWh per hour
    assert costs.days["2026-12-12"]["wash"] == counted  # never overwritten
    assert costs.backfilled["wash"]["days"] == 2
    view = costs.view(dt_util.now().date())
    assert view is not None and view["periods"]["month"]["rows"][0]["hourly_days"] == 2

    # A second start: nothing again.
    before = {d: dict(v) for d, v in costs.days.items()}
    await _run(hass, costs, log, [WASHER], {"sensor.washer_kwh": _changes(days, 9.9)})
    assert costs.days == before


async def test_a_new_consumer_is_calculated_back_and_taken_out_of_the_rest(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(datetime(2026, 12, 14, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    log = _Costs(_quarters("2026-12-12", house=None))
    costs = ConsumerCosts(hass, "test")
    costs.days["2026-12-12"] = {"wash": [0.7, 0.21, 0.0, False, False], REST: [10.0, 3.0, 0.0, False, False]}
    costs.backfilled["wash"] = {"counters": WASHER[3], "until": "2026-12-13", "days": 0}
    await _run(hass, costs, log, [WASHER, HEAT], {"sensor.heat_kwh": _changes(["2026-12-12"], 0.2)})
    heat = costs.days["2026-12-12"]["heat"]
    assert heat[0] == pytest.approx(4.8) and heat[2] == 0.0  # no house use known: no battery share
    assert costs.days["2026-12-12"][REST][0] == pytest.approx(10.0 - 4.8)  # its use was in the rest
    assert costs.days["2026-12-12"]["wash"] == [0.7, 0.21, 0.0, False, False]


async def test_an_hour_without_a_price_makes_the_day_partial(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(datetime(2026, 12, 14, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    log = _Costs(_quarters("2026-12-11")[4:])  # the first hour has no quarters in the log
    costs = ConsumerCosts(hass, "test")
    await _run(hass, costs, log, [WASHER], {"sensor.washer_kwh": _changes(["2026-12-11"], 0.1)})
    kwh, cost, _battery, partial, _hourly = costs.days["2026-12-11"]["wash"]
    assert kwh == pytest.approx(2.4) and cost == pytest.approx(23 * 0.1 * 0.30) and partial is True
