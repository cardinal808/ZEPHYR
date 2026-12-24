"""Quality scale ``log-when-unavailable``: once when a set becomes unreachable, once when back."""

from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest

from custom_components.zephyr.coordinator import SetCoordinator
from custom_components.zephyr.core.health import SetHealth


def _set(use: bool = True) -> SimpleNamespace:
    return SimpleNamespace(number=1, health=SetHealth(), own=SimpleNamespace(use=use), _logged_online=None, _offline_logged_at=None)


def _read(s: SimpleNamespace, now: float, ok: bool) -> None:
    if ok:
        s.health.record_success(now)
    else:
        s.health.record_failure(now, "timeout")
    s.health.check_stale(now)
    SetCoordinator._log_reachability(s, now)  # type: ignore[arg-type]


def _lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.INFO and "reachable" in r.getMessage()]


def test_a_set_that_drops_out_is_logged_once_and_once_when_back(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="custom_components.zephyr")
    s = _set()
    t = 0.0
    _read(s, t, True)  # online at the start: nothing
    assert _lines(caplog) == []
    t += 5
    _read(s, t, False)  # one failed read: nothing
    _read(s, t + 1, True)
    assert _lines(caplog) == []
    t += 10
    for i in range(3):  # three failed reads: offline, one line
        _read(s, t + i * 5, False)
    assert _lines(caplog) == ["Set 1 is not reachable: timeout"]
    for i in range(10):  # ten more: no extra line
        _read(s, t + 15 + i * 5, False)
    assert len(_lines(caplog)) == 1
    t += 125
    _read(s, t, True)
    _read(s, t + 5, True)  # back (two good reads): one line with the duration
    assert _lines(caplog)[1].startswith("Set 1 is reachable again after ")
    assert len(_lines(caplog)) == 2


def test_a_set_unreachable_from_the_start_is_logged_once(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="custom_components.zephyr")
    s = _set()
    for i in range(6):
        _read(s, i * 5.0, False)
    assert _lines(caplog) == ["Set 1 is not reachable since the start: timeout"]
    _read(s, 40.0, True)  # the first good read after that: back
    assert _lines(caplog)[-1].startswith("Set 1 is reachable again")


def test_a_set_not_in_use_is_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="custom_components.zephyr")
    s = _set(use=False)
    _read(s, 0.0, True)
    for i in range(6):
        _read(s, 5 + i * 5.0, False)
    _read(s, 60.0, True)
    _read(s, 65.0, True)
    assert _lines(caplog) == []


def test_every_platform_sets_parallel_updates_to_zero() -> None:
    """Quality scale ``parallel-updates``: explicit, and 0, so a service call (turning off live
    control) never waits for another entity of the same platform (the off-grid socket's check)."""
    import importlib

    from custom_components.zephyr import PLATFORMS

    for platform in PLATFORMS:
        module = importlib.import_module(f"custom_components.zephyr.{platform.value}")
        assert getattr(module, "PARALLEL_UPDATES", None) == 0, platform
