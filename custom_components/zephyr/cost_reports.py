"""Cost log: reading, savings before the log, export, plan check, own use and diagnostics.

Part of ``CostRecorder`` (cost_recorder.py), split off without a change in behaviour (audit §4).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    LOGGER,
)
from .core import plan_check
from .core.costs import (
    Summary,
    summarize,
    suspect_solar,
    to_csv,
)
from .core.energy_counters import ETA_IN, ETA_OUT

if TYPE_CHECKING:
    pass

from .cost_recorder_base import CostRecorderBase

FIRST_DAY_MIN_QUARTERS: Final = 48
"""A first measured day with fewer quarters (the cost log began late that day) is worked out per
hour by the backfill instead."""


DIAG_DAYS = 30
"""27-12: the day parts of the diagnostics go back this many days (was 7)."""

HINDSIGHT_S = 60
"""The hindsight plan may take this long (slow systems): then it is left out for that day."""


class ReportsMixin(CostRecorderBase):
    def period(self, name: str) -> tuple[date, date]:
        today = dt_util.now().date()
        if name == "today":
            return today, today
        if name == "month":
            return today.replace(day=1), today
        return today.replace(month=1, day=1), today

    def summary(self, name: str) -> Summary:
        if name not in self._summaries:
            first, last = self.period(name)
            self._summaries[name] = summarize(self.days, first, last, self.tariffs.tariffs_for(first))
        return self._summaries[name]

    async def async_records(self, first: date, last: date) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for month in sorted(self.months):
            if month < first.strftime("%Y-%m") or month > last.strftime("%Y-%m"):
                continue
            if month == self.current_month:
                quarters = self.current
            else:
                quarters = list((await self._month_store(month).async_load() or {}).get("quarters") or [])
            for record in quarters:
                day = dt_util.as_local(datetime.fromisoformat(record["start"])).date()
                if first <= day <= last:
                    out.append(record)
        return out

    @property
    def measured_since(self) -> str | None:
        """First day the cost log measured itself (not worked out afterwards)."""
        measured = [k for k, v in self.days.items() if v.get("source") is None]
        return min(measured) if measured else None

    async def async_backfill(
        self,
        first: date,
        charge_entity: str,
        discharge_entity: str,
        solar_entities: list[str],
        price_entity: str | None,
        soc_entity: str | None = None,
        capacity_kwh: float | None = None,
    ) -> dict[str, Any]:
        """Work out the days from ``first`` up to the cost log again from hourly statistics (replaces an earlier run)."""
        from .core.backfill import PRICE_ENERGYZERO, SOURCE_HOURLY, backfill_days, series_to_hours
        from .planner_const import hourly_statistics

        tz = dt_util.get_default_time_zone()
        self._restore_replaced()
        since = self.measured_since
        end_day = date.fromisoformat(since) if since else dt_util.now().date()
        # The first measured day mostly before the cost log began (installed late that day): it is
        # worked out per hour too and stands in for it (the measured day is kept to put back).
        short = (
            since is not None
            and since < dt_util.now().date().isoformat()  # today is still being counted
            and int(self.days[since].get("quarters") or 0) < FIRST_DAY_MIN_QUARTERS
        )
        if short:
            end_day += timedelta(days=1)
        if first >= end_day:
            return {"days": 0, "hours": 0, "skipped": 0, "priced_hours": 0, "first": None, "last": None}
        start = datetime.combine(first, datetime.min.time(), tz)
        end = datetime.combine(end_day, datetime.min.time(), tz)
        counters = [*self.import_counters, *self.export_counters, charge_entity, discharge_entity]
        from_sensor = price_entity if price_entity and price_entity != PRICE_ENERGYZERO else None
        ids = [*counters, *solar_entities, *([from_sensor] if from_sensor else [])]
        if soc_entity and capacity_kwh:
            ids.append(soc_entity)
        stats = await hourly_statistics(self.hass, start, end, list(dict.fromkeys(ids)))

        series: dict[str, dict[datetime, float]] = {}
        for entity in ids:
            field = "mean" if entity in (price_entity, soc_entity) else "change"
            rows: dict[datetime, float] = {}
            for row in stats.get(entity, []):
                value, begin = row.get(field), row.get("start")
                if value is None or begin is None:
                    continue
                moment = begin if isinstance(begin, datetime) else datetime.fromtimestamp(float(begin), UTC)
                rows[dt_util.as_utc(moment)] = float(value)
            series[entity] = rows
        failed_days = 0
        if price_entity == PRICE_ENERGYZERO:
            series[PRICE_ENERGYZERO], failed_days = await self._energyzero(first, end_day, tz)

        starts = []
        t = dt_util.as_utc(start)
        while t < dt_util.as_utc(end):
            starts.append(t)
            t += timedelta(hours=1)
        hours = series_to_hours(
            starts,
            series,
            self.import_counters,
            self.export_counters,
            lambda moment: series[charge_entity].get(moment),
            lambda moment: series[discharge_entity].get(moment),
            solar_entities,
            price_entity,
            (lambda moment: None if (soc := series[soc_entity].get(moment)) is None else soc / 100 * capacity_kwh)
            if soc_entity and capacity_kwh
            else None,
        )
        result = backfill_days(hours, self.tariffs.tariffs_for, tz)
        self.backfill_entities = {"charge_entity": charge_entity, "discharge_entity": discharge_entity}
        # The battery counters now known: fill quarters without data from their statistics.
        await self._recompute_all()
        self.days = {k: v for k, v in self.days.items() if v.get("source") != SOURCE_HOURLY}
        for key, day in result.days.items():
            if since is None or key < since:
                self.days[key] = day
            elif short and key == since:
                self.days[key] = {**day, "replaced": self.days[key]}
        self._summaries.clear()
        await self._main.async_save(self._main_data())
        keys = sorted(result.days)
        return {
            "days": len(keys),
            "hours": result.hours,
            "skipped": result.skipped,
            "priced_hours": sum(1 for h in hours if h.market is not None and h.import_kwh is not None),
            "first": keys[0] if keys else None,
            "last": keys[-1] if keys else None,
            "price_failed_days": failed_days,
        }

    async def _energyzero(self, first: date, end_day: date, tz: Any) -> tuple[dict[datetime, float], int]:
        """Market prices per hour from EnergyZero, one request per day (small, and one bad day does not stop the rest)."""
        import aiohttp
        from homeassistant.helpers.aiohttp_client import async_get_clientsession

        from .core.backfill import ENERGYZERO_URL, energyzero_params, energyzero_prices

        session = async_get_clientsession(self.hass)
        prices: dict[datetime, float] = {}
        failed = 0
        day = first
        while day < end_day:
            start = datetime.combine(day, datetime.min.time(), tz)
            stop = datetime.combine(day + timedelta(days=1), datetime.min.time(), tz) - timedelta(milliseconds=1)
            try:
                async with session.get(
                    ENERGYZERO_URL, params=energyzero_params(start, stop), timeout=aiohttp.ClientTimeout(total=20)
                ) as response:
                    response.raise_for_status()
                    found = energyzero_prices(await response.json(content_type=None))
            except (aiohttp.ClientError, TimeoutError, ValueError) as err:
                LOGGER.warning("EnergyZero prices for %s not available: %s", day, err)
                found = {}
            if not found:
                failed += 1
            prices.update(found)
            day += timedelta(days=1)
        return prices, failed

    def _restore_replaced(self) -> None:
        """A first measured day that a day per hour stood in for gets its measured quarters back."""
        for key, day in list(self.days.items()):
            if isinstance(day.get("replaced"), dict):
                self.days[key] = day["replaced"]

    async def async_clear_backfill(self) -> int:
        """Remove the days worked out afterwards."""
        from .core.backfill import SOURCE_HOURLY

        self._restore_replaced()
        before = len(self.days)
        self.days = {k: v for k, v in self.days.items() if v.get("source") != SOURCE_HOURLY}
        self._summaries.clear()
        await self._main.async_save(self._main_data())
        return before - len(self.days)

    async def async_export(self, first: date, last: date) -> dict[str, Any]:
        records = await self.async_records(first, last)
        path = Path(self.hass.config.path(DOMAIN, f"costs_{first.isoformat()}_{last.isoformat()}.csv"))
        text = to_csv(records)

        def write() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

        await self.hass.async_add_executor_job(write)
        return {"path": str(path), "rows": len(records)}

    def plan_check(self, days: int = 14) -> dict[str, Any]:
        """Plan against reality (B38) for the last ``days`` local days, today included."""
        today = dt_util.now().date()
        items = plan_check.checks(self.days, today - timedelta(days=days - 1), today)
        use = self.runtime.temperature_use
        if use is not None and use.enabled:
            for item in items:  # the consumers on the outdoor temperature (OPDRACHT-verbruikers-temperatuur 5)
                consumers = use.day_check(item["date"])
                if consumers:
                    item["consumers"] = consumers
        past: list[Mapping[str, Any]] = [i for i in items if i["date"] < today.isoformat()]
        summary = plan_check.summary(past)
        per_consumer = plan_check.consumer_summary(past)
        if per_consumer:
            summary["consumers"] = per_consumer
            assert use is not None
            # The user's own names for the panel (not in the repo, only at runtime).
            # #677: the own name or None (named by its kind, ``consumer_kinds``); never the id.
            summary["consumer_names"] = {c.id: c.name or None for c in use.consumers if c.id in per_consumer}
            summary["consumer_kinds"] = {c.id: c.kind for c in use.consumers if c.id in per_consumer}
        return {"days": items, "summary": summary}

    def _fill_by_day(self, count: int) -> dict[str, dict[str, Any]]:
        """Per day: quarters measured, estimated and missing, by cause and method, and the kWh added."""
        out: dict[str, dict[str, Any]] = {}
        for key in sorted(self.days)[-count:]:
            day = self.days[key]
            quarters = int(day.get("quarters", 0))
            estimated, missing = int(day.get("estimated", 0)), int(day.get("incomplete", 0))
            out[key] = {
                "measured": quarters - estimated - missing,
                "estimated": estimated,
                "missing": missing,
                "without_price": int(day.get("no_price", 0)),
                "price_interpolated": int(day.get("price_interpolated", 0)),
                "causes": {k[6:]: v for k, v in day.items() if k.startswith("cause_")},
                "methods": {k[7:]: v for k, v in day.items() if k.startswith("method_")},
                "filled_kwh": {k[7:]: round(v, 3) for k, v in day.items() if k.startswith("filled_")},
            }
        return out

    def _add_twin(self, record: dict[str, Any]) -> None:
        """In shadow mode what ZEPHYR's twin did this quarter (grid import/export, SOC), so plan
        against reality compares the plan with ZEPHYR and not with the system that drives the sets."""
        control = self.runtime.control
        summary = control.engine.twin_summary() if control is not None and control.shadow else None
        if summary is None:
            self._twin_wh = None
            return
        now = (summary["import_wh_zephyr"], summary["export_wh_zephyr"])
        before, self._twin_wh = self._twin_wh, now
        if before is None:
            return  # the first quarter in shadow mode: no start to count from
        twin_soc = control.engine.twin_soc() if control is not None else None
        record["twin"] = {
            "import_kwh": round(max(now[0] - before[0], 0.0) / 1000, 4),
            "export_kwh": round(max(now[1] - before[1], 0.0) / 1000, 4),
            "soc": None if twin_soc is None else round(twin_soc, 1),
        }

    def _etas(self) -> tuple[float, float]:
        eta_in, eta_out = ETA_IN, ETA_OUT  # audit #4: the same default as the planner
        planner = self.runtime.planner
        battery = (planner.inputs or {}).get("battery") if planner is not None else None
        if isinstance(battery, Mapping):
            eta_in, eta_out = float(battery.get("eta_in", eta_in)), float(battery.get("eta_out", eta_out))
        return eta_in, eta_out

    def energy_balance(self, days: int = 7) -> list[dict[str, Any]]:
        """Per day: charged × η − delivered − the own use against the change of the battery's energy (diagnostics)."""
        from .core.cost_checks import energy_balance

        tz = dt_util.get_default_time_zone()
        first = (dt_util.now().date() - timedelta(days=days - 1)).isoformat()
        records = [r for r in self.current if dt_util.as_local(datetime.fromisoformat(r["start"])).date().isoformat() >= first]
        totals = self.runtime.totals()
        eta_in, eta_out = self._etas()
        min_soc, max_soc = self._soc_bounds()
        return energy_balance(records, totals.capacity_kwh, eta_in, eta_out, tz, self.self_use_w()[0], min_soc, max_soc)

    def _soc_bounds(self) -> tuple[float, float]:
        control = self.runtime.control
        if control is None:
            return 10.0, 100.0
        return control.engine.settings.min_soc, control.engine.settings.max_soc

    async def _on_hindsight(self, _now: Any = None) -> None:
        await self.async_hindsight(dt_util.now().date() - timedelta(days=1))

    async def async_hindsight(self, day: date) -> dict[str, Any] | None:
        """Plan ``day`` again with what was measured (``core.hindsight``) and keep the measured and
        optimal costs and the regret in its day total (``hindsight_*``). At most ``HINDSIGHT_S``."""
        import asyncio

        from .core.hindsight import hindsight

        planner = self.runtime.planner
        total = self.days.get(day.isoformat())
        if planner is None or total is None:
            return None
        battery = planner._battery()
        if battery is None:
            return None
        records = sorted(await self.async_records(day, day), key=lambda r: r["start"])
        try:
            result = await asyncio.wait_for(
                self.hass.async_add_executor_job(
                    hindsight, records, battery.battery(), planner.settings, battery.min_soc, battery.capacity_kwh
                ),
                HINDSIGHT_S,
            )
        except Exception:  # a nice-to-have: never in the way
            LOGGER.debug("Hindsight plan of %s failed", day, exc_info=True)
            return None
        if result is None:
            return None
        total["hindsight_actual"], total["hindsight_optimal"], total["hindsight_regret"] = (
            result["actual"],
            result["optimal"],
            result["regret"],
        )
        self._main.async_delay_save(self._main_data, 30)
        for listener in list(self._listeners):
            listener()
        return result

    async def async_estimate_self_use(self) -> None:
        """§3.4: the own use between anchors (full or empty), else over days; once a day."""
        from .core.cost_checks import energy_balance
        from .core.self_use_estimate import IDLE_DAYS, anchor_periods, estimate, idle_periods

        today = dt_util.now().date()
        self._self_use_day = today
        try:
            records = await self.async_records(today - timedelta(days=28), today - timedelta(days=1))
            records = sorted(records, key=lambda r: r["start"])
            capacity = self.runtime.totals().capacity_kwh
            eta_in, eta_out = self._etas()
            min_soc, max_soc = self._soc_bounds()
            periods = anchor_periods(records, capacity, eta_in, eta_out, min_soc, max_soc)
            idle = idle_periods([r for r in records if r["start"] >= (today - timedelta(days=IDLE_DAYS)).isoformat()], capacity, min_soc)
            recent = [r for r in records if r["start"] >= (today - timedelta(days=14)).isoformat()]
            balance = energy_balance(recent, capacity, eta_in, eta_out, dt_util.get_default_time_zone(), 0.0, min_soc, max_soc)
            window_start = (today - timedelta(days=28)).isoformat()
            # the first day with data, as a local day (the balance days are local)
            first = dt_util.as_local(datetime.fromisoformat(records[0]["start"])).date().isoformat() if records else None
            first_day = first if first is not None and first > window_start else None
            previous = self._self_use_previous
            self.self_use = estimate(
                balance,
                periods,
                previous.get("w"),
                first_day=first_day,
                previous_day=previous.get("day"),
                today=today.isoformat(),
                idle=idle,
            )
            if self.self_use.get("estimated_w") is not None and previous.get("day") != today.isoformat():
                self._self_use_previous = {"w": self.self_use["estimated_w"], "day": today.isoformat()}
                self._main.async_delay_save(self._main_data, 30)
        except Exception:
            LOGGER.debug("Own use from the energy balance failed", exc_info=True)
            return
        try:
            self._estimate_soc_efficiency(recent, capacity, min_soc, max_soc, first_day)
        except Exception:
            LOGGER.debug("Efficiency from the SOC failed", exc_info=True)

    def _estimate_soc_efficiency(
        self, records: list[dict[str, Any]], capacity: float | None, min_soc: float, max_soc: float, first_day: str | None
    ) -> None:
        """OPDRACHT-planner-rendement-celverlies: what the SOC really does against the learned
        efficiency, with the own use taken off (the planner has that apart)."""
        from .core.cost_checks import energy_balance
        from .core.energy_counters import effective_eta
        from .core.soc_efficiency import soc_correction

        energy = self.runtime.energy
        counters = list(energy.counters.sets.values()) if energy is not None else []
        # The learned efficiency, not the corrected one the planner uses: the factor is relative to it.
        eta_in, eta_out = effective_eta(counters, "in"), effective_eta(counters, "out")
        tz = dt_util.get_default_time_zone()
        balance = energy_balance(records, capacity, eta_in, eta_out, tz, self.self_use_w()[0], min_soc, max_soc)
        self.soc_efficiency = soc_correction(balance, eta_in, eta_out, capacity, first_day) | {
            "learned_in": round(eta_in, 4),
            "learned_out": round(eta_out, 4),
        }

    def self_use_w(self) -> tuple[float, str]:
        """The set's constant own use (W) for the planner and the balance, and where it comes from:
        a valid measurement, else the estimate, else 0 (§3.2.3)."""
        from .core.self_use_estimate import MAX_W

        control = self.runtime.control
        last = control.self_use_last if control is not None else None
        if isinstance(last, Mapping) and last.get("complete"):
            measured = [s.get("standby_w") for s in (last.get("sets") or {}).values()]
            total = sum(float(w) for w in measured if w is not None)
            if total > 0:
                return min(total, MAX_W), "measured"
        estimated = self.self_use.get("estimated_w")
        if estimated is not None:
            return float(estimated), "estimated"
        model = self.model_standby_w()
        if model > 0:
            return min(model, MAX_W), "model"  # until measured or learned: what the model is known to use
        return 0.0, "none"

    def model_standby_w(self) -> float:
        """The own use at rest of the sets' models (W, summed; 0 for a model without a known value)."""
        from .core.device_table import model_info

        total = 0.0
        for coordinator in self.runtime.coordinators.values():
            info = model_info(coordinator.product or "")
            if info is not None and info.standby_w:
                total += info.standby_w
        return total

    async def async_price_check(self, days: int = 2) -> dict[str, Any]:
        """Quarter prices of the last days against EnergyZero's hour prices (diagnostics)."""
        from .core.cost_checks import price_check

        tz = dt_util.get_default_time_zone()
        today = dt_util.now().date()
        first = today - timedelta(days=days - 1)
        records = [r for r in self.current if dt_util.as_local(datetime.fromisoformat(r["start"])).date() >= first]
        key = f"check@{dt_util.utcnow().strftime('%Y-%m-%dT%H')}"
        if key not in self._ez_cache:
            self._ez_cache = {k: v for k, v in self._ez_cache.items() if not k.startswith("check@")}
            self._ez_cache[key], _failed = await self._energyzero(first, today + timedelta(days=1), tz)
        hourly = self._ez_cache[key]
        return {"hours_compared": len(hourly), "deviations": price_check(records, hourly)}

    def diagnostics(self) -> dict[str, Any]:
        return {
            "tariffs": self.tariffs.diagnostics(),
            "price_entity": self.price_entity,
            "solar_counters": len(self.solar_entities),
            "import_counters": self.import_counters,
            "export_counters": self.export_counters,
            "open_quarter": None if self.open_start is None else self.open_start.isoformat(),
            "open_market": self.open_market,
            "pools": self.pools.as_dict(),
            "days_stored": len(self.days),
            "months_stored": self.months,
            "today": self.summary("today").as_dict(),
            "month": self.summary("month").as_dict(),
            "last_quarters": self.current[-8:],
            "gap_corrections": self._corrections_log[-10:],
            "fill_by_day": self._fill_by_day(DIAG_DAYS),
            "energy_balance": self.energy_balance(DIAG_DAYS),
            "self_use": {**self.self_use, "used_w": self.self_use_w()[0], "source": self.self_use_w()[1]},
            "soc_efficiency": self.soc_efficiency,
            "missed_quarters": self._gap_log[-10:],
            "counter_glitches": list(self.counter_glitches),
            "counter_resets": list(self.counter_resets),
            "price_check": self.price_check,
            "prices_replaced": list(self.prices_replaced),
            "history_filled": self.repaired,
            "repairs": list(self.repairs),
            "confirmed_days": list(self.confirmed_days),
            "last_closed": None if self.last_closed is None else self.last_closed.isoformat(),
            "plan_check": self.plan_check(DIAG_DAYS),
            "against_meter": self.against_meter(),
        }

    def against_meter(self) -> dict[str, Any]:
        """Per hour of the last 24 h and per day of the last 7: the battery against the meter (§3.1)."""
        cutoff = (dt_util.utcnow() - timedelta(hours=24)).isoformat()
        hours: dict[str, dict[str, float]] = {}
        for record in self.current[-200:]:
            if str(record.get("start", "")) < cutoff or record.get("export_while_discharging_kwh") is None:
                continue
            hour = dt_util.as_local(datetime.fromisoformat(record["start"])).strftime("%Y-%m-%d %H:00")
            item = hours.setdefault(hour, {"export_while_discharging_kwh": 0.0, "import_while_charging_kwh": 0.0})
            for name in item:
                item[name] = round(item[name] + float(record.get(name) or 0.0), 4)
        days = {
            day: {name: total[name] for name in ("export_while_discharging_kwh", "import_while_charging_kwh") if name in total}
            for day, total in sorted(self.days.items())[-7:]
        }
        return {"hours": hours, "days": {d: v for d, v in days.items() if v}}

    def export_days(self, days: int) -> tuple[int, float]:
        """(days with a total, kWh exported) over the last ``days`` closed days (29-12: does this
        connection feed in at all?)."""
        first = (dt_util.now().date() - timedelta(days=days)).isoformat()
        today = dt_util.now().date().isoformat()
        recent = [v for day, v in self.days.items() if first <= day < today]
        return len(recent), sum(float(v.get("export_kwh") or 0.0) for v in recent)

    def export_since(self, start: date) -> float:
        """kWh exported (grid meter) from ``start`` through the last closed quarter (core 0.14: the
        solar bonus cap counts all export of the counting year)."""
        first = start.isoformat()
        return sum(float(v.get("export_kwh") or 0.0) for day, v in self.days.items() if day >= first)

    def bonus_since(self, start: date) -> float:
        """€ of solar bonus received from ``start`` through the last closed quarter (core 0.15: a
        cap in euros). Days from before 0.8.5xx have only the bonus on solar export: that one."""
        first = start.isoformat()
        return sum(float(v.get("bonus_value", v.get("solar_bonus_value")) or 0.0) for day, v in self.days.items() if day >= first)

    def suspect_solar_days(self) -> list[dict[str, Any]]:
        """OPDRACHT-teller-dag-corrigeren §3: days of the last 30 whose solar cannot be right (a
        counter jump, not sun); see ``suspect_solar`` for the rules."""
        solar = {day: float(v.get("solar_kwh") or 0.0) for day, v in self.days.items() if v.get("solar_kwh") is not None}
        recorder = self.runtime.solar
        forecast: dict[str, float] = {}
        if recorder is not None:
            for day, item in recorder.history.days.items():
                total = (item.get("forecast") or {}).get("total_kwh")
                if isinstance(total, int | float):
                    forecast[day] = float(total)
        return suspect_solar(solar, forecast, self.confirmed_days)
