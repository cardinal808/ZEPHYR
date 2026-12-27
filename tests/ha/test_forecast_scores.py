"""The forecast scores as sensors and in the diagnostics (VOORSTEL-plan-tegen-werkelijkheid-planner D)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .conftest import FakeSets
from .test_planner import PRICE, _set_prices, _setup


async def test_yesterdays_forecast_errors_as_sensors(hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory) -> None:
    from custom_components.zephyr.diagnostics import _forecast_scores
    from custom_components.zephyr.forecast_scores_view import scores_of

    _set_prices(hass)
    entry = await _setup(hass, fake_sets, freezer, (14, 0), price_entity=PRICE)
    runtime = entry.runtime_data
    yesterday = dt_util.now().date() - timedelta(days=1)
    start = dt_util.as_utc(dt_util.start_of_local_day(yesterday))
    source = runtime.planner.price_forecast
    source.runs = [
        {
            "day": (yesterday - timedelta(days=1)).isoformat(),
            "slots": [[(start + timedelta(minutes=15 * i)).isoformat(), 0.12] for i in range(96)],
        }
    ]
    source.actual = lambda moment: 0.10
    runtime.costs.days[yesterday.isoformat()] = {"ahead_quarters": 96, "ahead_load_abs_err": 9.6, "ahead_load_kwh": 10.0}
    scores_of(runtime)._for = None  # work it out again
    from custom_components.zephyr.sensor import ZephyrForecastScoreSensor

    def value(kind: str) -> float | None:
        return ZephyrForecastScoreSensor(runtime, entry, kind).native_value

    assert value("jeroen") == pytest.approx(0.02)
    assert value("load") == pytest.approx(0.1)
    assert value("dyntarnl") is None
    assert hass.states.get("sensor.zephyr_forecast_error_load") is not None  # on by default
    assert hass.states.get("sensor.zephyr_forecast_error_epex") is None  # not the source in use: off
    diag = _forecast_scores(runtime)
    assert diag is not None and diag["last_30"]["price"]["jeroen"]["1"]["days"] == 1
