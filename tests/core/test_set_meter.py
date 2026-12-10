"""OPDRACHT-ac-meter-per-set: the own AC meter of a set and its check against the set's report."""

from __future__ import annotations

from zephyr_core.set_meter import MISMATCH_FOR_S, MeterConfig, MismatchWatch, Reading, energy_issue, meter_power, power_check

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
