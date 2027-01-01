"""Cost log: the price per quarter, retries and the daily price check.

Part of ``CostRecorder`` (cost_recorder.py), split off without a change in behaviour (audit §4).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, tzinfo
from typing import TYPE_CHECKING, Any

from homeassistant.util import dt as dt_util

from .const import (
    LOGGER,
)
from .core.cost_correction import MAX_AGE as MAX_CORRECTION_AGE
from .core.costs import (
    COMPARE_FIELDS,
    QUARTER_SECONDS,
    add_to_day,
    compare_quarter,
)
from .core.quarter_fill import (
    interpolate,
)
from .cost_offloop import async_reevaluate
from .prices import price_state

if TYPE_CHECKING:
    pass

from .cost_const import PRICE_CHECK_DAYS, PRICE_CHECK_VERSION, PRICE_OFF_EUR, PRICE_OFF_SHARE, _days_in_month, _needs_price, market_price
from .cost_recorder_base import CostRecorderBase


class PricesMixin(CostRecorderBase):
    def _price_for(self, start: datetime) -> tuple[float | None, str | None]:
        """A price for a quarter Nord Pool has no price for (step 3): between the last known
        price before and the next one after (the sensor, up to 2 h ahead), else the mean of the
        same quarter over 7 days."""
        before: float | None = None
        for back in range(1, 9):
            record = self._record_looking_back(start - timedelta(seconds=QUARTER_SECONDS * back))
            if record is not None and record.get("market") is not None:
                before = float(record["market"])
                break
        state = price_state(self.hass, self.price_entity) if self.price_entity else None
        after = next(
            (p for p in (market_price(state, start + timedelta(seconds=QUARTER_SECONDS * i)) for i in range(1, 9)) if p is not None),
            None,
        )
        values = interpolate(before, after, 1)
        if values:
            return values[0], "interpolated"
        history = [self._record_looking_back(start - timedelta(days=d)) for d in range(1, 8)]
        known = [float(r["market"]) for r in history if r is not None and r.get("market") is not None]
        if known:
            return sum(known) / len(known), "interpolated"
        return None, None

    async def _retry_prices(self, _event: Any = None) -> None:
        """Replace interpolated prices by real ones: Nord Pool, after an hour EnergyZero (step 3)."""
        if not self.price_entity:
            return  # no price source chosen: nothing to fill a price from
        now = dt_util.utcnow()
        oldest = (now - MAX_CORRECTION_AGE).isoformat()
        # Also quarters without any price (a new log that started before the price sensor had a
        # value): they get a price as soon as one is known (OPDRACHT-accu-naar-net §4).
        waiting = [r for r in self.current if _needs_price(r) and r.get("start", "") >= oldest]
        if not waiting:
            return
        state = price_state(self.hass, self.price_entity) if self.price_entity else None
        corrections: dict[str, dict[str, float]] = {}
        updates: dict[str, dict[str, Any]] = {}
        for record in waiting:
            start = datetime.fromisoformat(record["start"])
            price, source = market_price(state, start), "nordpool"
            if price is None and now - start >= timedelta(hours=1):
                price, source = await self._energyzero_hour(start), "energyzero"
            if price is None:
                continue
            corrections[record["start"]] = {"market": price}
            causes = [c for c in record.get("fill_causes") or [] if c != "price"]
            updates[record["start"]] = {"price_source": source, "fill_causes": causes}
        if corrections and await self._correct(corrections, updates):
            self._summaries.clear()
            assert self.current_month is not None
            self._save_month(self.current_month, self.current)
            self._main.async_delay_save(self._main_data, 30)
            LOGGER.debug("Cost log: %d interpolated prices replaced", len(corrections))
            for listener in list(self._listeners):
                listener()

    async def _daily_price_check(self, _now: Any = None) -> None:
        if self.price_entity:
            await self.async_check_prices(PRICE_CHECK_DAYS)

    async def async_check_prices(self, days: int | None) -> dict[str, Any]:
        """Replace interpolated prices of any age by EnergyZero's, and real prices that are far
        off EnergyZero's (more than ``PRICE_OFF_EUR`` and ``PRICE_OFF_SHARE``) for the last
        ``days`` (None: the whole log). Each month is evaluated again from its first corrected
        quarter (its own pools). OPDRACHT-voorlopige-prijzen: the 48-hour limit is for energy,
        not for a price from a reliable source."""
        tz = dt_util.get_default_time_zone()
        now = dt_util.utcnow()
        since = None if days is None else (now - timedelta(days=days)).isoformat()
        months = sorted({*self.months, *([self.current_month] if self.current_month else [])})
        series: list[tuple[str, list[dict[str, Any]]]] = []
        for month in months:
            if month == self.current_month:
                series.append((month, self.current))
            else:
                series.append((month, list((await self._month_store(month).async_load() or {}).get("quarters") or [])))
        settled = (now - timedelta(hours=1)).isoformat()
        wanted: set[date] = set()
        for _, records in series:
            for record in records:
                start = record.get("start", "")
                if start >= settled:
                    continue
                if _needs_price(record) or ((since is None or start >= since) and record.get("market") is not None):
                    wanted.add(dt_util.as_local(datetime.fromisoformat(start)).date())
        summary: dict[str, Any] = {"time": now.isoformat(timespec="seconds"), "version": PRICE_CHECK_VERSION}
        replaced = off_count = 0
        if not wanted:
            self.price_check = {**summary, "replaced": 0, "off": 0, "failed_days": 0, "waiting": 0}
            self._main.async_delay_save(self._main_data, 30)
            return self.price_check
        prices: dict[datetime, float] = {}
        failed = 0
        for day in sorted(wanted):
            found, bad = await self._energyzero(day, day + timedelta(days=1), tz)
            prices.update(found)
            failed += bad
        changed_any = False
        for month, records in series:
            corrections: dict[str, dict[str, float]] = {}
            updates: dict[str, dict[str, Any]] = {}
            for record in records:
                start_text = record.get("start", "")
                if start_text >= settled:
                    continue
                start = datetime.fromisoformat(start_text)
                ez = prices.get(dt_util.as_utc(start).replace(minute=0))
                if ez is None:
                    continue
                market: float | None = record.get("market")
                interpolated = _needs_price(record)
                off = (
                    not interpolated
                    and market is not None
                    and (since is None or start_text >= since)
                    and abs(float(market) - ez) > PRICE_OFF_EUR
                    and abs(float(market) - ez) > PRICE_OFF_SHARE * max(abs(ez), 0.01)
                )
                if not interpolated and not off:
                    continue
                corrections[start_text] = {"market": ez}
                causes = [c for c in record.get("fill_causes") or [] if c != "price"]
                updates[start_text] = {"price_source": "energyzero", "fill_causes": causes}
                if off and market is not None:
                    off_count += 1
                    self.prices_replaced.append({"start": start_text, "was": round(float(market), 5), "energyzero": round(ez, 5)})
            if not corrections:
                continue
            result = await async_reevaluate(
                self.hass, records, corrections, self.tariffs.tariffs_for, _days_in_month, tz, now.isoformat(timespec="seconds")
            )
            if result is None:
                continue
            for record in records:
                if record["start"] in updates:
                    record.update(updates[record["start"]])
                    if not record.get("fill_causes"):
                        record.pop("fill_causes", None)
            built: dict[str, dict[str, Any]] = {}
            for record in records:
                add_to_day(built.setdefault(dt_util.as_local(datetime.fromisoformat(record["start"])).date().isoformat(), {}), record)
            touched = {dt_util.as_local(datetime.fromisoformat(start)).date().isoformat() for start in corrections}
            self.days.update({k: v for k, v in built.items() if k in touched and self.days.get(k, {}).get("source") is None})
            if month == self.current_month:
                self.pools = result[0]
                self._save_month(month, records)
            else:
                await self._month_store(month).async_save({"quarters": records})
            replaced += len(corrections)
            changed_any = True
        waiting = sum(1 for _, records in series for r in records if r.get("price_source") == "interpolated")
        self.price_check = {**summary, "replaced": replaced, "off": off_count, "failed_days": failed, "waiting": waiting}
        self._main.async_delay_save(self._main_data, 30)
        if changed_any:
            self._summaries.clear()
            LOGGER.info("Cost log: %d prices replaced by EnergyZero (%d far off)", replaced, off_count)
            for listener in list(self._listeners):
                listener()
        return self.price_check

    async def async_fill_fixed(self) -> int:
        """OPDRACHT-vast-contract-zonder-prijssensor F1: with a fixed contract, the stored quarters
        that have no costs (no price sensor) get them from the contract, once per contract (the
        amounts as fingerprint). Quarters with a market price keep theirs. Returns the count."""
        today = dt_util.now().date()
        fixed = self.tariffs.tariffs_for(today).fixed
        if fixed is None:
            return 0
        mark = repr(fixed)
        if self.price_check.get("fixed") == mark:
            return 0
        tz = dt_util.get_default_time_zone()
        now = dt_util.utcnow()
        settled = (now - timedelta(minutes=15)).isoformat()
        months = sorted({*self.months, *([self.current_month] if self.current_month else [])})
        filled = 0
        for month in months:
            if month == self.current_month:
                records = self.current
            else:
                records = list((await self._month_store(month).async_load() or {}).get("quarters") or [])
            corrections: dict[str, dict[str, float]] = {}
            for record in records:
                start_text = record.get("start", "")
                if start_text >= settled or record.get("cost") is not None or record.get("market") is not None:
                    continue
                if self.tariffs.tariffs_for(dt_util.as_local(datetime.fromisoformat(start_text)).date()).fixed is None:
                    continue
                corrections[start_text] = {}
            if not corrections:
                continue
            first = min(corrections)
            result = await async_reevaluate(
                self.hass, records, corrections, self.tariffs.tariffs_for, _days_in_month, tz, now.isoformat(timespec="seconds")
            )
            if result is None:
                continue
            for record in records:
                if record["start"] in corrections and record.get("cost") is not None:
                    record["price_source"] = "fixed"
                    filled += 1
            first_day = dt_util.as_local(datetime.fromisoformat(first)).date().isoformat()
            built: dict[str, dict[str, Any]] = {}
            for record in records:
                add_to_day(built.setdefault(dt_util.as_local(datetime.fromisoformat(record["start"])).date().isoformat(), {}), record)
            # The pools run on from the first quarter: every day from there changes.
            self.days.update({k: v for k, v in built.items() if k >= first_day and self.days.get(k, {}).get("source") is None})
            if month == self.current_month:
                self.pools = result[0]
                self._save_month(month, records)
            else:
                await self._month_store(month).async_save({"quarters": records})
        self.price_check = {**self.price_check, "fixed": mark, "fixed_filled": filled}
        self._main.async_delay_save(self._main_data, 30)
        if filled:
            self._summaries.clear()
            LOGGER.info("Cost log: %d quarters without a price get the costs of the fixed contract", filled)
            for listener in list(self._listeners):
                listener()
        return filled

    async def async_fill_compare(self) -> int:
        """#886: the stored quarters get the fixed contract to compare with (or lose it when it is
        cleared), once per comparison. Only the flows without the battery and the day's tariffs are
        needed: the pools and the real costs stay as they are. Per month the day's tariffs are taken
        here, the quarters are worked out in the executor (review: not on the event loop). Returns
        the quarters changed."""
        mark = getattr(self.tariffs, "compare_mark", None)
        if self.price_check.get("compare") == mark:
            return 0
        if mark is not None and getattr(self.tariffs, "table", None) is None:
            return 0  # the tariff table is not loaded yet: the next start or change
        tz = dt_util.get_default_time_zone()
        months = sorted({*self.months, *([self.current_month] if self.current_month else [])})
        changed = 0
        for month in months:
            current = month == self.current_month
            stored = self.current if current else list((await self._month_store(month).async_load() or {}).get("quarters") or [])
            records = [dict(r) for r in stored]  # a copy: the recorder may add to the current month meanwhile
            rates: dict[date, Any] = {}
            if mark is not None:
                for record in records:
                    if record.get("start") and record.get("cost") is not None:
                        local = datetime.fromisoformat(record["start"]).astimezone(tz).date()
                        if local not in rates:
                            rates[local] = self.tariffs.tariffs_for(local)
            fields, built = await self.hass.async_add_executor_job(_compare_records, records, rates, tz)
            if not fields:
                continue
            if current:
                by_start = {r.get("start"): r for r in self.current}
                for start_text, values in fields.items():
                    target = by_start.get(start_text)
                    if target is None:
                        continue
                    for name in COMPARE_FIELDS:
                        target.pop(name, None)
                    target.update(values)
                stored = self.current
            else:
                stored = records
            changed += len(fields)
            self.days.update({k: v for k, v in built.items() if self.days.get(k, {}).get("source") is None})
            if current:
                self._save_month(month, stored)
            else:
                await self._month_store(month).async_save({"quarters": stored})
        self.price_check = {**self.price_check, "compare": mark, "compare_filled": changed}
        self._main.async_delay_save(self._main_data, 30)
        if changed:
            self._summaries.clear()
            LOGGER.info("Cost log: %d quarters compared with the fixed contract", changed)
            for listener in list(self._listeners):
                listener()
        return changed

    @property
    def prices_final(self) -> bool:
        """Interpolated prices stay (EnergyZero did not answer at the last check): the panel then
        says *geschatte prijs* instead of a provisional one that is replaced later."""
        return bool(self.price_check.get("failed_days")) and bool(self.price_check.get("waiting"))

    async def _energyzero_hour(self, start: datetime) -> float | None:
        """EnergyZero's price for the hour of ``start`` (one request per day and hour of the clock)."""
        tz = dt_util.get_default_time_zone()
        day = dt_util.as_local(start).date()
        key = f"{day.isoformat()}@{dt_util.utcnow().strftime('%Y-%m-%dT%H')}"
        if key not in self._ez_cache:
            self._ez_cache = {k: v for k, v in self._ez_cache.items() if k.startswith(day.isoformat())}
            prices, _failed = await self._energyzero(day, day + timedelta(days=1), tz)
            self._ez_cache[key] = prices
        hour = dt_util.as_utc(start).replace(minute=0)
        return self._ez_cache[key].get(hour)


