"""What the parts of ``ZephyrControl`` share (audit §4): the attributes and the methods one part
uses from another, declared for the type checker. ``ZephyrControl`` sets and defines them; the
methods here are only placeholders, the real ones come first in the method resolution order."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Mapping
from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store

from .core.calibration import SetCalibration
from .core.charge_ceiling import ChargeCeiling
from .core.engine import Mode, SetView, StepResult, ZephyrEngine
from .core.self_use import Measurement
from .core.shortfall import ShortfallWatch
from .core.small_power import ForeignChange
from .core.stroom import RegulationLog, ZeroScore
from .log_file import LogFile
from .writer import SetWriter

if TYPE_CHECKING:
    from . import ZephyrRuntime
    from .small_power import SmallPower


class ControlBase:
    """Declarations only; see ``ZephyrControl``."""

    _leftover: dict[str, Any] | None
    _self_use_task: asyncio.Task[None] | None
    _test_seen: dict[str, int | None]
    live_since: float | None
    self_use: Measurement | None
    self_use_last: dict[str, Any] | None
    test: dict[str, Any] | None
    _previous_mode: Mode
    mode_since: str | None
    _test_started: float
    _writes_restored: bool
    wanted_live: bool

    runtime: ZephyrRuntime
    engine: ZephyrEngine
    writers: dict[str, SetWriter]
    hass: HomeAssistant

    def _log_event(self, event: str, **extra: Any) -> None:
        raise NotImplementedError

    def _solar_expected_kw(self) -> float:
        raise NotImplementedError

    def ac_pv_inverter(self, key: str) -> bool | None:
        raise NotImplementedError

    _ac_pv_intent: dict[str, dict[str, int]]
    _ac_pv_outlets: dict[str, Any]
    _ac_pv_ticked: float
    _live_offline_issue: bool
    entry: Any

    shadow: bool
    live_history: deque[dict[str, Any]]
    _foreign: deque[float]
    zero: ZeroScore
    _zero_restored: bool
    offgrid: dict[str, dict[str, Any]]

    @callback
    def async_step(self) -> None:
        raise NotImplementedError

    _smartmode_issues: dict[str, int]

    def _online(self, key: str) -> bool:
        raise NotImplementedError

    _foreign_seen: list[dict[str, Any]]
    _checked_report: dict[str, int | None]
    _uncertain_seen: dict[str, int | None]
    shortfalls: dict[str, ShortfallWatch]
    charge_ceilings: dict[str, ChargeCeiling]
    result: StepResult | None

    async def _write_now(self, key: str, props: Mapping[str, int], kind: str, *, flash: bool = False) -> bool:
        raise NotImplementedError

    _set_restart: dict[str, tuple[float, str, dict[str, Any]]]

    def note_live(self, event: str, reason: str, **details: Any) -> None:
        raise NotImplementedError

    foreign_in_shadow: dict[str, float]

    def _views(self) -> list[SetView]:
        raise NotImplementedError

    set_calibration_watch: SetCalibration
    p1_gaps: deque[tuple[float, float]]
    log_file: LogFile
    leftover_stopped: list[dict[str, Any]]
    _zero_store: Store[dict[str, Any]]
    _writes_store: Store[dict[str, Any]]
    _shadow_limits: dict[str, tuple[int | None, int, int]]
    _self_use_store: Store[dict[str, Any]]
    _reverted: dict[str, bool]
    _not_applied: dict[str, dict[str, Any]]
    _restart_rewritten: dict[str, float]
    _restart_rewrites: dict[str, deque[float]]
    _report_seen: dict[str, tuple[float, int | None]]
    _reader_power_off: set[str]
    _pv_last: dict[str, float]
    _pv_started: dict[str, float]
    _pv_start_day: dict[str, Any]
    _message_ids: dict[str, tuple[int, int | None]]
    _loaded_at: float
    _live_store: Store[dict[str, Any]]

    async def _all_to_zero(self) -> None:
        raise NotImplementedError

    tests: deque[dict[str, Any]]
    small_power: SmallPower
    regulation: RegulationLog
    p1_pair: tuple[str, str] | None
    p1_entity: str | None
    foreign_changes: deque[ForeignChange]

    async def async_set_live(self, live: bool, reason: str = "user") -> None:
        raise NotImplementedError

    _test_task: asyncio.Task[None] | None

    async def _save_peak(self, _now: datetime | None = None) -> None:
        raise NotImplementedError

    async def _save_aircos(self, _now: datetime | None = None) -> None:
        raise NotImplementedError

    _last_own: dict[str, dict[str, int]]

    def _busy_itself(self, key: str) -> bool:
        raise NotImplementedError

    def _apply_poll_interval(self) -> None:
        raise NotImplementedError

    FOREIGN_BEFORE_LIVE: float
