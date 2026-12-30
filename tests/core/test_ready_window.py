"""OPDRACHT-apparaat-niet-voor-backend: *Klaar om* with *Niet vóór*."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from zephyr_core.appliances import ready_window, standard_window


def _at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=UTC)


def test_not_before_eight_ready_at_eight_in_the_evening() -> None:
    assert ready_window(_at(15, 6, 30), "08:00:00", "20:00:00") == (_at(15, 8), _at(15, 20))


def test_across_midnight() -> None:
    assert ready_window(_at(15, 17), "20:00:00", "07:00:00") == (_at(15, 20), _at(16, 7))
    assert ready_window(_at(15, 22), "20:00:00", "07:00:00") == (_at(15, 22), _at(16, 7))  # the window began
    # At 03:00 the window of last evening is still open: ready this morning, not tomorrow.
    assert ready_window(_at(16, 3), "20:00:00", "07:00:00") == (_at(16, 3), _at(16, 7))


def test_after_the_window_the_next_one() -> None:
    assert ready_window(_at(15, 21), "08:00:00", "20:00:00") == (_at(16, 8), _at(16, 20))


def test_without_not_before_as_before() -> None:
    now = _at(15, 6, 30)
    assert ready_window(now, None, "20:00:00") == standard_window(now, "", "20:00:00") == (now, _at(15, 20))
    assert ready_window(now, "", "05:00:00") == (now, _at(15, 5) + timedelta(days=1))


def test_a_ready_time_the_run_can_no_longer_make_is_the_next_one() -> None:
    """*Klaar om* 22:30 with a run of 2.5 hours: planned at 21:00 it would start at once (a window
    too short), or at 22:20 even at 22:30, ending around 01:00. That ready time is passed: from now
    to tomorrow's 22:30. One that still fits stays today."""
    run = 150
    assert ready_window(_at(15, 19, 45), None, "22:30:00", run) == (_at(15, 19, 45), _at(15, 22, 30))
    assert ready_window(_at(15, 21), None, "22:30:00", run) == (_at(15, 21), _at(16, 22, 30))
    assert ready_window(_at(15, 22, 20), None, "22:30:00", run) == (_at(15, 22, 20), _at(16, 22, 30))
    # Rounded to the next quarter: up to 20:00 the first start is 20:00, which still just fits.
    assert ready_window(_at(15, 19, 50), None, "22:30:00", run) == (_at(15, 19, 50), _at(15, 22, 30))
    assert ready_window(_at(15, 20, 1), None, "22:30:00", run) == (_at(15, 20, 1), _at(16, 22, 30))
    # With *Niet vóór*: the next window, from its own opening.
    assert ready_window(_at(15, 21), "18:00:00", "22:30:00", run) == (_at(16, 18), _at(16, 22, 30))
    assert ready_window(_at(16, 5), "20:00:00", "07:00:00", run) == (_at(16, 20), _at(17, 7))
