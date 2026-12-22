"""Issue #780: under H0 (the plan exports the solar surplus) a set with solar panels on its own DC
inputs delivers a steady level from that solar, instead of storing it.

The set has no command for "pass the solar through": with ``outputLimit`` 0 it puts all DC solar
into its packs. So ZEPHYR asks it to deliver about what its panels give. The level follows the
low side of the solar of the last minutes (a cloud does not pull it along at once, a short peak
goes into the packs), goes up slowly and down at once. If the set delivers a little more than its
solar for a moment, it makes that up from the packs (the firmware does, measured on the Mix).

Start and stop use the rules of charging from solar: start only on solar that lasts
(``solar_start_power`` over ``solar_start_window``), stop after ``solar_stop_delay`` below it, and
not before ``solar_min_on``. Pure (no Home Assistant), one instance per set.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Final

LEVEL_WINDOW: Final = 120.0
"""s of solar the level is the lowest of: a passing cloud does not pull the level along."""
RAISE_W_PER_S: Final = 10.0
"""The level goes up at most this fast (W/s); down it follows at once."""
STEP_W: Final = 10
"""The level in steps of this (W), rounded down."""


@dataclass(slots=True)
class DcExport:
    """The delivering level of one set from its own DC solar, while H0 asks for it."""

    on: bool = False
    level: float = 0.0
    on_since: float | None = None
    below_since: float | None = None
    _at: float | None = None
    _solar: deque[tuple[float, float]] = field(default_factory=deque)

    def reset(self) -> None:
        """Out of H0: forget the level and the solar seen (next time it starts with the rules)."""
        self.on, self.level, self.on_since, self.below_since, self._at = False, 0.0, None, None, None
        self._solar.clear()

    def step(self, now: float, solar_w: float, *, start_power: float, start_window: float, stop_delay: float, min_on: float) -> int:
        """The W to deliver now (≥ 0) for ``solar_w`` W of DC solar."""
        solar = max(0.0, solar_w)
        self._solar.append((now, solar))
        keep = max(LEVEL_WINDOW, start_window)
        while self._solar and now - self._solar[0][0] > keep:
            self._solar.popleft()
        dt = 0.0 if self._at is None else max(0.0, now - self._at)
        self._at = now
        if not self.on:
            recent = [w for t, w in self._solar if now - t <= start_window]
            span = now - self._solar[0][0]
            if span >= start_window and recent and sum(recent) / len(recent) >= start_power:
                self.on, self.on_since, self.below_since, self.level = True, now, None, 0.0
            else:
                return 0
        if solar < start_power:
            self.below_since = now if self.below_since is None else self.below_since
            lasting = now - self.below_since >= stop_delay
            if lasting and self.on_since is not None and now - self.on_since >= min_on:
                self.on, self.level, self.on_since, self.below_since = False, 0.0, None, None
                return 0
        else:
            self.below_since = None
        target = min(w for t, w in self._solar if now - t <= LEVEL_WINDOW)
        if target < self.level:
            self.level = target  # down at once: a set cannot give what its panels do not
        else:
            self.level = min(target, self.level + RAISE_W_PER_S * dt) if dt > 0 else min(target, self.level)
        return int(self.level) // STEP_W * STEP_W
