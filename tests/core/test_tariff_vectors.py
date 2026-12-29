"""P4 §8: the published test vectors of energieprijzen-nl-be, for the vendored core and for
ZEPHYR's own path (table → Tariffs per day, hour average for hourly suppliers)."""

from __future__ import annotations

import dataclasses
import datetime as dt
import json
from pathlib import Path

import pytest

from zephyr_core.tariff_table import billed_market, parse_table
from zephyr_core.vendor.energieprijzen_core import __version__ as core_version
from zephyr_core.vendor.energieprijzen_core.vectors import check_vectors

ROOT = Path(__file__).resolve().parents[2]
TABLE = json.loads((ROOT / "custom_components/zephyr/data/tariffs.json").read_text(encoding="utf-8"))
VECTORS = json.loads((ROOT / "tests/fixtures/tariff_testvectors.json").read_text(encoding="utf-8"))


def test_vendored_core_passes_the_vectors() -> None:
    assert VECTORS["core_version"] == core_version
    assert check_vectors(VECTORS, TABLE) == []


@pytest.mark.parametrize("vector", VECTORS["vectors"], ids=lambda v: f"{v['supplier']}-{v['date']}-{len(v['user_values'])}")
def test_zephyr_tariffs_match_the_vectors(vector: dict) -> None:
    table = parse_table(TABLE)
    day = dt.date.fromisoformat(vector["date"])
    relief = vector["user_values"].get("battery_tax_relief")  # core 0.22: a yes/no, not an amount
    tariffs = table.tariffs(vector["supplier"], day, vector["user_values"], options=vector.get("options") or (), battery_tax_relief=relief)
    assert tariffs is not None
    # Core 0.19: the fields that are an indication from comparison sites (not the supplier's own).
    assert list(tariffs.estimated) == list(vector.get("estimated") or [])
    # Core 0.20: of those, the fields the sites disagree on (a proposal to check).
    assert list(tariffs.estimated_open) == list(vector.get("estimated_open") or [])
    if vector.get("bonus_used_kwh") is not None:  # core 0.14: the export counted towards the yearly cap
        tariffs = dataclasses.replace(tariffs, bonus_used_kwh=vector["bonus_used_kwh"])
    # Core 0.15: a home battery in the household, the bonus received, the contract start.
    args = vector.get("bonus_args") or {}
    tariffs = dataclasses.replace(
        tariffs,
        has_battery=bool(args.get("has_battery", False)),
        bonus_used_eur=args.get("bonus_used_eur"),
        contract_start=dt.date.fromisoformat(args["contract_start"]) if args.get("contract_start") else None,
    )
    market = {dt.datetime.fromisoformat(m["start"]): m["price"] for m in vector["market"]}
    tol = VECTORS["tolerance"] * 10
    for expected in vector["expected"]:
        start = dt.datetime.fromisoformat(expected["start"])
        billed = billed_market(start, market[start], tariffs.resolution_minutes, market.get)
        assert billed == pytest.approx(expected["market"], abs=tol)
        assert tariffs.buy(billed) == pytest.approx(expected["buy"], abs=tol), start
        sell, part = tariffs.sell(billed, start, expected["daylight"])
        if expected.get("sell_battery") is not None and expected["sell_in_saldo"] is None:
            assert tariffs.sell_battery(billed, start, expected["daylight"]) == pytest.approx(expected["sell_battery"], abs=tol), start
            if expected.get("sell_battery_grid") is not None:
                # Core 0.22: grid power out of the battery, with the double energy tax corrected or not.
                grid = tariffs.sell_battery(billed, start, expected["daylight"]) + tariffs.tax_relief_per_kwh()
                assert grid == pytest.approx(expected["sell_battery_grid"], abs=tol), start
        within, outside = expected["sell_in_saldo"], expected["sell"]
        if within is not None:
            assert sell == pytest.approx(within, abs=tol), start
            if outside is not None:
                assert part == pytest.approx(within - outside, abs=tol)
        elif outside is not None:
            assert sell == pytest.approx(outside, abs=tol), start
            assert part == 0.0
        else:
            # No export margin known: ZEPHYR counts the market price (P4 §7) and asks for the value.
            assert sell == pytest.approx(billed, abs=tol)
            assert "markup_export" in tariffs.missing


