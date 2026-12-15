"""Why the plan changed (OPDRACHT-temperatuurcorrectie-wh-als-kwh §3.5).

Every plan run is summed up (grid charging, the actions of the next 12 hours, per local day the
expected use, solar and mean buy price, the battery now and as expected ahead). A run that clearly
changes the plan (grid charging ± more than 0.5 kWh, or delivering or holding in the next 12 hours)
gets ``plan_changed`` with its largest cause:

- ``settings``: the run was asked by a changed setting;
- ``load_forecast``: the expected use of a day (with the reason: ``temperature``, ``appliance`` or
  ``profile``);
- ``solar_forecast``: the expected solar of a day;
- ``prices``: new prices or a changed price forecast;
- ``soc``: the battery is not where the previous plan expected it.

Pure: no Home Assistant.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import datetime, timedelta, tzinfo
from typing import Any, Final

CHANGE_GRID_KWH: Final = 0.5
"""Grid charging in the plan that differs more than this is a change."""
AHEAD: Final = timedelta(hours=12)
WATCHED: Final = ("deliver", "hold")
"""Actions whose appearance or disappearance in the next 12 hours is a change."""
ENERGY_CAUSE_KWH: Final = 1.0
"""A day's use or solar that moved at least this much explains a change before the prices do."""
PRICE_CAUSE: Final = 0.01
"""€/kWh a day's mean price moved to count as a cause."""
SOC_CAUSE_KWH: Final = 0.3
SHARE_OF_LOAD: Final = 0.5
"""A part (temperature, appliances) that holds at least this share of a day's use change names it."""


def summarize(
    slots: Sequence[Any],
    steps: Sequence[Any],
    actions: Sequence[str],
    tz: tzinfo,
    battery_kwh: float | None,
    reason: str,
    temperature: Callable[[str], float | None] | None = None,
) -> dict[str, Any]:
    """The plan of one run in a few numbers (see the module)."""
    if not slots:
        return {}
    first = slots[0].start
    load: dict[str, float] = {}
    solar: dict[str, float] = {}
    appliance: dict[str, float] = {}
    buys: dict[str, list[float]] = {}
    known: set[str] = set()
    path: dict[str, float] = {}
    planned: dict[str, str] = {}
    grid = 0.0
    for slot, step, action in zip(slots, steps, actions, strict=False):
        day = slot.start.astimezone(tz).date().isoformat()
        load[day] = load.get(day, 0.0) + float(slot.load_kwh) + float(getattr(slot, "excluded_kwh", 0.0) or 0.0)
        solar[day] = solar.get(day, 0.0) + float(slot.solar_kwh)
        appliance[day] = appliance.get(day, 0.0) + float(getattr(slot, "appliance_kwh", 0.0) or 0.0)
        buys.setdefault(day, []).append(float(slot.buy))
        if not getattr(slot, "indicative", False):
            known.add(day)
        grid += float(getattr(step, "grid_charged", 0.0) or 0.0)
        key = slot.start.isoformat()
        path[key] = round(float(step.energy_after), 3)
        if slot.start < first + AHEAD:
            planned[key] = str(action)
    days = sorted(load)
    return {
        "at": first.isoformat(),
        "reason": reason,
        "grid_charge_kwh": round(grid, 3),
        "actions": planned,
        "battery_kwh": None if battery_kwh is None else round(battery_kwh, 3),
        "path": path,
        "load": {d: round(load[d], 3) for d in days},
        "solar": {d: round(solar[d], 3) for d in days},
        "appliance": {d: round(appliance[d], 3) for d in days},
        "temperature": {d: round(v, 3) for d in days if temperature is not None and (v := temperature(d)) is not None},
        "price": {d: round(sum(buys[d]) / len(buys[d]), 4) for d in days},
        "known_days": sorted(known),
    }


