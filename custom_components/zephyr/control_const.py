"""Constants and small helpers shared by the parts of ``ZephyrControl`` (audit §4)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, Final

from .core.engine import ReasonCode

LEFTOVER_AFTER_S = 60.0
"""s after the restart before a command that keeps running is stopped (SPEC-planner §7)."""


LEFTOVER_WATCH_S = 600.0
"""s after the restart that ZEPHYR watches for such a command."""


FAILED_START_W: Final = 50
"""A set blocked after a failed start that does (almost) nothing is not a second controller; one that runs is."""


LAST_LIMITS_KEY: Final = "_last_limits"


P1_QUALITY_KEY: Final = "_p1_quality"


SHORTFALL_KEY: Final = "_shortfall"
CEILING_KEY: Final = "_charge_ceiling"
"""OPDRACHT-laadmaximum-per-set-leren: the learned charging maximum per set."""


CALIBRATION_KEY: Final = "_set_calibration"


LIMIT_TOLERANCE_W: Final = 20
"""A reported limit within this many W of a written one is the same command (rounding of the set; audit #17)."""


STOP_ZERO_REASONS = frozenset(
    {ReasonCode.PLAN_CHARGE, ReasonCode.PLAN_EXPORT, ReasonCode.FAST_CHARGE, ReasonCode.FAST_DISCHARGE, ReasonCode.RECHARGE_MIN}
)
"""Fixed grid charging or export: at a stop of HA without a restart these go to 0 W (audit #7)."""


def _matches_earlier(lim_in: int, lim_out: int, recent: Iterable[tuple[float, int, int]], now: float, within: float) -> bool:
    """True when (in, out) equals, within 20 W, a command sent in the last ``within`` seconds."""
    return any(now - at <= within and abs(lim_in - a) <= LIMIT_TOLERANCE_W and abs(lim_out - b) <= LIMIT_TOLERANCE_W for at, a, b in recent)


def _measured_nothing(result: Mapping[str, Any]) -> bool:
    """A set's own-use result in which every figure is 0 or missing."""
    keys = ("standby_w", "awake_w", "standby_packs_w", "awake_packs_w")
    return all(result.get(k) in (None, 0, 0.0) for k in keys)
