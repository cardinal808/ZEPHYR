"""Use and costs per consumer (OPDRACHT-verbruik-per-apparaat-kosten, the *Savings* page).

Per quarter, per consumer with an energy counter: the counter's delta (kWh), × the quarter's
all-in buy price (the price of the cost log), also when the energy came from the battery or the
sun: what the battery and the sun save is shown apart on the page and must not count twice. The
part from the battery: kWh × (battery to the house ÷ house use), at most 1. The rest: house use
minus the consumers, at least 0.

Kept per day per consumer: ``[kwh, cost, battery_kwh, partial, hourly]`` (partial: the counter was
unavailable or went back within the day, or an hour had no price; hourly: the day was calculated
back from the counter's hourly statistics, ``hour_split``). ``REST`` is the key of the rest; a day without a known
house use has no rest. Pure Python.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any, Final

REST: Final = "_rest"
KEEP_DAYS: Final = 400
QUARTER_CAP_KWH: Final = 10.0
"""A counter step above this in one quarter is a glitch (40 kW), not use."""


@dataclass(frozen=True, slots=True)
class Step:
    delta: float | None
    """kWh since the last reading; None when it cannot be known (first reading, unavailable, back)."""
    partial: bool
    basis: float | None
    """The reading to count from next quarter."""


def counter_step(previous: float | None, reading: float | None) -> Step:
    """One counter over one quarter. The first reading only starts counting (a new consumer counts
    from when it was added); unavailable keeps the basis and marks the day partial; a counter that
    went back (a reset) or jumped starts again from the new reading and marks it partial too."""
    if reading is None:
        return Step(None, previous is not None, previous)
    if previous is None:
        return Step(None, False, reading)
    delta = reading - previous
    if delta < 0 or delta > QUARTER_CAP_KWH:
        return Step(None, True, reading)
    return Step(delta, False, reading)


def quarter_split(
    kwh: Mapping[str, float], house_kwh: float | None, battery_to_house_kwh: float, buy: float | None
) -> dict[str, tuple[float, float, float]]:
    """Per consumer (and ``REST``): (kWh, €, kWh from the battery) for one quarter."""
    price = buy or 0.0
    share = min(1.0, max(0.0, battery_to_house_kwh) / house_kwh) if house_kwh and house_kwh > 0 else 0.0
    out = {key: (value, value * price, value * share) for key, value in kwh.items()}
    if house_kwh is not None:
        rest = max(0.0, house_kwh - sum(kwh.values()))
        out[REST] = (rest, rest * price, rest * share)
    return out


def add_quarter(day: dict[str, list[Any]], split: Mapping[str, tuple[float, float, float]], partial: Iterable[str] = ()) -> None:
    """Add one quarter to a day: ``{id: [kwh, cost, battery_kwh, partial]}``."""
    for key, (kwh, cost, battery) in split.items():
        row = day.setdefault(key, [0.0, 0.0, 0.0, False, False])
        row[0] = round(row[0] + kwh, 5)
        row[1] = round(row[1] + cost, 5)
        row[2] = round(row[2] + battery, 5)
    for key in partial:
        day.setdefault(key, [0.0, 0.0, 0.0, False, False])[3] = True


def hour_totals(quarters: Iterable[Mapping[str, Any]]) -> tuple[float | None, float, float | None]:
    """One hour of the cost log: the house use (None unless every quarter knows it), the battery to
    the house (0 without the house use) and the mean all-in ``buy`` (None without any price)."""
    records = list(quarters)
    buys = [float(r["buy"]) for r in records if r.get("buy") is not None]
    buy = sum(buys) / len(buys) if buys else None
    known = bool(records) and all(r.get("house_kwh") is not None for r in records)
    if not known:
        return None, 0.0, buy
    house = sum(float(r["house_kwh"]) for r in records)
    battery = sum(max(0.0, float(r.get("discharge_kwh") or 0.0) - float(r.get("export_while_discharging_kwh") or 0.0)) for r in records)
    return house, battery, buy


def spread_back(gap: float, hourly: Mapping[Any, float]) -> dict[Any, float]:
    """OPDRACHT-verbruik-per-apparaat-vandaag-aanvullen: the kWh a consumer missed before its live
    counting began, laid over the day's first hours of its statistics (the gap is at the start)."""
    out: dict[Any, float] = {}
    for hour in sorted(hourly):
        if gap <= 0:
            break
        part = min(gap, max(0.0, hourly[hour]))
        if part > 0:
            out[hour] = part
            gap -= part
    return out


def hour_split(kwh: Mapping[str, float], quarters: Iterable[Mapping[str, Any]]) -> tuple[dict[str, tuple[float, float, float]], bool]:
    """One hour calculated back (OPDRACHT-verbruik-per-apparaat-terugrekenen): the consumers' kWh
    priced at the mean all-in ``buy`` of the hour's quarters of the cost log; the battery share and
    the rest only when every quarter knows the house use. Returns the split and whether the hour
    lacked a price (then no amount: the day is partial)."""
    house, battery, buy = hour_totals(quarters)
    split = quarter_split(kwh, house, battery, buy)
    if house is None:
        # Without the house use there is no share from the battery either.
        split = {k: (v[0], v[1], 0.0) for k, v in split.items()}
    return split, buy is None


def prune(days: dict[str, Any], today: date) -> None:
    """Keep ``KEEP_DAYS`` days, so *this year* is always complete."""
    oldest = date.fromordinal(today.toordinal() - KEEP_DAYS).isoformat()
    for key in [k for k in days if k < oldest]:
        del days[key]


def period(
    days: Mapping[str, Mapping[str, list[Any]]], first: date, last: date, names: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any] | None:
    """The rows of one period (from ``first`` to ``last``, local days), heaviest first, and the rest;
    None when there is nothing. A consumer removed since keeps counting in the days it existed."""
    totals: dict[str, list[Any]] = {}
    for key, day in days.items():
        if not first.isoformat() <= key <= last.isoformat():
            continue
        for consumer, kept in day.items():
            total = totals.setdefault(consumer, [0.0, 0.0, 0.0, False, 0])
            total[0] += kept[0]
            total[1] += kept[1]
            total[2] += kept[2]
            total[3] = total[3] or bool(kept[3])
            total[4] += 1 if len(kept) > 4 and kept[4] else 0
    rest = totals.pop(REST, None)
    rows = []
    for consumer, (kwh, cost, battery, partial, hourly_days) in totals.items():
        info = names.get(consumer) or {}
        row: dict[str, Any] = {
            "id": consumer,
            # #677: the own name, or None (the panel names it by its kind); never the internal id.
            "name": info.get("name") or None,
            "kind": info.get("kind"),
            "kwh": round(kwh, 3),
            "cost": round(cost, 2),
        }
        if battery > 0.0005:
            row["battery_kwh"] = round(battery, 3)
        if partial:
            row["partial"] = True
        if hourly_days:
            row["hourly_days"] = hourly_days  # days in this period calculated back per hour
        rows.append(row)
    if not rows:
        return None
    rows.sort(key=lambda r: -r["kwh"])
    return {"rows": rows, "rest": None if rest is None else {"kwh": round(rest[0], 3), "cost": round(rest[1], 2)}}