def changed(previous: Mapping[str, Any], new: Mapping[str, Any]) -> bool:
    """Grid charging moved more than 0.5 kWh, or delivering/holding came or went in the next 12 hours."""
    if abs(float(new.get("grid_charge_kwh") or 0.0) - float(previous.get("grid_charge_kwh") or 0.0)) > CHANGE_GRID_KWH:
        return True
    before, after = previous.get("actions") or {}, new.get("actions") or {}
    return any(before[k] != after[k] and (before[k] in WATCHED or after[k] in WATCHED) for k in set(before) & set(after))


def _largest(before: Mapping[str, float], after: Mapping[str, float]) -> tuple[str, float, float] | None:
    """The common day whose value moved most: (day, was, now)."""
    best: tuple[str, float, float] | None = None
    for day in sorted(set(before) & set(after)):
        if best is None or abs(after[day] - before[day]) > abs(best[2] - best[1]):
            best = (day, float(before[day]), float(after[day]))
    return best


def explain(previous: Mapping[str, Any], new: Mapping[str, Any]) -> dict[str, Any] | None:
    """``plan_changed`` with the largest cause, None when the plan did not clearly change."""
    if not previous or not new or not changed(previous, new):
        return None
    out: dict[str, Any] = {
        "why": "plan_changed",
        "at": new["at"],
        "grid_charge_kwh": [previous.get("grid_charge_kwh"), new.get("grid_charge_kwh")],
    }
    if new.get("reason") == "settings":
        return {**out, "cause": "settings"}
    candidates: list[tuple[float, dict[str, Any]]] = []
    load = _largest(previous.get("load") or {}, new.get("load") or {})
    if load is not None:
        day, was, now = load
        moved = now - was
        temp = (new.get("temperature") or {}).get(day, 0.0) - (previous.get("temperature") or {}).get(day, 0.0)
        appl = (new.get("appliance") or {}).get(day, 0.0) - (previous.get("appliance") or {}).get(day, 0.0)
        part = "profile"
        if moved and abs(temp) >= SHARE_OF_LOAD * abs(moved):
            part = "temperature"
        elif moved and abs(appl) >= SHARE_OF_LOAD * abs(moved):
            part = "appliance"
        candidates.append((abs(moved), {"cause": "load_forecast", "day": day, "was": round(was, 2), "now": round(now, 2), "reason": part}))
    solar = _largest(previous.get("solar") or {}, new.get("solar") or {})
    if solar is not None:
        day, was, now = solar
        candidates.append((abs(now - was), {"cause": "solar_forecast", "day": day, "was": round(was, 2), "now": round(now, 2)}))
    energy = max(candidates, key=lambda c: c[0], default=None)
    if energy is not None and energy[0] >= ENERGY_CAUSE_KWH:
        return {**out, **energy[1]}
    new_days = sorted(set(new.get("known_days") or ()) - set(previous.get("known_days") or ()))
    price = _largest(previous.get("price") or {}, new.get("price") or {})
    if new_days:
        return {**out, "cause": "prices", "day": new_days[0], "new": True}
    if price is not None and abs(price[2] - price[1]) >= PRICE_CAUSE:
        return {**out, "cause": "prices", "day": price[0], "was": price[1], "now": price[2]}
    expected = (previous.get("path") or {}).get(_quarter_before(new["at"]))
    actual = new.get("battery_kwh")
    if expected is not None and actual is not None and abs(actual - expected) >= SOC_CAUSE_KWH:
        return {**out, "cause": "soc", "was": round(expected, 2), "now": round(actual, 2)}
    if energy is not None and energy[0] > 0:
        return {**out, **energy[1]}
    return {**out, "cause": "other"}


def _quarter_before(at: str) -> str:
    """The previous plan's energy *after* the quarter that ended when this plan begins."""
    return (datetime.fromisoformat(at) - timedelta(minutes=15)).isoformat()


def keep(history: list[dict[str, Any]], summary: Mapping[str, Any], size: int = 2) -> Iterable[dict[str, Any]]:
    """The last ``size`` summaries, newest last."""
    history.append(dict(summary))
    del history[:-size]
    return history
