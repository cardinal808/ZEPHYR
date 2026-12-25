"""PU6: the planner plans with the careful solar forecast when the option is chosen."""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

import pytest
from homeassistant.util import dt as dt_util

from custom_components.zephyr.core.solar_history import ForecastPeriod
from custom_components.zephyr.planner_inputs import InputsMixin


def _solar_at(option: str | None) -> float:
    start = dt_util.start_of_local_day() + timedelta(days=1, hours=12)
    periods = [ForecastPeriod((start + timedelta(minutes=30 * i)).isoformat(), 2.0, 1.0, 3.0) for i in range(2)]
    solar = SimpleNamespace(forecast_periods=lambda: periods, planner_periods=lambda: periods, energy_entities=[])
    inputs = object.__new__(InputsMixin)
    inputs.runtime = SimpleNamespace(solar=solar, options={} if option is None else {"solar_caution": option})  # type: ignore[attr-defined]
    at, source = inputs._solar()
    assert source == "forecast"
    return at(dt_util.as_utc(start))


@pytest.mark.parametrize(("option", "kwh"), [(None, 0.5), ("off", 0.5), ("caution_light", 0.425), ("caution_careful", 0.35)])
def test_the_planner_plans_with_the_careful_forecast(option: str | None, kwh: float) -> None:
    assert _solar_at(option) == pytest.approx(kwh)
