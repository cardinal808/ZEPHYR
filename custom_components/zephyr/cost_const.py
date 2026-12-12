"""Constants and helpers shared by the parts of ``CostRecorder`` (audit §4)."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import State
from homeassistant.util import dt as dt_util

from .core.price_window import parse_nordpool_raw
from .core.solar_history import energy_kwh

if TYPE_CHECKING:
    pass


def _number(state: State | None) -> float | None:
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN, ""):
        return None
    try:
        return float(state.state)
    except ValueError:
        return None


PRICE_CHECK_VERSION = 2
"""The whole log is checked against EnergyZero once per version of this check."""


PRICE_CHECK_DAYS = 2


PRICE_OFF_EUR = 0.10
"""€/kWh: a real price this far off EnergyZero's hour (and ``PRICE_OFF_SHARE``) is replaced."""


PRICE_OFF_SHARE = 0.5
"""Version of the one-off work on the stored history: 1 fills it (OPDRACHT-onvolledige-kwartieren
eis 5), 2 adds the solar savings split (OPDRACHT-besparing-zon), 3 fills the older months too."""


MAX_GAP_QUARTERS = 31 * 96
"""A longer interruption is not filled with quarters (a month of guesses helps nobody)."""


def _counter_kwh(state: State | None) -> float | None:
    value = _number(state)
    if value is None or state is None:
        return None
    return energy_kwh(value, state.attributes.get("unit_of_measurement"))


def market_price(state: State | None, start: datetime) -> float | None:
    """Bare market price (€/kWh) of the slot that contains ``start``, from a Nord Pool sensor."""
    if state is None:
        return None
    slots = parse_nordpool_raw(state.attributes.get("raw_today")) + parse_nordpool_raw(state.attributes.get("raw_tomorrow"))
    slot = next((s for s in slots if s.start <= start < s.end), None)
    if slot is None:
        return None
    unit = str(state.attributes.get("unit") or state.attributes.get("unit_of_measurement") or "")
    value = slot.price
    if "MWh" in unit:
        value /= 1000
    if state.attributes.get("price_in_cents") is True:
        value /= 100
    return value


def quarter_floor(moment: datetime) -> datetime:
    utc = dt_util.as_utc(moment)
    return utc.replace(minute=utc.minute - utc.minute % 15, second=0, microsecond=0)


def _month_key(start: datetime) -> str:
    return dt_util.as_local(start).strftime("%Y-%m")


def _days_in_month(day: date) -> int:
    nxt = date(day.year + (day.month == 12), day.month % 12 + 1, 1)
    return (nxt - date(day.year, day.month, 1)).days


def _needs_price(record: Mapping[str, Any]) -> bool:
    """An interpolated price, or none at all: to be replaced by a real one."""
    if record.get("price_source") == "fixed":
        return False  # a fixed contract needs no market price (OPDRACHT-vast-contract-zonder-prijssensor)
    return record.get("price_source") == "interpolated" or ("cost" in record and record.get("market") is None)
