"""OPDRACHT-verbruik-per-apparaat-terugrekenen: calculating consumer use back per hour (made-up data)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.zephyr.consumer_costs import ConsumerCosts
from custom_components.zephyr.core.consumer_costs import REST

WASHER = ("wash", "Wasmachine", "washer", ["sensor.washer_kwh"])
HEAT = ("heat", "Warmtepomp", "heat_pump", ["sensor.heat_kwh"])


class _Costs:
    """The parts of the cost log the back-calculation reads."""

    def __init__(self, records: list[dict[str, Any]]) -> None:
        self.days = {"2026-12-01": {}}
        self.current_month = "2026-12"
        self.current = records


def _quarters(day: str, buy: float = 0.30, house: float | None = 0.5, discharge: float = 0.25) -> list[dict[str, Any]]:
    start = datetime.fromisoformat(f"{day}T00:00:00+01:00").astimezone(UTC)
    return [
        {"start": (start + timedelta(minutes=15 * i)).isoformat(), "buy": buy, "house_kwh": house, "discharge_kwh": discharge}
        for i in range(96)
    ]


def _changes(days: list[str], kwh_per_hour: float) -> dict[datetime, float]:
    out = {}
    for day in days:
        start = datetime.fromisoformat(f"{day}T00:00:00+01:00").astimezone(UTC)
        for h in range(24):
            out[start + timedelta(hours=h)] = kwh_per_hour
    return out


async def _run(hass: HomeAssistant, costs: ConsumerCosts, log: _Costs, consumers: list, changes: dict) -> None:
    with (
        patch.object(ConsumerCosts, "_consumers", lambda self, entry: consumers),
        patch.object(ConsumerCosts, "_hourly_changes", lambda self, entities, start, end: _async(changes)),
    ):
        await costs.async_backfill(None, log)  # type: ignore[arg-type]


async def _async(value: Any) -> Any:
    return value


async def test_missing_days_are_filled_counted_days_stay_and_it_runs_once(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(datetime(2026, 12, 14, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    days = ["2026-12-10", "2026-12-11", "2026-12-12"]
    log = _Costs([q for d in days for q in _quarters(d)])
    costs = ConsumerCosts(hass, "test")
    counted = [0.7, 0.21, 0.0, False, False]
    costs.days["2026-12-12"] = {"wash": list(counted), REST: [10.0, 3.0, 5.0, False, False]}  # counted per quarter
    await _run(hass, costs, log, [WASHER], {"sensor.washer_kwh": _changes(days, 0.1)})
    # Two missing days filled: 24 × 0.1 kWh at 0.30, half from the battery (0.25 of 0.5 per quarter).
    for day in days[:2]:
        kwh, cost, battery, partial, hourly = costs.days[day]["wash"]
        assert kwh == pytest.approx(2.4) and cost == pytest.approx(0.72) and battery == pytest.approx(1.2)
        assert hourly is True and partial is False
        assert costs.days[day][REST][0] == pytest.approx(24 * 2.0 - 2.4)  # house 2 kWh per hour
    assert costs.days["2026-12-12"]["wash"] == counted  # never overwritten
    assert costs.backfilled["wash"]["days"] == 2
    view = costs.view(dt_util.now().date())
    assert view is not None and view["periods"]["month"]["rows"][0]["hourly_days"] == 2

    # A second start: nothing again.
    before = {d: dict(v) for d, v in costs.days.items()}
    await _run(hass, costs, log, [WASHER], {"sensor.washer_kwh": _changes(days, 9.9)})
    assert costs.days == before


async def test_a_new_consumer_is_calculated_back_and_taken_out_of_the_rest(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(datetime(2026, 12, 14, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    log = _Costs(_quarters("2026-12-12", house=None))
    costs = ConsumerCosts(hass, "test")
    costs.days["2026-12-12"] = {"wash": [0.7, 0.21, 0.0, False, False], REST: [10.0, 3.0, 0.0, False, False]}
    costs.backfilled["wash"] = {"counters": WASHER[3], "until": "2026-12-13", "days": 0}
    await _run(hass, costs, log, [WASHER, HEAT], {"sensor.heat_kwh": _changes(["2026-12-12"], 0.2)})
    heat = costs.days["2026-12-12"]["heat"]
    assert heat[0] == pytest.approx(4.8) and heat[2] == 0.0  # no house use known: no battery share
    assert costs.days["2026-12-12"][REST][0] == pytest.approx(10.0 - 4.8)  # its use was in the rest
    assert costs.days["2026-12-12"]["wash"] == [0.7, 0.21, 0.0, False, False]


async def test_an_hour_without_a_price_makes_the_day_partial(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(datetime(2026, 12, 14, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    log = _Costs(_quarters("2026-12-11")[4:])  # the first hour has no quarters in the log
    costs = ConsumerCosts(hass, "test")
    await _run(hass, costs, log, [WASHER], {"sensor.washer_kwh": _changes(["2026-12-11"], 0.1)})
    kwh, cost, _battery, partial, _hourly = costs.days["2026-12-11"]["wash"]
    assert kwh == pytest.approx(2.4) and cost == pytest.approx(23 * 0.1 * 0.30) and partial is True


class _Entry:
    """The parts of the config entry ``quarter_closed`` uses: the cost log and background tasks."""

    def __init__(self, log: _Costs) -> None:
        self.runtime_data = type("R", (), {"costs": log})()
        self.tasks: list[Any] = []

    def async_create_background_task(self, hass: HomeAssistant, coro: Any, name: str) -> None:
        self.tasks.append(coro)

    async def run(self) -> None:
        while self.tasks:
            await self.tasks.pop(0)


def _record(quarter: datetime) -> dict[str, Any]:
    return {"start": quarter.isoformat(), "buy": 0.30, "house_kwh": 0.5, "discharge_kwh": 0.25}


async def test_today_before_the_counting_began_is_added_once(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """OPDRACHT-verbruik-per-apparaat-vandaag-aanvullen: the update at 22:00 fills 00:00–22:00."""
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    tz = dt_util.get_default_time_zone()
    log = _Costs(_quarters("2026-12-14"))
    entry = _Entry(log)
    costs = ConsumerCosts(hass, "test")
    costs.backfilled["wash"] = {"counters": WASHER[3], "until": "2026-12-13", "days": 0, "stats": "ok"}
    stats = {
        "sensor.washer_kwh": {h: v for h, v in _changes(["2026-12-14"], 0.1).items() if h < datetime(2026, 12, 14, 21, 0, tzinfo=UTC)}
    }  # 00–22 local
    hass.states.async_set("sensor.washer_kwh", "10.0", {"unit_of_measurement": "kWh"})
    with (
        patch.object(ConsumerCosts, "_consumers", lambda self, entry: [WASHER]),
        patch.object(ConsumerCosts, "_hourly_changes", lambda self, entities, start, end: _async(stats)),
    ):
        # 21:45–22:00: the first quarter only sets the basis; 22:00–22:15 counts 0.1 kWh live.
        first = datetime(2026, 12, 14, 21, 45, tzinfo=tz)
        freezer.move_to(first + timedelta(minutes=15))
        costs.quarter_closed(entry, first, _record(first))  # type: ignore[arg-type]
        assert costs.fill["2026-12-14"]["snap"]["wash"][1] == 0.0
        hass.states.async_set("sensor.washer_kwh", "10.1", {"unit_of_measurement": "kWh"})
        second = first + timedelta(minutes=15)
        freezer.move_to(second + timedelta(minutes=15))
        costs.quarter_closed(entry, second, _record(second))  # type: ignore[arg-type]
        await entry.run()
        kwh, cost, battery, partial, hourly = costs.days["2026-12-14"]["wash"]
        assert kwh == pytest.approx(0.1 + 2.2) and cost == pytest.approx(2.3 * 0.30) and battery == pytest.approx(2.3 / 2)
        assert hourly is True and partial is False
        # The rest: 22 hours of 2 kWh minus the washer, plus the live quarter (0.5 − 0.1).
        assert costs.days["2026-12-14"][REST][0] == pytest.approx(22 * (2.0 - 0.1) + 0.4)

        # The next quarters only add the live use; another run adds nothing.
        before = [list(r) for r in costs.days["2026-12-14"].values()]
        hass.states.async_set("sensor.washer_kwh", "10.3", {"unit_of_measurement": "kWh"})
        third = second + timedelta(minutes=15)
        costs.quarter_closed(entry, third, _record(third))  # type: ignore[arg-type]
        assert not entry.tasks
        assert costs.days["2026-12-14"]["wash"][0] == pytest.approx(before[0][0] + 0.2)
        await costs.async_fill_days(entry, log, third)  # type: ignore[arg-type]
        assert costs.days["2026-12-14"]["wash"][0] == pytest.approx(before[0][0] + 0.2)


async def test_the_fill_waits_for_the_last_hour_of_statistics(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    tz = dt_util.get_default_time_zone()
    log = _Costs(_quarters("2026-12-14"))
    costs = ConsumerCosts(hass, "test")
    costs.fill["2026-12-14"] = {"started": ["wash"], "snap": {"wash": [datetime(2026, 12, 14, 22, 0, tzinfo=tz).isoformat(), 0.0]}}
    costs.fill["2026-12-14"].update({"filled": [], "rest_from": None})
    early = {
        "sensor.washer_kwh": {h: v for h, v in _changes(["2026-12-14"], 0.1).items() if h < datetime(2026, 12, 14, 20, 0, tzinfo=UTC)}
    }  # up to 21:00 local
    now = datetime(2026, 12, 14, 22, 15, tzinfo=tz)
    with (
        patch.object(ConsumerCosts, "_consumers", lambda self, entry: [WASHER]),
        patch.object(ConsumerCosts, "_hourly_changes", lambda self, entities, start, end: _async(early)),
    ):
        await costs.async_fill_days(None, log, now)  # type: ignore[arg-type]
    assert "wash" not in costs.days.get("2026-12-14", {}) and costs.fill["2026-12-14"]["filled"] == []


async def test_the_diagnostics_say_whether_statistics_were_found(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(datetime(2026, 12, 14, 12, 0, tzinfo=dt_util.get_default_time_zone()))
    log = _Costs(_quarters("2026-12-12"))
    costs = ConsumerCosts(hass, "test")
    cool = ("cool", "Airco", "airco", ["sensor.cool_kwh"])
    changes = {"sensor.washer_kwh": _changes(["2026-12-12"], 0.1), "sensor.cool_kwh": _changes(["2026-12-12"], 0.0)}
    await _run(hass, costs, log, [WASHER, HEAT, cool], changes)
    assert {k: v["stats"] for k, v in costs.backfilled.items()} == {"wash": "ok", "heat": "none", "cool": "zero"}


async def test_after_the_update_yesterday_is_filled_up_to_its_statistics(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Running the version before: yesterday's live total is its snapshot at midnight; the rest is only taken out."""
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    tz = dt_util.get_default_time_zone()
    freezer.move_to(datetime(2026, 12, 15, 0, 20, tzinfo=tz))
    costs = ConsumerCosts(hass, "test")
    stored = {
        "days": {"2026-12-14": {"wash": [1.0, 0.3, 0.5, False, False], REST: [5.0, 1.5, 2.5, False, False]}},
        "names": {"wash": {"name": "Wasmachine", "kind": "washer"}},
        "readings": {"sensor.washer_kwh": 12.0},
        "backfilled": {"wash": {"counters": WASHER[3], "until": "2026-12-13", "days": 0, "stats": "ok"}},
    }
    with patch.object(costs._store, "async_load", lambda: _async(stored)):
        await costs.async_load()
    log = _Costs(_quarters("2026-12-14"))
    with (
        patch.object(ConsumerCosts, "_consumers", lambda self, entry: [WASHER]),
        patch.object(
            ConsumerCosts,
            "_hourly_changes",
            lambda self, entities, start, end: _async({"sensor.washer_kwh": _changes(["2026-12-14"], 0.1)}),
        ),
    ):
        await costs.async_fill_days(None, log, dt_util.utcnow())  # type: ignore[arg-type]
        assert costs.days["2026-12-14"]["wash"][0] == pytest.approx(2.4) and costs.days["2026-12-14"]["wash"][4] is True
        assert costs.days["2026-12-14"][REST][0] == pytest.approx(5.0 - 1.4)
        await costs.async_fill_days(None, log, dt_util.utcnow())  # type: ignore[arg-type]
        assert costs.days["2026-12-14"]["wash"][0] == pytest.approx(2.4)


