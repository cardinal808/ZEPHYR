"""Water heaters planned as kWh per day (OPDRACHT-ui-verbruikers-een-lijst §2, IDEE-boiler).

A large consumer with ``plan_mode`` ``energy`` gets a flexible request of its own
(``zephyr.plan_flexible`` under the hood, ``load`` = its id): what is left of its energy for
the day, before midnight (the cheapest hours of the day) or before the next ``ready_at``. The
planner places it with the batteries; the entities ``run_now`` and ``target_power`` of the load
say when, and with *ZEPHYR switches the plug* the switch follows them.

What it needs per day and its power when on are learned from its meters: the counter's use per
day (last 14 days) and the power readings while it heats.
"""

from __future__ import annotations

import contextlib
import statistics
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from typing import TYPE_CHECKING, Any, Final

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN, LOGGER
from .core.aircos import BOILER_HEATPUMP, PLAN_ENERGY, AircoConfig, meter_value
from .core.flexible import FlexRequest

if TYPE_CHECKING:
    from . import ZephyrRuntime

STORAGE_VERSION: Final = 1
CHECK_EVERY: Final = timedelta(minutes=1)
DAYS_KEPT: Final = 14
ON_W: Final = 100.0
"""Above this the water heater heats (for its learned power)."""
POWER_SAMPLES: Final = 240
RENEW_KWH: Final = 0.1
"""A new request only when the energy left changes more than this (or the deadline does)."""
MIN_KWH: Final = 0.05
"""Less left than this: nothing to plan today."""
DEFAULT_KWH_DAY: Final = 3.0
"""Before anything is learned (an electric water heater of 80 l: about 3 kWh a day)."""
DEFAULT_POWER_W: Final = 2000.0


def counter_kwh(state: Any) -> float | None:
    """A counter state in kWh (Wh and MWh converted), None when unknown."""
    if state is None:
        return None
    try:
        value = float(state.state)
    except (TypeError, ValueError):
        return None
    unit = state.attributes.get("unit_of_measurement")
    return value / 1000 if unit == "Wh" else value * 1000 if unit == "MWh" else value


def ready_moments(ready_at: tuple[str, ...], now: datetime) -> list[datetime]:
    """The ``ready_at`` times of today (local), sorted."""
    day = dt_util.as_local(now).date()
    tz = dt_util.get_default_time_zone()
    out = []
    for text in ready_at:
        with contextlib.suppress(ValueError):
            hour, minute = (int(x) for x in text.split(":")[:2])
            out.append(datetime.combine(day, time(hour, minute), tz))
    return sorted(out)


def due_left(consumer: AircoConfig, kwh_day: float, used_today: float, now: datetime) -> tuple[float, datetime]:
    """(kWh still due, deadline), not yet capped by what fits.

    Without ``ready_at``: the rest of the day's energy before midnight. With one or two moments:
    the day's energy split over them; before the next moment what is due by then, after the last
    one the rest before midnight."""
    local = dt_util.as_local(now)
    midnight = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    moments = ready_moments(consumer.ready_at, now)
    due, deadline = kwh_day, midnight
    for index, moment in enumerate(moments):
        if moment > local:
            due, deadline = kwh_day * (index + 1) / len(moments), moment
            break
    return due - used_today, dt_util.as_utc(deadline)


def next_request(consumer: AircoConfig, kwh_day: float, used_today: float, power_w: float, now: datetime) -> tuple[float, datetime] | None:
    """(kWh, deadline) for what is left; None when nothing is. Never more than fits before the
    deadline at its power (``due_left`` minus that is what the plan warns about)."""
    left, deadline = due_left(consumer, kwh_day, used_today, now)
    room = max((deadline - now).total_seconds() / 3600 * power_w / 1000, 0.0)
    left = min(left, room)
    if left < MIN_KWH:
        return None
    return round(left, 3), deadline


SHORT_KWH: Final = 0.2
"""kWh a water heater may miss of what is due before a *Why this plan* note says so."""


