"""Option *Correct the solar forecast*: learned from ZEPHYR's own record (and HA's statistics)."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.zephyr.core.solar_history import ForecastPeriod
from custom_components.zephyr.solar_recorder import SolarRecorder

HELIOS = "sensor.helios_forecast_power_now"


def _points(day: datetime, watts: float) -> list[dict[str, object]]:
    return [{"datetime": (day + timedelta(minutes=15 * q)).isoformat(), "watts": watts if 44 <= q < 52 else 0.0} for q in range(96)]


async def test_the_planner_gets_the_correction_only_when_switched_on(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Twenty days the forecast said 2 kW from 11 to 13, the panels gave 1.5 kW: 25 % too high.
    The correction is learned either way (Diagnose); the planner plans with it only when on."""
    tz = dt_util.get_default_time_zone()
    freezer.move_to("2026-12-21T09:00:00+00:00")
    today = datetime(2026, 12, 21, tzinfo=tz)
    hass.states.async_set(HELIOS, "0", {"forecast": _points(today, 2000.0), "unit_of_measurement": "W"})
    raw_on = SolarRecorder(hass, "e1", {"solar_forecast_entity": HELIOS, "solar_correction": True})
    raw_off = SolarRecorder(hass, "e2", {"solar_forecast_entity": HELIOS})
    for recorder in (raw_on, raw_off):
        for back in range(1, 21):
            day = today - timedelta(days=back)
            iso = day.date().isoformat()
            periods = [ForecastPeriod((day + timedelta(hours=h)).isoformat(), 2.0 if 11 <= h < 13 else 0.0, None, None) for h in range(24)]
            recorder.history.record_forecast(iso, day.isoformat(), HELIOS, periods)
            for h in range(25):
                kwh = 1.5 * max(0, min(h, 13) - 11)
                when = day + timedelta(hours=h)
                recorder.history.record_counter(when.date().isoformat(), when.hour, 100 + 10 * back + kwh)
        await recorder.async_refresh_model()  # no recorder in this test: the statistics are skipped
    assert raw_on.model is not None and raw_on.model.recent_level == pytest.approx(1 + (0.75 - 1) * 20 / 30)
    q = raw_on.model_quality
    assert q is not None and q["raw"]["mean_error_kwh"] == pytest.approx(1.0) and q["corrected"]["mean_error_kwh"] < 0.5
    on = max(p.estimate for p in raw_on.planner_periods())
    off = max(p.estimate for p in raw_off.planner_periods())
    assert off == 2.0 and on == pytest.approx(2.0 * raw_on.model.recent_level)
    assert max(p.estimate for p in raw_on.forecast_periods()) == 2.0  # the history keeps the raw forecast
    diag = raw_off.diagnostics()["correction"]
    assert diag["on"] is False and diag["model"]["recent_level"] is not None and diag["quality"]["raw"]["days"] == 20
    view = raw_on.correction_view()
    assert view["on"] is True and len(view["days"]) >= 20
    last = view["days"][-2]
    assert last["forecast_kwh"] == pytest.approx(4.0) and last["actual_kwh"] == pytest.approx(3.0)
    assert last["corrected_kwh"] == pytest.approx(4.0 * raw_on.model.recent_level, abs=0.01)
