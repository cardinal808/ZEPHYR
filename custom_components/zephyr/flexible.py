"""Flexible loads in Home Assistant (SPEC-zephyr-control Z2): ``zephyr.plan_flexible``.

Another integration (ZEPHYR Control) or an automation asks for an amount of energy before a
deadline (an EV charger, a heat-pump buffer, a boiler). The requests are kept in a store, the
planner places them in each plan (``core.flexible``), and the result is in the plan
(``zephyr.get_plan`` → ``flexible``) and in the answer of the action.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any, Final

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_change, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN, LOGGER
from .core.avoid import AvoidBlock, AvoidPlan, AvoidRequest
from .core.avoid import expired as avoid_expired
from .core.flexible import FlexPlan, FlexRequest, ReleaseWatch, expired

STORAGE_VERSION: Final = 1
WATCH_EVERY: Final = timedelta(seconds=30)
"""Z8e: how often the meter of a load with fixed blocks is read."""
LINK_DAYS: Final = 14
"""A large consumer stays linked to its requests this long after the last one."""
EVENT_PLAN_FEEDBACK: Final = "zephyr_plan_feedback"
"""Z9: the conflicts of a load with fixed blocks changed (an empty list when they are gone)."""
EVENT_PLAN_CHANGED: Final = "zephyr_plan_changed"
"""SPEC-zephyr-control Z3: the blocks of a flexible load moved (or it was cleared)."""
EVENT_AVOID_CHANGED: Final = "zephyr_avoid_changed"
"""OPDRACHT-zephyr-api-avoid: the blocks to avoid of a load moved (or were cleared)."""


BATTERY_CHOICES = frozenset({"free", "no_charge", "hold", "limit"})


def _choice(raw: dict[str, Any]) -> dict[str, Any]:
    """The battery rule of a reservation: what the next one starts with."""

    def number(key: str) -> float | None:
        value = raw.get(key)
        return float(value) if isinstance(value, (int, float)) else None

    return {
        "battery": raw["battery"],
        "battery_max_charge_w": number("battery_max_charge_w"),
        "battery_max_charge_w_per_set": number("battery_max_charge_w_per_set"),
    }


class FlexibleManager:
    """The requests for flexible loads and their latest placement."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self.hass = hass
        self.requests: dict[str, FlexRequest] = {}
        self.plans: dict[str, FlexPlan] = {}
        self.planned_at: datetime | None = None
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.flexible")
        self._replan: Callable[[], None] = lambda: None
        self._listeners: list[Callable[[], None]] = []
        self._new_load: list[Callable[[str], None]] = []
        self._new_fixed: list[Callable[[str], None]] = []
        self._fixed_announced: set[str] = set()
        """Loads with fixed blocks that have their feedback sensor (Z9)."""
        self.linked: dict[str, datetime] = {}
        """Large consumer id → when a request last named it (IDEE-evcc-plan-in-zephyr Z8): its use
        comes into the plan by the requests, so it is not learned in the excluded profile."""
        self._fired: dict[str, tuple[Any, ...]] = {}
        self.watches: dict[str, ReleaseWatch] = {}
        """Z8e per load: what its meter did in the fixed blocks."""
        self.consumers: Callable[[], list[Any]] = list
        """The large consumers (``AircoConfig``), set by the control: whose meter a load reads."""
        self._feedback: dict[str, tuple[Any, ...]] = {}
        self.avoid: dict[str, AvoidRequest] = {}
        """OPDRACHT-zephyr-api-avoid: per load the expensive moments it may be off or lower."""
        self.avoid_plans: dict[str, AvoidPlan] = {}
        self.battery_choice: dict[str, dict[str, Any]] = {}
        """OPDRACHT-ui-reservering-en-vakantiedata §2: per large consumer the battery rule of its last
        reservation by hand (``origin: manual``), the default of the next one. Kept after the
        reservation ends or is removed."""
        self._avoid_fired: dict[str, tuple[Any, ...]] = {}
        """Per load what the last ``zephyr_plan_feedback`` said."""
        """Per load what the last event said (blocks, reachable), so only a change fires one."""

    async def async_start(self, replan: Callable[[], None]) -> Callable[[], None]:
        self._replan = replan
        stored = await self._store.async_load() or {}
        for raw in stored.get("requests") or []:
            try:
                req = FlexRequest.from_dict(raw)
            except (KeyError, TypeError, ValueError):
                continue
            if not expired(req, dt_util.utcnow()):
                self.requests[req.load] = req
        for key, when in (stored.get("linked") or {}).items():
            with contextlib.suppress(TypeError, ValueError):
                self.linked[str(key)] = datetime.fromisoformat(str(when))
        for raw in stored.get("avoid") or []:
            try:
                wish = AvoidRequest.from_dict(raw)
            except (KeyError, TypeError, ValueError):
                continue
            if not avoid_expired(wish, dt_util.utcnow()):
                self.avoid[wish.load] = wish
        for load, raw in (stored.get("avoid_blocks") or {}).items():
            # The blocks of before the restart: a block that runs now stays as it is.
            with contextlib.suppress(KeyError, TypeError, ValueError):
                if load in self.avoid:
                    self.avoid_plans[str(load)] = AvoidPlan(str(load), [AvoidBlock.from_dict(b) for b in raw])
        for key, raw in (stored.get("battery_choice") or {}).items():
            if isinstance(raw, dict) and raw.get("battery") in BATTERY_CHOICES:
                self.battery_choice[str(key)] = _choice(raw)
        for key, raw in (stored.get("watches") or {}).items():
            with contextlib.suppress(TypeError, ValueError, AttributeError):
                self.watches[str(key)] = ReleaseWatch.from_dict(raw)
        # Each quarter the entities say what runs now (the plan itself changes less often).
        unsubs = [
            async_track_time_change(self.hass, self._on_quarter, minute=[0, 15, 30, 45], second=1),
            async_track_time_interval(self.hass, self._watch, WATCH_EVERY),
        ]

        def stop() -> None:
            for unsub in unsubs:
                unsub()

        return stop

    def _meter_w(self, req: FlexRequest) -> float | None:
        """Z8e: W the load's consumer draws now (its power meter; A × V for a current meter), or
        None without a meter or reading. The consumer: the one named, else the only charge point."""
        from .core.aircos import CURRENT, meter_kind, meter_value

        consumers = self.consumers()
        consumer = next((c for c in consumers if c.id == req.consumer), None) if req.consumer else None
        if consumer is None and not req.consumer:
            evs = [c for c in consumers if c.kind == "ev"]
            consumer = evs[0] if len(evs) == 1 else None
        if consumer is None or not consumer.power_entity:
            return None
        state = self.hass.states.get(consumer.power_entity)
        if state is None:
            return None
        unit = state.attributes.get("unit_of_measurement")
        value = meter_value(state.state, unit)
        if value is None:
            return None
        if meter_kind(unit, state.attributes.get("device_class")) == CURRENT:
            volts = None
            if consumer.voltage_entity and (v := self.hass.states.get(consumer.voltage_entity)) is not None:
                with contextlib.suppress(TypeError, ValueError):
                    volts = float(v.state)
            return value * (volts if volts and volts > 0 else 230.0)
        return value

    @callback
    def _watch(self, _now: datetime | None = None) -> None:
        """Z8e: release a load's fixed blocks once its meter says it is done (and back once if it
        draws again in a block)."""
        now = dt_util.utcnow()
        changed = False
        for load, req in list(self.requests.items()):
            if not req.fixed:
                continue
            watch = self.watches.setdefault(load, ReleaseWatch())
            before = (sorted(watch.drew), dict(watch.restores))
            step = watch.step(req, self._meter_w(req), now)
            if step == "release":
                done = watch.below_since or now
                self.requests[load] = replace(req, released_at=done)
                LOGGER.info("Flexible load %s done at %s: its fixed blocks and battery rule no longer count", load, done.isoformat())
                self._fire_release(load, done)
            elif step == "restore":
                self.requests[load] = replace(req, released_at=None)
                LOGGER.info("Flexible load %s draws again: its fixed blocks count again", load)
                self._fire_release(load, None)
            if step is not None or before != (sorted(watch.drew), dict(watch.restores)):
                changed = True
            if step is not None:
                self._notify()
                self._replan()
        if changed:
            self._save()

    def _fire_release(self, load: str, at: datetime | None) -> None:
        self.hass.bus.async_fire(
            EVENT_PLAN_CHANGED,
            {
                "load": load,
                "released": at is not None,
                "reason": "load_finished" if at is not None else "load_draws_again",
                "released_at": at.isoformat() if at else None,
            },
        )

    @callback
    def _on_quarter(self, _now: datetime) -> None:
        self._notify()

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def async_on_new_load(self, listener: Callable[[str], None]) -> Callable[[], None]:
        """For the platforms: a load that was not there yet gets its entities."""
        self._new_load.append(listener)
        return lambda: self._new_load.remove(listener)

    @callback
    def async_on_new_fixed_load(self, listener: Callable[[str], None]) -> Callable[[], None]:
        """Z9: a load with fixed blocks gets its feedback sensor (the ones known now at once)."""
        self._new_fixed.append(listener)
        for load, req in list(self.requests.items()):
            if req.fixed:
                self._fixed_announced.add(load)
                listener(load)
        return lambda: self._new_fixed.remove(listener)

    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    def power_now(self, load: str, now: datetime | None = None) -> float:
        """W the plan has for ``load`` in this quarter (0: not now, or no plan)."""
        plan = self.plans.get(load)
        return plan.power_at(now or dt_util.utcnow()) if plan is not None else 0.0

    def _fire(self, load: str, data: dict[str, Any]) -> None:
        key = (
            tuple((b["start"], b["end"], b["power_w"]) for b in data.get("blocks", [])),
            data.get("reachable"),
            data.get("cleared", False),
        )
        if self._fired.get(load) == key:
            return
        self._fired[load] = key
        self.hass.bus.async_fire(EVENT_PLAN_CHANGED, {"load": load, **data})

    def _save(self) -> None:
        # At once (a request is rare): a reload right after it must still find it.
        data = {
            "requests": [r.as_dict() for r in self.requests.values()],
            "linked": {k: v.isoformat() for k, v in self.linked.items()},
            "watches": {k: w.as_dict() for k, w in self.watches.items() if k in self.requests},
            "avoid": [r.as_dict() for r in self.avoid.values()],
            "avoid_blocks": {k: [b.as_dict() for b in p.blocks] for k, p in self.avoid_plans.items() if k in self.avoid},
            "battery_choice": self.battery_choice,
        }
        self.hass.async_create_task(self._store.async_save(data), "zephyr: save flexible loads")

    def request(self, req: FlexRequest) -> None:
        """A new or changed request (one per load): the planner places it in the next plan."""
        new = req.load not in self.requests
        old = self.requests.get(req.load)
        if old is not None and old.released_at is not None and (old.fixed_blocks, old.battery) == (req.fixed_blocks, req.battery):
            # Z8e: the same blocks sent again (an adapter repeats them): the release stays.
            req = replace(req, released_at=old.released_at)
        else:
            self.watches.pop(req.load, None)  # another request: what the meter did starts over
        self.requests[req.load] = req
        if req.consumer:
            self.linked[req.consumer] = dt_util.utcnow()
            if req.fixed and req.origin == "manual" and req.battery in BATTERY_CHOICES:
                # A reservation by hand: its battery rule is the default of the next one.
                self.battery_choice[req.consumer] = _choice(req.as_dict())
        # Fixed blocks: another planner steers the load, so no target power or run-now entities.
        if new and not req.fixed:
            for listener in list(self._new_load):
                listener(req.load)
        if req.fixed and req.load not in self._fixed_announced:
            self._fixed_announced.add(req.load)
            for listener in list(self._new_fixed):
                listener(req.load)
        self._save()
        LOGGER.info(
            "Flexible load %s: %.2f kWh before %s%s",
            req.load,
            req.energy_kwh,
            dt_util.as_local(req.deadline).strftime("%a %H:%M"),
            f" (fixed, {req.origin or 'other planner'})" if req.fixed else "",
        )
        self._replan()

    def clear(self, load: str) -> bool:
        found = self.requests.pop(load, None) is not None
        self.plans.pop(load, None)
        if found:
            self._save()
            self._fire(load, {"blocks": [], "kwh": 0.0, "need_kwh": 0.0, "cost": 0.0, "reachable": False, "cleared": True})
            self._notify()
            self._replan()
        return found

    def request_avoid(self, wish: AvoidRequest) -> None:
        """OPDRACHT-zephyr-api-avoid: a new or changed wish (one per load); the next plan places it."""
        self.avoid[wish.load] = wish
        self._save()
        LOGGER.info("Load %s: expensive moments to avoid (%s, %.0f W)", wish.load, wish.action, wish.power_w)
        self._replan()

    def clear_avoid(self, load: str) -> bool:
        found = self.avoid.pop(load, None) is not None
        self.avoid_plans.pop(load, None)
        if found:
            self._save()
            self._fire_avoid(load, AvoidPlan(load))
            self._replan()
        return found

    def avoid_active(self, now: datetime) -> list[AvoidRequest]:
        gone = [k for k, r in self.avoid.items() if avoid_expired(r, now)]
        for key in gone:
            self.clear_avoid(key)
        return list(self.avoid.values())

    def avoid_locked(self, now: datetime) -> dict[str, list[AvoidBlock]]:
        """The blocks that run now: they do not move any more."""
        return {
            load: [b for b in plan.blocks if b.start <= now < b.end]
            for load, plan in self.avoid_plans.items()
            if load in self.avoid and any(b.start <= now < b.end for b in plan.blocks)
        }

    def _fire_avoid(self, load: str, plan: AvoidPlan) -> None:
        key = plan.key()
        if self._avoid_fired.get(load, ()) == key:
            return  # only when the blocks move (a first empty plan says nothing new)
        self._avoid_fired[load] = key
        self.hass.bus.async_fire(EVENT_AVOID_CHANGED, plan.as_dict())

    def published_avoid(self, plans: dict[str, AvoidPlan]) -> None:
        moved = any(self.avoid_plans.get(k, AvoidPlan(k)).key() != p.key() for k, p in plans.items())
        self.avoid_plans = {k: p for k, p in plans.items() if k in self.avoid}
        for load, plan in self.avoid_plans.items():
            self._fire_avoid(load, plan)
        if moved:
            self._save()

    def avoid_view(self, load: str) -> dict[str, Any]:
        plan = self.avoid_plans.get(load)
        return plan.as_dict() if plan is not None else {"load": load, "blocks": [], "saving_eur": None}

    def linked_consumers(self, now: datetime) -> set[str]:
        """Large consumers named by a request in the last ``LINK_DAYS`` days."""
        return {k for k, when in self.linked.items() if now - when <= timedelta(days=LINK_DAYS)}

    def active(self, now: datetime) -> list[FlexRequest]:
        """The requests still ahead, as the planner and the control use them (Z8e: without the
        fixed blocks after a release); the expired ones are dropped."""
        gone = [k for k, r in self.requests.items() if expired(r, now)]
        for key in gone:
            del self.requests[key]
            self.plans.pop(key, None)
            self._fire(key, {"blocks": [], "kwh": 0.0, "need_kwh": 0.0, "cost": 0.0, "reachable": False, "cleared": True})
        for key in gone:
            self.watches.pop(key, None)
        if gone:
            self._save()
        return [r.effective() for r in self.requests.values()]

    def _fire_feedback(self, load: str, plan: FlexPlan | None) -> None:
        """Z9: fired when the conflicts change, or a cheaper plan appears, moves or goes."""
        data = plan.feedback() if plan is not None else {"conflicts": [], "cost": 0.0, "solar_kwh": 0.0, "saving": 0.0, "best": None}
        best = data["best"]
        key = (
            tuple((c["start"], c["end"], c["kind"], c["over_w"]) for c in data["conflicts"]),
            tuple((b["start"], b["end"], b["power_w"]) for b in best["blocks"]) if best else (),
        )
        empty: tuple[Any, ...] = ((), ())
        if self._feedback.get(load, empty) == key and (load in self._feedback or key == empty):
            return
        self._feedback[load] = key
        self.hass.bus.async_fire(EVENT_PLAN_FEEDBACK, {"load": load, **data})

    def published(self, plans: dict[str, FlexPlan], now: datetime) -> None:
        self.plans = plans
        self.planned_at = now
        for load, plan in plans.items():
            self._fire(load, plan.as_dict() | {"load": load})
            if plan.fixed:
                self._fire_feedback(load, plan)
        # A load with fixed blocks that is gone: its conflicts are gone too.
        for load in [k for k in self._feedback if k not in plans]:
            if self._feedback[load] != ((), ()):
                self._fire_feedback(load, None)
            self._feedback.pop(load, None)
        self._notify()

    def response(self) -> dict[str, Any]:
        """For ``zephyr.get_plan`` and the diagnostics."""
        loads: dict[str, Any] = {
            k: {**self.plans[k].as_dict(), "request": r.as_dict()} if k in self.plans else {"request": r.as_dict()}
            for k, r in self.requests.items()
        }
        for load, wish in self.avoid.items():
            view = self.avoid_view(load)
            loads.setdefault(load, {}).update(
                {"avoid_blocks": view["blocks"], "avoid_saving_eur": view["saving_eur"], "avoid_request": wish.as_dict()}
            )
        return {
            "planned_at": self.planned_at.isoformat() if self.planned_at else None,
            "loads": loads,
            "battery_choice": dict(self.battery_choice),
        }
