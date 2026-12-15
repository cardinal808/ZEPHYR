"""Use and costs per consumer, from their energy counters (OPDRACHT-verbruik-per-apparaat-kosten).

Every closed quarter of the cost log: the delta of each consumer's energy counter(s), priced with
that quarter's buy price, with the part from the battery and the rest of the house; kept per
local day for ``KEEP_DAYS`` days next to the cost log. The consumers are the rows of the list
*Consumers* (``ws_consumers.consumers_view``): one row per device, merged ones once; two rows
on the same counter count once.
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from functools import partial as partial_fn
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
CLOSE_MIN_KWH: Final = 0.01
"""A day close adds nothing below this (the counters and their statistics round differently)."""
REPAIR_DAYS: Final = 7
REPAIR_MIN_KWH: Final = 0.05
REPAIR_MIN_SHARE: Final = 0.1
"""The one-time repair only touches a day whose statistics clearly exceed what was counted live."""
FILL_VERSION: Final = 2
QUARTER: Final = timedelta(minutes=15)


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
        the first quarter with a live rest. Vervolg 2 (the day close): ``h`` per consumer per hour
        [kWh, quarters] counted live (and added), ``rq`` per hour the quarters of the rest that
        are counted, ``closed`` the consumers whose day is closed, ``from`` when this tracking
        began when that was not at the start of the day."""
        self.fill_version = FILL_VERSION
        self._filling = False
        self._fill_warned = False
        self._store: Store[dict[str, Any]] = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry_id}.consumer_costs")

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.days = dict(data.get("days") or {})
        for rows in self.days.values():
            for row in rows.values():
                row.extend([False] * (5 - len(row)))  # rows from before ``hourly`` had four fields
        self.names = dict(data.get("names") or {})
        self.readings = {str(k): float(v) for k, v in (data.get("readings") or {}).items()}
        self.backfilled = dict(data.get("backfilled") or {})
        self.fill_version = int(data.get("fill_version") or (FILL_VERSION if not self.readings else 1))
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
        if self.fill_version < FILL_VERSION:
            # Vervolg 2: today is tracked per hour from now on (before now its rest counts as live);
            # the days before are repaired once (``_repair``).
            today_state = self.fill.setdefault(
                dt_util.now().date().isoformat(), {"started": [], "snap": {}, "filled": [], "rest_from": None}
            )
            today_state.update({"h": {}, "rq": {}, "closed": [], "from": dt_util.utcnow().isoformat()})

    def _data(self) -> dict[str, Any]:
        return {
            "days": self.days,
            "names": self.names,
            "readings": self.readings,
            "backfilled": self.backfilled,
            "fill": self.fill,
            "fill_version": self.fill_version,
        }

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
        if "h" in state:
            hour = _hour_key(start)
            for consumer, value in kwh.items():
                kept = state["h"].setdefault(consumer, {}).setdefault(hour, [0.0, 0])
                kept[0] = round(kept[0] + value, 5)
                kept[1] += 1
            if REST in split:
                state["rq"][hour] = state["rq"].get(hour, 0.0) + 1.0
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
        if not self._filling and not self._backfilling and (self._fill_due(start) or self._close_due(start)):
            costs = entry.runtime_data.costs
            if costs is not None:
                self._filling = True
                entry.async_create_background_task(
                    self.hass, self.async_fill_days(entry, costs, start), "zephyr: consumer use before counting"
                )

    def _day_state(self, day: date) -> dict[str, Any]:
        """The fill state of a local day; only today's and yesterday's are kept."""
        key = day.isoformat()
        for old in [k for k in self.fill if k < (day - timedelta(days=2)).isoformat()]:
            del self.fill[old]
        return self.fill.setdefault(
            key, {"started": [], "snap": {}, "filled": [], "rest_from": None, "h": {}, "rq": {}, "closed": [], "from": None}
        )

    def _close_due(self, now: datetime) -> bool:
        """The one-time repair, or a tracked day that has ended and is not closed yet."""
        if self.fill_version < FILL_VERSION:
            return True
        return any("h" in state and not state.get("done") and _day_end(key) + QUARTER <= now for key, state in self.fill.items())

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
            if self.fill_version < FILL_VERSION:
                await self._repair(entry, costs, now)
                self.fill_version = FILL_VERSION
            for key, state in list(self.fill.items()):
                if "h" in state and not state.get("done") and _day_end(key) + QUARTER <= now:
                    await self._close_day(entry, costs, date.fromisoformat(key), state, now)
            await self._store.async_save(self._data())
        except Exception:
            # Once as a warning (it is tried again every quarter), then quiet.
            LOGGER.log(
                logging.DEBUG if self._fill_warned else logging.WARNING, "Consumer use: filling or closing a day failed", exc_info=True
            )
            self._fill_warned = True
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
            live_rest = None if state.get("rest_from") is None else datetime.fromisoformat(state["rest_from"])
            await self._add_hours(costs, day, parts, lambda hour: _before(live_rest, hour), state)
        state["filled"].extend(done)

    async def _add_hours(
        self,
        costs: Any,
        day: date,
        parts: dict[datetime, dict[str, float]],
        open_share: Callable[[datetime], float],
        state: dict[str, Any] | None = None,
    ) -> None:
        """Add the consumers' kWh per hour to a day, priced per hour. ``open_share``: the part of
        the hour whose rest was not counted yet (it gets house − consumers, the rest only loses
        the consumers). With a tracked ``state`` the additions are noted, so nothing is added twice."""
        quarters: dict[datetime, list[dict[str, Any]]] = defaultdict(list)
        for record in await self._records(costs, day, day):
            moment = dt_util.as_utc(datetime.fromisoformat(record["start"]))
            quarters[moment.replace(minute=0, second=0, microsecond=0)].append(record)
        target = self.days.setdefault(day.isoformat(), {})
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
                kept.extend([False] * (5 - len(kept)))
                kept[4] = True  # partly calculated back per hour
            # The rest: the share of the hour it did not count live yet, minus these consumers.
            house, battery, buy = hour_totals(records)
            before = open_share(hour)
            if state is not None and "h" in state:
                key = _hour_key(hour)
                for consumer, value in kwh.items():
                    kept_h = state["h"].setdefault(consumer, {}).setdefault(key, [0.0, 0])
                    kept_h[0] = round(kept_h[0] + value, 5)
                if house is not None and before > 0:
                    state["rq"][key] = state["rq"].get(key, 0.0) + 4 * before
            delta = (house * before if house is not None else 0.0) - sum(kwh.values())
            if (house is None and before >= 1.0) or (delta <= 0 and REST not in target):
                continue  # no rest was counted then: nothing to add or take out
            share = min(1.0, battery / house) if house else 0.0
            rest = target.setdefault(REST, [0.0, 0.0, 0.0, False, False])
            rest[0] = round(max(0.0, rest[0] + delta), 5)
            rest[1] = round(max(0.0, rest[1] + delta * (buy or 0.0)), 5)
            rest[2] = round(max(0.0, rest[2] + delta * share), 5)

    async def _close_day(self, entry: ZephyrConfigEntry, costs: Any, day: date, state: dict[str, Any], now: datetime) -> None:
        """Vervolg 2, the day close: once its hourly statistics are complete, per consumer that did
        not count every quarter live, statistics − live over the hours not fully counted, added
        like the fill. Covers a start before the fill existed, ``unavailable`` and restarts."""
        consumers = {c[0]: c[3] for c in self._consumers(entry)}
        begin, end = _day_begin(day), _day_end(day.isoformat())
        changes = await self._hourly_changes(sorted({e for c in consumers.values() for e in c}), begin, end)
        tracked_from = None if state.get("from") is None else _floor_hour(datetime.fromisoformat(state["from"]))
        quarters_in_day = round((end - begin) / QUARTER)
        last_hour = end - timedelta(hours=1)
        parts: dict[datetime, dict[str, float]] = defaultdict(dict)
        waiting = False
        for consumer, counters in consumers.items():
            if consumer in state["closed"]:
                continue
            stats: dict[datetime, float] = defaultdict(float)
            for entity in counters:
                for hour, value in changes.get(entity, {}).items():
                    if begin <= hour < end:
                        stats[hour] += max(0.0, value)
            if stats and last_hour not in stats and now < end + STATS_WAIT:
                waiting = True
                continue  # the day's last hour is not compiled yet
            state["closed"].append(consumer)
            hours = state["h"].get(consumer, {})
            if sum(q for _kwh, q in hours.values()) >= quarters_in_day:
                continue  # every quarter counted live
            row = self.days.get(day.isoformat(), {}).get(consumer)
            gap = sum(stats.values()) - (row[0] if row else 0.0)
            if gap < CLOSE_MIN_KWH:
                continue
            excess = {}
            for hour, value in stats.items():
                if tracked_from is not None and hour < tracked_from:
                    continue  # before the tracking: in the gap, not per hour
                kwh_q = hours.get(_hour_key(hour), [0.0, 0])
                if kwh_q[1] < 4:
                    excess[hour] = max(0.0, value - kwh_q[0])
            untracked = {h: v for h, v in stats.items() if tracked_from is not None and h < tracked_from}
            spread = sum(excess.values())
            if untracked:
                # Before the tracking only the total is known: the gap goes there first.
                early = spread_back(max(0.0, gap - spread), untracked)
                for hour, part in early.items():
                    parts[hour][consumer] = part
                gap -= sum(early.values())
            scale = min(1.0, gap / spread) if spread > 0 else 0.0
            for hour, value in excess.items():
                if value * scale > 0:
                    parts[hour][consumer] = parts[hour].get(consumer, 0.0) + value * scale
            LOGGER.info(
                "Consumer use: %.3f kWh of %s added at the close of %s", sum(p.get(consumer, 0.0) for p in parts.values()), consumer, day
            )
        if parts:

            def open_share(hour: datetime) -> float:
                if tracked_from is not None and hour < tracked_from:
                    return 0.0  # not known whether the rest was counted: only taken out
                return max(0.0, 1.0 - float(state["rq"].get(_hour_key(hour), 0.0)) / 4)

            await self._add_hours(costs, day, parts, open_share, state)
        if not waiting:
            state["done"] = True

    async def _repair(self, entry: ZephyrConfigEntry, costs: Any, now: datetime) -> None:
        """Vervolg 2, once: the last days that were not tracked per hour (their counting began
        before the fill existed) and whose statistics clearly exceed what was counted live get
        the difference, at the start of the day, with the rest where it was not counted yet."""
        consumers = {c[0]: c[3] for c in self._consumers(entry)}
        today = dt_util.as_local(now).date()
        for back in range(REPAIR_DAYS, 0, -1):
            day = today - timedelta(days=back)
            if "h" in self.fill.get(day.isoformat(), {}) or day.isoformat() not in self.days:
                continue
            begin, end = _day_begin(day), _day_end(day.isoformat())
            changes = await self._hourly_changes(sorted({e for c in consumers.values() for e in c}), begin, end)
            counted = self.days[day.isoformat()]
            parts: dict[datetime, dict[str, float]] = defaultdict(dict)
            for consumer, counters in consumers.items():
                row = counted.get(consumer)
                if row is not None and len(row) > 4 and row[4]:
                    continue  # already calculated back (partly)
                stats: dict[datetime, float] = defaultdict(float)
                for entity in counters:
                    for hour, value in changes.get(entity, {}).items():
                        if begin <= hour < end:
                            stats[hour] += max(0.0, value)
                total = sum(stats.values())
                gap = total - (row[0] if row else 0.0)
                if gap < max(REPAIR_MIN_KWH, REPAIR_MIN_SHARE * total):
                    continue
                for hour, part in spread_back(gap, stats).items():
                    parts[hour][consumer] = part
                LOGGER.info("Consumer use: %.3f kWh of %s repaired on %s", gap, consumer, day)
            if parts:
                live_rest = await self._rest_began(costs, day, counted)
                await self._add_hours(costs, day, parts, partial_fn(_before, live_rest))

    async def _rest_began(self, costs: Any, day: date, counted: dict[str, list[Any]]) -> datetime:
        """When the live rest of an untracked day began, estimated: the house use of the cost log
        counted back from the end of the day until it holds what was counted live (rest and
        consumers). Without the house use: the start of the day (the rest is then only taken out)."""
        begin = _day_begin(day)
        live = sum(row[0] for row in counted.values() if not (len(row) > 4 and row[4]))
        records = sorted(await self._records(costs, day, day), key=lambda r: r["start"], reverse=True)
        mine = [r for r in records if dt_util.as_local(datetime.fromisoformat(r["start"])).date() == day]
        if not mine or any(r.get("house_kwh") is None for r in mine):
            return begin
        for record in mine:
            live -= float(record["house_kwh"])
            if live <= 0:
                return dt_util.as_utc(datetime.fromisoformat(record["start"]))
        return begin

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
            # Vervolg 2: whether the one-time repair ran, and per day what the fill and close did.
            "fill_version": self.fill_version,
            "fill": {
                day: {
                    "started": state.get("started", []),
                    "filled": state.get("filled", []),
                    "tracked": "h" in state,
                    "from": state.get("from"),
                    "closed": state.get("closed", []),
                    "done": bool(state.get("done")),
                    "live_quarters": {c: sum(q for _k, q in hours.values()) for c, hours in (state.get("h") or {}).items()},
                }
                for day, state in self.fill.items()
            },
        }


def _hour_key(moment: datetime) -> str:
    return _floor_hour(moment).isoformat()


def _floor_hour(moment: datetime) -> datetime:
    return dt_util.as_utc(moment).replace(minute=0, second=0, microsecond=0)


def _day_begin(day: date) -> datetime:
    return datetime.combine(day, datetime.min.time(), dt_util.get_default_time_zone()).astimezone(UTC)


def _day_end(key: str) -> datetime:
    return _day_begin(date.fromisoformat(key) + timedelta(days=1))


def _before(live_rest: datetime | None, hour: datetime) -> float:
    """The part of an hour before the live rest began (1 when it never did)."""
    if live_rest is None:
        return 1.0
    return min(1.0, max(0.0, (live_rest - hour).total_seconds() / 3600))