def _late_counted_day() -> dict[str, list[Any]]:
    """14 December counted live only 22:00–24:00: 0.2 kWh washer, the rest 8 × 0.5 − 0.2."""
    return {"wash": [0.2, 0.06, 0.1, False], REST: [3.8, 1.14, 1.9, False]}  # four fields, as stored before ``hourly``


async def _close(hass: HomeAssistant, costs: ConsumerCosts, now: datetime) -> None:
    with (
        patch.object(ConsumerCosts, "_consumers", lambda self, entry: [WASHER]),
        patch.object(
            ConsumerCosts,
            "_hourly_changes",
            lambda self, entities, start, end: _async({"sensor.washer_kwh": _changes(["2026-12-14"], 0.1)}),
        ),
    ):
        await costs.async_fill_days(None, _Costs(_quarters("2026-12-14")), now)  # type: ignore[arg-type]


async def test_a_day_counted_before_the_fill_existed_is_repaired_once(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Vervolg 2: ``fill`` stored already (no transition), yesterday never ``started``: repaired once."""
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    tz = dt_util.get_default_time_zone()
    freezer.move_to(datetime(2026, 12, 15, 0, 50, tzinfo=tz))
    costs = ConsumerCosts(hass, "test")
    stored = {
        "days": {"2026-12-14": _late_counted_day()},
        "names": {"wash": {"name": "Wasmachine", "kind": "washer"}},
        "readings": {"sensor.washer_kwh": 12.0},
        "backfilled": {"wash": {"counters": WASHER[3], "until": "2026-12-13", "days": 0, "stats": "ok"}},
        "fill": {"2026-12-14": {"started": [], "snap": {}, "filled": [], "rest_from": None}},
    }
    with patch.object(costs._store, "async_load", lambda: _async(stored)):
        await costs.async_load()
    await _close(hass, costs, dt_util.utcnow())
    wash = costs.days["2026-12-14"]["wash"]
    assert wash[0] == pytest.approx(2.4) and wash[1] == pytest.approx(2.4 * 0.30) and wash[4] is True
    # The live rest began at 22:00 (estimated from the house use): the 22 hours before get house − washer.
    assert costs.days["2026-12-14"][REST][0] == pytest.approx(3.8 + 22 * (2.0 - 0.1))
    diag = costs.diagnostics()
    assert diag["fill_version"] == 2 and diag["fill"]["2026-12-15"]["tracked"] is True
    before = [list(r) for r in costs.days["2026-12-14"].values()]
    await _close(hass, costs, dt_util.utcnow() + timedelta(hours=1))
    assert [list(r) for r in costs.days["2026-12-14"].values()] == before


async def test_the_day_close_adds_the_hours_not_counted_live(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Vervolg 2: a tracked day with only 22:00–24:00 live is completed to its statistics once."""
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    tz = dt_util.get_default_time_zone()
    freezer.move_to(datetime(2026, 12, 15, 1, 0, tzinfo=tz))
    costs = ConsumerCosts(hass, "test")
    costs.days["2026-12-14"] = _late_counted_day()
    hours = [datetime(2026, 12, 14, h, 0, tzinfo=tz).astimezone(UTC).isoformat() for h in (22, 23)]
    state = costs._day_state(datetime(2026, 12, 14).date())
    state["h"] = {"wash": {h: [0.1, 4] for h in hours}}
    state["rq"] = dict.fromkeys(hours, 4.0)
    await _close(hass, costs, dt_util.utcnow())
    assert costs.days["2026-12-14"]["wash"][0] == pytest.approx(2.4)
    assert costs.days["2026-12-14"][REST][0] == pytest.approx(3.8 + 22 * (2.0 - 0.1))
    assert state["done"] is True and state["closed"] == ["wash"]
    await _close(hass, costs, dt_util.utcnow() + timedelta(hours=1))
    assert costs.days["2026-12-14"]["wash"][0] == pytest.approx(2.4)


async def test_a_day_counted_in_full_is_left_alone_at_the_close(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    tz = dt_util.get_default_time_zone()
    freezer.move_to(datetime(2026, 12, 15, 1, 0, tzinfo=tz))
    costs = ConsumerCosts(hass, "test")
    costs.days["2026-12-14"] = {"wash": [2.3, 0.69, 1.15, False, False]}
    state = costs._day_state(datetime(2026, 12, 14).date())
    start = datetime(2026, 12, 14, 0, 0, tzinfo=tz).astimezone(UTC)
    state["h"] = {"wash": {(start + timedelta(hours=h)).isoformat(): [0.0958, 4] for h in range(24)}}
    await _close(hass, costs, dt_util.utcnow())
    assert costs.days["2026-12-14"]["wash"][0] == 2.3  # every quarter live: the statistics' 2.4 is not added
