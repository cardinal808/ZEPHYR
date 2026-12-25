"""The payback time of the battery for ``zephyr/savings`` (experimental).

The figures come from ``core.payback``. Last year's export (for the prognosis before enough is
measured) comes from Home Assistant's statistics of the export counters, fetched once a day in the
background; until then the prognosis is missing (``per_year_eur`` null).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.util import dt as dt_util

from .const import CONF_BATTERY_PURCHASE, CONF_BATTERY_START, CONF_COST_EXPORT_COUNTERS, CONF_EXP_PAYBACK, LOGGER
from .core.payback import payback

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from . import ZephyrConfigEntry

DEFAULT_EFFICIENCY = 0.85
"""Round trip when the planner has none yet."""


class ExportHistory:
    """Export per local day over the last year, from the statistics (refreshed once a day)."""

    def __init__(self) -> None:
        self.by_day: dict[date, float] | None = None
        self.fetched_on: date | None = None
        self.entities: tuple[str, ...] = ()
        self._busy = False
        self.battery: tuple[float, float] | None = None
        """The last known usable capacity (kWh) and round trip, for while no set is reachable."""

    def wants_refresh(self, entities: tuple[str, ...], today: date) -> bool:
        return not self._busy and (self.fetched_on != today or self.entities != entities)

    async def async_refresh(self, hass: HomeAssistant, entities: tuple[str, ...]) -> None:
        self._busy = True
        try:
            today = dt_util.now().date()
            if not entities:
                self.by_day, self.fetched_on, self.entities = None, today, entities
                return
            start = dt_util.start_of_local_day(today - timedelta(days=365))
            end = dt_util.start_of_local_day(today)
            from homeassistant.components.recorder.statistics import statistics_during_period
            from homeassistant.helpers.recorder import get_instance

            rows = await get_instance(hass).async_add_executor_job(
                statistics_during_period, hass, start, end, set(entities), "day", {"energy": "kWh"}, {"change"}
            )
            by_day: dict[date, float] = {}
            for entity in entities:
                for row in rows.get(entity, []):
                    item: dict[str, Any] = dict(row)
                    value, begin = item.get("change"), item.get("start")
                    if value is None or begin is None:
                        continue
                    moment = begin if isinstance(begin, datetime) else datetime.fromtimestamp(float(begin), dt_util.UTC)
                    day = dt_util.as_local(moment).date()
                    by_day[day] = by_day.get(day, 0.0) + float(value)
            self.by_day, self.fetched_on, self.entities = (by_day or None), today, entities
        except Exception:
            LOGGER.debug("Payback: no export statistics of %s", entities, exc_info=True)
            self.fetched_on, self.entities = dt_util.now().date(), entities
        finally:
            self._busy = False


def payback_view(entry: ZephyrConfigEntry) -> dict[str, Any] | None:
    """``payback`` of ``zephyr/savings``: None when the experiment is off or there is no purchase price."""
    options = entry.options
    purchase = options.get(CONF_BATTERY_PURCHASE)
    if not options.get(CONF_EXP_PAYBACK) or not isinstance(purchase, (int, float)) or purchase <= 0:
        return None
    runtime = entry.runtime_data
    costs = runtime.costs
    if costs is None:
        return None
    from .core.costs import Summary

    today = dt_util.now().date()
    saved: dict[date, float] = {}
    without_nm: dict[date, float] = {}
    for key, totals in costs.days.items():
        value = Summary(days=1, totals=dict(totals)).savings_battery
        if value is not None:
            day = date.fromisoformat(key)
            saved[day] = value
            # Without net metering the netting part of the export goes: the battery's saving grows
            # by what it took off the export's netting (``saldering`` is € of netting in the cost).
            without_nm[day] = value + float(totals.get("saldering_no_battery") or 0.0) - float(totals.get("saldering") or 0.0)
    start = options.get(CONF_BATTERY_START)
    try:
        since = date.fromisoformat(str(start)) if start else min(saved, default=today)
    except ValueError:
        since = min(saved, default=today)

    history: ExportHistory | None = runtime.export_history
    if history is None:
        history = ExportHistory()
        runtime.export_history = history
    entities = tuple(options.get(CONF_COST_EXPORT_COUNTERS) or ())
    if history.wants_refresh(entities, today):
        hass = costs.hass
        entry.async_create_background_task(hass, history.async_refresh(hass, entities), "zephyr: export history")

    usable, efficiency = 0.0, DEFAULT_EFFICIENCY
    planner = runtime.planner
    battery = planner._battery() if planner is not None else None
    if battery is not None and battery.battery().capacity_kwh > 0:
        usable = battery.battery().capacity_kwh
        efficiency = max(min(battery.eta_in * battery.eta_out, 1.0), 0.5)
        history.battery = (usable, efficiency)
    elif history.battery is not None:
        usable, efficiency = history.battery  # no set reachable now: the last known battery
    market = _mean_market(entry)
    tariffs = costs.tariffs

    def value_per_kwh(month: int) -> float:
        """A kWh from the battery instead of the grid, for that month of the coming 12 months: the
        import price minus what exporting it would have paid (net metering ends with its date)."""
        year = today.year if month > today.month else today.year + 1
        moment = dt_util.as_utc(datetime(year, month, 15, 12, 0, tzinfo=dt_util.get_default_time_zone()))
        t = tariffs.tariffs_for(moment.date())
        return max(t.buy(market, moment) - t.sell_battery(market, moment, daylight=True), 0.0)

    # Net metering ends within the coming year (NL, 1-1-2027): the prognosis prices the measured
    # days without it. Without net metering (BE) both are the same.
    ends = tariffs.tariffs_for(today).saldering_until
    rate = without_nm if ends <= today + timedelta(days=365) else None
    return payback(float(purchase), since, today, saved, history.by_day, usable, efficiency, value_per_kwh, rate)


def _mean_market(entry: ZephyrConfigEntry) -> float:
    """The mean market price of the plan's horizon (€/kWh, bare), 0.10 without a plan."""
    planner = entry.runtime_data.planner
    outcome = planner.outcome if planner is not None else None
    slots = [s.market for s in outcome.slots] if outcome is not None else []
    return sum(slots) / len(slots) if slots else 0.10
