"""An own AC meter per set in Home Assistant (OPDRACHT-ac-meter-per-set §1, §2 live check, §4).

The settings are in the set's subentry (``meter``). Every 30 s the meter's power is compared with
the set's report; a difference that lasts 10 minutes goes into the log as ``set_meter_mismatch``
(diagnostics only, no notice). ``view`` gives the panel the settings and the line under each field.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, Final

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .const import DOMAIN, LOGGER
from .core.set_meter import (
    MeterConfig,
    MeterHour,
    MismatchWatch,
    Reading,
    energy_issue,
    meter_power,
    meter_together,
    meter_week,
    power_check,
)

if TYPE_CHECKING:
    from .coordinator import SetCoordinator

CONF_SET_METER: Final = "meter"
CHECK_EVERY = timedelta(seconds=30)
HISTORY_CACHE_S: Final = 3600.0


def _reading(hass: HomeAssistant, entity: str | None) -> Reading | None:
    if not entity:
        return None
    state = hass.states.get(entity)
    if state is None:
        return None
    try:
        value: float | None = float(state.state)
    except (TypeError, ValueError):
        value = None
    return Reading(value, state.attributes.get("unit_of_measurement"), state.attributes.get("state_class"))


class SetMeters:
    """The meters of the sets: their settings, the live check and the mismatch log."""

    def __init__(self, hass: HomeAssistant, coordinators: dict[str, SetCoordinator], log_event: Callable[..., None]) -> None:
        self.hass = hass
        self.coordinators = coordinators
        self._log_event = log_event
        self.configs: dict[str, MeterConfig] = {}
        self.watches: dict[str, MismatchWatch] = {}
        self.last_mismatch: dict[str, dict[str, Any]] = {}
        """Per set the last ``set_meter_mismatch`` (for the diagnostics)."""
        self._history: dict[str, tuple[float, str | None]] = {}
        self._asking: set[str] = set()

    def load(self, key: str, data: Any) -> None:
        """The settings of set ``key`` from its subentry data (``meter``); None removes them."""
        cfg = MeterConfig.from_data(data)
        if cfg is None:
            self.configs.pop(key, None)
            self.watches.pop(key, None)
            return
        self.configs[key] = cfg
        self.watches.setdefault(key, MismatchWatch())

    def async_start(self) -> Callable[[], None]:
        return async_track_time_interval(self.hass, self._tick, CHECK_EVERY)

    def _set_power(self, key: str) -> float | None:
        coordinator = self.coordinators.get(key)
        report = coordinator.snapshot().report if coordinator is not None else None
        return None if report is None else float(report.battery_power_ac)

    def power(self, key: str) -> float | None:
        """The meter's W with the set's sign (+ charging); None without one or unreadable."""
        cfg = self.configs.get(key)
        if cfg is None or not cfg.has_power:
            return None
        read = {e: r for e in (cfg.power_entity, cfg.power_in_entity, cfg.power_out_entity) if e and (r := _reading(self.hass, e))}
        return meter_power(cfg, read)[0]

    @callback
    def _tick(self, _now: datetime) -> None:
        now = time.monotonic()
        for key, watch in self.watches.items():
            meter_w, set_w = self.power(key), self._set_power(key)
            if watch.update(meter_w, set_w, now) and meter_w is not None and set_w is not None:
                coordinator = self.coordinators.get(key)
                big = max(abs(meter_w), abs(set_w))
                entry = {
                    "set": coordinator.number if coordinator is not None else None,
                    "diff_w": round(meter_w - set_w),
                    "diff_pct": round(abs(meter_w - set_w) / big * 100) if big else 0,
                }
                self.last_mismatch[key] = {"at": dt_util.utcnow().isoformat(timespec="seconds"), **entry}
                self._log_event("set_meter_mismatch", **entry)
                LOGGER.info("Set %s: its meter and its report differ by %s W for 10 minutes", entry["set"], entry["diff_w"])

    def _history_since(self, entity: str | None) -> str | None:
        """The first month of the counter in HA's long-term statistics (cached; fetched in the background)."""
        if not entity:
            return None
        cached = self._history.get(entity)
        if (cached is None or time.monotonic() - cached[0] > HISTORY_CACHE_S) and entity not in self._asking:
            self._asking.add(entity)
            self.hass.async_create_task(self._ask_history(entity), "zephyr: meter history")
        return cached[1] if cached else None

    async def _ask_history(self, entity: str) -> None:
        since: str | None = None
        try:
            from homeassistant.components.recorder.statistics import statistics_during_period
            from homeassistant.helpers.recorder import get_instance

            rows = await get_instance(self.hass).async_add_executor_job(
                statistics_during_period,
                self.hass,
                dt_util.utcnow() - timedelta(days=400),
                None,
                {entity},
                "month",
                None,
                {"change"},
            )
            first = next(iter(rows.get(entity) or []), None)
            if first is not None:
                begin = first.get("start")
                moment = begin if isinstance(begin, datetime) else dt_util.utc_from_timestamp(float(begin or 0))
                since = dt_util.as_local(moment).date().isoformat()
        except Exception:  # no recorder: no history to show
            LOGGER.debug("No statistics of a set meter counter", exc_info=True)
        finally:
            self._asking.discard(entity)
        self._history[entity] = (time.monotonic(), since)

    def view(self, key: str) -> dict[str, Any] | None:
        """``meter`` of a set in ``zephyr/sets``: the settings and ``check`` per field (None: no meter)."""
        cfg = self.configs.get(key)
        if cfg is None:
            return None
        check: dict[str, Any] = {}
        if cfg.has_power:
            read = {e: r for e in (cfg.power_entity, cfg.power_in_entity, cfg.power_out_entity) if e and (r := _reading(self.hass, e))}
            meter_w, issue = meter_power(cfg, read)
            watch = self.watches.get(key)
            check["power"] = power_check(meter_w, issue, self._set_power(key), watch.since if watch else None, time.monotonic())
        for field, entity in (("energy_in", cfg.energy_in_entity), ("energy_out", cfg.energy_out_entity)):
            if entity:
                issue = energy_issue(_reading(self.hass, entity))
                check[field] = {"ok": issue is None, "history_since": self._history_since(entity), "issue": issue}
        return {**cfg.as_data(), "check": check}

    async def _hourly(self, entities: set[str], start: datetime, end: datetime) -> dict[str, dict[datetime, dict[str, Any]]]:
        """Hourly statistics rows per entity, by the hour's start (UTC)."""
        try:
            from homeassistant.components.recorder.statistics import statistics_during_period
            from homeassistant.helpers.recorder import get_instance

            rows = await get_instance(self.hass).async_add_executor_job(
                statistics_during_period, self.hass, start, end, entities, "hour", None, {"change", "mean"}
            )
        except Exception:
            LOGGER.debug("No hourly statistics for the set meters", exc_info=True)
            return {}
        out: dict[str, dict[datetime, dict[str, Any]]] = {}
        for entity, items in rows.items():
            for row in items:
                begin = row.get("start")
                moment = begin if isinstance(begin, datetime) else dt_util.utc_from_timestamp(float(begin or 0))
                out.setdefault(entity, {})[dt_util.as_utc(moment)] = dict(row)
        return out

    def _set_entity(self, key: str, suffix: str) -> str | None:
        from homeassistant.helpers import entity_registry as er

        coordinator = self.coordinators.get(key)
        if coordinator is None:
            return None
        return er.async_get(self.hass).async_get_entity_id("sensor", DOMAIN, f"{coordinator.serial}_{suffix}")

    async def async_week(self, start: datetime, end: datetime) -> dict[str, Any]:
        """OPDRACHT-ac-meter-per-set §C: per set the efficiency from its report and from its meter,
        and the stand-by; ``together`` over the sets with a meter. From HA's hourly statistics."""
        wanted: dict[str, tuple[str | None, str | None, str | None, str | None]] = {}
        for key in self.coordinators:
            cfg = self.configs.get(key)
            energy = (cfg.energy_in_entity, cfg.energy_out_entity) if cfg is not None and cfg.has_energy else (None, None)
            wanted[key] = (*energy, self._set_entity(key, "state_of_charge"), self._set_entity(key, "power"))
        entities = {e for row in wanted.values() for e in row if e}
        rows = await self._hourly(entities, start, end) if entities else {}
        tz = dt_util.get_default_time_zone()
        sets: dict[str, dict[str, Any]] = {}
        for key, (e_in, e_out, soc, power) in wanted.items():
            starts = sorted({moment for e in (e_in, e_out, soc, power) if e for moment in rows.get(e, {})})

            def value(entity: str | None, moment: datetime, field: str) -> float | None:
                row = rows.get(entity or "", {}).get(moment)
                raw = row.get(field) if row else None
                return None if raw is None else float(raw)

            hours = [
                MeterHour(
                    start=moment,
                    meter_in=value(e_in, moment, "change"),
                    meter_out=value(e_out, moment, "change"),
                    soc=value(soc, moment, "mean"),
                    set_w=value(power, moment, "mean"),
                )
                for moment in starts
            ]
            coordinator = self.coordinators[key]
            capacity = coordinator.snapshot().capacity_kwh or None
            week = meter_week(hours, capacity, lambda m: m.astimezone(tz).date())
            sets[key] = {"id": key, "number": coordinator.number, "name": coordinator.name_own, "meter": key in self.configs, **week}
        metered = [s for s in sets.values() if s["meter"]]
        return {
            "sets": sets,
            "together": meter_together(metered),
            "together_days": max((s["efficiency_meter_days"] or 0 for s in metered), default=0) or None,
            "meter_sets": len(metered),
        }

    def diagnostics(self) -> dict[str, Any]:
        """Per set number (B18: no entity names)."""
        out: dict[str, Any] = {}
        for key, cfg in self.configs.items():
            coordinator = self.coordinators.get(key)
            watch = self.watches.get(key)
            out[str(coordinator.number if coordinator is not None else key)] = {
                **cfg.diagnostics(),
                "meter_check": {
                    "mismatch_for_s": None if watch is None or watch.since is None else round(time.monotonic() - watch.since),
                    "last": self.last_mismatch.get(key),
                },
            }
        return out
