"""OPDRACHT-mix3000-nacht-zon §6.1/§6.2: other forecast sensors, the fallback, and night solar."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util

from custom_components.zephyr.const import DOMAIN
from custom_components.zephyr.core.solar_history import ForecastPeriod
from custom_components.zephyr.solar_recorder import ISSUE_FORECAST_UNREADABLE, SolarRecorder

HELIOS = "sensor.helios_forecast_power_now"


def _points(day: datetime) -> list[dict[str, object]]:
    """Helios Forecast's documented ``forecast``: every 15 minutes ``datetime`` and ``watts``."""
    out: list[dict[str, object]] = []
    for q in range(96):
        start = day + timedelta(minutes=15 * q)
        w = 2000.0 if 44 <= q < 52 else 0.0
        out.append({"datetime": start.isoformat(), "watts": w, "p10": None, "p90": None})
    return out


async def test_a_helios_forecast_sensor_is_read(hass: HomeAssistant) -> None:
    day = datetime(2026, 12, 18, tzinfo=dt_util.get_default_time_zone())
    hass.states.async_set(HELIOS, "0", {"forecast": _points(day), "unit_of_measurement": "W"})
    solar = SolarRecorder(hass, "e1", {"solar_forecast_entity": HELIOS})
    periods = solar.forecast_periods()
    assert len(periods) == 96 and max(p.estimate for p in periods) == 2.0  # kW
    assert solar.source_kind == "sensor" and not solar.sensor_unreadable
    assert solar.forecast_days()[day.date().isoformat()] == 4.0  # 8 quarters × 2 kW × 0.25 h


async def test_an_unreadable_sensor_falls_back_and_says_so(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.other_forecast", "5", {"unit_of_measurement": "kWh"})
    solar = SolarRecorder(hass, "e1", {"solar_forecast_entity": "sensor.other_forecast"})
    solar._update_issue()
    assert solar.source_kind is None and solar.sensor_unreadable
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_FORECAST_UNREADABLE)
    assert issue is not None and issue.translation_key == "solar_forecast_unreadable_none"
    # The Energy dashboard has a forecast: that is used (before: yesterday's solar).
    start = dt_util.now().replace(minute=0, second=0, microsecond=0)
    solar._energy_periods, solar.energy_sources = [ForecastPeriod(start.isoformat(), 1.5, None, None)], ["forecast_solar"]
    solar._update_issue()
    assert solar.forecast_periods() == solar._energy_periods and solar.source == "energy:forecast_solar"
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_FORECAST_UNREADABLE)
    assert issue is not None and issue.translation_key == "solar_forecast_unreadable_energy"
    # The sensor's own integration gives a forecast: that one goes first.
    solar._integration_periods, solar.integration_source = [ForecastPeriod(start.isoformat(), 2.5, None, None)], "helios"
    solar._update_issue()
    assert solar.forecast_periods()[0].estimate == 2.5 and solar.source == "integration:helios"
    # Readable again: no repair.
    hass.states.async_set("sensor.other_forecast", "5", {"forecast": _points(start)})
    solar._update_issue()
    assert solar.source_kind == "sensor" and ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_FORECAST_UNREADABLE) is None


async def test_a_small_inverter_reading_at_night_is_no_solar(hass: HomeAssistant) -> None:
    from custom_components.zephyr.control import _solar_w

    hass.states.async_set("sensor.envoy_power", "11", {"unit_of_measurement": "W"})
    assert _solar_w(hass.states.get("sensor.envoy_power")) == 0.0
    hass.states.async_set("sensor.envoy_power", "0.4", {"unit_of_measurement": "kW"})
    assert _solar_w(hass.states.get("sensor.envoy_power")) == 400.0
    assert _solar_w(None) is None
    # A kWh meter on the inverter's group shows production as export (negative): solar all the same.
    hass.states.async_set("sensor.pv_meter", "-1850", {"unit_of_measurement": "W", "device_class": "power"})
    assert _solar_w(hass.states.get("sensor.pv_meter")) == 1850.0
    hass.states.async_set("sensor.pv_meter", "-6", {"unit_of_measurement": "W", "device_class": "power"})
    assert _solar_w(hass.states.get("sensor.pv_meter")) == 0.0
