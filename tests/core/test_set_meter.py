"""OPDRACHT-ac-meter-per-set: the own AC meter of a set and its check against the set's report."""

from __future__ import annotations

from zephyr_core.set_meter import (
    ETA_MAX,
    MISMATCH_FOR_S,
    MeterConfig,
    MeterHour,
    MismatchWatch,
    Reading,
    energy_issue,
    history_result,
    meter_power,
    meter_together,
    meter_week,
    planner_etas,
    power_check,
    round_trip,
)

W = Reading(0.0, "W", "measurement")


def _w(value: float, unit: str = "W") -> Reading:
    return Reading(value, unit, "measurement")


def test_signed_split_and_inverted_power() -> None:
    signed = MeterConfig(power_mode="signed", power_entity="sensor.p")
    assert meter_power(signed, {"sensor.p": _w(760)}) == (760, None)
    assert meter_power(MeterConfig(power_mode="signed", power_entity="sensor.p", invert=True), {"sensor.p": _w(0.76, "kW")}) == (-760, None)
    split = MeterConfig(power_mode="split", power_in_entity="sensor.i", power_out_entity="sensor.o")
    assert meter_power(split, {"sensor.i": _w(0), "sensor.o": _w(800)}) == (-800, None)
    assert meter_power(signed, {"sensor.p": Reading(5.0, "kWh", "total_increasing")}) == (None, "unit")
    assert meter_power(signed, {}) == (None, "unavailable")


def test_settings_round_trip_and_empty_is_no_meter() -> None:
    cfg = MeterConfig.from_data(
        {"power_mode": "signed", "power_entity": "sensor.p", "energy_in_entity": "sensor.a", "energy_out_entity": "sensor.b"}
    )
    assert cfg is not None and cfg.has_power and cfg.has_energy
    assert MeterConfig.from_data(cfg.as_data()) == cfg
    assert MeterConfig.from_data({"power_mode": "none"}) is None
    assert MeterConfig.from_data(None) is None
    assert cfg.diagnostics() == {"power_mode": "signed", "has_energy": True, "has_soc": False}


def test_the_check_against_the_report() -> None:
    """800 W reported, 760 W measured: 5 %, fine. 600 W for 10 minutes: mismatch."""
    ok = power_check(-760, None, -800, None, 0.0)
    assert ok["ok"] and ok["diff_pct"] == 5 and ok["issue"] is None
    watch = MismatchWatch()
    assert not watch.update(-600, -800, 0.0)
    assert not watch.update(-600, -800, MISMATCH_FOR_S - 1)
    assert watch.update(-600, -800, MISMATCH_FOR_S)  # once
    assert not watch.update(-600, -800, MISMATCH_FOR_S + 30)
    assert power_check(-600, None, -800, watch.since, MISMATCH_FOR_S)["issue"] == "mismatch"
    assert power_check(760, None, -800, None, 0.0)["issue"] == "sign"
    assert power_check(10, None, 5, None, 0.0)["issue"] == "idle"
    assert not watch.update(-790, -800, MISMATCH_FOR_S + 60) and watch.since is None  # back in line


def test_an_energy_counter_must_be_a_total() -> None:
    assert energy_issue(Reading(120.5, "kWh", "total_increasing")) is None
    assert energy_issue(Reading(120.5, "kWh", "measurement")) == "state_class"
    assert energy_issue(Reading(120.5, "W", "total_increasing")) == "unit"
    assert energy_issue(None) == "unavailable"


def _hours(n: int, **fields: float | None) -> list[MeterHour]:
    from datetime import UTC, datetime, timedelta

    t0 = datetime(2026, 12, 1, tzinfo=UTC)
    return [MeterHour(start=t0 + timedelta(hours=i), **fields) for i in range(n)]  # type: ignore[arg-type]


def test_round_trip_from_the_meter() -> None:
    """In 10 kWh, out 8.4 kWh, the same SoC at both ends: 84 %. The set reported 88 %."""
    hours = _hours(10, meter_in=1.0, meter_out=0.84, soc=50.0, set_w=0.0)
    hours[0] = MeterHour(hours[0].start, 1.0, 0.84, 50.0, 1000.0)
    week = meter_week(hours, 10.0, lambda m: m.date())
    assert week["efficiency_meter"] == 0.84 and week["efficiency_meter_days"] == 1
    assert round_trip(10.0, 8.8, 50.0, 50.0, 10.0) == 0.88
    # A change in storage: 2 kWh more in the battery at the end.
    assert round_trip(12.0, 8.4, 30.0, 50.0, 10.0) == 0.84
    assert round_trip(1.0, 0.9, 50.0, 50.0, 10.0) is None  # too little


def test_set_efficiency_uses_the_soc_of_the_hours_its_power_covers() -> None:
    """The set's power only for the last part of the week (sensor off or gone before): the change in
    storage is taken over those hours, not from the SoC at the start of the week."""
    early = _hours(24, soc=20.0)  # no power data: SoC 20 %
    late = [
        MeterHour(early[-1].start + (i + 1) * (early[1].start - early[0].start), soc=soc, set_w=w)
        for i, (soc, w) in enumerate([(80.0, 2000.0), (90.0, 1000.0), (90.0, -2000.0), (70.0, -1400.0), (60.0, 0.0)])
    ]
    # Over the covered hours: in 3.0 kWh, out 3.4 kWh, SoC 80 → 60 % (2 kWh less stored): 3.4 / 5.0.
    assert meter_week([*early, *late], 10.0, lambda m: m.date())["efficiency"] == 0.68
    assert meter_week(early, 10.0, lambda m: m.date())["efficiency"] is None  # no power data at all