class BoilerPlanner:
    """Per water heater: what is left of its day, its flexible request, and its switch."""

    def __init__(self, hass: HomeAssistant, entry_id: str, runtime: ZephyrRuntime) -> None:
        self.hass = hass
        self.runtime = runtime
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.boilers")
        self.days: dict[str, dict[str, float]] = {}
        """Per consumer id: kWh per local day (ISO), from its counter."""
        self.day_start: dict[str, tuple[str, float]] = {}
        """Per consumer id: (day, counter kWh at its first reading that day)."""
        self.power: dict[str, list[float]] = {}
        """Per consumer id: recent power readings while it heats."""
        self.loads: set[str] = set()
        """Requests this planner made (to clear them when a consumer stops being planned)."""
        self._sent: dict[str, tuple[float, str]] = {}
        self._switched: dict[str, bool] = {}
        self._taken: dict[str, float] = {}

    def consumers(self) -> list[AircoConfig]:
        control = self.runtime.control
        return [c for c in (control.consumers if control is not None else []) if c.plan_mode == PLAN_ENERGY and c.power_entity]

    async def async_start(self) -> Callable[[], None]:
        stored = await self._store.async_load() or {}
        self.days = {str(k): {str(d): float(v) for d, v in (days or {}).items()} for k, days in (stored.get("days") or {}).items()}
        for key, raw in (stored.get("day_start") or {}).items():
            with contextlib.suppress(TypeError, ValueError, IndexError):
                self.day_start[str(key)] = (str(raw[0]), float(raw[1]))
        self.power = {str(k): [float(v) for v in values][-POWER_SAMPLES:] for k, values in (stored.get("power") or {}).items()}
        self.loads = {str(x) for x in stored.get("loads") or []}
        unsubs = [async_track_time_interval(self.hass, self._check, CHECK_EVERY)]
        flexible = self.runtime.flexible
        if flexible is not None:
            unsubs.append(flexible.async_add_listener(self._switch))
        self._check()

        def stop() -> None:
            for unsub in unsubs:
                unsub()

        return stop

    def _save(self) -> None:
        data = {
            "days": self.days,
            "day_start": {k: list(v) for k, v in self.day_start.items()},
            "power": self.power,
            "loads": sorted(self.loads),
        }
        self._store.async_delay_save(lambda: data, 30)

    # --- learned ---------------------------------------------------------------------------

    def learned_kwh_day(self, consumer_id: str) -> float | None:
        """Mean kWh per whole day of the last 14 (not today); None before one whole day."""
        today = dt_util.now().date().isoformat()
        days = [v for d, v in sorted(self.days.get(consumer_id, {}).items()) if d != today][-DAYS_KEPT:]
        return round(statistics.fmean(days), 2) if days else None

    def learned_power_w(self, consumer_id: str) -> float | None:
        """The median power while it heats; None before 10 readings."""
        values = self.power.get(consumer_id) or []
        return round(statistics.median(values)) if len(values) >= 10 else None

    def kwh_day(self, consumer: AircoConfig) -> float:
        return consumer.kwh_per_day or self.learned_kwh_day(consumer.id) or DEFAULT_KWH_DAY

    def power_w(self, consumer: AircoConfig) -> float:
        return consumer.power_w or self.learned_power_w(consumer.id) or DEFAULT_POWER_W

    def used_today(self, consumer_id: str) -> float:
        today = dt_util.now().date().isoformat()
        return self.days.get(consumer_id, {}).get(today, 0.0)

    def _read(self, consumer: AircoConfig, today: date) -> None:
        """Counter and power: the use of today, and a power sample while it heats."""
        kwh = counter_kwh(self.hass.states.get(consumer.energy_entity))
        key = today.isoformat()
        if kwh is not None:
            day, start = self.day_start.get(consumer.id, ("", kwh))
            if day != key or kwh < start:  # a new day (the day before keeps its last value), or a reset counter
                start = kwh
                self.day_start[consumer.id] = (key, kwh)
            self.days.setdefault(consumer.id, {})[key] = round(max(kwh - start, 0.0), 3)
            keep = sorted(self.days[consumer.id])[-(DAYS_KEPT + 1) :]
            self.days[consumer.id] = {d: self.days[consumer.id][d] for d in keep}
        state = self.hass.states.get(consumer.power_entity or "")
        if state is not None:
            watts = meter_value(state.state, state.attributes.get("unit_of_measurement"))
            if watts is not None and watts > ON_W:
                samples = self.power.setdefault(consumer.id, [])
                samples.append(round(watts))
                del samples[:-POWER_SAMPLES]

    # --- the requests ------------------------------------------------------------------------

    def short_notes(self, plans: dict[str, Any], now: datetime | None = None) -> list[dict[str, Any]]:
        """*Why this plan*: a ``boiler_short`` note per water heater whose planned kWh fall short
        of what is due by its deadline (too few hours left at its power, or no grid room)."""
        now = now or dt_util.utcnow()
        out = []
        for consumer in self.consumers():
            due, deadline = due_left(consumer, self.kwh_day(consumer), self.used_today(consumer.id), now)
            if due < MIN_KWH:
                continue
            plan = plans.get(consumer.id)
            planned = plan.kwh if plan is not None else 0.0
            if due - planned < SHORT_KWH:
                continue
            out.append(
                {
                    "code": "boiler_short",
                    "load": consumer.id,
                    "name": consumer.name,
                    "need_kwh": round(due, 1),
                    "planned_kwh": round(planned, 1),
                    "until": dt_util.as_local(deadline).strftime("%H:%M"),
                    "power_w": round(self.power_w(consumer)),
                }
            )
        return out

    @callback
    def _check(self, _now: datetime | None = None) -> None:
        flexible = self.runtime.flexible
        if flexible is None:
            return
        now = dt_util.utcnow()
        today = dt_util.now().date()
        planned = {c.id: c for c in self.consumers()}
        for consumer in planned.values():
            self._read(consumer, today)
            power = self.power_w(consumer)
            wanted = next_request(consumer, self.kwh_day(consumer), self.used_today(consumer.id), power, now)
            if wanted is None:
                if consumer.id in flexible.requests:
                    flexible.clear(consumer.id)
                self._sent.pop(consumer.id, None)
                continue
            kwh, deadline = wanted
            sent = self._sent.get(consumer.id)
            if (
                sent is not None
                and sent[1] == deadline.isoformat()
                and abs(sent[0] - kwh) <= RENEW_KWH
                and consumer.id in flexible.requests
            ):
                continue
            request = FlexRequest(
                load=consumer.id,
                energy_kwh=kwh,
                deadline=deadline,
                max_w=power,
                min_w=power,
                interruptible=consumer.interruptible,
                min_block_min=30 if consumer.kind == BOILER_HEATPUMP or not consumer.interruptible else 15,
                consumer=consumer.id,
            )
            self._sent[consumer.id] = (kwh, deadline.isoformat())
            self.loads.add(consumer.id)
            flexible.request(request)
        # Requests of its own (load = consumer id) for a consumer no longer planned this way: also the
        # ones from before a restart that was not saved yet.
        control = self.runtime.control
        users = {c.id for c in (control.consumers if control is not None else []) if not c.by}
        own = {k for k, r in flexible.requests.items() if r.consumer == k and not r.fixed and k in users}
        for load in sorted((self.loads | own) - set(planned)):
            # No longer planned as kWh per day (another choice, or removed).
            flexible.clear(load)
            self.loads.discard(load)
            self._sent.pop(load, None)
            self._switched.pop(load, None)
        self._save()

    @callback
    def _switch(self) -> None:
        """*ZEPHYR switches the plug*: on while its plan has power for this quarter, else off. Only
        a change is sent, so a hand on the switch in between is not fought every minute."""
        flexible = self.runtime.flexible
        if flexible is None:
            return
        for consumer in self.consumers():
            if not consumer.switch_by_zephyr or not consumer.switch_entity:
                continue
            on = flexible.power_now(consumer.id) > 0
            if self._switched.get(consumer.id) == on:
                continue
            self._switched[consumer.id] = on
            state = self.hass.states.get(consumer.switch_entity)
            if state is not None and state.state == ("on" if on else "off"):
                continue  # already so (after a restart): nothing to send
            LOGGER.info("Water heater %s: %s as planned", consumer.name or consumer.id, "on" if on else "off")
            self.hass.async_create_task(
                self.hass.services.async_call(
                    "homeassistant", "turn_on" if on else "turn_off", {"entity_id": consumer.switch_entity}, blocking=False
                ),
                "zephyr: switch the water heater",
            )

    def take_energy(self) -> float:
        """For the house profile, once per closed quarter: the kWh the planned water heaters used
        since the last call (their counters). They come into the plan by their requests, so they
        are not learned in the house too. A consumer kept off the battery is learned apart already."""
        total = 0.0
        for consumer in self.consumers():
            kwh = counter_kwh(self.hass.states.get(consumer.energy_entity))
            if kwh is None:
                continue
            last = self._taken.get(consumer.id)
            self._taken[consumer.id] = kwh
            if last is not None and kwh >= last and not consumer.not_from_battery:
                total += kwh - last
        return total
