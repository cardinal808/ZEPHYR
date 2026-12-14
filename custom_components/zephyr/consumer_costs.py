"""Use and costs per consumer, from their energy counters (OPDRACHT-verbruik-per-apparaat-kosten).

Every closed quarter of the cost log: the delta of each consumer's energy counter(s), priced with
that quarter's buy price, with the part from the battery and the rest of the house; kept per
local day for ``KEEP_DAYS`` days next to the cost log. The consumers are the rows of the list
*Consumers* (``ws_consumers.consumers_view``): one row per device, merged ones once; two rows
on the same counter count once.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any, Final

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN, LOGGER
from .core.consumer_costs import REST, add_quarter, counter_step, period, prune, quarter_split
from .cost_const import _counter_kwh

if TYPE_CHECKING:
    from . import ZephyrConfigEntry

STORE_VERSION: Final = 1


class ConsumerCosts:
    """The days per consumer, the counter readings, and the view of the *Savings* page."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self.hass = hass
        self.days: dict[str, dict[str, list[Any]]] = {}
        self.names: dict[str, dict[str, Any]] = {}
        """Per consumer its last name and kind: a removed one keeps its days under its name."""
        self.readings: dict[str, float] = {}
        self._store: Store[dict[str, Any]] = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry_id}.consumer_costs")

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.days = dict(data.get("days") or {})
        self.names = dict(data.get("names") or {})
        self.readings = {str(k): float(v) for k, v in (data.get("readings") or {}).items()}

    def _data(self) -> dict[str, Any]:
        return {"days": self.days, "names": self.names, "readings": self.readings}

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
        kwh: dict[str, float] = {}
        partial: list[str] = []
        for consumer, name, kind, counters in consumers:
            self.names[consumer] = {"name": name, "kind": kind}
            total: float | None = 0.0
            for entity in counters:
                step = counter_step(self.readings.get(entity), _counter_kwh(self.hass.states.get(entity)))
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
        local_day = dt_util.as_local(start).date()
        add_quarter(self.days.setdefault(local_day.isoformat(), {}), split, partial)
        prune(self.days, local_day)
        self._store.async_delay_save(self._data, 60)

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
            "kinds": {k: v.get("kind") for k, v in self.names.items()},
            "days": dict(sorted(self.days.items())[-14:]),
            "readings": self.readings,
        }
