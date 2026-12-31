"""Re-evaluating stored quarters off the event loop (review: no long loops on the event loop).

``reevaluate`` works out every quarter from the first corrected one again. Over a month or more
that is real work, so it runs in the executor. The day's tariffs are taken first, on the loop
(the provider and its cache are not shared with a thread), and the executor works on a copy of
the list: the recorder may add a quarter to the current month meanwhile. The result is put back
quarter by quarter on the loop.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from datetime import date, datetime, tzinfo
from typing import Any

from homeassistant.core import HomeAssistant

from .core.cost_correction import reevaluate
from .core.costs import Pools, Tariffs

_LOCK_KEY = "zephyr_reevaluate_lock"


async def async_reevaluate(
    hass: HomeAssistant,
    records: list[dict[str, Any]],
    corrections: Mapping[str, Mapping[str, float]],
    tariffs_for: Callable[[date], Tariffs],
    days_in_month: Callable[[date], int],
    tz: tzinfo,
    corrected_at: str,
    short: frozenset[str] | set[str] = frozenset(),
) -> tuple[Pools, list[tuple[dict[str, Any], dict[str, Any]]]] | None:
    """``reevaluate`` in the executor; ``records`` is changed as ``reevaluate`` would (on the loop).
    Quarters added to ``records`` while it ran are worked out again from the corrected pools.
    One at a time: two re-evaluations of the same month (a quarter's gap correction and a price
    check) must not work on the same list at once."""
    lock: asyncio.Lock = hass.data.setdefault(_LOCK_KEY, asyncio.Lock())
    async with lock:
        return await _reevaluate(hass, records, corrections, tariffs_for, days_in_month, tz, corrected_at, short)


async def _reevaluate(
    hass: HomeAssistant,
    records: list[dict[str, Any]],
    corrections: Mapping[str, Mapping[str, float]],
    tariffs_for: Callable[[date], Tariffs],
    days_in_month: Callable[[date], int],
    tz: tzinfo,
    corrected_at: str,
    short: frozenset[str] | set[str],
) -> tuple[Pools, list[tuple[dict[str, Any], dict[str, Any]]]] | None:
    first = next((i for i, r in enumerate(records) if r.get("start") in corrections), None)
    if first is None:
        return None
    rates: dict[date, Tariffs] = {}
    for record in records[first:]:
        start = record.get("start")
        if start:
            day = datetime.fromisoformat(start).astimezone(tz).date()
            if day not in rates:
                rates[day] = tariffs_for(day)
    work = list(records)
    result = await hass.async_add_executor_job(
        reevaluate, work, dict(corrections), rates.__getitem__, days_in_month, tz, corrected_at, frozenset(short)
    )
    if result is None:
        return None
    for index, record in enumerate(work):
        if index < len(records) and records[index].get("start") == record.get("start"):
            records[index] = record
    tail = len(work)
    if len(records) > tail and "pools" in records[tail] and records[tail].get("start"):
        # Quarters added meanwhile started from the pools before the correction: those few again,
        # here, from the corrected pools (so the pools after the last quarter are right too).
        pools, changes = result
        records[tail] = {**records[tail], "pools": pools.as_dict()}
        more = reevaluate(records, {records[tail]["start"]: {}}, tariffs_for, days_in_month, tz, corrected_at)
        if more is not None:
            result = (more[0], [*changes, *more[1]])
    return result
