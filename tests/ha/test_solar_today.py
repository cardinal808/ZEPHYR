"""27-12: with *Adjust the solar forecast during the day* the planner plans the rest of today by
today's production so far; without it the forecast stays as it is."""

from __future__ import annotations

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.zephyr.core.solar_history import ForecastPeriod
from custom_components.zephyr.solar_recorder import SolarRecorder


def _recorder(hass: HomeAssistant, on: bool, periods: list[ForecastPeriod], counter: list[float]) -> SolarRecorder:
    solar = SolarRecorder(hass, "e1", {"solar_today": on})
    solar.forecast_periods = lambda: list(periods)  # type: ignore[method-assign]
    solar.sets_total = lambda: counter[0]
    return solar


async def test_rest_of_today_follows_production(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    day = dt_util.start_of_local_day()
    freezer.move_to(day + timedelta(hours=13))
    periods = [ForecastPeriod((day + timedelta(hours=7, minutes=30 * i)).isoformat(), 1.0, None, None) for i in range(24)]
    counter = [100.0]
    on, off = _recorder(hass, True, periods, counter), _recorder(hass, False, periods, counter)
    for solar in (on, off):
        solar.history.record_counter(day.date().isoformat(), 0, 100.0)
    # 6 kWh forecast until 13:00, 3 produced: the rest of today at half.
    counter[0] = 103.0
    after = {p.start: p.estimate for p in on.planner_periods()}
    assert after[(day + timedelta(hours=12)).isoformat()] == 1.0
    assert after[(day + timedelta(hours=14)).isoformat()] == 0.5
    assert {p.estimate for p in off.planner_periods()} == {1.0}
    assert on.diagnostics()["today"] == {"on": True, "factor": 0.5, "produced_kwh": 3.0, "expected_kwh": 6.0, "weight": 1.0}
