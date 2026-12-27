"""Stores the solar forecast and the real production every day (B31, B32).

* 23:00:30 local time: the forecast for tomorrow (day-ahead), from the
  ``detailedForecast`` attribute of the chosen forecast sensor (Solcast), or without one
  from the solar forecast of Home Assistant's Energy dashboard.
* Every full hour: the production counter (kWh), for the production per hour.

Kept in ZEPHYR's own storage (400 days) and shown in the diagnostics.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date, datetime, timedelta
from itertools import pairwise
from typing import Any, cast

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_call_later, async_track_time_change, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import CONF_SOLAR_CORRECTION, CONF_SOLAR_FORECAST, CONF_SOLAR_TODAY, DOMAIN, LOGGER
from .core.solar_correction import DayPairs, SolarModel, build_model, hour_shape, quality
from .core.solar_history import (
    ForecastPeriod,
    SolarHistory,
    bin_wh_hours,
    forecast_lengths,
    parse_detailed_forecast,
    parse_power_forecast,
    period_lengths,
    periods_from_wh_hours,
)
from .core.solar_today import adjust_today, today_factor
from .solar_counters import counters_view, solar_counter_entities, solar_counter_total

ISSUE_FORECAST_UNREADABLE = "solar_forecast_unreadable"
STORAGE_VERSION = 1
FORECAST_AT = (23, 0, 30)


ENERGY_REFRESH = timedelta(minutes=30)
MODEL_AT = (4, 17, 0)
"""Local time the correction of the solar forecast is learned again (once a day)."""
MODEL_FIRST = timedelta(minutes=2)
PAIR_DAYS = 30
"""Recent days of ZEPHYR's own day-ahead record for the shape per hour."""
STAT_DAYS = 730
"""Days of Home Assistant's statistics read for the ceiling and the level per month."""
FORECAST_HOUR = 6
"""Local hour whose value of the forecast sensor counts as that day's forecast (in the statistics)."""
"""How often the forecast of the Energy dashboard is read again (the sources update hourly or less)."""
PERIOD_END_DOMAINS = frozenset({"forecast_solar"})
"""Energy-dashboard forecasts whose times are the end of each period (issue #394, notes.md)."""


SOLCAST_PLATFORM = "solcast_solar"
SOLCAST_DAYS = ("forecast_today", "forecast_tomorrow", *(f"forecast_day_{n}" for n in range(3, 8)))
"""The day sensors of one Solcast entry (translation keys), in order (OPDRACHT-solcast-andere-dag-nl-namen)."""
NAME_PAIRS = (
    ("forecast_today", "forecast_tomorrow"),
    ("voorspelling_vandaag", "voorspelling_morgen"),
    ("prognose_heute", "prognose_morgen"),
)
"""Without the entity registry (a YAML or template sensor): the sibling by its entity id."""


def solcast_day(entry: Any) -> int | None:
    """Place of a Solcast day sensor in ``SOLCAST_DAYS`` (by its translation key, else the end of
    its unique id), None for another sensor."""
    key = entry.translation_key
    if key in SOLCAST_DAYS:
        return SOLCAST_DAYS.index(key)
    unique = str(entry.unique_id or "")
    return next((i for i, day in enumerate(SOLCAST_DAYS) if unique.endswith(day)), None)


def solar_entities(hass: HomeAssistant | None, entity: str | None) -> list[str]:
    """The chosen forecast sensor and the other days of the same Solcast entry, so the horizon
    has every day the forecast offers.

    The other days are found in the entity registry (platform, config entry, translation key),
    whatever the language of the entity ids; without a registry entry, by the entity id
    (today ↔ tomorrow in English, Dutch or German)."""
    if not entity:
        return []
    if hass is not None:
        from homeassistant.helpers import entity_registry as er

        registry = er.async_get(hass)
        chosen = registry.async_get(entity)
        if chosen is not None and chosen.platform == SOLCAST_PLATFORM and chosen.config_entry_id:
            days = sorted(
                (
                    (day, e.entity_id)
                    for e in er.async_entries_for_config_entry(registry, chosen.config_entry_id)
                    if e.domain == "sensor" and e.disabled_by is None and (day := solcast_day(e)) is not None
                ),
            )
            found = [entity_id for _day, entity_id in days]
            if found:
                return [entity, *(e for e in found if e != entity)]
    out = [entity]
    for today, tomorrow in NAME_PAIRS:
        for a, b in ((tomorrow, today), (today, tomorrow)):
            if entity.endswith(a):
                out.append(entity[: -len(a)] + b)
    return out


