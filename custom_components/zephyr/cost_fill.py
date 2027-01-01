"""Cost log: filling missed or incomplete quarters and repairing counters (OPDRACHT-onvolledige-kwartieren).

Part of ``CostRecorder`` (cost_recorder.py), split off without a change in behaviour (audit §4).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.sun import is_up
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    LOGGER,
)
from .core.cost_repair import ESTIMATE_DAYS, estimate_quarters, hourly_totals, quarters_from_statistics, remove_jumps
from .core.costs import (
    COUNTER_EPS_KWH,
    MAX_COUNTER_QUARTER_KWH,
    QUARTER_SECONDS,
    QuarterInput,
    add_to_day,
    counter_delta,
    evaluate,
    quarter_status,
)
from .core.quarter_fill import (
    FULL_SHARE,
    Part,
    QuarterFill,
    fill_gap,
    fill_part,
    history_mean,
    interpolate,
    neighbour_value,
    scale_to,
)
from .core.tariff_table import billed_market
from .cost_offloop import async_reevaluate
from .prices import price_state

if TYPE_CHECKING:
    pass

from .cost_const import MAX_GAP_QUARTERS, _counter_kwh, _days_in_month, _month_key, market_price, quarter_floor
from .cost_recorder_base import CostRecorderBase


class FillMixin(CostRecorderBase):
    async def _add_solar_values(self) -> None:
        """Once: the solar savings split (direct, export, bonus) for the stored quarters, from
        their stored prices and kWh; the day totals get the sums (OPDRACHT-besparing-zon)."""
        from .core.costs import SOLAR_VALUE_FIELDS

        added = 0
        for month in sorted(self.months):
            quarters = (
                self.current
                if month == self.current_month
                else list((await self._month_store(month).async_load() or {}).get("quarters") or [])
            )
            changed = False
            for record in quarters:
                if record.get("cost_no_solar") is None or "solar_direct_value" in record:
                    continue
                buy, sell, market = record.get("buy"), record.get("sell"), record.get("market")
                if buy is None or sell is None or market is None:
                    continue
                local = dt_util.as_local(datetime.fromisoformat(record["start"])).date()
                tariffs = self.tariffs.tariffs_for(local)
                exp_nb = float(record.get("export_no_battery_kwh") or 0.0)
                values = {
                    "solar_direct_value": round(float(record.get("solar_direct_kwh") or 0.0) * float(buy), 5),
                    "solar_export_value": round(exp_nb * float(sell), 5),
                    "solar_bonus_value": round(
                        exp_nb * tariffs.bonus(float(market), bool(record.get("daylight")), datetime.fromisoformat(record["start"])), 5
                    ),
                }
                record.update(values)
                day = self.days.get(local.isoformat())
                if day is not None and day.get("source") is None:
                    for name in SOLAR_VALUE_FIELDS:
                        day[name] = round(day.get(name, 0.0) + values[name], 5)
                changed = True
                added += 1
            if changed and month != self.current_month:
                await self._month_store(month).async_save({"quarters": quarters})
        if added:
            self._summaries.clear()
            LOGGER.info("Cost log: solar savings split added to %d stored quarters", added)

    async def async_sets_solar_back(self) -> int:
        """OPDRACHT-zon-van-sets-zonder-externe-teller S1, once: without a solar counter, the stored
        quarters without solar whose battery came from the own counters get the sets' solar from
        the statistics of ``sensor.zephyr_solar_energy`` (5 minutes, else the hour ÷ 4) and are
        evaluated again; the days are built again from the first one. Returns the count."""
        if self.price_check.get("sets_solar") or not self.solar_from_sets():
            return 0
        months = sorted({*self.months, *([self.current_month] if self.current_month else [])})
        series: list[tuple[str, list[dict[str, Any]]]] = []
        for month in months:
            records = (
                self.current
                if month == self.current_month
                else list((await self._month_store(month).async_load() or {}).get("quarters") or [])
            )
            series.append((month, records))
        wanted = [
            r
            for _, records in series
            for r in records
            if r.get("solar_kwh") is None and r.get("battery_source") == "counters" and "pools" in r
        ]
        filled = 0
        if wanted:
            first = dt_util.as_utc(datetime.fromisoformat(wanted[0]["start"]))
            last = dt_util.as_utc(datetime.fromisoformat(wanted[-1]["start"]))
            entity = "sensor.zephyr_solar_energy"
            fine, hourly = await self._statistic_rows([entity], first, last)
            per5 = {t: v for t, v in fine.get(entity, [])}
            per_hour = {t: v for t, v in hourly.get(entity, [])}
            tz = dt_util.get_default_time_zone()
            now = dt_util.utcnow().isoformat(timespec="seconds")
            for month, records in series:
                corrections: dict[str, dict[str, float]] = {}
                for record in records:
                    if record.get("solar_kwh") is not None or record.get("battery_source") != "counters" or "pools" not in record:
                        continue
                    start = dt_util.as_utc(datetime.fromisoformat(record["start"]))
                    steps = [start + timedelta(minutes=5 * i) for i in range(3)]
                    if all(t in per5 for t in steps):
                        kwh = sum(max(per5[t], 0.0) for t in steps)
                    elif start.replace(minute=0) in per_hour:
                        kwh = max(per_hour[start.replace(minute=0)], 0.0) / 4
                    else:
                        continue
                    corrections[record["start"]] = {"solar_from_sets": round(kwh, 4)}
                if not corrections:
                    continue
                result = await async_reevaluate(self.hass, records, corrections, self.tariffs.tariffs_for, _days_in_month, tz, now)
                if result is None:
                    continue
                first_day = dt_util.as_local(datetime.fromisoformat(min(corrections))).date().isoformat()
                for record in records:
                    if record["start"] in corrections:
                        record["solar_basis"] = "sets"
                        record["solar_set_kwh"] = corrections[record["start"]]["solar_from_sets"]
                        filled += 1
                built: dict[str, dict[str, Any]] = {}
                for record in records:
                    add_to_day(built.setdefault(dt_util.as_local(datetime.fromisoformat(record["start"])).date().isoformat(), {}), record)
                self.days.update({k: v for k, v in built.items() if k >= first_day and self.days.get(k, {}).get("source") is None})
                if month == self.current_month:
                    self.pools = result[0]
                    self._save_month(month, records)
                else:
                    await self._month_store(month).async_save({"quarters": records})
        self.price_check = {**self.price_check, "sets_solar": True, "sets_solar_filled": filled}
        self._main.async_delay_save(self._main_data, 30)
        if filled:
            self._summaries.clear()
            LOGGER.info("Cost log: the sets' solar added to %d stored quarters (no solar counter)", filled)
            for listener in list(self._listeners):
                listener()
        return filled

    async def _repair_older_months(self) -> None:
        """Once: the months before the current one, filled like the current month (0.8.89). Each
        month is evaluated again on its own; the pools of the current month are not touched."""
        done: dict[str, Any] = {}
        for month in sorted(self.months):
            if month == self.current_month:
                continue
            store = self._month_store(month)
            quarters = list((await store.async_load() or {}).get("quarters") or [])
            result = await self._repair_history(quarters, current=False)
            if result is not None:
                await store.async_save({"quarters": quarters})
                done[month] = result
        if done:
            self.repaired = {**(self.repaired or {}), "older_months": done}

    async def _repair_counter_jumps(self) -> None:
        """Once (0.8.102): quarters with an impossible counter value (a counter that dropped and
        came back counted its whole reading, OPDRACHT-teller-sprong) get the mean of their
        neighbours, estimated; each month is evaluated again from the first one touched."""
        done: dict[str, Any] = {}
        months = {*self.months, *([self.current_month] if self.current_month else [])}
        for month in sorted(months):
            current = month == self.current_month
            if current:
                quarters = self.current
            else:
                store = self._month_store(month)
                quarters = list((await store.async_load() or {}).get("quarters") or [])
            count = await self._fix_counter_jumps(quarters, current)
            if count:
                done[month] = count
                if not current:
                    await store.async_save({"quarters": quarters})
        if done:
            self.repaired = {**(self.repaired or {}), "counter_jumps": done}
            LOGGER.warning("Cost log: %d quarters with a counter jump repaired", sum(done.values()))

    async def _fix_counter_jumps(self, records: list[dict[str, Any]], current: bool) -> int:
        """Change ``records`` in place; returns the number of quarters repaired."""
        flows = {"import_kwh": "import", "export_kwh": "export", "solar_ext_kwh": "solar"}
        corrections: dict[str, dict[str, float]] = {}
        ext_new: dict[str, float] = {}
        for index, record in enumerate(records):
            for flow, key in flows.items():
                value = record.get(flow)
                if value is None or float(value) <= MAX_COUNTER_QUARTER_KWH:
                    continue
                around = [
                    float(r[flow])
                    for r in (records[index - 1] if index else None, records[index + 1] if index + 1 < len(records) else None)
                    if r is not None and r.get(flow) is not None and float(r[flow]) <= MAX_COUNTER_QUARTER_KWH
                ]
                new = sum(around) / len(around) if around else 0.0
                corrections.setdefault(record["start"], {})[key] = new - float(value)
                if flow == "solar_ext_kwh":
                    ext_new[record["start"]] = new
        if not corrections:
            return 0
        await self._apply_counter_values(
            records, corrections, {start: {"solar_ext_kwh": v} for start, v in ext_new.items()}, current, "counter_jump"
        )
        return len(corrections)

    async def _apply_counter_values(
        self,
        records: list[dict[str, Any]],
        corrections: Mapping[str, Mapping[str, float]],
        values: Mapping[str, Mapping[str, float]],
        current: bool,
        cause: str,
        days: Iterable[str] = (),
    ) -> None:
        """Evaluate ``records`` (one month) again with ``corrections`` (extra kWh per quarter start
        and flow key), set the new counter ``values`` per quarter start and rebuild the days touched.
        ``days``: local days rebuilt even when they hold a source of their own (a repair)."""
        flows = {"import_kwh": "import", "export_kwh": "export", "solar_ext_kwh": "solar"}
        tz = dt_util.get_default_time_zone()
        now = dt_util.utcnow().isoformat(timespec="seconds")
        result = await async_reevaluate(self.hass, records, corrections, self.tariffs.tariffs_for, _days_in_month, tz, now)
        if result is None:
            # Quarters from before the inputs were kept (0.8.31): set the energy itself at least.
            names = {key: flow for flow, key in flows.items()}
            for record in records:
                for key, extra in corrections.get(record["start"], {}).items():
                    if record.get(names[key]) is None:
                        continue
                    record[names[key]] = round(float(record[names[key]]) + extra, 4)
                    if key == "solar" and record.get("solar_kwh") is not None:
                        record["solar_kwh"] = round(float(record["solar_kwh"]) + extra, 4)
                if record["start"] in corrections:
                    record["estimated"] = True
        for record in records:
            start = record["start"]
            if start not in corrections and start not in values:
                continue
            for flow, value in values.get(start, {}).items():
                record[flow] = round(value, 4)
            record["fill_causes"] = sorted({*(record.get("fill_causes") or []), cause})
        if current and result is not None:
            self.pools = result[0]
        rebuilt: dict[str, dict[str, Any]] = {}
        for record in records:
            add_to_day(rebuilt.setdefault(dt_util.as_local(datetime.fromisoformat(record["start"])).date().isoformat(), {}), record)
        touched = {dt_util.as_local(datetime.fromisoformat(start)).date().isoformat() for start in (*corrections, *values)}
        forced = set(days)
        self.days.update({k: v for k, v in rebuilt.items() if k in touched and (k in forced or self.days.get(k, {}).get("source") is None)})
        self._summaries.clear()

    async def async_confirm_day(self, day: date) -> dict[str, Any]:
        """OPDRACHT-teller-dag-corrigeren (vervolg): *Klopt, niet meer melden*. The day is no longer
        reported as suspect and counts as an ordinary day for the days after it."""
        key = day.isoformat()
        if key not in self.days:
            raise ValueError("unknown_day")
        if key not in self.confirmed_days:
            self.confirmed_days = sorted([*self.confirmed_days, key])[-366:]
            self._main.async_delay_save(self._main_data, 1)
            for listener in list(self._listeners):
                listener()
        return {"date": key, "confirmed_days": list(self.confirmed_days)}

    async def async_repair_day(self, day: date, counters: str, mode: str) -> dict[str, Any]:
        """OPDRACHT-teller-dag-corrigeren §2: rebuild the counter values of ``day`` (local) and
        evaluate the log again from that day. ``counters``: ``solar``, ``grid`` or ``all``;
        ``mode``: ``statistics`` (from the long-term statistics of HA) or ``estimate`` (solar
        only: the same quarters of the days around it). Raises ValueError with a reason key."""
        if mode == "estimate" and counters != "solar":
            raise ValueError("estimate_solar_only")
        groups: dict[str, tuple[list[str], tuple[str, ...]]] = {}
        if counters in ("solar", "all") and self.solar_entities:
            groups["solar"] = (list(self.solar_entities), ("solar_ext_kwh",))
        if counters in ("grid", "all") and self.import_counters and self.export_counters:
            groups["grid"] = ([], ("import_kwh", "export_kwh"))
        if not groups:
            raise ValueError("no_counters")
        month = day.strftime("%Y-%m")
        current = month == self.current_month
        if current:
            records = self.current
        elif month in self.months:
            records = list((await self._month_store(month).async_load() or {}).get("quarters") or [])
        else:
            raise ValueError("no_quarters")
        mine = [r for r in records if dt_util.as_local(datetime.fromisoformat(r["start"])).date() == day]
        if not mine:
            raise ValueError("no_quarters")
        starts = [dt_util.as_utc(datetime.fromisoformat(r["start"])) for r in mine]
        by_start = {dt_util.as_utc(datetime.fromisoformat(r["start"])): r for r in mine}
        daylight = {q: bool(r.get("daylight", True)) for q, r in by_start.items()}
        new: dict[datetime, dict[str, float]] = {}
        jumps = 0
        for group, (_, flows) in groups.items():
            cap = self.quarter_cap(group)
            entity_sets = [self.solar_entities] if group == "solar" else [self.import_counters, self.export_counters]
            for flow, entities in zip(flows, entity_sets, strict=True):
                if mode == "estimate":
                    history = await self._flow_history(month, flow, starts[0], starts[-1])
                    values = estimate_quarters(history, starts, daylight, cap)
                else:
                    five, hourly = await self._statistic_rows(entities, starts[0], starts[-1])
                    shape = {q: (1.0 if daylight[q] else 0.0) if group == "solar" else 1.0 for q in starts}
                    values = quarters_from_statistics(five, hourly, starts, shape)
                    if not values:
                        continue
                    values, found = remove_jumps(values, cap)
                    jumps += found
                for quarter, kwh in values.items():
                    new.setdefault(quarter, {})[flow] = kwh
        if not new:
            raise ValueError("no_statistics")
        keys = {"import_kwh": "import", "export_kwh": "export", "solar_ext_kwh": "solar"}
        before: dict[str, float] = {}
        after: dict[str, float] = {}
        corrections: dict[str, dict[str, float]] = {}
        for quarter, flows_new in new.items():
            record = by_start[quarter]
            for flow, kwh in flows_new.items():
                old = float(record.get(flow) or 0.0)
                before[flow] = before.get(flow, 0.0) + old
                after[flow] = after.get(flow, 0.0) + kwh
                if abs(kwh - old) > 1e-6:
                    corrections.setdefault(record["start"], {})[keys[flow]] = kwh - old
        values_by_start = {by_start[q]["start"]: v for q, v in new.items()}
        cause = "repair_estimate" if mode == "estimate" else "repair_statistics"
        await self._apply_counter_values(records, corrections, values_by_start, current, cause, days=[day.isoformat()])
        if not current:
            await self._month_store(month).async_save({"quarters": records})
        if "solar" in groups and self.runtime.solar is not None:
            solar = {q: v["solar_ext_kwh"] for q, v in new.items() if "solar_ext_kwh" in v}
            self.runtime.solar.repair_day(day.isoformat(), None if mode == "estimate" else hourly_totals(solar, dt_util.as_local))
        entry = {
            "date": day.isoformat(),
            "counters": counters,
            "mode": mode,
            "at": dt_util.utcnow().isoformat(timespec="seconds"),
            "before_kwh": {flow: round(v, 3) for flow, v in before.items()},
            "after_kwh": {flow: round(v, 3) for flow, v in after.items()},
            "quarters": len(new),
            "jumps": jumps,
        }
        self.repairs = [*self.repairs, entry][-20:]
        self._main.async_delay_save(self._main_data, 1)
        if current:
            self._month_store(month).async_delay_save(lambda: {"quarters": self.current}, 1)
        LOGGER.warning(
            "Cost log: day %s repaired (%s, %s): %s → %s", entry["date"], counters, mode, entry["before_kwh"], entry["after_kwh"]
        )
        for listener in list(self._listeners):
            listener()
        return entry

    async def _flow_history(self, month: str, flow: str, first: datetime, last: datetime) -> dict[datetime, float]:
        """``flow`` per quarter of the ``ESTIMATE_DAYS`` days around ``first``–``last`` (other
        months too), leaving out quarters that were estimated by a repair."""
        lo, hi = first - timedelta(days=ESTIMATE_DAYS), last + timedelta(days=ESTIMATE_DAYS)
        months = {lo.strftime("%Y-%m"), month, hi.strftime("%Y-%m")}
        out: dict[datetime, float] = {}
        for key in sorted(months):
            if key == self.current_month:
                quarters = self.current
            elif key in self.months:
                quarters = list((await self._month_store(key).async_load() or {}).get("quarters") or [])
            else:
                continue
            for record in quarters:
                moment = dt_util.as_utc(datetime.fromisoformat(record["start"]))
                value = record.get(flow)
                outside = lo <= moment <= hi and not (first <= moment <= last)
                if outside and value is not None and "repair_estimate" not in (record.get("fill_causes") or ()):
                    out[moment] = float(value)
        return out

    async def _statistic_rows(
        self, entities: Iterable[str], first: datetime, last: datetime
    ) -> tuple[dict[str, list[tuple[datetime, float]]], dict[str, list[tuple[datetime, float]]]]:
        """The 5-minute and hourly ``change`` rows of ``entities`` between ``first`` and ``last`` + a quarter."""
        wanted = set(entities)
        out: list[dict[str, list[tuple[datetime, float]]]] = []
        for period in ("5minute", "hour"):
            try:
                from homeassistant.components.recorder.statistics import statistics_during_period
                from homeassistant.helpers.recorder import get_instance

                rows = await get_instance(self.hass).async_add_executor_job(
                    statistics_during_period,
                    self.hass,
                    first.replace(minute=0) if period == "hour" else first,
                    last + timedelta(seconds=QUARTER_SECONDS),
                    wanted,
                    period,
                    {"energy": "kWh"},
                    {"change"},
                )
            except Exception:
                LOGGER.debug("Cost log: no %s statistics of %s", period, wanted, exc_info=True)
                rows = {}
            per: dict[str, list[tuple[datetime, float]]] = {}
            for entity in wanted:
                for row in rows.get(entity, []):
                    item: dict[str, Any] = dict(row)
                    value, begin = item.get("change"), item.get("start")
                    if value is None or begin is None:
                        continue
                    moment = begin if isinstance(begin, datetime) else datetime.fromtimestamp(float(begin), UTC)
                    per.setdefault(entity, []).append((dt_util.as_utc(moment), float(value)))
            out.append(per)
        return out[0], out[1]

    async def _recompute_all(self, undo_grid: bool = False) -> None:
        """Once (0.8.108, OPDRACHT-besparing-volledig): complete the whole log (inputs, battery
        energy of quarters without data, prices, solar) and evaluate it again from the start;
        the days are built again from the quarters. Also after a new *Eerdere dagen terugrekenen*,
        whose battery counters then fill quarters without data from their statistics."""
        from .core.cost_complete import complete_series, undo_grid_fill

        months = sorted({*self.months, *([self.current_month] if self.current_month else [])})
        series: list[tuple[str, list[dict[str, Any]]]] = []
        for month in months:
            if month == self.current_month:
                series.append((month, self.current))
            else:
                series.append((month, list((await self._month_store(month).async_load() or {}).get("quarters") or [])))
        flat = [record for _, records in series for record in records]
        if not flat:
            return
        grid_counted = bool(self.import_counters and self.export_counters)
        undone = undo_grid_fill(flat) if undo_grid and grid_counted else 0
        statistics = await self._battery_statistics(datetime.fromisoformat(flat[0]["start"]), datetime.fromisoformat(flat[-1]["start"]))
        tz = dt_util.get_default_time_zone()
        result = complete_series(
            flat,
            daylight_of=lambda moment: is_up(self.hass, moment),
            capacity_kwh=self.runtime.totals().capacity_kwh,
            solar=bool(self.solar_entities),
            statistics=statistics,
            grid_counted=grid_counted,
            tariffs_for=self.tariffs.tariffs_for,
            days_in_month=_days_in_month,
            tz=tz,
        )
        position = 0
        for month, records in series:
            records[:] = flat[position : position + len(records)]
            position += len(records)
            if month != self.current_month:
                await self._month_store(month).async_save({"quarters": records})
        if self.current_month and series and series[-1][0] == self.current_month:
            self.pools = result.pools
        days: dict[str, dict[str, Any]] = {}
        for record in flat:
            add_to_day(days.setdefault(dt_util.as_local(datetime.fromisoformat(record["start"])).date().isoformat(), {}), record)
        for key, day in days.items():
            if self.days.get(key, {}).get("source") is None:
                self.days[key] = day
        self._summaries.clear()
        self.repaired = {
            **(self.repaired or {}),
            "complete": {
                "inputs": result.inputs,
                "battery": result.battery,
                "prices": result.prices,
                "solar": result.solar,
                "still_missing": result.still_missing,
                "grid_fill_undone": undone,
                "capped": result.capped,
            },
        }
        LOGGER.info(
            "Cost log completed: %d quarters with inputs set, battery filled %s, %d prices, %d solar, %d still without data",
            result.inputs,
            result.battery,
            result.prices,
            result.solar,
            result.still_missing,
        )

    async def _battery_statistics(self, first: datetime, last: datetime) -> dict[str, tuple[float, float]]:
        """Charged and discharged kWh per quarter from the 5-minute statistics: of ZEPHYR's own
        counters (``sensor.zephyr_energy_charged``/``_discharged``) where they have a whole
        quarter, else of the battery counters of the last *Eerdere dagen terugrekenen* (empty
        without them or without data). A counter no longer in HA (Gielz removed) still has its
        statistics in the recorder, so only its entity id is needed."""
        registry = er.async_get(self.hass)
        own = tuple(
            registry.async_get_entity_id("sensor", DOMAIN, f"{self.entry_id}_{key}") for key in ("energy_charged", "energy_discharged")
        )
        backfill = (self.backfill_entities.get("charge_entity"), self.backfill_entities.get("discharge_entity"))
        out: dict[str, tuple[float, float]] = {}
        for charge, discharge in (backfill, own):  # own last: it wins where both have a quarter
            if charge and discharge and charge != discharge:
                out.update(await self._counter_statistics(charge, discharge, first, last))
        return out

    async def _counter_statistics(self, charge: str, discharge: str, first: datetime, last: datetime) -> dict[str, tuple[float, float]]:
        try:
            from homeassistant.components.recorder.statistics import statistics_during_period
            from homeassistant.helpers.recorder import get_instance

            rows = await get_instance(self.hass).async_add_executor_job(
                statistics_during_period,
                self.hass,
                first,
                last + timedelta(seconds=QUARTER_SECONDS),
                {charge, discharge},
                "5minute",
                {"energy": "kWh"},
                {"change"},
            )
        except Exception:
            LOGGER.debug("Cost log: no 5-minute statistics of %s / %s", charge, discharge, exc_info=True)
            return {}
        per: dict[str, dict[str, float]] = {}
        for entity in (charge, discharge):
            for row in rows.get(entity, []):
                item: dict[str, Any] = dict(row)
                value, begin = item.get("change"), item.get("start")
                if value is None or begin is None:
                    continue
                moment = begin if isinstance(begin, datetime) else datetime.fromtimestamp(float(begin), UTC)
                quarter = quarter_floor(dt_util.as_utc(moment)).isoformat()
                box = per.setdefault(quarter, {"charge": 0.0, "discharge": 0.0, "n": 0.0})
                box["charge" if entity == charge else "discharge"] += max(float(value), 0.0)
                box["n"] += 0.5
        # Only whole quarters: three 5-minute rows of each counter.
        return {q: (round(b["charge"], 4), round(b["discharge"], 4)) for q, b in per.items() if b["n"] >= 3}

    async def _repair_history(self, records: list[dict[str, Any]] | None = None, current: bool = True) -> dict[str, Any] | None:
        """Once (eis 5): fill the stored quarters of a month that were incomplete, make the
        quarters missing between them, and evaluate the month again from the first one touched.
        ``records`` (changed in place) defaults to the current month."""
        if records is None:
            records = self.current
        if len(records) < 2 or "pools" not in records[0]:
            return None
        step = timedelta(seconds=QUARTER_SECONDS)
        flows = ("import_kwh", "export_kwh", "charge_kwh", "discharge_kwh")
        out: list[dict[str, Any]] = []
        touched: dict[str, dict[str, float]] = {}
        made = filled = 0
        for index, record in enumerate(records):
            if out:
                prev_start = datetime.fromisoformat(out[-1]["start"])
                here = datetime.fromisoformat(record["start"])
                count = int((here - prev_start).total_seconds() // QUARTER_SECONDS) - 1
                if 0 < count <= MAX_GAP_QUARTERS:
                    missed = [prev_start + step * (i + 1) for i in range(count)]
                    daylight = [is_up(self.hass, q + step / 2) for q in missed]
                    after = {f: neighbour_value(record, f) for f in flows}
                    for quarter, fill, day in zip(missed, fill_gap(out[-1], after, count, {}, daylight), daylight, strict=True):
                        new = {
                            "start": quarter.isoformat(),
                            "minutes": QUARTER_SECONDS / 60,
                            **{f: round(fill.values.get(f, 0.0), 4) for f in flows},
                            "solar_kwh": None,
                            "market": None,
                            "pools": record.get("pools"),
                            "stored_kwh": None,
                            "daylight": day,
                            "coverage": 1.0,
                            "measured_share": 0.0,
                            "battery_source": "meter",
                            "soc": None,
                            **fill.as_record(),
                        }
                        prices = interpolate(out[-1].get("market"), record.get("market"), 1)
                        if prices:
                            new["price_source"] = "interpolated"
                        out.append(new)
                        touched[new["start"]] = {"market": prices[0]} if prices else {}
                        made += 1
            if quarter_status(record) == "missing" and "pools" in record and "coverage" in record:
                share = float(record.get("coverage") or 0.0)
                nxt = records[index + 1] if index + 1 < len(records) else None
                prev = out[-1] if out else None
                extra: dict[str, float] = {}
                fields: dict[str, Any] = {}
                fill = QuarterFill(causes=["history"])
                for flow, key in zip(flows, ("import", "export", "charged", "discharged"), strict=True):
                    done = fill_part(Part(float(record.get(flow) or 0.0), share), neighbour_value(prev, flow), neighbour_value(nxt, flow))
                    if done is None or not done.added:
                        continue
                    extra[key] = done.added
                    fill.methods[flow] = done.method
                    fill.added[flow] = done.added
                if extra:
                    fields = {**fill.as_record(), "coverage": 1.0}
                    record = {**record, **fields}
                    touched[record["start"]] = extra
                    filled += 1
            if record.get("market") is None and "pools" in record and "coverage" in record:
                nxt_price = next((r.get("market") for r in records[index + 1 : index + 9] if r.get("market") is not None), None)
                prev_price = next((r.get("market") for r in reversed(out[-8:]) if r.get("market") is not None), None)
                prices = interpolate(prev_price, nxt_price, 1)
                if prices:
                    record = {**record, "price_source": "interpolated"}
                    record["fill_causes"] = sorted({*(record.get("fill_causes") or []), "price"})
                    touched.setdefault(record["start"], {})["market"] = prices[0]
                    filled += 1
            out.append(record)
        if not touched:
            return None
        tz = dt_util.get_default_time_zone()
        result = await async_reevaluate(
            self.hass, out, touched, self.tariffs.tariffs_for, _days_in_month, tz, dt_util.utcnow().isoformat(timespec="seconds")
        )
        if result is None:
            LOGGER.debug("Cost log: history fill not possible (quarters from before 0.8.31)")
            return None
        if current:
            self.pools = result[0]
        records[:] = out
        days: dict[str, dict[str, Any]] = {}
        for record in out:
            add_to_day(days.setdefault(dt_util.as_local(datetime.fromisoformat(record["start"])).date().isoformat(), {}), record)
        self.days.update({k: v for k, v in days.items() if self.days.get(k, {}).get("source") is None})
        summary: dict[str, Any] = {"made": made, "filled": filled, "from": min(touched)}
        if current:
            self.repaired = summary
        LOGGER.info("Cost log: history filled once: %d quarters made, %d filled", made, filled)
        return summary

    def _missed(self, start: datetime) -> list[datetime]:
        """Quarter starts between the last closed quarter and ``start`` (HA was off)."""
        if self.last_closed is None:
            return []
        first = self.last_closed + timedelta(seconds=QUARTER_SECONDS)
        count = int((start - first).total_seconds() // QUARTER_SECONDS)
        if count <= 0:
            return []
        if count > MAX_GAP_QUARTERS:
            LOGGER.warning("Cost log: %d quarters missed (more than a month): not filled", count)
            self._gap_log.append({"start": first.isoformat(), "quarters": count, "filled": False})
            return []
        return [first + timedelta(seconds=QUARTER_SECONDS * i) for i in range(count)]

    def _counter_since(self, entities: Iterable[str], boundary: datetime, since: datetime) -> float | None:
        """Counter difference from the boundary ``since`` (stored before HA went off) up to now."""
        total = 0.0
        for entity in entities:
            stored = self.counters.get(entity)
            reading = _counter_kwh(self.hass.states.get(entity))
            if not stored or stored[0] != since.isoformat() or reading is None:
                return None
            quarters = int((boundary - since).total_seconds() // QUARTER_SECONDS)
            group = self._counter_group(entities)
            if group == "solar":
                # OPDRACHT-teller-dag-corrigeren §1: a solar counter only adds in daylight.
                quarters = sum(
                    1 for i in range(quarters) if is_up(self.hass, since + timedelta(seconds=QUARTER_SECONDS * i + QUARTER_SECONDS / 2))
                )
            delta = counter_delta(stored[1], reading, quarters, self.quarter_cap(group)) if quarters > 0 else None
            if delta is None and quarters == 0 and reading - stored[1] <= COUNTER_EPS_KWH * 100:
                delta = max(reading - stored[1], 0.0)  # a night gap: nothing (or rounding) is fine
            if delta is None:
                return None
            total += delta
        return total

    def _note_counter_reset(self, entity: str, boundary: datetime, before: float, reading: float) -> None:
        """A counter that started again from a lower value (a counter of today at night): counted on."""
        self.counter_resets.append(
            {"time": boundary.isoformat(), "entity": entity, "before": round(before, 3), "reading": round(reading, 3)}
        )

    def _note_counter_glitch(self, entity: str, boundary: datetime, before: float, reading: float) -> None:
        """A counter that went back or jumped: the quarter is filled; kept for the diagnostics."""
        self.counter_glitches.append(
            {"time": boundary.isoformat(), "entity": entity, "before": round(before, 3), "reading": round(reading, 3)}
        )
        LOGGER.info("Cost log: counter %s went from %.3f to %.3f kWh: not counted as energy", entity, before, reading)

    async def _fill_missed(
        self, missed: list[datetime], rates: Mapping[str, float | None], totals: Mapping[str, float | None]
    ) -> dict[str, float]:
        """Make the quarters HA missed, filled (step 2), and return this quarter's share of a counter
        total over the interruption (which runs up to the end of this quarter)."""
        count = len(missed)
        before = self._record_at(missed[0] - timedelta(seconds=QUARTER_SECONDS))
        daylight = [is_up(self.hass, q + timedelta(seconds=QUARTER_SECONDS / 2)) for q in missed]
        here: dict[str, float] = {}
        gap_totals: dict[str, float | None] = {}
        for flow, total in totals.items():
            if total is None:
                continue
            spread = interpolate(neighbour_value(before, flow), rates.get(flow), count) or [0.0] * count
            last = rates.get(flow)
            last = spread[-1] if last is None and spread else (last or 0.0)
            if flow == "solar_ext_kwh":
                spread = [v if day else 0.0 for v, day in zip(spread, daylight, strict=True)]
            shares = scale_to([*spread, last], total)
            gap_totals[flow], here[flow] = sum(shares[:-1]), shares[-1]
        after = {flow: rates.get(flow) for flow in ("import_kwh", "export_kwh", "charge_kwh", "discharge_kwh", "solar_ext_kwh")}
        if self.runtime.energy is not None:
            # The own counters fill the battery over a restart (T2); their gap lands in these quarters.
            after.pop("charge_kwh")
            after.pop("discharge_kwh")
        if not self.solar_entities:
            after.pop("solar_ext_kwh")
        history = [{f: self._history(q, f) for f in after} for q in missed]
        fills = fill_gap(before, after, count, gap_totals, daylight, history)
        state = price_state(self.hass, self.price_entity) if self.price_entity else None
        for quarter, fill, day in zip(missed, fills, daylight, strict=True):
            v = fill.values
            if self.runtime.energy is not None:
                fill.methods.setdefault("charge_kwh", "counter")
                fill.methods.setdefault("discharge_kwh", "counter")
            ext = v.get("solar_ext_kwh") if self.solar_entities else None
            local = dt_util.as_local(quarter)
            market = market_price(state, quarter)
            source = "nordpool" if market is not None else None
            if market is None and self.price_entity:
                market, source = self._price_for(quarter)
            pools_before = self.pools.as_dict()
            record = evaluate(
                QuarterInput(
                    start=quarter,
                    minutes=QUARTER_SECONDS / 60,
                    import_kwh=v.get("import_kwh", 0.0),
                    export_kwh=v.get("export_kwh", 0.0),
                    charge_kwh=v.get("charge_kwh", 0.0),
                    discharge_kwh=v.get("discharge_kwh", 0.0),
                    solar_kwh=ext,
                    market=market,
                    coverage=0.0 if fill.status == "missing" else 1.0,
                    stored_kwh=None,
                    daylight=day,
                    billed_market=self._billed(quarter, market, local.date()),
                ),
                self.tariffs.tariffs_for(local.date()),
                self.pools,
                _days_in_month(local.date()),
            )
            record.update(
                {
                    "pools": pools_before,
                    "stored_kwh": None,
                    "daylight": day,
                    "coverage": 0.0 if fill.status == "missing" else 1.0,
                    "measured_share": 0.0,
                    "battery_source": "counters" if self.runtime.energy is not None else "meter",
                    "soc": None,
                    **fill.as_record(),
                }
            )
            if self.solar_entities:
                record["solar_ext_kwh"] = None if ext is None else round(ext, 4)
            if source is not None:
                record["price_source"] = source
            await self._load_month(_month_key(quarter))
            self.current.append(record)
            add_to_day(self.days.setdefault(local.date().isoformat(), {}), record)
            self._save_month(_month_key(quarter), self.current)
            self.last_closed = quarter
        self._gap_log.append({"start": missed[0].isoformat(), "quarters": count, "filled": True, "counters": sorted(gap_totals)})
        self._gap_log = self._gap_log[-20:]
        LOGGER.info("Cost log: %d quarters missed while Home Assistant was off, filled", count)
        return here

    def _billed(self, start: datetime, market: float | None, day: date) -> float | None:
        """For an hourly supplier: the hour's average market price (P4); otherwise None."""
        if market is None or self.tariffs is None:
            return None
        rates = self.tariffs.tariffs_for(day)
        if rates.resolution_minutes != 60:
            return None
        state = price_state(self.hass, self.price_entity) if self.price_entity else None

        def lookup(t: datetime) -> float | None:
            price = market_price(state, t) if state is not None else None
            if price is None:
                record = self._record_looking_back(t)
                price = None if record is None else record.get("market")
            return price

        return billed_market(start, market, 60, lookup)

    def _record_at(self, start: datetime) -> dict[str, Any] | None:
        """The stored quarter that starts at ``start`` (current month, searched from the end)."""
        return _find_quarter(self.current, dt_util.as_utc(start).isoformat())

    def _record_looking_back(self, start: datetime) -> dict[str, Any] | None:
        """As ``_record_at``, and else in the month before: for lookups that only read (the forecast
        quality, the 7-day guess, the prices). 1-1-2027: with the current month only, they found just
        a few quarters on the first days of a month. Never for a quarter that gets changed: the month
        before is not evaluated again (audit 4.5)."""
        found = self._record_at(start)
        if found is None and self.previous:
            found = _find_quarter(self.previous, dt_util.as_utc(start).isoformat())
        return found

    def _history(self, start: datetime, flow: str) -> float | None:
        """Mean of a flow at the same time of day over the last 7 days (guess without neighbours)."""
        records = [self._record_looking_back(start - timedelta(days=d)) for d in range(1, 8)]
        return history_mean([r for r in records if r is not None], flow)

    def _refine_previous(self, record: Mapping[str, Any]) -> tuple[dict[str, dict[str, float]], dict[str, dict[str, Any]]]:
        """The quarter before ``record`` was filled with its own rate standing in for the next
        quarter; now that is known: fill it again between its real neighbours. Returns the
        corrections (kWh to add per flow) for ``reevaluate`` and the fill fields to set afterwards."""
        start = datetime.fromisoformat(record["start"])
        prev = self._record_at(start - timedelta(seconds=QUARTER_SECONDS))
        if prev is None or not prev.get("fill_basis"):
            return {}, {}
        before = self._record_at(start - timedelta(seconds=2 * QUARTER_SECONDS))
        keys = {"import_kwh": "import", "export_kwh": "export", "charge_kwh": "charged", "discharge_kwh": "discharged"}
        out: dict[str, float] = {}
        fill_kwh = dict(prev.get("fill_kwh") or {})
        methods = dict(prev.get("fill") or {})
        fields: dict[str, Any] = {}
        for name, (kwh, share) in prev["fill_basis"].items():
            if share >= FULL_SHARE or prev.get("fill", {}).get(name) not in ("interpolated", "own_rate"):
                continue
            rates = interpolate(neighbour_value(before, name), neighbour_value(record, name), 1)
            if not rates:
                continue
            if name == "solar_ext_kwh" and not prev.get("daylight"):
                continue
            new_total = float(kwh) + max(rates[0], 0.0) * (1.0 - float(share))
            old_total = float(prev.get(name) or 0.0)
            delta = new_total - old_total
            if abs(delta) < 1e-4:
                continue
            out[keys.get(name, "solar")] = delta
            fill_kwh[name] = round(new_total - float(kwh), 4)
            if name == "solar_ext_kwh":
                fields["solar_ext_kwh"] = round(new_total, 4)
            methods[name] = "interpolated"
        prev.pop("fill_basis", None)  # refined once
        if not out:
            return {}, {}
        fields.update({"fill_kwh": fill_kwh, "fill": methods})
        return {prev["start"]: out}, {prev["start"]: fields}


def _find_quarter(quarters: list[dict[str, Any]], key: str) -> dict[str, Any] | None:
    """The quarter with ``start`` == ``key`` in a time-ordered list (binary search)."""
    low, high = 0, len(quarters)
    while low < high:
        mid = (low + high) // 2
        if str(quarters[mid].get("start", "")) < key:
            low = mid + 1
        else:
            high = mid
    if low < len(quarters) and quarters[low].get("start") == key:
        return quarters[low]
    return None
