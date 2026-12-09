"""Write-test summary and idle-small counter (MEET-W9)."""

from __future__ import annotations

from zephyr_core.test_summary import IdleSmall, summarize


def _report(t: float, home: float, dc: float, p1: float, grid_in: float = 0.0, set_: int = 1) -> dict[str, object]:
    return {"t": t, "set": set_, "home": home, "grid_in": grid_in, "dc": dc, "p1": p1, "smartMode": 1, "acMode": 2}


def test_delivering_75_w() -> None:
    reports = [_report(2, 0, 0, 150), _report(4, 40, -50, 110)] + [_report(t, 75 + (t % 4 - 1), -90, 75) for t in range(6, 62, 2)]
    s = summarize({"power": -75, "duration": 60, "p1_before": 150, "reports": reports})
    assert s["ac_w"] == 75.0 or abs(s["ac_w"] - 75) < 1.5
    assert abs(s["deviation_w"]) < 1.5 and s["stdev_w"] < 2
    assert s["dc_w"] == 90.0 and abs(s["efficiency"] - 75 / 90) < 0.02  # AC ÷ DC
    assert s["within_10w_s"] == 6.0
    assert s["p1_before_w"] == 150 and s["p1_w"] == 75


def test_charging_uses_grid_input_and_dc_over_ac() -> None:
    reports = [_report(t, 0, 45, -50, grid_in=50) for t in range(2, 62, 2)]
    s = summarize({"power": 50, "duration": 60, "reports": reports})
    assert s["ac_w"] == 50.0 and abs(s["efficiency"] - 0.9) < 1e-6


def test_a_set_that_stays_at_zero() -> None:
    s = summarize({"power": -30, "duration": 60, "reports": [_report(t, 0, 0, 200) for t in range(2, 62, 2)]})
    assert s["ac_w"] == 0.0 and s["within_10w_s"] is None and s["efficiency"] is None


def test_idle_small_over_24_hours() -> None:
    idle = IdleSmall()
    t = 0.0
    for _ in range(60):  # 10 min idle at 80 W import, steps of 10 s
        idle.add(t, True, 80.0)
        t += 10
    idle.add(t, False, 300.0)
    v = idle.view(t)
    assert v["times"] == 1 and v["seconds"] == 590 and abs(v["kwh"] - 80 * 590 / 3600 / 1000) < 1e-3
    assert idle.view(t + 25 * 3600) == {"seconds": 0, "kwh": 0.0, "times": 0}  # out of the window


def test_three_sets_each_reach_the_target() -> None:
    """OPDRACHT-meting-klein-vermogen-meerdere-sets §2: the target is per set; the total is compared
    with target × sets, and every set has its own numbers."""
    from zephyr_core.small_power import step_ok

    reports = [_report(t, 150, -160, 0, set_=n) for t in range(2, 62, 2) for n in (1, 2, 3)]
    s = summarize({"power": -150, "duration": 60, "reports": reports})
    assert s["target_w"] == 450 and s["ac_w"] == 450.0 and s["deviation_w"] == 0.0
    assert [x["set"] for x in s["sets"]] == [1, 2, 3]
    assert all(x["deviation_w"] == 0.0 and x["started"] for x in s["sets"])
    assert "not_started" not in s and step_ok(s)


def test_a_set_that_does_not_start_fails_the_step() -> None:
    from zephyr_core.small_power import step_ok

    reports = [_report(t, 0 if n == 3 else 150, 0 if n == 3 else -160, 0, set_=n) for t in range(2, 62, 2) for n in (1, 2, 3)]
    s = summarize({"power": -150, "duration": 60, "reports": reports})
    assert s["not_started"] == [3] and not step_ok(s)
    assert s["sets"][0]["started"] and not s["sets"][2]["started"]


def test_one_set_of_three_off_target_fails_the_step() -> None:
    from zephyr_core.small_power import step_ok

    reports = [_report(t, 150 if n < 3 else 120, -160, 0, set_=n) for t in range(2, 62, 2) for n in (1, 2, 3)]
    s = summarize({"power": -150, "duration": 60, "reports": reports})
    assert "not_started" not in s and not step_ok(s)
    assert s["sets"][2]["deviation_w"] == -30.0
