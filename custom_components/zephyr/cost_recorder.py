"""Cost log in Home Assistant (B38, SPEC-kosten).

Every second (with the control loop) the P1 value and the battery power of the
sets are integrated; at every quarter (:00, :15, :30, :45) the quarter is closed
with the meter counters (optional), the solar counter and the market price that
applied at its start. Quarters are stored per month (24 months), day totals
without limit. Also in shadow mode: then it shows the costs of the current system.
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.helpers.sun import is_up
from homeassistant.util import dt as dt_util

from .const import (
    CONF_COST_EXPORT_COUNTERS,
    CONF_COST_IMPORT_COUNTERS,
    CONF_PRICE_ENTITY,
    DOMAIN,
    LOGGER,
)
from .core.costs import (
    MAX_COUNTER_QUARTER_KWH,
    PEAK_DAYS,
    QUARTER_SECONDS,
    Pools,
    QuarterInput,
    QuarterMeter,
    Summary,
    add_to_day,
    counter_step,
    evaluate,
    grid_quarter_cap,
    solar_quarter_cap,
    summarize,
)
from .core.quarter_fill import (
    NIGHT,
    SHORT_GAP,
    Part,
    QuarterFill,
    fill_part,
    neighbour_value,
)
from .cost_const import (
    PRICE_CHECK_VERSION,
    _counter_kwh,
    _days_in_month,
    _month_key,
    market_price,
    quarter_floor,
)
from .cost_corrections import CorrectionsMixin
from .cost_fill import FillMixin
from .cost_prices import PricesMixin
from .cost_recorder_base import CostRecorderBase
from .cost_reports import ReportsMixin
from .prices import price_state
from .solar_counters import solar_counter_entities

if TYPE_CHECKING:
    from . import ZephyrRuntime
    from .tariff_provider import TariffProvider

STORAGE_VERSION = 1
KEEP_MONTHS = 24
P1_FRESH = 10.0
"""s; an older P1 value is not integrated (a gap in the quarter)."""
FILL_VERSION = 9
PRICE_CHECK_HOUR = 6


def _months_back(month: str, count: int) -> str:
    year, mon = (int(x) for x in month.split("-"))
    index = year * 12 + mon - 1 - count
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


@dataclass
class _Close:
    """The state of one quarter while it is closed (``CostRecorder._close``, audit §4)."""

    boundary: datetime
    start: datetime
    measured: Any
    market: float | None
    price_source: str | None = None
    missed: list[datetime] = field(default_factory=list)
    gap_totals: dict[str, float | None] = field(default_factory=dict)
    imp: float = 0.0
    exp: float = 0.0
    grid_share: float = 0.0
    charge: float = 0.0
    discharge: float = 0.0
    set_solar: float = 0.0
    battery_share: float = 0.0
    own: dict[str, float] | None = None
    corrections: dict[str, dict[str, float]] = field(default_factory=dict)
    ext: float | None = None
    solar: float | None = None
    measured_share: float = 0.0
    totals: Any = None
    local_start: datetime | None = None
    daylight: bool = False
    fill: QuarterFill = field(default_factory=QuarterFill)
    basis: dict[str, list[float]] = field(default_factory=dict)


class CostRecorder(FillMixin, PricesMixin, CorrectionsMixin, ReportsMixin, CostRecorderBase):
    def __init__(
        self, hass: HomeAssistant, entry_id: str, options: Mapping[str, Any], runtime: ZephyrRuntime, tariffs: TariffProvider
    ) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.runtime = runtime
        self.tariffs = tariffs
        self.price_entity: str | None = options.get(CONF_PRICE_ENTITY)
        self.solar_entities: list[str] = solar_counter_entities(options)
        """The solar production counters (OPDRACHT-zonteller-meerdere): per counter its own delta."""
        self.import_counters: list[str] = list(options.get(CONF_COST_IMPORT_COUNTERS) or [])
        self.export_counters: list[str] = list(options.get(CONF_COST_EXPORT_COUNTERS) or [])
        self.meter = QuarterMeter()
        self.days: dict[str, dict[str, Any]] = {}
        self.pools = Pools()
        self.counters: dict[str, list[Any]] = {}
        self.quarter_peaks: dict[str, dict[str, float]] = {}
        self.repairs: list[dict[str, Any]] = []
        self.confirmed_days: list[str] = []
        """OPDRACHT-teller-dag-corrigeren (vervolg): days the user said are right (*Klopt*)."""
        """Highest measured quarter per local day and group (``solar``/``grid``), for ``quarter_cap``."""
        """entity → [boundary (ISO UTC), kWh]: the reading at the last quarter boundary."""
        self._corrections_log: list[dict[str, Any]] = []
        self._gap_here = False
        self._gap_here_long = False
        self._short_gap_quarters: set[str] = set()
        """Quarters filled by the own counters only over short gaps of the set (not estimated)."""
        self._excluded_total: float | None = None
        self._airco_totals: dict[str, float] = {}
        self._airco_measured: dict[str, float] = {}
        """B41: the excluded load's energy total at the last quarter close (None until the first close)."""
        self.months: list[str] = []
        self.current: list[dict[str, Any]] = []
        self.current_month: str | None = None
        self.previous: list[dict[str, Any]] = []
        """The month before ``current_month`` (read only): for lookups that look back a few days,
        which on the first days of a month would otherwise find nothing (1-1-2027)."""
        self.open_start: datetime | None = None
        self.open_market: float | None = None
        self.last_closed: datetime | None = None
        self._close_lock = asyncio.Lock()
        """Start of the last closed quarter: quarters after it up to the next close were missed."""
        self._gap_log: list[dict[str, Any]] = []
        self.counter_glitches: deque[dict[str, Any]] = deque(maxlen=20)
        self.counter_resets: deque[dict[str, Any]] = deque(maxlen=20)
        """Counters that started again from a lower value (a reset, not a glitch)."""
        """Counter readings that went back or jumped (OPDRACHT-teller-sprong), for the diagnostics."""
        self.fill_version = FILL_VERSION
        self.repaired: dict[str, Any] | None = None
        self.backfill_entities: dict[str, str] = {}
        self.price_check: dict[str, Any] = {}
        self.self_use: dict[str, Any] = {"estimated_w": None, "days_used": 0, "days": []}
        self._self_use_previous: dict[str, Any] = {}
        self.soc_efficiency: dict[str, Any] = {"in": 1.0, "out": 1.0, "days_in": 0, "days_out": 0, "days": []}
        """OPDRACHT-planner-rendement-celverlies: the factors on the learned η from the SOC (daily)."""
        """§3.5.3: the last estimate and its day, kept over a restart (a step at most a day)."""
        """OPDRACHT-herstart-standby §3.2.2: the set's own use estimated from the energy balance."""
        self._self_use_day: date | None = None
        self._twin_wh: tuple[float, float] | None = None
        """Last check of the stored prices against EnergyZero (OPDRACHT-voorlopige-prijzen)."""
        self.prices_replaced: deque[dict[str, Any]] = deque(maxlen=50)
        """The battery counters of the last *Eerdere dagen terugrekenen*: their statistics fill
        quarters without data (OPDRACHT-besparing-volledig eis 1)."""
        self._ez_cache: dict[str, dict[datetime, float]] = {}
        self._main: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.costs")
        from .consumer_costs import ConsumerCosts

        self.consumer_costs = ConsumerCosts(hass, entry_id)
        """OPDRACHT-verbruik-per-apparaat-kosten: use and costs per consumer, per day."""
        self._listeners: list[Callable[[], None]] = []
        self._summaries: dict[str, Summary] = {}
        self._stores: dict[str, Store[dict[str, Any]]] = {}

    # --- lifecycle ---------------------------------------------------------------

    def _month_store(self, month: str) -> Store[dict[str, Any]]:
        if month not in self._stores:
            self._stores[month] = Store(self.hass, STORAGE_VERSION, f"{DOMAIN}.{self.entry_id}.costs.{month}")
        return self._stores[month]

    async def async_save(self) -> None:
        """Write everything now (unload, reload): delayed saves only flush when HA stops."""
        if self.current_month is not None:
            await self._month_store(self.current_month).async_save({"quarters": self.current})
        await self._main.async_save(self._main_data())
        await self.consumer_costs.async_save()

    async def async_start(self) -> Callable[[], None]:
        await self.consumer_costs.async_load()
        data = await self._main.async_load() or {}
        self.days = {k: dict(v) for k, v in (data.get("days") or {}).items()}
        self.pools = Pools.from_dict(data.get("pools"))
        if "grid_value" not in (data.get("pools") or {"grid_value": 0}) and self.pools.grid_kwh > 0:
            # Before 0.8.83 the pools did not keep what the grid energy cost: start at the mean
            # buy price of the last week (only the energy now in the battery).
            week = summarize(
                self.days, dt_util.now().date() - timedelta(days=7), dt_util.now().date(), self.tariffs.tariffs_for(dt_util.now().date())
            )
            mean = week.as_dict().get("mean_buy_price")
            self.pools.grid_value = self.pools.grid_kwh * float(mean or 0.0)
        self.counters = dict(data.get("counters") or {})
        peaks = data.get("quarter_peaks")
        self.quarter_peaks = {str(k): dict(v) for k, v in peaks.items() if isinstance(v, dict)} if isinstance(peaks, dict) else {}
        repairs = data.get("repairs")
        self.repairs = [dict(r) for r in repairs if isinstance(r, dict)] if isinstance(repairs, list) else []
        confirmed = data.get("confirmed_days")
        self.confirmed_days = sorted({str(d) for d in confirmed if isinstance(d, str)}) if isinstance(confirmed, list) else []
        self.months = list(data.get("months") or [])
        self.backfill_entities = dict(data.get("backfill_entities") or {})
        self.price_check = dict(data.get("price_check") or {})
        self._self_use_previous = dict(data.get("self_use_previous") or {})
        self.hass.async_create_task(self.async_estimate_self_use(), "zephyr: own use from the energy balance")
        now = dt_util.utcnow()
        await self._load_month(_month_key(now))
        self.last_closed = self._find_last_closed(data.get("last_closed"))
        self.fill_version = int(data.get("fill_version") or 0)
        if self.fill_version < FILL_VERSION:
            if self.fill_version < 1:
                await self._repair_history()
            if self.fill_version < 3:
                await self._repair_older_months()
            if self.fill_version < 4:
                await self._repair_counter_jumps()
            if self.fill_version < 9:
                # 5: complete the whole log; 6: without filling the grid of old quarters that had
                # P1 counters (OPDRACHT-oude-kwartieren-net), so first take that back.
                await self._recompute_all(undo_grid=self.fill_version == 5)
            await self._add_solar_values()
            self.fill_version = FILL_VERSION
            await self.async_save()
        self._open(quarter_floor(now))
        self.hass.async_create_background_task(self.async_sets_solar_back(), "zephyr: the sets' solar for stored quarters")
        self.hass.async_create_background_task(self.async_fill_fixed(), "zephyr: costs of quarters without a price, fixed contract")
        self.hass.async_create_background_task(self.async_fill_compare(), "zephyr: the fixed contract to compare with")
        listeners = getattr(self.tariffs, "table_listeners", None)
        if isinstance(listeners, list):
            # A new table (a new or final CBS month): the comparison again.
            listeners.append(
                lambda: self.hass.async_create_background_task(self.async_fill_compare(), "zephyr: the fixed contract to compare with")
            )
        unsubs: list[Callable[[], None]] = [
            async_track_time_change(self.hass, self._on_boundary, minute=[0, 15, 30, 45], second=0),
            # Once a day: interpolated prices of any age and the last day against EnergyZero.
            async_track_time_change(self.hass, self._daily_price_check, hour=PRICE_CHECK_HOUR, minute=20, second=0),
            # VOORSTEL-plan-tegen-werkelijkheid-planner C: yesterday planned again in hindsight, at night.
            async_track_time_change(self.hass, self._on_hindsight, hour=4, minute=7, second=0),
        ]
        if self.price_entity and self.price_check.get("version") != PRICE_CHECK_VERSION:
            # Once after the update: the whole log (OPDRACHT-voorlopige-prijzen).
            self.hass.async_create_background_task(self.async_check_prices(None), "zephyr: check stored prices")
        if self.runtime.control is not None:
            unsubs.append(self.runtime.control.async_add_listener(self._sample))
        if self.price_entity:
            unsubs.append(async_track_state_change_event(self.hass, [self.price_entity], self._on_price))
        self._summaries.clear()
        for listener in list(self._listeners):  # the sensors were added before the history was loaded
            listener()

        def stop() -> None:
            for unsub in unsubs:
                unsub()

        return stop

    async def _load_month(self, month: str) -> None:
        if month == self.current_month:
            return
        stored = await self._month_store(month).async_load() or {}
        before = _months_back(month, 1)
        if self.current_month == before:
            self.previous = self.current  # the month that just ended, as it is in memory
        else:
            self.previous = list((await self._month_store(before).async_load() or {}).get("quarters") or [])
        self.current = list(stored.get("quarters") or [])
        self.current_month = month
        if month not in self.months:
            self.months.append(month)
            for old in [m for m in self.months if m <= _months_back(month, KEEP_MONTHS)]:
                self.months.remove(old)
                await self._month_store(old).async_remove()
                self._stores.pop(old, None)

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    # --- measuring ----------------------------------------------------------------

    @callback
    def _sample(self) -> None:
        now = time.monotonic()
        control = self.runtime.control
        grid: float | None = None
        if control is not None and control.p1_at is not None and now - control.p1_at <= P1_FRESH:
            grid = control.p1_watts
        flows = self.runtime.cost_flows()
        if flows is None:
            self.meter.sample(now, grid, None)
        else:
            deliberate = control is not None and control.deliberate_grid_charge
            self.meter.sample(now, grid, flows.charge, flows.deliver, flows.solar, flows.complete, deliberate)

    def _open(self, start: datetime) -> None:
        self.open_start = start
        self.open_market = market_price(price_state(self.hass, self.price_entity), start) if self.price_entity else None

    @callback
    def _on_price(self, _event: Any) -> None:
        self.hass.async_create_task(self._retry_prices(), "zephyr: retry interpolated prices")

    @callback
    def _on_boundary(self, now: datetime) -> None:
        self.hass.async_create_task(self.async_close(quarter_floor(now)), "zephyr: close cost quarter")

    def _counter_sum(self, entities: Iterable[str], boundary: datetime, previous: datetime) -> float | None:
        """Sum of the counter deltas since ``previous``; None when one is unknown. Stores the new readings.

        A drop is held one quarter (``counter_step``): back at the old reading it was a glitch
        (noted, not counted); still low or rising from the low value it was a reset, such as a
        counter of today that starts at 0 every night (OPDRACHT-zonteller-dagreset).
        """
        group = self._counter_group(entities)
        cap = self.quarter_cap(group)
        total: float | None = 0.0
        for entity in entities:
            reading = _counter_kwh(self.hass.states.get(entity))
            stored = self.counters.get(entity)
            follows = stored is not None and stored[0] == previous.isoformat()
            basis = stored[1] if stored is not None and follows else None
            dropped = stored[2] if stored is not None and follows and len(stored) > 2 else None
            step = counter_step(basis, dropped, reading, max_kwh=cap)
            if step.kind in ("glitch", "step_back") and dropped is not None and basis is not None:
                self._note_counter_glitch(entity, boundary, basis, dropped)
            elif step.kind == "jump" and basis is not None and reading is not None:
                self._note_counter_glitch(entity, boundary, basis, reading)
            elif step.kind == "reset" and basis is not None and reading is not None:
                self._note_counter_reset(entity, boundary, basis, reading)
            if step.basis is None:
                self.counters.pop(entity, None)
            else:
                self.counters[entity] = [boundary.isoformat(), step.basis, *([step.dropped] if step.dropped is not None else [])]
            total = None if total is None or step.delta is None else total + step.delta
        if total is not None:
            self._note_peak(group, boundary, total)
        return total

    def _counter_group(self, entities: Iterable[str]) -> str:
        """``solar`` for the solar counters, else ``grid`` (the P1 counters)."""
        return "solar" if list(entities) == list(self.solar_entities) and self.solar_entities else "grid"

    def quarter_cap(self, group: str) -> float:
        """OPDRACHT-teller-dag-corrigeren §1: the most a counter may add in one quarter. Solar: 1.5 ×
        the highest quarter of the last 30 days (25 kWh until 3 days are known). Grid: what the main
        fuse can carry (main fuse × phases × 230 V × 0.25 h)."""
        if group == "solar":
            return solar_quarter_cap({day: peaks.get("solar", 0.0) for day, peaks in self.quarter_peaks.items() if peaks.get("solar")})
        control = self.runtime.control
        if control is None:
            return MAX_COUNTER_QUARTER_KWH
        return min(MAX_COUNTER_QUARTER_KWH, grid_quarter_cap(control.engine.settings.main_fuse, 3 if control.three_phases else 1))

    def _note_peak(self, group: str, boundary: datetime, kwh: float) -> None:
        """Keep the highest measured quarter per local day (``PEAK_DAYS`` days) for ``quarter_cap``."""
        day = dt_util.as_local(boundary - timedelta(seconds=QUARTER_SECONDS)).date().isoformat()
        peaks = self.quarter_peaks.setdefault(day, {})
        if kwh > peaks.get(group, 0.0):
            peaks[group] = round(kwh, 4)
        for old in sorted(self.quarter_peaks)[:-PEAK_DAYS]:
            del self.quarter_peaks[old]

    async def async_close(self, boundary: datetime) -> dict[str, Any] | None:
        """Close the quarter that ends at ``boundary`` and open the next one. One close at a time,
        and a quarter that is already closed is not closed again: after a long gap filling the
        missed quarters can outlast the next boundary (audit #9)."""
        async with self._close_lock:
            start = boundary - timedelta(seconds=QUARTER_SECONDS)
            if self.last_closed is not None and start <= self.last_closed:
                return None
            return await self._close(boundary)

    async def _close(self, boundary: datetime) -> dict[str, Any] | None:
        """One quarter in steps (audit §4): what was measured, the quarters HA missed, what is
        still missing, the record, the air conditioners, and storing it."""
        c = self._close_measured(boundary)
        if c.missed:
            await self._close_missed(c)
        if c.market is None and self.price_entity:
            # No price yet (step 3): between the last and the next known price; replaced by a real
            # one as soon as Nord Pool or EnergyZero has it (``_retry_prices``).
            c.market, c.price_source = self._price_for(c.start)
        self._close_fill(c)
        record = self._close_record(c)
        self._close_excluded(record)
        if self.runtime.planner is not None:
            record.update(self.runtime.planner.quarter_closed(c.start, record, bool(self.solar_entities)))
        if self.runtime.control is not None:
            record.update(self.runtime.control.plan_execution.take(c.start))
        entry = self.hass.config_entries.async_get_entry(self.entry_id)
        if entry is not None:
            self.consumer_costs.quarter_closed(entry, c.start, record)
        await self._close_store(c, record)
        return record

    def solar_from_sets(self) -> bool:
        """OPDRACHT-zon-van-sets-zonder-externe-teller: without a solar counter the sets' own PV is
        the solar, once its own solar counter counted some or a set reports solar now."""
        if self.solar_entities:
            return False
        energy = self.runtime.energy
        if energy is not None and float(energy.counters.totals.get("solar") or 0.0) > 0:
            return True
        # A set reporting solar now; PV inputs alone are no proof (a set without panels may list them at 0 W).
        return any(
            c.data is not None and c.data.report is not None and c.data.report.solar_power > 0 for c in self.runtime.coordinators.values()
        )

    def _close_measured(self, boundary: datetime) -> _Close:
        """What the meter, the counters and the set measured in the quarter that ends at ``boundary``."""
        measured = self.meter.take(time.monotonic())
        start = boundary - timedelta(seconds=QUARTER_SECONDS)
        market = self.open_market if self.open_start == start else None
        if market is None and self.price_entity:
            market = market_price(price_state(self.hass, self.price_entity), start)
        c = _Close(boundary=boundary, start=start, measured=measured, market=market)
        c.price_source = "nordpool" if market is not None else None
        c.missed = self._missed(start)
        since = c.missed[0] if c.missed else None
        if since is not None and self.import_counters and self.export_counters:
            # The meter counted on while HA was off: from the last boundary before up to now.
            c.gap_totals["import_kwh"] = self._counter_since(self.import_counters, boundary, since)
            c.gap_totals["export_kwh"] = self._counter_since(self.export_counters, boundary, since)
        if since is not None and self.solar_entities:
            c.gap_totals["solar_ext_kwh"] = self._counter_since(self.solar_entities, boundary, since)
        c.imp, c.exp = measured.import_kwh, measured.export_kwh
        c.grid_share = measured.grid_seconds / QUARTER_SECONDS
        if self.import_counters and self.export_counters:
            counted_imp = self._counter_sum(self.import_counters, boundary, start)
            counted_exp = self._counter_sum(self.export_counters, boundary, start)
            if counted_imp is not None and counted_exp is not None:
                c.imp, c.exp, c.grid_share = counted_imp, counted_exp, 1.0
        c.charge, c.discharge, c.set_solar = measured.charge_kwh, measured.discharge_kwh, measured.set_solar_kwh
        c.corrections, filled = self._gap_corrections(start)
        c.own = self._own_counters(boundary, start)
        # The coverage follows the source: the own energy counters count the whole quarter, also
        # when the power readings of the set had a gap (0.8.79; before, such a quarter counted
        # as incomplete although its energy was right).
        c.battery_share = 1.0 if c.own is not None or not self.runtime.coordinators else measured.battery_seconds / QUARTER_SECONDS
        if c.own is not None:
            # SPEC-tellers T3: the own energy counters, without what they filled for earlier quarters.
            c.charge = max(c.own["charged"] - filled["charged"], 0.0)
            c.discharge = max(c.own["discharged"] - filled["discharged"], 0.0)
            c.set_solar = max(c.own["solar"] - filled["solar"], 0.0)
        if self.solar_entities:
            c.ext = self._counter_sum(self.solar_entities, boundary, start)
        c.totals = self.runtime.totals()
        c.local_start = dt_util.as_local(start)
        c.daylight = is_up(self.hass, start + timedelta(seconds=QUARTER_SECONDS / 2))
        return c

    async def _close_missed(self, c: _Close) -> None:
        """HA was off: make the missed quarters and fill them (step 2); a counter total over the gap
        also sets this quarter's part of it."""
        rates = {
            "import_kwh": c.imp / c.grid_share if c.grid_share > 0.05 else None,
            "export_kwh": c.exp / c.grid_share if c.grid_share > 0.05 else None,
            "solar_ext_kwh": None if c.ext is None else c.ext,
        }
        if self.runtime.energy is None:
            rates["charge_kwh"] = c.charge / c.battery_share if c.battery_share > 0.05 else None
            rates["discharge_kwh"] = c.discharge / c.battery_share if c.battery_share > 0.05 else None
        here = await self._fill_missed(c.missed, rates, c.gap_totals)
        for name, kwh in here.items():
            if name == "import_kwh":
                c.imp, c.grid_share = kwh, 1.0
            elif name == "export_kwh":
                c.exp = kwh
            elif name == "solar_ext_kwh":
                c.ext = kwh
            c.fill.methods[name] = "scaled"
            c.fill.added[name] = kwh
        if here:
            c.fill.causes.append("ha_off")

    def _close_fill(self, c: _Close) -> None:
        """Fill what was not measured (OPDRACHT-onvolledige-kwartieren): neighbours, own rate, history."""
        start, fill = c.start, c.fill
        prev = self._record_at(start - timedelta(seconds=QUARTER_SECONDS))
        parts = {
            "import_kwh": (Part(c.imp, c.grid_share), "p1", True),
            "export_kwh": (Part(c.exp, c.grid_share), "p1", True),
            "charge_kwh": (Part(c.charge, c.battery_share), "set", True),
            "discharge_kwh": (Part(c.discharge, c.battery_share), "set", True),
        }
        if self.solar_entities:
            parts["solar_ext_kwh"] = (Part(c.ext or 0.0, 0.0 if c.ext is None else 1.0), "solar_counter", c.daylight)
        for name in list(fill.methods):
            parts.pop(name, None)  # set from a counter total over the interruption
        values: dict[str, float] = {"import_kwh": c.imp, "export_kwh": c.exp, "charge_kwh": c.charge, "discharge_kwh": c.discharge}
        if self.solar_entities and c.ext is not None:
            values["solar_ext_kwh"] = c.ext
        for name, (part, cause, allowed) in parts.items():
            done = fill_part(part, neighbour_value(prev, name), None, self._history(start, name), allowed)
            if done is None:
                values[name] = part.kwh
                continue
            values[name] = done.kwh
            fill.methods[name] = done.method
            fill.added[name] = done.added
            if done.method != NIGHT:
                fill.causes.append(cause)
            c.basis[name] = [round(part.kwh, 5), round(part.share, 4)]
        if c.own is not None and self._gap_here:
            # The set was unreadable for a while: the own counters filled that part (SPEC-tellers T2).
            for name in ("charge_kwh", "discharge_kwh"):
                fill.methods.setdefault(name, "counter" if self._gap_here_long else SHORT_GAP)
            if self._gap_here_long:
                fill.causes.append("set")
        c.imp, c.exp = values["import_kwh"], values["export_kwh"]
        c.charge, c.discharge = values["charge_kwh"], values["discharge_kwh"]
        if self.solar_entities:
            c.ext = values["solar_ext_kwh"]
            c.solar = c.ext + c.set_solar
        elif self.solar_from_sets():
            # OPDRACHT-zon-van-sets-zonder-externe-teller S1: no solar counter, panels on the sets.
            c.solar = c.set_solar
        c.measured_share = min(c.grid_share, c.battery_share, 1.0 if c.ext is not None or not self.solar_entities else 0.0)

    def _close_record(self, c: _Close) -> dict[str, Any]:
        """The costs of the quarter and what is kept with them."""
        start, totals, local_start, measured = c.start, c.totals, c.local_start, c.measured
        assert totals is not None and local_start is not None
        coverage = c.measured_share if c.fill.status == "missing" else 1.0
        pools_before = self.pools.as_dict()
        record = evaluate(
            QuarterInput(
                start=start,
                minutes=QUARTER_SECONDS / 60,
                import_kwh=c.imp,
                export_kwh=c.exp,
                charge_kwh=c.charge,
                discharge_kwh=c.discharge,
                solar_kwh=c.solar,
                market=c.market,
                coverage=coverage,
                stored_kwh=totals.energy_kwh,
                daylight=c.daylight,
                billed_market=self._billed(start, c.market, local_start.date()),
            ),
            self.tariffs.tariffs_for(local_start.date()),
            self.pools,
            _days_in_month(local_start.date()),
        )
        # Inputs kept for a later correction (T3): pools before, energy stored, daylight, coverage.
        record.update(
            {
                "pools": pools_before,
                "stored_kwh": None if totals.energy_kwh is None else round(totals.energy_kwh, 4),
                "daylight": c.daylight,
                "coverage": round(coverage, 3),
                "measured_share": round(c.measured_share, 3),
                "battery_source": "counters" if c.own is not None else "meter",
                **c.fill.as_record(),
            }
        )
        if self.solar_entities:
            record["solar_ext_kwh"] = None if c.ext is None else round(c.ext, 4)
        if c.solar is not None:
            record["solar_basis"] = "counter+sets" if self.solar_entities else "sets"
            record["solar_set_kwh"] = round(c.set_solar, 4)
        if c.market is None and self.price_entity:
            # No price at all yet (start of a new log): mark it; ``_retry_prices`` fills it later.
            record["fill_causes"] = sorted({*(record.get("fill_causes") or []), "price"})
        if c.market is None and self.tariffs.tariffs_for(local_start.date()).fixed is not None:
            record["price_source"] = "fixed"  # costs from the fixed contract, no market price
        if c.price_source is not None:
            record["price_source"] = c.price_source
            if c.price_source == "interpolated":
                record.setdefault("fill_causes", [])
                record["fill_causes"] = sorted({*record["fill_causes"], "price"})
        if c.basis:
            record["fill_basis"] = c.basis  # to refine the fill once the next quarter is known
        record["soc"] = None if totals.soc is None else round(totals.soc, 1)
        if measured.grid_seconds > 0 and measured.battery_seconds > 0:
            # OPDRACHT-accu-naar-net §3.1: from the P1 power, also when the totals come from counters.
            record["export_while_discharging_kwh"] = round(measured.export_while_discharging_kwh, 4)
            record["import_while_charging_kwh"] = round(measured.import_while_charging_kwh, 4)
        self._add_twin(record)
        if self.runtime.vacation is not None and self.runtime.vacation.was(start):
            record["vacation"] = True  # B42: filter vacations out of overviews; the planner learns apart
        return record

    def _close_excluded(self, record: dict[str, Any]) -> None:
        """B41: use of the load the battery may not feed (the air conditioner), from its counter."""
        excluded = self.runtime.control.excluded if self.runtime.control is not None else None
        if excluded is None:
            return
        total = excluded.energy_total
        previous = self._excluded_total if self._excluded_total is not None else total
        record["excluded_kwh"] = round(max(total - previous, 0.0), 3)
        self._excluded_total = total
        # OPDRACHT-airco-gemeten-verbruik §2: per air conditioner the measured use (``aircos_kwh``,
        # its counter in any mode) and the excluded part (``aircos_excluded_kwh``). A shared meter
        # gives its members the same value: count it once. Records before 0.8.219 have
        # ``aircos_kwh`` as the excluded part and no ``aircos_excluded_kwh``.
        by_id = excluded.energy_by_id()
        measured_by_id = excluded.measured_by_id()
        record["aircos_excluded_kwh"] = {
            key: round(max(value - self._airco_totals.get(key, value), 0.0), 3) for key, value in by_id.items()
        }
        record["aircos_kwh"] = {
            key: round(max(value - self._airco_measured.get(key, value), 0.0), 3) for key, value in measured_by_id.items()
        }
        self._airco_totals, self._airco_measured = by_id, measured_by_id

    async def _close_store(self, c: _Close, record: dict[str, Any]) -> None:
        """Open the next quarter, keep the record, refine the previous one and save."""
        start, local_start = c.start, c.local_start
        assert local_start is not None
        self._open(c.boundary)
        await self._load_month(_month_key(start))
        self.current.append(record)
        self.last_closed = start
        add_to_day(self.days.setdefault(local_start.date().isoformat(), {}), record)
        refine, updates = self._refine_previous(record)
        for quarter, extra in refine.items():
            target = c.corrections.setdefault(quarter, {})
            for key, kwh in extra.items():
                target[key] = target.get(key, 0.0) + kwh
        if c.corrections:
            await self._correct(c.corrections, updates)
        self._summaries.clear()
        if self._self_use_day != local_start.date():
            self.hass.async_create_task(self.async_estimate_self_use(), "zephyr: own use from the energy balance")
        assert self.current_month is not None
        month_store, quarters = self._month_store(self.current_month), self.current
        month_store.async_delay_save(lambda: {"quarters": quarters}, 30)
        self._main.async_delay_save(self._main_data, 30)
        LOGGER.debug("Cost quarter %s: %s", start.isoformat(), record)
        for listener in list(self._listeners):
            listener()
        if self.price_entity:
            self.hass.async_create_task(self._retry_prices(), "zephyr: retry interpolated prices")

    # --- storage ------------------------------------------------------------------

    def _save_month(self, month: str, quarters: list[dict[str, Any]]) -> None:
        def data() -> dict[str, Any]:
            return {"quarters": quarters}

        self._month_store(month).async_delay_save(data, 30)

    def records_since(self, start: datetime) -> dict[datetime, dict[str, Any]]:
        """Stored quarters of the current month from ``start`` on, by start time (UTC); for the panel."""
        out: dict[datetime, dict[str, Any]] = {}
        for record in self.current:
            moment = dt_util.as_utc(datetime.fromisoformat(record["start"]))
            if moment >= start:
                out[moment] = record
        return out

    def _main_data(self) -> dict[str, Any]:
        return {
            "days": self.days,
            "pools": self.pools.as_dict(),
            "counters": self.counters,
            "months": self.months,
            "last_closed": None if self.last_closed is None else self.last_closed.isoformat(),
            "fill_version": self.fill_version,
            "backfill_entities": self.backfill_entities,
            "price_check": self.price_check,
            "self_use_previous": self._self_use_previous,
            "quarter_peaks": self.quarter_peaks,
            "repairs": self.repairs,
            "confirmed_days": self.confirmed_days,
        }

    def _find_last_closed(self, stored: Any) -> datetime | None:
        """The last closed quarter: stored (0.8.80), else the last quarter of the month, else the
        last counter boundary (an interruption over the turn of a month)."""
        if isinstance(stored, str):
            return dt_util.as_utc(datetime.fromisoformat(stored))
        if self.current:
            return dt_util.as_utc(datetime.fromisoformat(self.current[-1]["start"]))
        boundaries = [v[0] for v in self.counters.values() if isinstance(v, list) and v and isinstance(v[0], str)]
        if boundaries:
            return dt_util.as_utc(datetime.fromisoformat(max(boundaries))) - timedelta(seconds=QUARTER_SECONDS)
        return None
