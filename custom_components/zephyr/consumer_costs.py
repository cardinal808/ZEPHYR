"""Use and costs per consumer, from their energy counters (OPDRACHT-verbruik-per-apparaat-kosten).

Every closed quarter of the cost log: the delta of each consumer's energy counter(s), priced with
that quarter's buy price, with the part from the battery and the rest of the house; kept per
local day for ``KEEP_DAYS`` days next to the cost log. The consumers are the rows of the list
*Consumers* (``ws_consumers.consumers_view``): one row per device, merged ones once; two rows
on the same counter count once.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING, Any, Final

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN, LOGGER
from .core.consumer_costs import (
    KEEP_DAYS,
    REST,
    add_quarter,
    counter_step,
    hour_split,
    hour_totals,
    period,
    prune,
    quarter_split,
    spread_back,
)
from .cost_const import _counter_kwh

if TYPE_CHECKING:
    from . import ZephyrConfigEntry

STORE_VERSION: Final = 1
STATS_WAIT: Final = timedelta(hours=2)
"""How long the fill of a day waits for the last hour's statistics before using what is there."""
GAP_MIN_KWH: Final = 0.001


class ConsumerCosts:
    """The days per consumer, the counter readings, and the view of the *Savings* page."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self.hass = hass
        self.days: dict[str, dict[str, list[Any]]] = {}
        self.names: dict[str, dict[str, Any]] = {}
        """Per consumer its last name and kind: a removed one keeps its days under its name."""
        self.readings: dict[str, float] = {}
        self.backfilled: dict[str, dict[str, Any]] = {}
        """OPDRACHT-verbruik-per-apparaat-terugrekenen: per consumer the counters it was calculated
        back with, up to which day and how many days; again only for new counters."""
        self._backfilling = False
        self.fill: dict[str, dict[str, Any]] = {}
        """OPDRACHT-verbruik-per-apparaat-vandaag-aanvullen, per local day (today and yesterday):
        ``started`` the consumers whose live counting began that day, ``snap`` per consumer the last
        hour boundary and its live kWh of the day then, ``filled`` the consumers done, ``rest_from``
        the first quarter with a live rest."""
        self._filling = False
        self._store: Store[dict[str, Any]] = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry_id}.consumer_costs")

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.days = dict(data.get("days") or {})
        self.names = dict(data.get("names") or {})
        self.readings = {str(k): float(v) for k, v in (data.get("readings") or {}).items()}
        self.backfilled = dict(data.get("backfilled") or {})
        if "fill" in data:
            self.fill = dict(data.get("fill") or {})
        elif self.readings:
            # Updated to this version: the live counting may have begun today or yesterday. Today
            # gets its snapshot at the next hour boundary; yesterday's is its whole live total.
            today = dt_util.now().date()
            yesterday = today - timedelta(days=1)
            midnight = datetime.combine(today, datetime.min.time(), dt_util.get_default_time_zone()).astimezone(UTC)
            counted = self.days.get(yesterday.isoformat(), {})
            tz = dt_util.get_default_time_zone()

            def day_start(day: date) -> str:
                # When the live rest began is not known: as if all day, so it is only taken out.
                return datetime.combine(day, datetime.min.time(), tz).astimezone(UTC).isoformat()

            self.fill = {
                yesterday.isoformat(): {
                    "started": sorted(self.names),
                    "snap": {c: [midnight.isoformat(), (counted.get(c) or [0.0])[0]] for c in sorted(self.names)},
                    "filled": [],
                    "rest_from": day_start(yesterday),
                },
                today.isoformat(): {"started": sorted(self.names), "snap": {}, "filled": [], "rest_from": day_start(today)},
            }

    def _data(self) -> dict[str, Any]:
        return {"days": self.days, "names": self.names, "readings": self.readings, "backfilled": self.backfilled, "fill": self.fill}

    async def async_save(self) -> None:
        await self._store.async_save(self._data())

    def _consumers(self, entry: ZephyrConfigEntry) -> list[tuple[str, str, str | None, list[str]]]:
        """(id, name, kind, energy counters) per consumer with a counter; a counter set counted once."""
        from .ws_consumers import consumers_view

        out: list[tuple[str, str, str | None, list[str]]] = []
        seen: set[tuple[str, ...]] = set()
        for row in consumers_view(self.hass, entry)["consumers"]:
            if not row.get("counted", True):
                continue
            entities = row.get("entities") or {}
            counters = [e for e in [entities.get("energy"), *(entities.get("extra_energy") or [])] if e]
            key = tuple(sorted(set(counters)))
            if not key or key in seen:
                continue
            seen.add(key)
            out.append((str(row["id"]), str(row.get("name") or ""), row.get("kind"), list(key)))
        return out

    def quarter_closed(self, entry: ZephyrConfigEntry, start: datetime, record: dict[str, Any]) -> None:
        """One closed quarter of the cost log: the counters' deltas, priced and kept per day."""
        try:
            consumers = self._consumers(entry)
        except Exception:
            LOGGER.debug("Consumer costs: the consumers could not be read", exc_info=True)
            return
        local_day = dt_util.as_local(start).date()
        state = self._day_state(local_day)
        kwh: dict[str, float] = {}
        partial: list[str] = []
        for consumer, name, kind, counters in consumers:
            self.names[consumer] = {"name": name, "kind": kind}
            total: float | None = 0.0
            for entity in counters:
                previous = self.readings.get(entity)
                step = counter_step(previous, _counter_kwh(self.hass.states.get(entity)))
                if previous is None and step.basis is not None and consumer not in state["started"]:
                    state["started"].append(consumer)  # live counting begins: fill before it later
                if step.basis is None:
                    self.readings.pop(entity, None)
                else:
                    self.readings[entity] = step.basis
                if step.partial:
                    partial.append(consumer)
                total = None if total is None or step.delta is None else total + step.delta
            if total is not None:
                kwh[consumer] = total
        house = record.get("house_kwh")
        battery_to_house = max(0.0, float(record.get("discharge_kwh") or 0.0) - float(record.get("export_while_discharging_kwh") or 0.0))
        split = quarter_split(kwh, None if house is None else float(house), battery_to_house, record.get("buy"))
        if not kwh and not partial:
            split.pop(REST, None)  # nothing measured yet: no rest without consumers
        day = self.days.setdefault(local_day.isoformat(), {})
        add_quarter(day, split, partial)
        if REST in split and state["rest_from"] is None:
            state["rest_from"] = start.isoformat()
        end = start + timedelta(minutes=15)
        if dt_util.as_local(end).minute == 0:
            # An hour boundary: the live kWh of the day so far, for those still to fill.
            for consumer in state["started"]:
                if consumer not in state["filled"]:
                    state["snap"][consumer] = [end.isoformat(), (day.get(consumer) or [0.0])[0]]
        prune(self.days, local_day)
        self._store.async_delay_save(self._data, 60)
        if not self._backfilling and any(self._to_backfill(c) for c in consumers):
            costs = entry.runtime_data.costs
            if costs is not None:
                self._backfilling = True
                entry.async_create_background_task(self.hass, self.async_backfill(entry, costs), "zephyr: consumer use back per hour")
        if not self._filling and not self._backfilling and self._fill_due(start):
            costs = entry.runtime_data.costs
            if costs is not None:
                self._filling = True
                entry.async_create_background_task(
                    self.hass, self.async_fill_days(entry, costs, start), "zephyr: consumer use before counting"
                )

    def _day_state(self, day: date) -> dict[str, Any]:
        """The fill state of a local day; only today's and yesterday's are kept."""
        key = day.isoformat()
        for old in [k for k in self.fill if k < (day - timedelta(days=1)).isoformat()]:
            del self.fill[old]
        return self.fill.setdefault(key, {"started": [], "snap": {}, "filled": [], "rest_from": None})

    def _fill_due(self, now: datetime) -> bool:
        """A consumer with a snapshot from an earlier hour boundary, not filled yet."""
        return any(
            consumer not in state["filled"] and datetime.fromisoformat(snap[0]) <= now
            for state in self.fill.values()
            for consumer, snap in state["snap"].items()
        )

    async def async_fill_days(self, entry: ZephyrConfigEntry, costs: Any, now: datetime) -> None:
        """OPDRACHT-verbruik-per-apparaat-vandaag-aanvullen: per consumer whose live counting began
        on a day, its statistics from 00:00 to an hour boundary minus what it counted live by then:
        the kWh before the start, over the day's first hours, priced like the back-calculation and
        added to the day (never overwritten). The rest gets what it did not count yet and loses
        what it had counted in the consumer's stead. Once per consumer per day."""
        try:
            for key, state in list(self.fill.items()):
                await self._fill_day(entry, costs, date.fromisoformat(key), state, now)
            await self._store.async_save(self._data())
        except Exception:
            LOGGER.debug("Consumer use: filling the day before counting failed", exc_info=True)
        finally:
            self._filling = False

    async def _fill_day(self, entry: ZephyrConfigEntry, costs: Any, day: date, state: dict[str, Any], now: datetime) -> None:
        todo = {c: snap for c, snap in state["snap"].items() if c not in state["filled"] and datetime.fromisoformat(snap[0]) <= now}
        if not todo:
            return
        counters = {c[0]: c[3] for c in self._consumers(entry)}
        tz = dt_util.get_default_time_zone()
        begin = datetime.combine(day, datetime.min.time(), tz).astimezone(UTC)
        end = max(datetime.fromisoformat(s[0]) for s in todo.values())
        changes = await self._hourly_changes(sorted({e for c in todo for e in counters.get(c, [])}), begin, end)
        parts: dict[datetime, dict[str, float]] = defaultdict(dict)
        done: list[str] = []
        for consumer, (until_iso, live) in todo.items():
            until = datetime.fromisoformat(until_iso)
            hourly: dict[datetime, float] = defaultdict(float)
            for entity in counters.get(consumer, []):
                for hour, value in changes.get(entity, {}).items():
                    if begin <= hour < until:
                        hourly[hour] += max(0.0, value)
            last_hour = until - timedelta(hours=1)
            if consumer in counters and hourly and last_hour not in hourly and now < until + STATS_WAIT:
                continue  # the last hour's statistics are not compiled yet: next quarter
            done.append(consumer)
            gap = sum(hourly.values()) - float(live)
            if gap < GAP_MIN_KWH:
                continue
            for hour, part in spread_back(gap, hourly).items():
                parts[hour][consumer] = part
            LOGGER.info("Consumer use: %.3f kWh of %s before its counting began on %s", gap, consumer, day)
        if parts:
            await self._add_hours(costs, day, parts, state.get("rest_from"))
        state["filled"].extend(done)

    async def _add_hours(self, costs: Any, day: date, parts: dict[datetime, dict[str, float]], rest_from: str | None) -> None:
        quarters: dict[datetime, list[dict[str, Any]]] = defaultdict(list)
        for record in await self._records(costs, day, day):
            moment = dt_util.as_utc(datetime.fromisoformat(record["start"]))
            quarters[moment.replace(minute=0, second=0, microsecond=0)].append(record)
        target = self.days.setdefault(day.isoformat(), {})
        live_rest = None if rest_from is None else datetime.fromisoformat(rest_from)
        for hour, kwh in sorted(parts.items()):
            records = quarters.get(hour, [])
            split, no_price = hour_split(kwh, records)
            split.pop(REST, None)
            temp: dict[str, list[Any]] = {}
            add_quarter(temp, split, list(kwh) if no_price else ())
            for consumer, row in temp.items():
                kept = target.setdefault(consumer, [0.0, 0.0, 0.0, False, False])
                for i in range(3):
                    kept[i] = round(kept[i] + row[i], 5)
                kept[3] = bool(kept[3] or row[3])
                kept[4] = True  # partly calculated back per hour
            # The rest: the share of the hour it did not count live yet, minus these consumers.
            house, battery, buy = hour_totals(records)
            before = 1.0 if live_rest is None else min(1.0, max(0.0, (live_rest - hour).total_seconds() / 3600))
            delta = (house * before if house is not None else 0.0) - sum(kwh.values())
            if (house is None and before >= 1.0) or (delta <= 0 and REST not in target):
                continue  # no rest was counted then: nothing to add or take out
            share = min(1.0, battery / house) if house else 0.0
            rest = target.setdefault(REST, [0.0, 0.0, 0.0, False, False])
            rest[0] = round(max(0.0, rest[0] + delta), 5)
            rest[1] = round(max(0.0, rest[1] + delta * (buy or 0.0)), 5)
            rest[2] = round(max(0.0, rest[2] + delta * share), 5)

    def _to_backfill(self, consumer: tuple[str, str, str | None, list[str]]) -> bool:
        """New counters, or calculated back before ``stats`` existed (once: counted days stay)."""
        done = self.backfilled.get(consumer[0], {})
        return done.get("counters") != consumer[3] or "stats" not in done

    async def async_backfill(self, entry: ZephyrConfigEntry, costs: Any) -> None:
        """Once per consumer (again after a new counter): the days it misses, from its counters'
        hourly statistics, priced with the cost log's quarters of each hour. A day already counted
        per quarter is never touched. In steps of a month, in the background."""
        try:
            todo = [c for c in self._consumers(entry) if self._to_backfill(c)]
            if not todo:
                return
            today = dt_util.now().date()
            first = max(date(today.year, 1, 1), today - timedelta(days=KEEP_DAYS))
            if costs.days:
                first = max(first, date.fromisoformat(min(costs.days)))
            last = today - timedelta(days=1)
            filled: dict[str, int] = defaultdict(int)
            found: dict[str, float] = {}
            month = first.replace(day=1)
            while first <= last and month <= last:
                following = (month + timedelta(days=32)).replace(day=1)
                await self._backfill_month(costs, todo, max(first, month), min(last, following - timedelta(days=1)), filled, found)
                month = following
                await asyncio.sleep(0)  # let HA breathe between the months
            for consumer, _name, _kind, counters in todo:
                stats = "none" if consumer not in found else "ok" if found[consumer] > 0 else "zero"
                self.backfilled[consumer] = {
                    "counters": counters,
                    "until": last.isoformat(),
                    "days": filled.get(consumer, 0),
                    "stats": stats,
                }
                LOGGER.info("Consumer use: %s day(s) calculated back per hour for %s", filled.get(consumer, 0), consumer)
            await self._store.async_save(self._data())
        except Exception:
            LOGGER.debug("Consumer use: calculating back failed", exc_info=True)
        finally:
            self._backfilling = False

    async def _backfill_month(
        self,
        costs: Any,
        todo: list[tuple[str, str, str | None, list[str]]],
        first: date,
        last: date,
        filled: dict[str, int],
        found: dict[str, float],
    ) -> None:
        tz = dt_util.get_default_time_zone()
        start = datetime.combine(first, datetime.min.time(), tz).astimezone(UTC)
        end = datetime.combine(last + timedelta(days=1), datetime.min.time(), tz).astimezone(UTC)
        changes = await self._hourly_changes(sorted({e for c in todo for e in c[3]}), start, end)
        for consumer, _name, _kind, counters in todo:
            values = [v for e in counters for v in changes.get(e, {}).values()]
            if values:
                # Statistics found (OPDRACHT-…-vandaag-aanvullen): ``stats`` in the diagnostics.
                found[consumer] = found.get(consumer, 0.0) + sum(max(0.0, v) for v in values)
        if not changes:
            return
        quarters: dict[datetime, list[dict[str, Any]]] = defaultdict(list)
        for record in await self._records(costs, first, last):
            moment = dt_util.as_utc(datetime.fromisoformat(record["start"]))
            quarters[moment.replace(minute=0, second=0, microsecond=0)].append(record)
        # Per local day, per hour: the kWh of each consumer that misses that day.
        per_day: dict[str, dict[datetime, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))
        for consumer, _name, _kind, counters in todo:
            for hour in sorted({h for e in counters for h in changes.get(e, {})}):
                day = dt_util.as_local(hour).date().isoformat()
                if consumer in self.days.get(day, {}):
                    continue  # counted per quarter (or already back): never overwritten
                per_day[day][hour][consumer] = sum(max(0.0, changes.get(e, {}).get(hour, 0.0)) for e in counters)
        for day, hours in per_day.items():
            new_day = day not in self.days
            temp: dict[str, list[Any]] = {}
            for hour, kwh in hours.items():
                split, no_price = hour_split(kwh, quarters.get(hour, []))
                add_quarter(temp, split, list(kwh) if no_price else ())
            target = self.days.setdefault(day, {})
            rest = temp.pop(REST, None)
            for consumer, row in temp.items():
                row[4] = True  # calculated back per hour
                target[consumer] = row
                filled[consumer] += 1
                if not new_day and REST in target:
                    # Its use was in the rest of the house while it was not counted.
                    kept = target[REST]
                    for i in range(3):
                        kept[i] = round(max(0.0, kept[i] - row[i]), 5)
            if new_day and rest is not None:
                target[REST] = rest

    async def _hourly_changes(self, entities: list[str], start: datetime, end: datetime) -> dict[str, dict[datetime, float]]:
        """The hourly ``change`` (kWh) of the counters' long-term statistics, by hour start (UTC)."""
        try:
            from homeassistant.components.recorder.statistics import statistics_during_period
            from homeassistant.helpers.recorder import get_instance

            rows = await get_instance(self.hass).async_add_executor_job(
                statistics_during_period, self.hass, start, end, set(entities), "hour", {"energy": "kWh"}, {"change"}
            )
        except Exception:
            LOGGER.debug("Consumer use: no hourly statistics of %s", entities, exc_info=True)
            return {}
        out: dict[str, dict[datetime, float]] = {}
        for entity, items in rows.items():
            for row in items:
                item: dict[str, Any] = dict(row)
                value, begin = item.get("change"), item.get("start")
                if value is None or begin is None:
                    continue
                moment = begin if isinstance(begin, datetime) else datetime.fromtimestamp(float(begin), UTC)
                out.setdefault(entity, {})[dt_util.as_utc(moment)] = float(value)
        return out

    async def _records(self, costs: Any, first: date, last: date) -> list[dict[str, Any]]:
        """The cost log's quarters of these days (the month stores, without loading them as current)."""
        out: list[dict[str, Any]] = []
        for month in sorted({first.strftime("%Y-%m"), last.strftime("%Y-%m")}):
            if month == costs.current_month:
                out.extend(costs.current)
            else:
                stored = await costs._month_store(month).async_load() or {}
                out.extend(stored.get("quarters") or [])
        return out

    def view(self, today: date) -> dict[str, Any] | None:
        """``consumers`` of ``zephyr/savings``: the periods of the page; None without any row."""
        week_start = today - timedelta(days=today.weekday())
        yesterday = today - timedelta(days=1)
        ranges = {
            "yesterday": (yesterday, yesterday),
            "today": (today, today),
            "week": (week_start, today),
            "month": (today.replace(day=1), today),
            "year": (today.replace(month=1, day=1), today),
        }
        periods = {
            name: found for name, (first, last) in ranges.items() if (found := period(self.days, first, last, self.names)) is not None
        }
        return {"periods": periods} if periods else None

    def diagnostics(self) -> dict[str, Any]:
        """Days per consumer by id and kind (no names); the counters are aliased by the diagnostics."""
        return {
            "backfilled": self.backfilled,
            "kinds": {k: v.get("kind") for k, v in self.names.items()},
            "days": dict(sorted(self.days.items())[-14:]),
            "readings": self.readings,
        }