def test_stand_by_from_the_rest_hours() -> None:
    hours = _hours(8, meter_in=0.011, meter_out=0.0, soc=50.0, set_w=0.0)
    assert meter_week(hours, 10.0, lambda m: m.date())["standby_w"] == 11
    assert meter_week(hours[:5], 10.0, lambda m: m.date())["standby_w"] is None  # too few hours


def test_together_adds_the_sets_up() -> None:
    a = {"efficiency_meter": 0.84, "meter_in_kwh": 10.0, "meter_out_kwh": 8.4, "stored_kwh": 0.0}
    b = {"efficiency_meter": 0.80, "meter_in_kwh": 5.0, "meter_out_kwh": 4.0, "stored_kwh": 0.0}
    assert meter_together([a, b]) == round(12.4 / 15.0, 3)
    assert meter_together([{"efficiency_meter": None}]) is None


def _cycles(days: int, eff: float, standby_kwh: float = 0.0, with_soc: bool = True) -> list[MeterHour]:
    """Each day: 4 hours charging 0.75 kWh, 4 hours delivering, back to 50 % at midnight; rest hours
    with a little stand-by."""
    from datetime import UTC, datetime, timedelta

    t0 = datetime(2026, 9, 1, tzinfo=UTC)
    out = []
    for d in range(days):
        for h in range(24):
            moment = t0 + timedelta(days=d, hours=h)
            if 2 <= h < 6:
                row = MeterHour(moment, 0.75, 0.0, 50.0 + (h - 1) * 6 if with_soc else None, 750.0)
            elif 18 <= h < 22:
                row = MeterHour(moment, 0.0, 0.75 * eff, 74.0 - (h - 18) * 6 if with_soc else None, -700.0)
            else:
                soc = (74.0 if 6 <= h < 18 else 50.0) if with_soc else None
                row = MeterHour(moment, standby_kwh, 0.0, soc, 0.0)
            out.append(row)
    return out


def test_history_over_periods_with_the_same_soc() -> None:
    result = history_result(_cycles(90, 0.84), lambda m: m.strftime("%Y-%m"))
    assert result["state"] == "done" and result["method"] == "same_soc"
    assert result["efficiency"] == 0.84 and result["periods"] >= 12
    assert result["spread"] == [0.84, 0.84]
    assert [m["month"] for m in result["months"]] == ["2026-09", "2026-10", "2026-11"]
    assert result["days"] == 90 and (result["from"], result["to"]) == ("2026-09-01", "2026-11-29")


def test_history_takes_the_stand_by_apart_for_the_planner() -> None:
    result = history_result(_cycles(30, 0.84, standby_kwh=0.011), lambda m: m.strftime("%Y-%m"))
    assert result["standby_w"] == 11
    assert result["efficiency"] < 0.84 < result["efficiency_ex_standby"] + 0.001


def test_history_without_soc_or_too_short() -> None:
    total = history_result(_cycles(30, 0.84, with_soc=False), lambda m: m.strftime("%Y-%m"))
    assert total["method"] == "total" and total["efficiency"] == 0.84 and total["spread"] is None
    assert history_result(_cycles(3, 0.84), lambda m: m.strftime("%Y-%m"))["error"] == "too_short"
    assert history_result([], lambda m: m)["error"] == "no_statistics"


def test_a_round_trip_split_like_the_learned_one() -> None:
    eta_in, eta_out = planner_etas(0.93, 0.90, 0.81)
    assert round(eta_in * eta_out, 3) == 0.81 and round(eta_in / eta_out, 3) == round(0.93 / 0.90, 3)


def test_an_implausible_learned_split_is_split_evenly() -> None:
    """OPDRACHT-planner-rendement-splitsing: learned 0.85 / 1.00 gave 84 % / 99 % (capped, product off)."""
    eta_in, eta_out = planner_etas(0.85, 1.00, 0.83)
    assert round(eta_in * eta_out, 3) == 0.83
    assert eta_in == eta_out == round(0.83**0.5, 4)
    assert max(eta_in, eta_out) < 0.95


def test_a_side_above_the_maximum_keeps_the_round_trip() -> None:
    eta_in, eta_out = planner_etas(0.95, 0.91, 0.95)  # ratio 1.044: out 0.954, in 0.996
    assert eta_in == ETA_MAX and round(eta_in * eta_out, 3) == 0.95


def test_the_small_power_steps_carry_the_meter() -> None:
    """§D: with a meter on every set the step has ``meter_w`` (the socket), next to the reported AC."""
    from zephyr_core.test_summary import summarize

    reports = [{"t": t, "set": 1, "home": 100, "grid_in": 0, "dc": 110, "meter": -92} for t in range(0, 60, 2)]
    out = summarize({"power": -100, "duration": 60, "reports": reports})
    assert out["ac_w"] == 100 and out["meter_w"] == 92
    without = summarize({"power": -100, "duration": 60, "reports": [{k: v for k, v in r.items() if k != "meter"} for r in reports]})
    assert without["meter_w"] is None


def test_the_week_without_stand_by_for_the_planner() -> None:
    hours = _hours(24, meter_in=0.5, meter_out=0.0, soc=50.0, set_w=500.0)
    hours += _hours(0)
    rest = [MeterHour(h.start, 0.01, 0.0, 50.0, 0.0) for h in _hours(12)]
    out = [MeterHour(h.start, 0.0, 0.4, 50.0, -400.0) for h in _hours(24)]
    week = meter_week([*hours[:12], *rest, *out[:12]], 10.0, lambda m: m.date())
    assert week["standby_w"] == 10 and week["efficiency_meter_ex_standby"] > week["efficiency_meter"]
