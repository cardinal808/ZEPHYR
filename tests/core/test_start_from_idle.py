"""Live, idle by our own command: a start is computed from the P1 alone (diagnosis 28-11)."""

from __future__ import annotations

from zephyr_core.controller import ControllerInput, ZeroMeterController
from zephyr_core.settings import Settings


def _live_idle() -> ZeroMeterController:
    controller = ZeroMeterController(Settings().validated(), trust_commands=False)
    controller.wait_for_reach = True
    controller.take_over(0, 0.0)
    return controller


def _run(controller: ZeroMeterController, grid: float, reported: float, seconds: int, start: float = 100.0) -> list[int]:
    out = []
    for i in range(seconds):
        now = start + i
        result = controller.step(
            ControllerInput(
                now=now, grid_power=grid, battery_power=reported, max_charge=2400, max_deliver=2400, p1_interval=1.0, sample=int(now)
            )
        )
        out.append(result.setpoint)
    return out


def test_small_surplus_with_a_lagging_report_does_not_start() -> None:
    # 28-11 11:52: 50 W export, the report still said 169 W after 0 W was sent: start at 170 W.
    assert set(_run(_live_idle(), grid=-53, reported=169, seconds=20)) == {0}


def test_surplus_above_the_minimum_starts_with_the_surplus_after_confirmation() -> None:
    setpoints = _run(_live_idle(), grid=-300, reported=169, seconds=40)
    first = next(i for i, sp in enumerate(setpoints) if sp != 0)
    assert first >= 29  # a lasting surplus (solar_start_window) and two samples above the minimum
    assert 240 <= setpoints[first] <= 280  # the surplus (300 W − 30 W target), not 169 + 300


def test_import_starts_delivering_from_the_p1_alone() -> None:
    setpoints = _run(_live_idle(), grid=300, reported=-150, seconds=10)
    assert -310 <= min(setpoints) <= -250


def test_a_lasting_surplus_survives_one_sample_without_it_and_a_reset() -> None:
    """31-12: a surplus of 300–1300 W for 7.5 minutes never started charging: the 30-second window
    started over each time one sample asked nothing (or the engine reset the controller). Now one
    such sample, or a reset, keeps the window; a real pause of more than 5 s starts it over."""
    controller = _live_idle()
    setpoints: list[int] = []
    for second in range(60):
        now = 100.0 + second
        grid = 40.0 if second % 12 == 6 else -600.0  # one sample in twelve: no surplus
        if second == 20:
            controller.reset(now)
        out = controller.step(
            ControllerInput(now=now, grid_power=grid, battery_power=0.0, max_charge=2400, max_deliver=2400, p1_interval=1.0, sample=second)
        )
        setpoints.append(out.setpoint)
    first = next(i for i, sp in enumerate(setpoints) if sp > 0)
    assert first <= 40  # 30 s and the confirmation, not never
    assert any(cause == "reset_kept" for _, cause, _ in controller.surplus_restarts)
    # A house that imports for a moment lowers the mean instead of starting the window over:
    # 6 s of 400 W surplus and 4 s of 300 W import is no lasting surplus (mean ~120 W).
    busy = _live_idle()
    starts = []
    for second in range(90):
        grid = 300.0 if second % 10 >= 6 else -430.0
        out = busy.step(
            ControllerInput(
                now=100.0 + second, grid_power=grid, battery_power=0.0, max_charge=2400, max_deliver=0, p1_interval=1.0, sample=second
            )
        )
        starts.append(out.setpoint > 0)
    assert not any(starts)


def test_a_meter_every_two_seconds_with_jitter_still_starts() -> None:
    """31-12: with a P1 every 2 s (a few hundredths of a second of jitter) the window was at most
    28.x s after pruning, below the 29 s asked: a surplus of 2.4 kW waited 20 minutes."""
    for jitter in (0.0, 0.07, 0.4):
        controller = ZeroMeterController(Settings().validated())
        first = None
        for i in range(120):
            now = 100.0 + 2 * i + (jitter if i % 2 else 0.0)
            out = controller.step(
                ControllerInput(
                    now=now, grid_power=-2400.0, battery_power=0.0, max_charge=2400, max_deliver=2400, p1_interval=1.0, sample=i
                )
            )
            if out.setpoint > 0:
                first = 2 * i
                break
        assert first is not None and 30 <= first <= 36, (jitter, first)
