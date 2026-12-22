"""Issue #780: under H0 (the plan exports the solar surplus) a set with solar panels on its own DC
inputs delivers a steady level from that solar, instead of storing it.

The set has no command for "pass the solar through": with ``outputLimit`` 0 it puts all DC solar
into its packs. So ZEPHYR asks it to deliver about what its panels give.

What the set reports as solar is not what its panels can give (measured on a Mix Pro, #781): while
the packs neither charge nor deliver it holds the panels back to what it delivers (setpoint 100 W
→ solar 100 W, setpoint 130 W → solar 129 W), and only some 30 W above that do the packs make up
the rest. A level of "the solar reported × an efficiency" would then go down step by step. So the
level searches, like an MPPT: it aims ``PROBE_W`` above the solar reported and goes up slowly
(held-back panels then give more, and the solar reported follows); when the packs start to make
up the difference (``COVER_W``) the panels give no more (or a cloud came): back to the solar at
once, and no searching for ``COVER_HOLD_S``.

Start and stop use the rules of charging from solar: start only on solar that lasts
(``solar_start_power`` over ``solar_start_window``), stop after ``solar_stop_delay`` below it, and
not before ``solar_min_on``. Pure (no Home Assistant), one instance per set.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Final

RAISE_W_PER_S: Final = 10.0
"""The level goes up at most this fast (W/s); down it follows at once."""
STEP_W: Final = 10
"""The level in steps of this (W), rounded down."""
PROBE_W: Final = 20.0
"""W above the solar reported that the level searches: held-back panels then give more."""
COVER_W: Final = 10.0
"""W from the packs above which the panels give no more: back to the solar reported."""
COVER_HOLD_S: Final = 60.0
"""s after that before searching again, so the packs do not keep making up ``PROBE_W``."""


@dataclass(slots=True)
class DcExport:
    """The delivering level of one set from its own DC solar, while H0 asks for it."""

    on: bool = False
    level: float = 0.0
    on_since: float | None = None
    below_since: float | None = None
    covered_at: float | None = None
    _at: float | None = None
    _solar: deque[tuple[float, float]] = field(default_factory=deque)

    def reset(self) -> None:
        """Out of H0: forget the level and the solar seen (next time it starts with the rules)."""
        self.on, self.level, self.on_since, self.below_since, self._at = False, 0.0, None, None, None
        self.covered_at = None
        self._solar.clear()

    def step(
        self,
        now: float,
        solar_w: float,
        *,
        start_power: float,
        start_window: float,
        stop_delay: float,
        min_on: float,
        from_packs_w: float = 0.0,
    ) -> int:
        """The W to deliver now (≥ 0) for ``solar_w`` W of DC solar reported, with ``from_packs_w``
        W out of the packs now."""
        solar = max(0.0, solar_w)
        self._solar.append((now, solar))
        keep = start_window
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
        if self.level > 0 and from_packs_w > COVER_W:
            self.covered_at = now  # the panels give no more (or a cloud): the packs make up the rest
        searching = self.covered_at is None or now - self.covered_at >= COVER_HOLD_S
        target = solar + PROBE_W if searching else solar
        if target < self.level:
            self.level = target  # down at once: a set cannot give what its panels do not
        else:
            self.level = min(target, self.level + RAISE_W_PER_S * dt) if dt > 0 else min(target, self.level)
        return int(self.level) // STEP_W * STEP_W
