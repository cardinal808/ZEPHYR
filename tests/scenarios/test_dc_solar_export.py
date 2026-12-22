"""Issue #780: a sunny morning with clouds under H0 on a set with solar on its own DC inputs. The
set delivers a steady part of its solar; its packs stay about level and it does not switch on and
off with every cloud."""

from __future__ import annotations

import math

from conftest import load_fixture
from zephyr_core.engine import Mode, ReasonCode, SetView, ZephyrEngine
from zephyr_core.planner import Action as Plan
from zephyr_core.settings import Settings
from zephyr_core.zensdk import parse_report

CAP = 8.64
ETA_DC = 0.98  # DC solar into the packs
ETA_INV = 0.95  # packs or DC solar to AC


def _sun(t: float) -> float:
    """W of DC solar: rising to ~1800 W, with a cloud of 3 minutes every 20 minutes and flicker."""
    base = 1800 * math.sin(math.pi * min(t, 10800) / 21600 + math.pi / 6)
    cloud = 0.25 if t % 1200 < 180 else 1.0
    return max(0.0, base * cloud + 40 * math.sin(t / 7))


def _view(soc: float, solar: float, ac_out: float) -> SetView:
    """The set as it would report: the inverter takes ``ac_out`` from the DC bus, the packs the rest."""
    dc_need = ac_out / ETA_INV
    packs = solar * ETA_DC - dc_need  # + into the packs
    data = load_fixture("deliver_760")
    data["properties"].update(
        electricLevel=round(soc),
        solarInputPower=round(solar),
        outputPackPower=round(max(packs, 0.0)),
        packInputPower=round(max(-packs, 0.0)),
        gridInputPower=0,
        outputHomePower=round(ac_out),
        inputLimit=0,
        outputLimit=round(ac_out),
        acMode=2 if ac_out else 1,
    )
    return SetView("a", 1, parse_report(data), True, capacity_kwh=CAP)


def test_a_cloudy_morning_under_h0_keeps_the_battery_level_with_few_switches() -> None:
    e = ZephyrEngine(Settings(min_soc=10, max_soc=95), Mode.FORECAST)
    soc, ac_out, lag = 60.0, 0.0, []
    switches, delivering, exported_wh, solar_wh = 0, False, 0.0, 0.0
    for t in range(0, 3 * 3600, 2):
        solar = _sun(float(t))
        e.p1_reported(t, 400.0 - ac_out)  # the house uses 400 W; the set's output lowers the import
        r = e.step(t, [_view(soc, solar, ac_out)], plan_action=Plan.HOLD_EXPORT)
        lag.append(max(0.0, -r.setpoint))
        ac_out = min(lag.pop(0) if len(lag) > 2 else 0.0, solar * ETA_DC * ETA_INV + (2400 if soc > 10 else 0))
        packs = solar * ETA_DC - ac_out / ETA_INV
        soc = min(100.0, max(0.0, soc + packs * 2 / 3600 / 1000 / CAP * 100))
        if (ac_out > 0) != delivering:
            switches += 1
            delivering = ac_out > 0
        exported_wh += ac_out * 2 / 3600
        solar_wh += solar * 2 / 3600
        if t > 600:
            assert r.reason.code in (ReasonCode.PLAN_EXPORT_SOLAR, ReasonCode.PLAN_HOLD_EXPORT), (t, r.reason.code)
    # The packs move a little (a cloud's dip is made up, a peak goes in), not the 4+ kWh of sun.
    assert abs(soc - 60.0) < 12, soc
    assert exported_wh > 0.75 * solar_wh * ETA_INV, (exported_wh, solar_wh)
    assert switches <= 4, switches
