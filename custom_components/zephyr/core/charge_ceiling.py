"""The real charging maximum of a set, learned from repeated shortfalls (OPDRACHT-laadmaximum-per-set-leren).

10-12: two SolarFlow 800 Plus report ``chargeMaxLimit`` 1000 W, but charge from the grid at
±820 W (2 packs) and ±545 W (1 pack), every time, cold and at a low SOC. The planner counted on
2.0 kW and got ±1.37 kW: a cheap block ended with the battery not full.

Per set:

- a **qualifying shortfall** while charging: cause ``unknown``, ``stuck`` or ``set_limit`` (not heat,
  near full or a pack), the inverter below ``COOL_C``, no solar into the set (``MAX_PV_W``), and
  long enough to have a mean;
- **learned** when at least ``MIN_HITS`` qualifying shortfalls on at least ``MIN_DAYS`` days lie
  within ±``SPREAD`` of their median: the median of those;
- **forgotten** when the packs change (number or serials; only a hash is kept), or the set charges
  at ``OVER`` × the learned value or more for ``OVER_FOR_S`` twice;
- before it is learned, a shortfall near an earlier qualifying one counts as ``set_limit`` (the
  set does not charge faster, likely its packs) instead of ``unknown``/``stuck``.

Only charging: a shortfall while delivering often ends because the house asks less.

Pure Python.
"""

from __future__ import annotations

import hashlib
import statistics
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

COOL_C: Final = 35.0
MAX_PV_W: Final = 50.0
MIN_HITS: Final = 3
MIN_DAYS: Final = 2
SPREAD: Final = 0.10
OVER: Final = 1.15
OVER_FOR_S: Final = 60.0
OVER_TIMES: Final = 2
ROOM: Final = 1.2
"""The distributor asks the set at most this × the learned value: enough room to see it can do more."""
KEEP: Final = 12
QUALIFYING_CAUSES: Final = ("unknown", "stuck", "set_limit")


def packs_signature(serials: Iterable[str]) -> str:
    """A short hash of the packs (number and serials): no serial numbers are kept (B18)."""
    joined = ",".join(sorted(s for s in serials))
    return hashlib.sha256(joined.encode()).hexdigest()[:12]


@dataclass(slots=True)
class ChargeCeiling:
    """The learned charging maximum of one set."""

    hits: list[tuple[str, float]] = field(default_factory=list)
    """(local day, mean W) of the qualifying shortfalls, oldest first."""
    packs: str | None = None
    over_count: int = 0
    _over_since: float | None = None
    forgotten: str | None = None
    """Why the last learned value was dropped (``packs``, ``over``), for the diagnostics."""

    def note(self, day: str, mean_w: float | None, cause: str, inv_temp_c: float | None, pv_w: float) -> bool:
        """A charging shortfall ended; True when it counts."""
        if mean_w is None or mean_w <= 0 or cause not in QUALIFYING_CAUSES:
            return False
        if (inv_temp_c is not None and inv_temp_c >= COOL_C) or pv_w >= MAX_PV_W:
            return False
        self.hits = [*self.hits, (day, float(mean_w))][-KEEP:]
        return True

    def learned_w(self) -> float | None:
        if len(self.hits) < MIN_HITS:
            return None
        middle = statistics.median(w for _, w in self.hits)
        close = [(d, w) for d, w in self.hits if abs(w - middle) <= SPREAD * middle]
        if len(close) < MIN_HITS or len({d for d, _ in close}) < MIN_DAYS:
            return None
        return float(statistics.median(w for _, w in close))

    def reference_w(self) -> float | None:
        """What a new shortfall is compared with for ``set_limit``: the learned value, else the
        median of the qualifying shortfalls so far (one is enough)."""
        learned = self.learned_w()
        if learned is not None:
            return learned
        return float(statistics.median(w for _, w in self.hits)) if self.hits else None

    def check_packs(self, signature: str | None) -> None:
        if signature is None:
            return
        if self.packs is not None and signature != self.packs and self.hits:
            self._forget("packs")
        self.packs = signature

    def observe(self, at: float, charging_w: float) -> None:
        """The set charges ``charging_w`` (AC, from the grid): twice at ``OVER`` × the learned value
        for ``OVER_FOR_S`` and the learned value is dropped."""
        learned = self.learned_w()
        if learned is None or charging_w < OVER * learned:
            self._over_since = None
            return
        if self._over_since is None:
            self._over_since = at
            return
        if at - self._over_since >= OVER_FOR_S:
            self._over_since = None
            self.over_count += 1
            if self.over_count >= OVER_TIMES:
                self._forget("over")
            else:
                self._over_since = float("inf")  # once per stretch: wait for it to drop first

    def _forget(self, why: str) -> None:
        self.hits, self.over_count, self._over_since, self.forgotten = [], 0, None, why

    def view(self) -> dict[str, Any]:
        learned = self.learned_w()
        return {
            "learned_charge_max_w": None if learned is None else round(learned),
            "hits": [{"day": d, "mean_w": round(w)} for d, w in self.hits],
            "over_count": self.over_count,
            "forgotten": self.forgotten,
        }

    def export(self) -> dict[str, Any]:
        return {"hits": [[d, w] for d, w in self.hits], "packs": self.packs, "over_count": self.over_count, "forgotten": self.forgotten}

    @classmethod
    def restore(cls, data: Any) -> ChargeCeiling:
        out = cls()
        if not isinstance(data, Mapping):
            return out
        hits = data.get("hits")
        if isinstance(hits, list):
            out.hits = [
                (str(h[0]), float(h[1]))
                for h in hits[-KEEP:]
                if isinstance(h, list | tuple) and len(h) == 2 and isinstance(h[1], int | float)
            ]
        out.packs = data.get("packs") if isinstance(data.get("packs"), str) else None
        out.over_count = int(data.get("over_count") or 0)
        out.forgotten = data.get("forgotten") if isinstance(data.get("forgotten"), str) else None
        return out
