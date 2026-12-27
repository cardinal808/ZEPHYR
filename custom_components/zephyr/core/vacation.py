"""Vacation (B42): away from home, use is low and must not end up in the normal profile.

Two ways to be on vacation:

- **manual**: a switch, with an optional end (``until``); at the end it switches off by itself;
  with a start (``start``, 27-12) it switches on by itself at that moment, and the planner
  already plans the time from it as vacation;
- **auto** (option): nobody home for ``AWAY_AFTER`` (zone.home = 0); ends when someone is back;
- **calendar** (option, 27-12): every event in a chosen vacation calendar is vacation; the
  periods ahead are known, so the planner sees the leaving and the coming home in advance.

Past vacations are kept as periods, so the recorder fill and a profile reset can skip them.
Pure Python, no Home Assistant.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

AWAY_AFTER = timedelta(hours=24)
KEEP_PERIODS = timedelta(days=400)


@dataclass(slots=True)
class VacationState:
    manual: bool = False
    until: datetime | None = None
    """End of a manual vacation (aware); None = until switched off."""
    start: datetime | None = None
    """Planned start of a manual vacation (aware); at it the vacation switches on. None = none planned."""
    auto: bool = False
    started: datetime | None = None
    """Start of the current vacation (manual or auto)."""
    periods: list[tuple[datetime, datetime]] = field(default_factory=list)
    """Past vacations, oldest first."""
    calendar: list[tuple[datetime, datetime]] = field(default_factory=list)
    """The events of the vacation calendar ahead (merged), from the last read."""
    calendar_on: bool = False
    """An event of the vacation calendar is going on (as of the last check)."""

    # --- now and the plan ---------------------------------------------------

    def active(self, now: datetime) -> bool:
        return (self.manual and (self.until is None or now < self.until)) or self.auto or self.calendar_on

    def in_calendar(self, moment: datetime) -> bool:
        return any(start <= moment < end for start, end in self.calendar)

    def active_at(self, moment: datetime, now: datetime) -> bool:
        """Is ``moment`` (in the plan's horizon) still vacation, as far as known now?

        A manual vacation with an end stops at that end, so the planner charges for the
        return home. Without an end (or when away automatically) the whole horizon counts.
        The vacation calendar's events count where they are, also ahead.
        """
        if self.in_calendar(moment):
            return True
        if self.auto:
            return True
        if self.manual and self.active(now):
            return self.until is None or moment < self.until
        # Planned: from the start up to the end, if one is set.
        return self.start is not None and self.start <= moment and (self.until is None or moment < self.until)

    def was(self, moment: datetime, now: datetime) -> bool:
        """Was ``moment`` (in the past) part of a vacation?"""
        if self.started is not None and self.active(now) and self.started <= moment:
            return True
        return any(start <= moment < end for start, end in self.periods)

    # --- changes ---------------------------------------------------------------

    def set_manual(self, on: bool, now: datetime, until: datetime | None = None) -> None:
        self.check(now)
        was = self.active(now)
        self.manual = on
        self.until = until if on else None
        self.start = None  # switched on now, or off: no start planned any more
        self._transition(was, now)

    def set_until(self, until: datetime | None, now: datetime) -> None:
        self.check(now)
        was = self.active(now)
        self.until = until
        self._transition(was, now)

    def set_start(self, start: datetime | None, now: datetime) -> None:
        """Plan the start of a manual vacation; one now or in the past switches it on now."""
        self.check(now)
        if start is not None and not self.active(now) and self.until is not None and self.until <= start:
            self.until = None  # an end before the new start is from an earlier plan
        self.start = start
        self.check(now)

    def set_calendar(self, events: list[tuple[datetime, datetime]], now: datetime) -> bool:
        """The events of the vacation calendar ahead (overlapping and touching ones merged).
        Returns True when the state changed."""
        merged: list[tuple[datetime, datetime]] = []
        for start, end in sorted(e for e in events if e[1] > e[0]):
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
        changed = merged != self.calendar
        self.calendar = merged
        return self.check(now) or changed

    def set_auto(self, on: bool, now: datetime) -> None:
        self.check(now)
        was = self.active(now)
        self.auto = on
        self._transition(was, now)

    def check(self, now: datetime) -> bool:
        """Time passed: start a planned vacation at its start, end a manual one at its end. Returns
        True when the state changed."""
        on = self.in_calendar(now)
        if on != self.calendar_on:
            was = self.active(now)
            self.calendar_on = on
            self._transition(was, now)
            self.check(now)
            return True
        if self.start is not None and now >= self.start:
            begin, was = self.start, self.active(now)
            self.start, self.manual = None, True
            self._transition(was, begin)  # the vacation counts from its start, not from this check
            if self.until is not None and now >= self.until:
                self.check(now)
            return True
        if self.manual and self.until is not None and now >= self.until:
            end = self.until
            self.manual, self.until = False, None
            if not self.auto and not self.calendar_on:
                self._close(end, now)
            return True
        return False

    def _transition(self, was: bool, now: datetime) -> None:
        now_active = self.active(now)
        if now_active and not was:
            self.started = now
        elif was and not now_active:
            self._close(now, now)

    def _close(self, end: datetime, now: datetime) -> None:
        if self.started is not None and end > self.started:
            self.periods.append((self.started, end))
        self.started = None
        self.periods = [(s, e) for s, e in self.periods if e >= now - KEEP_PERIODS]

    # --- storage ---------------------------------------------------------------

    def as_dict(self) -> dict[str, Any]:
        return {
            "manual": self.manual,
            "until": None if self.until is None else self.until.isoformat(),
            "start": None if self.start is None else self.start.isoformat(),
            "auto": self.auto,
            "started": None if self.started is None else self.started.isoformat(),
            "periods": [[s.isoformat(), e.isoformat()] for s, e in self.periods],
            "calendar": [[s.isoformat(), e.isoformat()] for s, e in self.calendar],
            "calendar_on": self.calendar_on,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> VacationState:
        if not data:
            return cls()

        def moment(value: Any) -> datetime | None:
            return None if not value else datetime.fromisoformat(str(value))

        def spans(items: Any) -> list[tuple[datetime, datetime]]:
            out: list[tuple[datetime, datetime]] = []
            for item in items or []:
                start, end = moment(item[0]), moment(item[1])
                if start is not None and end is not None:
                    out.append((start, end))
            return out

        periods = spans(data.get("periods"))
        return cls(
            manual=bool(data.get("manual")),
            until=moment(data.get("until")),
            start=moment(data.get("start")),
            auto=bool(data.get("auto")),
            started=moment(data.get("started")),
            periods=periods,
            calendar=spans(data.get("calendar")),
            calendar_on=bool(data.get("calendar_on")),
        )


def base_load(hourly: Iterable[float], default: float) -> float:
    """Standby use (kWh per hour) while away: the lowest of the given hours, else ``default``."""
    values = [v for v in hourly if v > 0]
    return min(values) if values else default
