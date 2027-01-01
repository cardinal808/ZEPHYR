"""What the parts of ``CostRecorder`` share (audit §4), declared for the type checker.

The class sets the attributes and defines the methods; the placeholders here come last in the
method resolution order.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable, Mapping
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .core.costs import (
    Pools,
    Summary,
)

if TYPE_CHECKING:
    from .tariff_provider import TariffProvider


class CostRecorderBase:
    """Declarations only; see ``CostRecorder``."""

    def _counter_group(self, entities: Iterable[str]) -> str:
        raise NotImplementedError

    def quarter_cap(self, group: str) -> float:
        raise NotImplementedError

    quarter_peaks: dict[str, dict[str, float]]
    repairs: list[dict[str, Any]]
    confirmed_days: list[str]

    async def _correct(self, corrections: dict[str, dict[str, float]], updates: Mapping[str, Mapping[str, Any]]) -> bool:
        raise NotImplementedError

    _corrections_log: list[dict[str, Any]]

    async def _energyzero(self, first: date, end_day: date, tz: Any) -> tuple[dict[datetime, float], int]:
        raise NotImplementedError

    _gap_log: list[dict[str, Any]]
    _listeners: list[Callable[[], None]]

    async def _load_month(self, month: str) -> None:
        raise NotImplementedError

    _main: Store[dict[str, Any]]

    def _main_data(self) -> dict[str, Any]:
        raise NotImplementedError

    def _month_store(self, month: str) -> Store[dict[str, Any]]:
        raise NotImplementedError

    def _price_for(self, start: datetime) -> tuple[float | None, str | None]:
        raise NotImplementedError

    async def _recompute_all(self, undo_grid: bool = False) -> None:
        raise NotImplementedError

    def _record_at(self, start: datetime) -> dict[str, Any] | None:
        raise NotImplementedError

    def _record_looking_back(self, start: datetime) -> dict[str, Any] | None:
        raise NotImplementedError

    def _save_month(self, month: str, quarters: list[dict[str, Any]]) -> None:
        raise NotImplementedError

    def solar_from_sets(self) -> bool:
        raise NotImplementedError

    _summaries: dict[str, Summary]
    backfill_entities: dict[str, str]
    counter_glitches: deque[dict[str, Any]]
    counter_resets: deque[dict[str, Any]]
    counters: dict[str, list[Any]]
    current: list[dict[str, Any]]
    previous: list[dict[str, Any]]
    current_month: str | None
    days: dict[str, dict[str, Any]]
    entry_id: str
    export_counters: list[str]
    hass: HomeAssistant
    import_counters: list[str]
    last_closed: datetime | None
    months: list[str]
    open_market: float | None
    open_start: datetime | None
    pools: Pools
    price_check: dict[str, Any]

    price_entity: str | None
    prices_replaced: deque[dict[str, Any]]
    repaired: dict[str, Any] | None
    runtime: Any
    solar_entities: list[str]
    tariffs: TariffProvider
    _ez_cache: dict[str, dict[datetime, float]]
    _gap_here: bool
    _gap_here_long: bool
    _self_use_day: date | None
    _self_use_previous: dict[str, Any]
    soc_efficiency: dict[str, Any]
    _short_gap_quarters: set[str]
    _twin_wh: tuple[float, float] | None
    self_use: dict[str, Any]
