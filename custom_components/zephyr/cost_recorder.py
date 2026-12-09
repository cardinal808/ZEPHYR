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

    async def async_start(self) -> Callable[[], None]:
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
                self._repair_history()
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
        unsubs: list[Callable[[], None]] = [
            async_track_time_change(self.hass, self._on_boundary, minute=[0, 15, 30, 45], second=0),
            # Once a day: interpolated prices of any age and the last day against EnergyZero.
            async_track_time_change(self.hass, self._daily_price_check, hour=PRICE_CHECK_HOUR, minute=20, second=0),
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
        mono = time.monotonic()
        measured = self.meter.take(mono)
        start = boundary - timedelta(seconds=QUARTER_SECONDS)
        market = self.open_market if self.open_start == start else None
        if market is None and self.price_entity:
            market = market_price(price_state(self.hass, self.price_entity), start)
        price_source = "nordpool" if market is not None else None
        missed = self._missed(start)
        since = missed[0] if missed else None
        gap_totals: dict[str, float | None] = {}
        if since is not None and self.import_counters and self.export_counters:
            # The meter counted on while HA was off: from the last boundary before up to now.
            gap_totals["import_kwh"] = self._counter_since(self.import_counters, boundary, since)
            gap_totals["export_kwh"] = self._counter_since(self.export_counters, boundary, since)
        if since is not None and self.solar_entities:
            gap_totals["solar_ext_kwh"] = self._counter_since(self.solar_entities, boundary, since)
        imp, exp = measured.import_kwh, measured.export_kwh
        grid_share = measured.grid_seconds / QUARTER_SECONDS
        if self.import_counters and self.export_counters:
            counted_imp = self._counter_sum(self.import_counters, boundary, start)
            counted_exp = self._counter_sum(self.export_counters, boundary, start)
            if counted_imp is not None and counted_exp is not None:
                imp, exp, grid_share = counted_imp, counted_exp, 1.0
        charge, discharge, set_solar = measured.charge_kwh, measured.discharge_kwh, measured.set_solar_kwh
        corrections, filled = self._gap_corrections(start)
        own = self._own_counters(boundary, start)
        # The coverage follows the source: the own energy counters count the whole quarter, also
        # when the power readings of the set had a gap (0.8.79; before, such a quarter counted
        # as incomplete although its energy was right).
        battery_share = 1.0 if own is not None or not self.runtime.coordinators else measured.battery_seconds / QUARTER_SECONDS
        if own is not None:
            # SPEC-tellers T3: the own energy counters, without what they filled for earlier quarters.
            charge = max(own["charged"] - filled["charged"], 0.0)
            discharge = max(own["discharged"] - filled["discharged"], 0.0)
            set_solar = max(own["solar"] - filled["solar"], 0.0)
        ext: float | None = None
        if self.solar_entities:
            ext = self._counter_sum(self.solar_entities, boundary, start)
        totals = self.runtime.totals()
        local_start = dt_util.as_local(start)
        daylight = is_up(self.hass, start + timedelta(seconds=QUARTER_SECONDS / 2))
        fill = QuarterFill()
        if missed:
            # HA was off: make the missed quarters and fill them (step 2); a counter total over
            # the gap also sets this quarter's part of it.
            rates = {
                "import_kwh": imp / grid_share if grid_share > 0.05 else None,
                "export_kwh": exp / grid_share if grid_share > 0.05 else None,
                "solar_ext_kwh": None if ext is None else ext,
            }
            if self.runtime.energy is None:
                rates["charge_kwh"] = charge / battery_share if battery_share > 0.05 else None
                rates["discharge_kwh"] = discharge / battery_share if battery_share > 0.05 else None
            here = await self._fill_missed(missed, rates, gap_totals)
            for name, kwh in here.items():
                if name == "import_kwh":
                    imp, grid_share = kwh, 1.0
                elif name == "export_kwh":
                    exp = kwh
                elif name == "solar_ext_kwh":
                    ext = kwh
                fill.methods[name] = "scaled"
                fill.added[name] = kwh
            if here:
                fill.causes.append("ha_off")
        if market is None and self.price_entity:
            # No price yet (step 3): between the last and the next known price; replaced by a real
            # one as soon as Nord Pool or EnergyZero has it (``_retry_prices``).
            market, price_source = self._price_for(start)
        # Fill what was not measured (OPDRACHT-onvolledige-kwartieren): neighbours, own rate, history.
        prev = self._record_at(start - timedelta(seconds=QUARTER_SECONDS))
        parts = {
            "import_kwh": (Part(imp, grid_share), "p1", True),
            "export_kwh": (Part(exp, grid_share), "p1", True),
            "charge_kwh": (Part(charge, battery_share), "set", True),
            "discharge_kwh": (Part(discharge, battery_share), "set", True),
        }
        if self.solar_entities:
            parts["solar_ext_kwh"] = (Part(ext or 0.0, 0.0 if ext is None else 1.0), "solar_counter", daylight)
        for name in list(fill.methods):
            parts.pop(name, None)  # set from a counter total over the interruption
        values: dict[str, float] = {"import_kwh": imp, "export_kwh": exp, "charge_kwh": charge, "discharge_kwh": discharge}
        if self.solar_entities and ext is not None:
            values["solar_ext_kwh"] = ext
        basis: dict[str, list[float]] = {}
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
            basis[name] = [round(part.kwh, 5), round(part.share, 4)]
        if own is not None and self._gap_here:
            # The set was unreadable for a while: the own counters filled that part (SPEC-tellers T2).
            for name in ("charge_kwh", "discharge_kwh"):
                fill.methods.setdefault(name, "counter" if self._gap_here_long else SHORT_GAP)
            if self._gap_here_long:
                fill.causes.append("set")
        imp, exp = values["import_kwh"], values["export_kwh"]
        charge, discharge = values["charge_kwh"], values["discharge_kwh"]
        solar: float | None = None
        if self.solar_entities:
            ext = values["solar_ext_kwh"]
            solar = ext + set_solar
        measured_share = min(grid_share, battery_share, 1.0 if ext is not None or not self.solar_entities else 0.0)
        coverage = measured_share if fill.status == "missing" else 1.0
        pools_before = self.pools.as_dict()
        record = evaluate(
            QuarterInput(
                start=start,
                minutes=QUARTER_SECONDS / 60,
                import_kwh=imp,
                export_kwh=exp,
                charge_kwh=charge,
                discharge_kwh=discharge,
                solar_kwh=solar,
                market=market,
                coverage=coverage,
                stored_kwh=totals.energy_kwh,
                daylight=daylight,
                billed_market=self._billed(start, market, local_start.date()),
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
                "daylight": daylight,
                "coverage": round(coverage, 3),
                "measured_share": round(measured_share, 3),
                "battery_source": "counters" if own is not None else "meter",
                **fill.as_record(),
            }
        )
        if self.solar_entities:
            record["solar_ext_kwh"] = None if ext is None else round(ext, 4)
        if market is None and self.price_entity:
            # No price at all yet (start of a new log): mark it; ``_retry_prices`` fills it later.
            record["fill_causes"] = sorted({*(record.get("fill_causes") or []), "price"})
        if price_source is not None:
            record["price_source"] = price_source
            if price_source == "interpolated":
                record.setdefault("fill_causes", [])
                record["fill_causes"] = sorted({*record["fill_causes"], "price"})
        if basis:
            record["fill_basis"] = basis  # to refine the fill once the next quarter is known
        record["soc"] = None if totals.soc is None else round(totals.soc, 1)
        if measured.grid_seconds > 0 and measured.battery_seconds > 0:
            # OPDRACHT-accu-naar-net §3.1: from the P1 power, also when the totals come from counters.
            record["export_while_discharging_kwh"] = round(measured.export_while_discharging_kwh, 4)
            record["import_while_charging_kwh"] = round(measured.import_while_charging_kwh, 4)
        self._add_twin(record)
        if self.runtime.vacation is not None and self.runtime.vacation.was(start):
            record["vacation"] = True  # B42: filter vacations out of overviews; the planner learns apart
        excluded = self.runtime.control.excluded if self.runtime.control is not None else None
        if excluded is not None:
            # B41: use of the load the battery may not feed (the air conditioner), from its counter.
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
        if self.runtime.planner is not None:
            record.update(self.runtime.planner.quarter_closed(start, record, bool(self.solar_entities)))
        if self.runtime.control is not None:
            record.update(self.runtime.control.plan_execution.take(start))
        self._open(boundary)
        await self._load_month(_month_key(start))
        self.current.append(record)
        self.last_closed = start
        add_to_day(self.days.setdefault(local_start.date().isoformat(), {}), record)
        refine, updates = self._refine_previous(record)
        for quarter, extra in refine.items():
            target = corrections.setdefault(quarter, {})
            for key, kwh in extra.items():
                target[key] = target.get(key, 0.0) + kwh
        if corrections:
            self._correct(corrections, updates)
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
        return record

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