def _compare_records(
    records: list[dict[str, Any]], rates: dict[date, Any], tz: tzinfo
) -> tuple[dict[str, dict[str, float]], dict[str, dict[str, Any]]]:
    """In the executor: the comparison fields of one month's quarters (``rates``: the day's tariffs;
    a day without one loses the comparison). Changes ``records`` in place and returns, per changed
    quarter, its new comparison fields ({} = removed), and the month's days built again."""
    changed: dict[str, dict[str, float]] = {}
    for record in records:
        start_text = record.get("start")
        if not start_text:
            continue
        start = datetime.fromisoformat(start_text)
        local = start.astimezone(tz).date()
        fields = None
        tariffs = rates.get(local)
        if record.get("cost") is not None and tariffs is not None:
            fields = compare_quarter(
                start,
                float(record.get("minutes") or 15),
                float(record.get("import_no_battery_kwh") or 0.0),
                float(record.get("export_no_battery_kwh") or 0.0),
                tariffs,
                _days_in_month(local),
            )
        if fields is None:
            if any(name in record for name in COMPARE_FIELDS):
                for name in COMPARE_FIELDS:
                    record.pop(name, None)
                changed[start_text] = {}
        elif any(record.get(k) != v for k, v in fields.items()):
            record.update(fields)
            changed[start_text] = fields
    built: dict[str, dict[str, Any]] = {}
    if changed:
        for record in records:
            if record.get("start"):
                add_to_day(built.setdefault(datetime.fromisoformat(record["start"]).astimezone(tz).date().isoformat(), {}), record)
    return changed, built