@pytest.mark.parametrize("vector", VECTORS["fixed_vectors"], ids=lambda v: f"fixed-{v['date']}")
def test_zephyr_fixed_contract_matches_the_vectors(vector: dict) -> None:
    """V18 through ZEPHYR's path: amounts entered incl. VAT (as on a tariff sheet), the core's results."""
    table = parse_table(TABLE)
    day = dt.date.fromisoformat(vector["date"])
    c = vector["contract"]
    vat = 1.21
    entered = {
        "supply": c["supply"] * vat,
        "supply_offpeak": None if c.get("supply_offpeak") is None else c["supply_offpeak"] * vat,
        "feed_in": c.get("feed_in"),
        "feed_in_cost": (c.get("feed_in_cost") or 0.0) * vat,
    }
    tariffs = table.fixed_tariffs(day, entered)
    assert tariffs is not None
    tol = VECTORS["tolerance"] * 10
    for expected in vector["expected"]:
        start = dt.datetime.fromisoformat(expected["start"])
        assert tariffs.offpeak(start) == expected["offpeak"]
        assert tariffs.buy(0.123, start) == pytest.approx(expected["buy"], abs=tol), start
        sell, part = tariffs.sell(0.123, start)
        if expected["sell_in_saldo"] is not None:
            assert sell == pytest.approx(expected["sell_in_saldo"], abs=tol)
            assert sell - part == pytest.approx(expected["sell"], abs=tol)
        else:
            assert sell == pytest.approx(expected["sell"], abs=tol) and part == 0.0


@pytest.mark.parametrize("vector", VECTORS["be_vectors"], ids=lambda v: f"be-{v['supplier']}-{v['grid_area']}-{v['date']}")
def test_zephyr_belgian_tariffs_match_the_vectors(vector: dict) -> None:
    """Core 0.12 (P5b-1) through ZEPHYR's path: grid area, no net metering, factor on Belpex."""
    table = parse_table(TABLE)
    day = dt.date.fromisoformat(vector["date"])
    if vector.get("contract") == "variable":
        # Core 0.17: a Belgian variable contract; ZEPHYR has no rules for it yet and says so.
        assert table.tariffs(vector["supplier"], day, vector["user_values"], grid_area=vector["grid_area"]) is None
        assert table.be_missing(vector["supplier"], day, vector["user_values"], vector["grid_area"]) == "contract:dynamic"
        assert table.options(vector["supplier"], day) == [] and table.field_info(vector["supplier"], day)["markup_export"] is None
        return
    tariffs = table.tariffs(vector["supplier"], day, vector["user_values"], grid_area=vector["grid_area"])
    assert tariffs is not None and tariffs.country == "BE"
    market = {dt.datetime.fromisoformat(m["start"]): m["price"] for m in vector["market"]}
    tol = VECTORS["tolerance"] * 10
    for expected in vector["expected"]:
        start = dt.datetime.fromisoformat(expected["start"])
        billed = billed_market(start, market[start], tariffs.resolution_minutes, market.get)
        assert billed == pytest.approx(expected["market"], abs=tol)
        assert tariffs.buy(billed) == pytest.approx(expected["buy"], abs=tol), start
        sell, part = tariffs.sell(billed, start)
        assert part == 0.0  # no net metering
        if expected["sell"] is not None:
            assert sell == pytest.approx(expected["sell"], abs=tol), start


@pytest.mark.parametrize("vector", VECTORS.get("month_vectors") or [], ids=lambda v: f"{v['supplier']}-{v['month']}")
def test_zephyr_month_floor_matches_the_vectors(vector: dict) -> None:
    """Core 0.21: the legal monthly floor through ZEPHYR's own cost log (every quarter of the month
    at the vector's price and export) gives the core's correction."""
    import datetime as dt

    from zephyr_core.costs import Pools, QuarterInput, add_to_day, evaluate, summarize

    year, month = (int(x) for x in vector["month"].split("-"))
    first = dt.date(year, month, 1)
    nxt = dt.date(year + month // 12, month % 12 + 1, 1)
    tz = dt.UTC
    from zoneinfo import ZoneInfo

    nl = ZoneInfo("Europe/Amsterdam")
    start = dt.datetime(year, month, 1, tzinfo=nl).astimezone(tz)
    end = dt.datetime(nxt.year, nxt.month, 1, tzinfo=nl).astimezone(tz)
    table = parse_table(TABLE)
    low, high = VECTORS["daylight"]["local_hours"]
    days: dict[str, dict] = {}
    pools = Pools()
    count = 0
    t = start
    while t < end:
        local = t.astimezone(nl)
        tariffs = table.tariffs(vector["supplier"], local.date(), vector["user_values"], options=vector.get("options") or ())
        assert tariffs is not None
        q = QuarterInput(
            start=t,
            minutes=15,
            import_kwh=0.0,
            export_kwh=vector["kwh_per_quarter"],
            charge_kwh=0.0,
            discharge_kwh=0.0,
            solar_kwh=None,
            market=vector["price_per_quarter"],
            daylight=low <= local.hour < high,
        )
        add_to_day(days.setdefault(local.date().isoformat(), {}), evaluate(q, tariffs, pools, 31))
        count += 1
        t += dt.timedelta(minutes=15)
    assert count == vector["expected"]["quarters"]
    s = summarize(days, first, nxt - dt.timedelta(days=1), tariffs)
    assert s.month_floor_correction == pytest.approx(vector["expected"]["correction"], abs=0.01)
