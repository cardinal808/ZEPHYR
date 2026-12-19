"""What the parts of ``PlanRunner`` share (audit §4), declared for the type checker.

The class sets the attributes and defines the methods; the placeholders here come last in the
method resolution order.
"""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant

from .core.aircos import AircoConfig
from .core.calibration import Calibration
from .core.forecast_plan import (
    ApplianceCache,
    PlanOutcome,
)
from .core.load_profile import LoadProfile
from .core.planner import PlannerSettings

if TYPE_CHECKING:
    from . import ZephyrRuntime
    from .price_forecast_source import PriceForecastSource


class PlanRunnerBase:
    """Declarations only; see ``PlanRunner``."""

    def _actual_market(self, moment: datetime) -> float | None:
        raise NotImplementedError

    def _check_profile(self) -> None:
        raise NotImplementedError

    _fill_task: asyncio.Task[None] | None

    def _plugs(self) -> list[str]:
        raise NotImplementedError

    def _save(self, delay: float) -> None:
        raise NotImplementedError

    ahead: dict[str, dict[str, dict[str, float]]]
    aircos: list[AircoConfig]
    buffer: float
    buffer_alert: dict[str, Any] | None
    by_quarter: dict[str, tuple[str, float, float | None]]
    calibration: Calibration
    _appliance_cache: ApplianceCache
    changed_by: dict[str, str]
    plan_change: dict[str, Any] | None
    plan_summaries: list[dict[str, Any]]
    entry_id: str
    excluded_entity: str | None
    excluded_profile: LoadProfile
    rare_profile: LoadProfile

    @property
    def force_charge(self) -> bool:
        raise NotImplementedError

    force_charge_since: datetime | None
    force_charge_at: datetime | None
    used_settings: PlannerSettings | None
    forecast_margins: dict[str, float]
    spread: dict[str, Any] | None
    """OPDRACHT-ui-prijsverschil-maat: the last ``spread`` of the view (diagnostics)."""
    hass: HomeAssistant
    inputs: dict[str, Any]
    known_at: dict[date, datetime]
    outcome: PlanOutcome | None
    price_forecast: PriceForecastSource
    profile: LoadProfile
    profile_fill: dict[str, Any]
    runtime: ZephyrRuntime
    settings: PlannerSettings
    snapshots: deque[dict[str, Any]]
    vacation_profile: LoadProfile
    house_hours: dict[str, float]
    workday_entity: str | None
    workdays: dict[date, bool]
    _fill_reason: str | None
    _gap_hours_skipped: int
    _fill_waits_for_plugs: bool
    _markets_by_start: dict[datetime, float]
    hour: dict[str, Any]
    profile_source: str
