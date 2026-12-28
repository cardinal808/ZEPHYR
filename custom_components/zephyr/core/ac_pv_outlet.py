"""A way out for the AC-coupled solar of a SolarFlow Mix (OPDRACHT-mix-pv-in-ac-poort d, b).

Measured on a 4000 Mix AC+ with an inverter on its PV-IN AC port: the Mix only lets that solar
through when it has somewhere to put it. Stopped with both limits at 0 (empty, or the plan holds)
the inverter delivers nothing; at ``outputLimit`` the Mix tops its own solar up from the pack, so
with a full battery and a small house demand the inverter is curtailed.

So, for such a Mix while the plan expects sun (a trial behind an option):

* **Not full, stopped:** charge ``OUTLET_W`` instead, so the AC solar can go into the battery.
  When the zero-meter then sees solar going to the grid, it raises the charging as always. If the
  AC solar stays below ``NO_SUN_W`` for ``CHECK_S`` while the outlet is open, that charging comes
  from the grid: the outlet closes for ``BACKOFF_S``.
* **Near the minimum:** the Mix lets no AC solar in below its own minimum SOC (and hardly at
  it, measured 12-12). While sun is expected it is charged up to ``floor + LIFT_SOC`` with
  ``LIFT_W`` first, also from the grid (a few tenths of a kWh), so the solar has a way in. No
  back-off there: the solar may only start once it is above the minimum.
* **Full:** deliver at least what the AC solar did in the last minutes, so it can pass to the
  house and the grid (not at a negative price when curtailing is on).

The commands of the engine are adjusted only at the moment they are written; the engine is not
told. ``OutletState`` per set keeps what the trial does.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Final

LIFT_SOC: Final = 2.0
"""SOC points above the minimum a Mix is charged to while sun is expected."""
LIFT_W: Final = 300
OUTLET_W: Final = 150
"""W of charging that keeps the AC port's way into the battery open."""
NO_SUN_W: Final = 50.0
CHECK_S: Final = 120.0
BACKOFF_S: Final = 900.0
MIN_SUN_KW: Final = 0.1
"""Only while the plan expects at least this much solar in the running quarter."""
RECENT_S: Final = 300.0
FULL_MARGIN: Final = 1.0
"""SOC points below the ceiling that count as full."""
CHARGE: Final = 1
DELIVER: Final = 2


@dataclass(slots=True)
class OutletState:
    """Per set: when the outlet opened, a back-off after it charged from the grid, the AC solar."""

    since: float | None = None
    backoff_until: float = 0.0
    passing: bool = False
    lifting: bool = False
    fed_in: bool = False
    """AC solar of at least ``NO_SUN_W`` was seen (28-12: the off-grid socket's inverter)."""
    sun: deque[tuple[float, float]] = field(default_factory=lambda: deque(maxlen=120))
    events: list[dict[str, Any]] = field(default_factory=list)

    def recent_sun(self, now: float) -> float:
        return max((w for t, w in self.sun if now - t <= RECENT_S), default=0.0)

    def observe(self, now: float, ac_pv_w: float | None) -> None:
        self.sun.append((now, max(ac_pv_w or 0.0, 0.0)))
        if (ac_pv_w or 0.0) >= NO_SUN_W:
            self.fed_in = True
        if self.since is not None and now - self.since >= CHECK_S and (ac_pv_w or 0.0) < NO_SUN_W:
            # The outlet charged from the grid, not from the sun: close it for a while.
            self.since = None
            self.backoff_until = now + BACKOFF_S
            self.events.append({"event": "ac_pv_outlet_backoff", "until_s": BACKOFF_S})

    def view(self, now: float) -> dict[str, Any]:
        return {
            "outlet_open": self.since is not None,
            "passing": self.passing,
            "lifting": self.lifting,
            "backoff_s": round(max(self.backoff_until - now, 0.0)),
            "recent_sun_w": round(self.recent_sun(now)),
        }


def stopped(props: dict[str, int]) -> bool:
    return int(props.get("inputLimit", 0)) == 0 and int(props.get("outputLimit", 0)) == 0


def adjust(
    props: dict[str, int],
    *,
    state: OutletState,
    now: float,
    ac_mode: int | None,
    soc: float,
    ceil_soc: float,
    floor_soc: float = 0.0,
    sun_expected_kw: float,
    curtail_now: bool,
    pass_only: bool = False,
) -> dict[str, int] | None:
    """The command to write instead of ``props`` for a Mix with an open AC port, or None to keep it.

    ``pass_only`` (28-12, an inverter on the off-grid socket of a 2400 AC+): only the full rule.
    That set takes the solar in by itself; it was lost only when the battery was full."""
    if sun_expected_kw < MIN_SUN_KW:
        state.since, state.passing = None, False
        return None
    if soc >= ceil_soc - FULL_MARGIN:
        state.since = None
        sun = state.recent_sun(now)
        if pass_only and sun < NO_SUN_W and not curtail_now:
            # The off-grid socket's inverter is held back while the set has nowhere to put its
            # power: give it ``OUTLET_W`` way out, so it starts and the pass follows it.
            sun = float(OUTLET_W)
        delivering = int(props.get("inputLimit", 0)) == 0
        if curtail_now or sun < NO_SUN_W or (delivering and int(props.get("outputLimit", 0)) >= sun):
            state.passing = False
            return None
        state.passing = True
        out = {"outputLimit": int(sun), "inputLimit": 0, "smartMode": 1}
        return {"acMode": DELIVER, **out} if ac_mode != DELIVER else out
    state.passing = False
    if pass_only:
        state.since, state.lifting = None, False
        return None
    if soc < floor_soc + LIFT_SOC and int(props.get("outputLimit", 0)) == 0 and int(props.get("inputLimit", 0)) < LIFT_W:
        # Near the minimum: lift it first; the solar cannot come in below it.
        state.since = None
        if not state.lifting:
            state.lifting = True
            state.events.append({"event": "ac_pv_outlet_lift", "to_soc": round(floor_soc + LIFT_SOC, 1)})
        out = {"inputLimit": LIFT_W, "outputLimit": 0, "smartMode": 1}
        return {"acMode": CHARGE, **out} if ac_mode != CHARGE else out
    state.lifting = False
    if not stopped(props) or now < state.backoff_until:
        if not stopped(props):
            state.since = None
        return None
    if state.since is None:
        state.since = now
        state.events.append({"event": "ac_pv_outlet_open", "w": OUTLET_W})
    out = {"inputLimit": OUTLET_W, "outputLimit": 0, "smartMode": 1}
    return {"acMode": CHARGE, **out} if ac_mode != CHARGE else out