class SolarRecorder:
    """Solar history (forecast against production) and the forecast for the planner.

    The forecast comes from the chosen sensor (Solcast, with half-hour detail and the 10/90 %
    bounds), or, without one, from the solar forecast in Home Assistant's Energy dashboard
    (Forecast.Solar, Solcast, Open-Meteo and every other integration that provides one).
    """

    def __init__(self, hass: HomeAssistant, entry_id: str, options: dict[str, Any]) -> None:
        self.hass = hass
        self.forecast_entity: str | None = options.get(CONF_SOLAR_FORECAST)
        self.energy_entities: list[str] = solar_counter_entities(options)
        self.history = SolarHistory()
        self.sets_total: Callable[[], float | None] = lambda: None
        """OPDRACHT-zon-van-sets-zonder-externe-teller S2: the sets' own solar counter (kWh), used
        as the production when no solar counter is chosen and the sets have PV (set at setup)."""
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.solar_history")
        self._energy_periods: list[ForecastPeriod] = []
        self.energy_sources: list[str] = []
        """Integrations whose forecast is used from the Energy dashboard (domains)."""
        self._integration_periods: list[ForecastPeriod] = []
        self.correct_on: bool = bool(options.get(CONF_SOLAR_CORRECTION, False))
        self.today_on: bool = bool(options.get(CONF_SOLAR_TODAY, False))
        """Set the rest of today's forecast by today's production so far (``core.solar_today``)."""
        self.model: SolarModel | None = None
        """ZEPHYR's correction of the forecast, learned once a day (also while off: for the diagnostics)."""
        self.model_quality: dict[str, Any] | None = None
        self.model_error: str | None = None
        self.integration_source: str | None = None
        """OPDRACHT-mix3000-nacht-zon §6.1: the domain of the chosen sensor's integration, when it gives
        Home Assistant a solar forecast (read when the sensor itself cannot be read)."""

    @property
    def enabled(self) -> bool:
        return True  # the Energy dashboard may have a forecast even without any setting

    @property
    def source(self) -> str | None:
        """Where the forecast comes from: the sensor, ``integration:<domain>`` (the chosen sensor's
        integration), ``energy:<domains>`` or nothing."""
        kind = self.source_kind
        if kind == "sensor":
            return self.forecast_entity
        if kind == "integration":
            return f"integration:{self.integration_source}"
        if kind == "energy":
            return f"energy:{','.join(self.energy_sources)}"
        return None

    @property
    def source_kind(self) -> str | None:
        """``sensor``, ``integration``, ``energy`` or None (the planner then uses yesterday's solar)."""
        if self.forecast_entity and self._sensor_periods():
            return "sensor"
        if self.forecast_entity and self._integration_periods:
            return "integration"
        if self._energy_periods:
            return "energy"
        return None

    @property
    def sensor_unreadable(self) -> bool:
        """A forecast sensor is chosen but gives no periods ZEPHYR can read (§6.1)."""
        return bool(self.forecast_entity) and not self._sensor_periods()

    def forecast_days(self) -> dict[str, float]:
        """kWh per local day in the forecast, for the diagnostics."""
        days: dict[str, float] = {}
        periods = self.forecast_periods()
        starts = [dt_util.parse_datetime(p.start) for p in periods]
        valid = sorted(t for t in starts if t is not None)
        step = min((b - a for a, b in pairwise(valid) if b > a), default=timedelta(minutes=30))
        hours = step.total_seconds() / 3600
        for period, start in zip(periods, starts, strict=True):
            if start is None:
                continue
            day = dt_util.as_local(start).date().isoformat()
            days[day] = round(days.get(day, 0.0) + period.estimate * hours, 2)
        return days

    def _sensor_periods(self) -> list[ForecastPeriod]:
        """The chosen sensor(s): Solcast's ``detailedForecast``, else a ``forecast`` of points with
        ``datetime`` and ``watts`` (Helios Forecast)."""
        periods: list[ForecastPeriod] = []
        if not self.forecast_entity:
            return periods
        seen: set[datetime] = set()
        for entity in solar_entities(self.hass, self.forecast_entity):
            state = self.hass.states.get(entity)
            if state is None:
                continue
            found = parse_detailed_forecast(state.attributes.get("detailedForecast")) or parse_power_forecast(
                state.attributes.get("forecast")
            )
            for period in found:
                # Days that overlap (today's sensor runs into tomorrow) count once.
                start = dt_util.parse_datetime(period.start)
                if start is None or start in seen:
                    continue
                seen.add(start)
                periods.append(period)
        return periods

    def forecast_periods(self) -> list[ForecastPeriod]:
        """The chosen sensor; when it cannot be read (OPDRACHT-mix3000-nacht-zon §6.1: a Helios sensor
        was ignored and the planner used yesterday's solar) its integration's forecast, else the
        Energy dashboard's."""
        if self.forecast_entity:
            periods = self._sensor_periods()
            if periods:
                return periods
            if self._integration_periods:
                return list(self._integration_periods)
        return list(self._energy_periods)

    def planner_periods(self) -> list[ForecastPeriod]:
        """What the planner plans with: the forecast, corrected when the option is on and learned;
        then, with *Adjust the solar forecast during the day*, the rest of today by today's production."""
        periods = self._corrected_periods()
        if self.today_on:
            now = dt_util.utcnow()
            factor = self.today_factor(periods, now)["factor"]
            return adjust_today(periods, factor, now, dt_util.as_local)
        return periods

    def _corrected_periods(self) -> list[ForecastPeriod]:
        periods = self.forecast_periods()
        if self.correct_on and self.model is not None and self.model.ready:
            return self.model.correct(periods, dt_util.as_local)
        return periods

    def _counter_now(self) -> float | None:
        return solar_counter_total(self.hass, self.energy_entities) if self.energy_entities else self.sets_total()

    def today_factor(self, periods: list[ForecastPeriod], now: datetime) -> dict[str, Any]:
        """Today's production since the first hourly reading of today against the forecast for that
        time: the factor for the rest of today (1 without a reading, or after a counter reset)."""
        local = dt_util.as_local(now)
        readings = self.history.days.get(local.date().isoformat(), {}).get("counter", {})
        kwh = self._counter_now()
        if not readings or kwh is None:
            return {"factor": 1.0, "produced_kwh": None, "expected_kwh": None, "weight": 0.0}
        hour = min(int(h) for h in readings)
        since = local.replace(hour=hour, minute=0, second=0, microsecond=0)
        return today_factor(periods, since, now, kwh - float(readings[str(hour)]))

    def day_pairs(self, last: int = PAIR_DAYS) -> list[DayPairs]:
        """ZEPHYR's stored day-ahead forecast next to the production, per local hour, recent days."""
        today = dt_util.now().date().isoformat()
        out: list[DayPairs] = []
        for day in [d for d in sorted(self.history.days) if d < today][-last:]:
            forecast = self.history.days[day].get("forecast") or {}
            periods = forecast.get("periods") or []
            real = self.history.production_per_hour(day)
            if not periods or not real:
                continue
            starts = [datetime.fromisoformat(p[0]) for p in periods]
            lengths = period_lengths(starts)
            per_hour: dict[int, float] = {}
            for p, start, hours in zip(periods, starts, lengths, strict=True):
                hour = dt_util.as_local(start).hour
                per_hour[hour] = per_hour.get(hour, 0.0) + max(float(p[1]), 0.0) * hours
            out.append(DayPairs(date.fromisoformat(day), per_hour, real))
        return out

    async def async_refresh_model(self, _now: datetime | None = None) -> None:
        """Learn the correction again from Home Assistant's statistics and ZEPHYR's own record."""
        try:
            hourly = await self._production_hourly()
            forecast_days = await self._forecast_daily()
        except Exception as err:  # the statistics are a nice-to-have
            LOGGER.debug("Solar correction: statistics not read", exc_info=True)
            self.model_error = str(err)
            hourly, forecast_days = {}, {}
        pairs = self.day_pairs()
        model = build_model(hourly, forecast_days, pairs, dt_util.now().isoformat(timespec="seconds"))
        self.model = model

        def without(pair: DayPairs) -> SolarModel:
            shape, recent = hour_shape([p for p in pairs if p.day != pair.day])
            return SolarModel(model.ceiling, model.months, shape, recent)

        self.model_quality = quality(
            pairs,
            without,
            lambda day, hour: dt_util.as_local(datetime(day.year, day.month, day.day, hour, tzinfo=dt_util.get_default_time_zone())),
        )

    async def _statistics(self, entities: set[str], days: int, types: set[str]) -> dict[str, list[dict[str, Any]]]:
        from homeassistant.components.recorder.statistics import statistics_during_period
        from homeassistant.helpers.recorder import get_instance

        end = dt_util.now()
        start = end - timedelta(days=days)
        rows = await get_instance(self.hass).async_add_executor_job(
            statistics_during_period, self.hass, start, end, entities, "hour", None, types
        )
        return {k: [dict(r) for r in v] for k, v in rows.items()}

    @staticmethod
    def _moment(value: Any) -> datetime:
        return value if isinstance(value, datetime) else datetime.fromtimestamp(float(value), dt_util.UTC)

    async def _production_hourly(self) -> dict[datetime, float]:
        """kWh per local hour start from the statistics of the solar counters (sum over them)."""
        if not self.energy_entities:
            return {}
        rows = await self._statistics(set(self.energy_entities), STAT_DAYS, {"change"})
        out: dict[datetime, float] = {}
        for entity in self.energy_entities:
            for row in rows.get(entity, []):
                value = row.get("change")
                if value is None or row.get("start") is None or not 0 <= float(value) <= 30:
                    continue
                local = dt_util.as_local(self._moment(row["start"])).replace(minute=0, second=0, microsecond=0, tzinfo=None)
                out[local] = out.get(local, 0.0) + float(value)
        return out

    async def _forecast_daily(self) -> dict[date, float]:
        """The day's forecast (kWh) from the statistics of the forecast sensor, when Home Assistant
        keeps it: its value in the ``FORECAST_HOUR`` hour; a Solcast sensor for tomorrow counts for
        the next day."""
        entity = self.forecast_entity
        if not entity:
            return {}
        rows = (await self._statistics({entity}, STAT_DAYS, {"mean", "state"})).get(entity, [])
        shift = 0
        from homeassistant.helpers import entity_registry as er

        entry = er.async_get(self.hass).async_get(entity)
        if entry is not None and entry.platform == SOLCAST_PLATFORM:
            shift = solcast_day(entry) or 0
        out: dict[date, float] = {}
        for row in rows:
            value = row.get("mean", row.get("state"))
            if value is None or row.get("start") is None:
                continue
            local = dt_util.as_local(self._moment(row["start"]))
            if local.hour == FORECAST_HOUR:
                out[local.date() + timedelta(days=shift)] = float(value)
        return out

    async def async_refresh_energy(self, _now: datetime | None = None) -> None:
        """Read the solar forecast of the Energy dashboard (sum over its forecast integrations)."""
        try:
            from homeassistant.components.energy.data import async_get_manager
            from homeassistant.components.energy.websocket_api import async_get_energy_platforms
        except ImportError:  # pragma: no cover - energy not available
            return
        if "energy" not in self.hass.config.components:
            return
        manager = await async_get_manager(self.hass)
        prefs: Mapping[str, Any] = cast(Mapping[str, Any], manager.data or {})
        entries: list[str] = [
            entry_id
            for source in prefs.get("energy_sources", [])
            if source.get("type") == "solar"
            for entry_id in source.get("config_entry_solar_forecast") or []
        ]
        platforms = await async_get_energy_platforms(self.hass)
        total: dict[str, float] = {}
        domains: list[str] = []
        for entry_id in dict.fromkeys(entries):
            entry = self.hass.config_entries.async_get_entry(entry_id)
            if entry is None or entry.domain not in platforms:
                continue
            try:
                forecast = await platforms[entry.domain](self.hass, entry_id)
            except Exception as err:  # one broken source must not stop the others
                LOGGER.debug("Solar forecast of %s failed: %s", entry.domain, err)
                continue
            wh_hours: Mapping[str, Any] = cast(Mapping[str, Any], forecast or {}).get("wh_hours") or {}
            # Issue #394: aligned to whole periods per source, so sources with another sunrise add
            # up per hour; Forecast.Solar gives the energy up to each time (notes.md).
            for key, wh in bin_wh_hours(wh_hours, period_end=entry.domain in PERIOD_END_DOMAINS).items():
                total[key] = total.get(key, 0.0) + wh
            if entry.domain not in domains:
                domains.append(entry.domain)
        self._energy_periods = periods_from_wh_hours(total)
        self.energy_sources = domains
        await self._refresh_integration(platforms)
        self._update_issue()

    def _update_issue(self) -> None:
        """§6.1: a repair while the chosen forecast sensor cannot be read, naming what is used instead."""
        from homeassistant.helpers import issue_registry as ir

        if not self.sensor_unreadable:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_FORECAST_UNREADABLE)
            return
        kind = self.source_kind
        used = self.integration_source if kind == "integration" else ", ".join(self.energy_sources) if kind == "energy" else "-"
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            ISSUE_FORECAST_UNREADABLE,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=f"{ISSUE_FORECAST_UNREADABLE}_{kind or 'none'}",
            translation_placeholders={"entity": str(self.forecast_entity), "used": used or "-"},
        )

    async def _refresh_integration(self, platforms: Mapping[str, Any]) -> None:
        """§6.1: the solar forecast that the chosen sensor's own integration gives Home Assistant,
        also when that integration is not in the Energy dashboard."""
        from homeassistant.helpers import entity_registry as er

        self._integration_periods, self.integration_source = [], None
        if not self.forecast_entity:
            return
        registry = er.async_get(self.hass)
        for entity in solar_entities(self.hass, self.forecast_entity):
            reg = registry.async_get(entity)
            entry = self.hass.config_entries.async_get_entry(reg.config_entry_id) if reg is not None and reg.config_entry_id else None
            if entry is None or entry.domain not in platforms:
                continue
            try:
                forecast = await platforms[entry.domain](self.hass, entry.entry_id)
            except Exception as err:
                LOGGER.debug("Solar forecast of %s failed: %s", entry.domain, err)
                continue
            wh_hours: Mapping[str, Any] = cast(Mapping[str, Any], forecast or {}).get("wh_hours") or {}
            periods = periods_from_wh_hours(bin_wh_hours(wh_hours, period_end=entry.domain in PERIOD_END_DOMAINS))
            if periods:
                self._integration_periods, self.integration_source = periods, entry.domain
                return

    async def async_start(self) -> Callable[[], None]:
        self.history = SolarHistory.from_dict(await self._store.async_load())
        unsubs: list[Callable[[], None]] = []
        if self.energy_entities:
            unsubs.append(async_track_time_change(self.hass, self._on_hour, minute=0, second=5))
        hour, minute, second = FORECAST_AT
        unsubs.append(async_track_time_change(self.hass, self._on_evening, hour=hour, minute=minute, second=second))
        # Also with a chosen sensor: its integration's forecast and the Energy dashboard's are the
        # fallback when the sensor cannot be read (§6.1).
        try:
            await self.async_refresh_energy()
        except Exception:  # the forecast is a nice-to-have at start
            LOGGER.exception("Solar forecast from the Energy dashboard failed")
        unsubs.append(async_track_time_interval(self.hass, self._on_refresh, ENERGY_REFRESH))
        hour, minute, second = MODEL_AT
        unsubs.append(async_track_time_change(self.hass, self._on_model, hour=hour, minute=minute, second=second))
        unsubs.append(async_call_later(self.hass, MODEL_FIRST, self._on_model))

        def stop() -> None:
            for unsub in unsubs:
                unsub()

        return stop

    @callback
    def _on_hour(self, now: datetime) -> None:
        self.record_counter(dt_util.as_local(now))

    @callback
    def _on_refresh(self, now: datetime) -> None:
        self.hass.async_create_task(self.async_refresh_energy(now), "zephyr: solar forecast from the Energy dashboard")

    @callback
    def _on_model(self, now: datetime) -> None:
        self.hass.async_create_background_task(self.async_refresh_model(now), "zephyr: solar forecast correction")

    @callback
    def _on_evening(self, now: datetime) -> None:
        self.record_forecast(dt_util.as_local(now))

    def record_counter(self, local_now: datetime) -> None:
        kwh = solar_counter_total(self.hass, self.energy_entities) if self.energy_entities else self.sets_total()
        if kwh is None:
            return  # no counter, or one is not readable: skip this hour
        self.history.record_counter(local_now.date().isoformat(), local_now.hour, kwh)
        self._store.async_delay_save(self.history.as_dict, 10)

    def record_forecast(self, local_now: datetime) -> None:
        periods = self.forecast_periods()
        source = self.source
        if not periods or source is None:
            return
        day = (local_now.date() + timedelta(days=1)).isoformat()
        # Only the periods of that day: some sources also list the edges of other days.
        periods = [p for p in periods if dt_util.as_local(datetime.fromisoformat(p.start)).date().isoformat() == day]
        if self.history.record_forecast(day, local_now.isoformat(), source, periods):
            self._store.async_delay_save(self.history.as_dict, 10)
        else:
            LOGGER.debug("No solar forecast for %s in %s", day, source)

    def _energy_tomorrow(self) -> dict[str, Any] | None:
        """Issue #394: the Energy dashboard's forecast for tomorrow, as ZEPHYR plans with it."""
        if self.forecast_entity or not self._energy_periods:
            return None
        day = (dt_util.now().date() + timedelta(days=1)).isoformat()
        periods = [p for p in self._energy_periods if dt_util.as_local(datetime.fromisoformat(p.start)).date().isoformat() == day]
        lengths = forecast_lengths(periods)
        return {"kwh": round(sum(p.estimate * h for p, h in zip(periods, lengths, strict=True)), 3), "periods": len(periods)}

    def repair_day(self, day: str, hours: dict[int, float] | None) -> None:
        """A day repaired in the cost log (OPDRACHT-teller-dag-corrigeren): its production per hour,
        or None when it was estimated (the forecast check then leaves the day out)."""
        self.history.set_repair(day, hours)
        self._store.async_delay_save(self.history.as_dict, 10)

    def correction_view(self, last: int = 30) -> dict[str, Any]:
        """``zephyr/solar_forecast``: per day the forecast, ZEPHYR's correction of it (with the model
        as it is now) and the real production, plus the option, the model and the quality."""
        corrected: dict[str, float] = {}
        if self.model is not None and self.model.ready:
            for pair in self.day_pairs(last):
                total = 0.0
                for hour, kwh in pair.forecast.items():
                    local = datetime(pair.day.year, pair.day.month, pair.day.day, hour)
                    v = max(kwh, 0.0) * self.model.factor(local)
                    cap = self.model.cap_kw(local)
                    total += min(v, cap) if cap is not None else v
                corrected[pair.day.isoformat()] = round(total, 3)
        days = [row | {"corrected_kwh": corrected.get(row["day"])} for row in self.history.summary(last)]
        return {
            "on": self.correct_on,
            "source": self.source,
            "model": None if self.model is None else self.model.summary(),
            "quality": self.model_quality,
            "days": days,
        }

    def diagnostics(self) -> dict[str, Any]:
        recent = sorted(self.history.days)[-3:]
        return {
            "forecast_entity": self.forecast_entity,
            "forecast_source": self.source,
            "forecast_source_kind": self.source_kind,
            "forecast_sensor_unreadable": self.sensor_unreadable,
            "energy_sources": self.energy_sources,
            "energy_counters": counters_view(self.hass, self.energy_entities),
            # S2: where the production per hour comes from.
            "basis": "counter" if self.energy_entities else ("sets" if self.sets_total() is not None else None),
            "energy_tomorrow": self._energy_tomorrow(),
            "days_stored": len(self.history.days),
            # ZEPHYR's correction of the forecast: on or off, what it learned, raw against corrected.
            "correction": {
                "on": self.correct_on,
                "model": None if self.model is None else self.model.summary(),
                "quality": self.model_quality,
                "error": self.model_error,
            },
            # Adjusting the rest of today by today's production: on or off, and the factor now.
            "today": {"on": self.today_on, **self.today_factor(self._corrected_periods(), dt_util.utcnow())},
            "summary": self.history.summary(60),
            "recent": {day: self.history.days[day] for day in recent},
        }
