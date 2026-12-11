"""Constants and helpers shared by the parts of ``planner_runner`` (audit §4)."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime
from functools import partial
from typing import TYPE_CHECKING, Any, Final

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant

from .core.load_profile import day_type_of

if TYPE_CHECKING:
    pass


LEARN_FROM_DAYS = 28
"""First fill of the profile: this many days of the recorder's hourly statistics, else of the cost log."""


MIN_VACATION_COUNT = 1
"""Hours of vacation use per day type and hour before the planner trusts them over the standby use."""


MIN_FILL_HOURS = 24
"""A fill from the recorder replaces the profile only with at least this many hours."""


def day_type(local: datetime, workdays: Mapping[date, bool] | None = None) -> str:
    return day_type_of(local, workdays)


def house_kwh(record: Mapping[str, Any], solar_known: bool) -> float | None:
    """House consumption of a closed cost quarter; without a solar counter only when there is no solar at all."""
    value = record.get("house_kwh")
    if value is not None:
        return float(value)
    if solar_known:
        return None
    try:
        return float(record["import_kwh"]) - float(record["export_kwh"]) - float(record["charge_kwh"]) + float(record["discharge_kwh"])
    except (KeyError, TypeError, ValueError):
        return None


async def climate_history(hass: HomeAssistant, start: datetime, end: datetime, entity: str) -> list[tuple[datetime, str | None]]:
    """``hvac_mode`` changes of a climate entity from the recorder, oldest first (with the state at ``start``)."""
    from homeassistant.components.recorder.history import state_changes_during_period
    from homeassistant.helpers.recorder import get_instance

    result = await get_instance(hass).async_add_executor_job(
        partial(state_changes_during_period, hass, start, end, entity, no_attributes=True, include_start_time_state=True)
    )
    return [
        (state.last_changed, None if state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN) else state.state) for state in result.get(entity, [])
    ]


async def hourly_statistics(hass: HomeAssistant, start: datetime, end: datetime, ids: list[str]) -> dict[str, list[dict[str, Any]]]:
    """Hourly statistics (change for counters, mean for power) from the recorder."""
    from homeassistant.components.recorder.statistics import statistics_during_period
    from homeassistant.helpers.recorder import get_instance

    result = await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        start,
        end,
        set(ids),
        "hour",
        {"energy": "kWh", "power": "W"},
        {"change", "mean"},
    )
    return {key: [dict(row) for row in rows] for key, rows in result.items()}


async def max_statistics(hass: HomeAssistant, start: datetime, end: datetime, ids: list[str]) -> dict[str, float]:
    """The highest hourly max (W) per power sensor from the recorder's statistics."""
    from homeassistant.components.recorder.statistics import statistics_during_period
    from homeassistant.helpers.recorder import get_instance

    result = await get_instance(hass).async_add_executor_job(
        statistics_during_period, hass, start, end, set(ids), "hour", {"power": "W"}, {"max"}
    )
    out: dict[str, float] = {}
    for key, rows in result.items():
        values = [float(v) for row in rows if (v := row.get("max")) is not None]
        if values:
            out[key] = max(values)
    return out


HOUSE_HOURS_DAYS: Final = 45
"""Days of house use per hour kept for the line against the outdoor temperature."""
HOUSE_NOTE_KWH: Final = 1.5
"""A ``house_temperature`` note from this much more (or less) house use than the profile expects."""
