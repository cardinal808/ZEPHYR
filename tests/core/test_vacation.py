"""B42: vacation state, periods and the base load."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from zephyr_core.vacation import VacationState, base_load

T0 = datetime(2026, 12, 20, 8, tzinfo=UTC)
H = timedelta(hours=1)


def test_manual_with_end_stops_by_itself_and_keeps_the_period() -> None:
    v = VacationState()
    v.set_manual(True, T0, until=T0 + 48 * H)
    assert v.active(T0 + H)
    assert v.active_at(T0 + 47 * H, T0 + H) and not v.active_at(T0 + 49 * H, T0 + H)  # return home is planned
    assert v.was(T0 + 2 * H, T0 + 3 * H)
    assert not v.check(T0 + 47 * H)
    assert v.check(T0 + 48 * H + timedelta(minutes=1))
    assert not v.active(T0 + 49 * H) and not v.manual
    assert v.periods == [(T0, T0 + 48 * H)]
    assert v.was(T0 + 10 * H, T0 + 60 * H) and not v.was(T0 + 50 * H, T0 + 60 * H)


def test_manual_without_end_and_switching_off() -> None:
    v = VacationState()
    v.set_manual(True, T0)
    assert v.active_at(T0 + 100 * H, T0 + H)  # no end known: the whole horizon
    v.set_manual(False, T0 + 5 * H)
    assert v.periods == [(T0, T0 + 5 * H)] and v.started is None


def test_auto_away_and_manual_together() -> None:
    v = VacationState()
    v.set_auto(True, T0)
    v.set_manual(True, T0 + H, until=T0 + 10 * H)
    assert v.active_at(T0 + 20 * H, T0 + 2 * H)  # still away automatically: no known end
    v.set_auto(False, T0 + 5 * H)
    assert v.active(T0 + 6 * H)  # manual keeps it on
    v.check(T0 + 10 * H)
    assert not v.active(T0 + 11 * H)
    assert v.periods == [(T0, T0 + 10 * H)]


def test_storage_round_trip_and_old_periods_dropped() -> None:
    v = VacationState()
    v.set_manual(True, T0 - timedelta(days=500))
    v.set_manual(False, T0 - timedelta(days=499))
    v.set_manual(True, T0, until=T0 + H)
    v.check(T0 + 2 * H)
    assert v.periods == [(T0, T0 + H)]
    again = VacationState.from_dict(v.as_dict())
    assert again == v
    assert VacationState.from_dict(None) == VacationState()


def test_base_load() -> None:
    assert base_load([0.43, 0.22, 0.25, 0.0], 0.35) == 0.22
    assert base_load([], 0.35) == 0.35


def test_planned_start_switches_on_and_is_planned_ahead() -> None:
    v = VacationState()
    v.set_until(T0 + 72 * H, T0)
    v.set_start(T0 + 24 * H, T0)
    assert not v.active(T0 + H) and not v.was(T0 + 30 * H, T0 + H)
    # The planner already sees the vacation from its start up to its end.
    assert not v.active_at(T0 + 23 * H, T0 + H)
    assert v.active_at(T0 + 30 * H, T0 + H) and not v.active_at(T0 + 73 * H, T0 + H)
    assert not v.check(T0 + 23 * H)
    assert v.check(T0 + 24 * H + timedelta(minutes=1))
    assert v.active(T0 + 25 * H) and v.manual and v.start is None and v.started == T0 + 24 * H
    assert v.check(T0 + 72 * H)
    assert v.periods == [(T0 + 24 * H, T0 + 72 * H)]
    restored = VacationState.from_dict(VacationState(start=T0, until=T0 + H).as_dict())
    assert restored.start == T0 and restored.until == T0 + H


def test_planned_start_edges() -> None:
    v = VacationState()
    v.set_until(T0 + 5 * H, T0)
    v.set_start(T0 + 10 * H, T0)  # an old end before the new start goes
    assert v.until is None and v.active_at(T0 + 100 * H, T0)
    v.set_start(None, T0)
    assert not v.active_at(T0 + 100 * H, T0)
    v.set_start(T0 - H, T0)  # a start in the past: on now
    assert v.active(T0) and v.start is None
    w = VacationState()
    w.set_start(T0 + 10 * H, T0)
    w.set_manual(True, T0 + H)  # switched on by hand: the plan is done
    assert w.start is None


def test_calendar_events_are_vacation_ahead_and_now() -> None:
    v = VacationState()
    trip = (T0 + 24 * H, T0 + 96 * H)
    # Two touching events become one; an empty one is left out.
    assert v.set_calendar([(trip[0], T0 + 48 * H), (T0 + 48 * H, trip[1]), (T0, T0)], T0)
    assert v.calendar == [trip]
    assert not v.active(T0 + H)
    assert v.active_at(T0 + 30 * H, T0 + H) and not v.active_at(T0 + 97 * H, T0 + H)
    assert not v.check(T0 + 23 * H)
    assert v.check(T0 + 24 * H) and v.active(T0 + 24 * H) and v.started == T0 + 24 * H
    # While on: the calendar's end, so the planner charges for the coming home.
    assert not v.active_at(T0 + 97 * H, T0 + 25 * H)
    assert v.check(trip[1]) and not v.active(trip[1])
    assert v.periods == [trip]
    assert VacationState.from_dict(v.as_dict()).calendar == [trip]


def test_calendar_event_removed_while_on() -> None:
    v = VacationState()
    v.set_calendar([(T0, T0 + 48 * H)], T0)
    assert v.active(T0 + H)
    assert v.set_calendar([], T0 + 2 * H)
    assert not v.active(T0 + 2 * H) and v.periods == [(T0, T0 + 2 * H)]
