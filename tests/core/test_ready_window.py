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
