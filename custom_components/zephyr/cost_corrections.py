"""Cost log: own energy counters and corrections (SPEC-tellers T3).

Part of ``CostRecorder`` (cost_recorder.py), split off without a change in behaviour (audit §4).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.util import dt as dt_util

from .const import (
    LOGGER,
)
from .core.cost_correction import MAX_AGE as MAX_CORRECTION_AGE
from .core.cost_correction import day_delta, gap_shares
from .core.costs import (
    refresh_content,
)
from .core.energy_counters import TOTAL_KEYS as ENERGY_TOTAL_KEYS
from .core.quarter_fill import (
    SHORT_GAP_S,
)

if TYPE_CHECKING:
    pass

from .cost_const import _days_in_month
from .cost_offloop import async_reevaluate
from .cost_recorder_base import CostRecorderBase


class CorrectionsMixin(CostRecorderBase):
    def _own_counters(self, boundary: datetime, previous: datetime) -> dict[str, float] | None:
        """Deltas of the installation's own energy counters since ``previous``; None without a reading then."""
        energy = self.runtime.energy
        if energy is None:
            return None
        out: dict[str, float] | None = {}
        for key in ENERGY_TOTAL_KEYS:
            reading = energy.counters.totals[key]
            stored = self.counters.get(f"zephyr:{key}")
            self.counters[f"zephyr:{key}"] = [boundary.isoformat(), reading]
            if out is None or not stored or stored[0] != previous.isoformat():
                out = None
                continue
            out[key] = max(reading - float(stored[1]), 0.0)
        return out

    def _gap_corrections(self, start: datetime) -> tuple[dict[str, dict[str, float]], dict[str, float]]:
        """Spread the gaps filled since the last close over their quarters.

        Returns the extra kWh per closed quarter (ISO start; only gaps that began less than
        48 h ago) and the total filled for quarters before ``start`` (taken out of this
        quarter's counter delta, also for older gaps).
        """
        corrections: dict[str, dict[str, float]] = {}
        filled = dict.fromkeys(ENERGY_TOTAL_KEYS, 0.0)
        self._gap_here = False
        self._gap_here_long = False
        long_quarters: set[str] = set()
        energy = self.runtime.energy
        if energy is None:
            return corrections, filled
        for gap in energy.take_gaps():
            if not gap.get("start") or not gap.get("end"):
                continue
            gap_start, gap_end = datetime.fromisoformat(gap["start"]), datetime.fromisoformat(gap["end"])
            recent = start - gap_start <= MAX_CORRECTION_AGE
            # A short gap (a restart of the set or HA, ≤ 2 min) is filled but not an estimate.
            short = (gap_end - gap_start).total_seconds() <= SHORT_GAP_S
            for quarter, share in gap_shares(gap_start, gap_end).items():
                if not short:
                    long_quarters.add(quarter.isoformat())
                if quarter >= start:
                    self._gap_here = True  # this quarter: the counter delta already holds it
                    self._gap_here_long = self._gap_here_long or not short
                    continue
                for key in ENERGY_TOTAL_KEYS:
                    kwh = float(gap["kwh"].get(key, 0.0)) * share
                    if kwh <= 0:
                        continue
                    filled[key] += kwh
                    if recent:
                        extra = corrections.setdefault(quarter.isoformat(), {})
                        extra[key] = extra.get(key, 0.0) + kwh
            self._corrections_log.append(
                {"start": gap["start"], "end": gap["end"], "method": gap.get("method"), "kwh": gap["kwh"], "corrected": recent}
            )
        self._corrections_log = self._corrections_log[-20:]
        self._short_gap_quarters = {q for q in corrections if q not in long_quarters}
        return corrections, filled

    async def _correct(self, corrections: dict[str, dict[str, float]], updates: Mapping[str, Mapping[str, Any]]) -> bool:
        """Evaluate again with ``corrections`` and then set ``updates`` (fields per quarter)."""
        if not await self._apply_corrections(corrections):
            return False
        for quarter, fields in updates.items():
            stored = self._record_at(datetime.fromisoformat(quarter))
            if stored is None:
                continue
            before = dict(stored)
            stored.update(fields)
            stored.pop("fill_basis", None)
            day = dt_util.as_local(datetime.fromisoformat(quarter)).date().isoformat()
            day_delta(self.days.setdefault(day, {}), before, stored)
        return True

    async def _apply_corrections(self, corrections: dict[str, dict[str, float]]) -> bool:
        """Evaluate the current month again from the first corrected quarter; update days and pools.
        In the executor (review: no long loops on the event loop), like the other re-evaluations."""
        tz = dt_util.get_default_time_zone()
        short, self._short_gap_quarters = self._short_gap_quarters, set()
        result = await async_reevaluate(
            self.hass,
            self.current,
            corrections,
            self.tariffs.tariffs_for,
            _days_in_month,
            tz,
            dt_util.utcnow().isoformat(timespec="seconds"),
            short,
        )
        if result is None:
            LOGGER.debug("Cost log: gap correction not possible (quarters missing or from before 0.8.31): %s", corrections)
            return False
        self.pools, changes = result
        touched: set[str] = set()
        for old, new in changes:
            day = dt_util.as_local(datetime.fromisoformat(new["start"])).date().isoformat()
            day_delta(self.days.setdefault(day, {}), old, new)
            touched.add(day)
        for day in touched:  # the battery's content at the day's start and end (0.8.83)
            refresh_content(
                self.days[day],
                (r for r in self.current if dt_util.as_local(datetime.fromisoformat(r["start"])).date().isoformat() == day),
            )
        LOGGER.debug("Cost log: %d quarters evaluated again after a gap", len(changes))
        return True
