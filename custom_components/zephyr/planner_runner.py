"""The planner in Home Assistant (SPEC-planner §2, §4, §5), shadow first.

Collects the inputs (Nord Pool prices with the tariffs, Solcast, the learned
consumption, the battery), runs the planner and keeps the outcome for the
entities and the diagnostics. In this version the plan is only calculated and
shown; the mode *Dynamic Forecasting* that carries it out follows.

* Recalculated every quarter at :10 s, when the prices change (tomorrow known),
  after a restart and, while there is no price for now, every minute (§5).
* Consumption is learned per hour from the cost log (house = import − export +
  solar − charged + delivered), in ZEPHYR's own storage (§2.3).
* The cost log gets the plan's action and expected cost per quarter (B38).
"""

from __future__ import annotations

import asyncio
import dataclasses
import functools
import time
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING, Any, Final

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later, async_track_state_change_event, async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_CALIBRATION_DAYS,
    CONF_CURTAIL_MODE,
    CONF_EXCLUDED_AIRCOS,
    CONF_EXCLUDED_CLIMATE,
    CONF_EXCLUDED_ENERGY,
    CONF_PLAN_ALLOW_EXPORT,
    CONF_PLAN_BUFFER,
    CONF_PLAN_BUFFER_RELEASE,
    CONF_PLAN_CHARGE_START_COST,
    CONF_PLAN_GRID_CHARGE_COST,
    CONF_PLAN_LOAD_MARGIN,
    CONF_PLAN_WEAR_COST,
    CONF_PRICE_ENTITY,
    CONF_WORKDAY_ENTITY,
    CURTAIL_OFF,
    DEFAULT_PLAN_BUFFER_RELEASE,
    DEFAULT_PLAN_CHARGE_START_COST,
    DEFAULT_PLAN_GRID_CHARGE_COST,
    DEFAULT_PLAN_WEAR_COST,
    DOMAIN,
    LOGGER,
)
from .core import plan_change
from .core.aircos import aircos_from_options, not_from_battery
from .core.calibration import DEFAULT_INTERVAL_DAYS, REST_MAX, Calibration
from .core.engine import Mode, RechargeHint
from .core.forecast_plan import (
    QUARTER,
    ApplianceCache,
    AvoidCache,
    BatteryInput,
    HorizonSlot,
    PlanOutcome,
    PlanState,
    build_horizon,
    horizon_markets,
    make_plan,
    market_slots,
    merge_reserve,
    no_prices,
    plan_appliances,
    price_at,
    quarter_floor,
    reason,
    remember,
    slot_cost,
    with_appliances,
)
from .core.load_profile import WEEKEND, WORKDAY, LoadProfile
from .core.plan_check import expectations
from .core.plan_execution import IDLE_KWH, stronger
from .core.plan_view import local_midnight, plan_view
from .core.plan_why import explain
from .core.planner import Action, PlannerSettings
from .core.price_forecast import DEFAULT_MARGIN, MODE_USE
from .core.price_window import PriceSlot
from .core.recharge_plan import recharge_hint
from .curtail import curtail_below, planner_curtails
from .planner_const import HOUSE_NOTE_KWH, MIN_FILL_HOURS
from .planner_diag import DiagnosticsMixin
from .planner_inputs import InputsMixin
from .planner_learning import LearningMixin
from .planner_runner_base import PlanRunnerBase
from .prices import price_state
from .solar_recorder import solar_entities

if TYPE_CHECKING:
    from . import ZephyrRuntime

STORAGE_VERSION = 1
SNAPSHOT_EVERY = timedelta(minutes=15)
SNAPSHOTS = 120
"""≥ 24 hours of snapshots every 15 minutes (§4)."""
FIRST_RUN_DELAY = 5.0
"""s after startup, so the sets have reported."""
FILL_BELOW_HOURS = 48
"""Fill from the recorder while fewer hours than this have been learned."""
FILL_RETRY = timedelta(hours=24)
"""OPDRACHT-snelle-opstart §2: with the same inputs a fill is tried again only after this long."""
PLUG_HISTORY_WAIT = 900.0
"""s the background fill waits for the plugs' recorder history before it fills once more (§4)."""
ISSUE_PRICE_FORMAT = "price_format"
# HA's own Nord Pool answers its action only once it has loaded: at a restart the sensor has a
# value before ZEPHYR can read its prices. The repair waits until they stay unreadable this long.
PRICE_FORMAT_GRACE = timedelta(minutes=10)
ISSUE_BUFFER = "buffer_not_refilled"
ISSUE_PROFILE_LOW = "profile_too_low"
BUFFER_ALERT_AFTER = timedelta(minutes=30)
"""B37: the buffer stays short with no refill in the plan this long before the melding."""


def planner_settings(options: Mapping[str, Any]) -> PlannerSettings:
    return PlannerSettings(
        wear_cost=float(options.get(CONF_PLAN_WEAR_COST, DEFAULT_PLAN_WEAR_COST)),
        grid_charge_cost=float(options.get(CONF_PLAN_GRID_CHARGE_COST, DEFAULT_PLAN_GRID_CHARGE_COST)),
        charge_start_cost=float(options.get(CONF_PLAN_CHARGE_START_COST, DEFAULT_PLAN_CHARGE_START_COST)),
        allow_export=bool(options.get(CONF_PLAN_ALLOW_EXPORT, False)),
        load_margin=float(options.get(CONF_PLAN_LOAD_MARGIN, 0.0)) / 100,
        curtail=planner_curtails(options),
        curtail_below=curtail_below(options),
        buffer_release_hours=float(options.get(CONF_PLAN_BUFFER_RELEASE, DEFAULT_PLAN_BUFFER_RELEASE)),
    )


FORCE_CHARGE_PENALTY: Final = 50.0
"""€ when the horizon never reaches a full battery while *Force charging* is on: more than any gain."""
FORCE_CHARGE_FULL: Final = 99.5
"""% of each set at which *Force charging* is done (``totals.every_set_full``): all sets full,
not the sets together (27-12: a slower set was still at 99 %)."""
FORCE_CHARGE_FOR: Final = timedelta(hours=48)
"""Off after this at the latest (a set that never reports 100 %)."""
PREVIEW_KEEP_S: Final = 60.0
"""A preview of the same runs on the same plan gives the same answer for this long (seconds)."""


def _forecast_compare(without: PlanOutcome, with_forecast: PlanOutcome) -> dict[str, Any]:
    """§3.4: what the plan would do with the indicative price forecast (diagnostics only)."""
    return {
        "action_without": without.action.value,
        "action_with": with_forecast.action.value,
        "first_action_differs": with_forecast.action is not without.action,
        "expected_cost_without": round(without.expected_cost, 3),
        "expected_cost_with": round(with_forecast.expected_cost, 3),
        "grid_charge_kwh_without": round(without.planned_grid_charge_kwh, 3),
        "grid_charge_kwh_with": round(with_forecast.planned_grid_charge_kwh, 3),
    }


class PlanRunner(InputsMixin, LearningMixin, DiagnosticsMixin, PlanRunnerBase):
    def __init__(self, hass: HomeAssistant, entry_id: str, options: Mapping[str, Any], runtime: ZephyrRuntime) -> None:
        self._markets_by_start: dict[datetime, float] = {}
        self.hass = hass
        self.entry_id = entry_id
        self.runtime = runtime
        self.profile_source = "none"
        self.price_entity: str | None = options.get(CONF_PRICE_ENTITY)
        self.settings = planner_settings(options)
        self.curtail_mode: str = options.get(CONF_CURTAIL_MODE, CURTAIL_OFF)
        self.buffer = float(options.get(CONF_PLAN_BUFFER, 0.0))
        self.buffer_alert: dict[str, Any] | None = None
        self.profile_low = False
        """§2.3.4: the warning *verbruiksprofiel lijkt te laag* is up."""
        """B37: the melding *buffer niet aangevuld* while it stands (diagnostics, panel)."""
        self._buffer_short_since: datetime | None = None
        self.calibration_days = float(options.get(CONF_CALIBRATION_DAYS, DEFAULT_INTERVAL_DAYS))
        self.calibration = Calibration(interval_days=self.calibration_days)
        self.force_charge_since: datetime | None = None
        self.force_charge_at: datetime | None = None
        """The first planned charging quarter while forced (OPDRACHT-laden-forceren-alleen-bekende-prijzen)."""
        self.used_settings: PlannerSettings | None = None
        self._appliance_cache = ApplianceCache()
        self._appliance_lock = asyncio.Lock()
        """One placement of appliance runs at a time: each is many full plans (OPDRACHT-zephyr-api-plan-snelheid §4)."""
        self._previews: dict[Any, tuple[float, list[tuple[Any, dict[str, Any]]]]] = {}
        """The same preview within ``PREVIEW_KEEP_S`` on the same plan: the same answer (§2)."""
        self._avoid_cache = AvoidCache()
        """The last best starts of the planned appliances, reused within a quarter."""
        self.forecast_margins: dict[str, float] = {}
        """OPDRACHT-plan-wacht-op-verwachte-prijs: per day the margin (all-in) on forecast prices."""
        self.estimate_source = "pattern"
        """OPDRACHT-horizon-overmorgen: what the indicative quarters of the last plan came from."""
        self.spread: dict[str, Any] | None = None
        """The settings of the last plan run, with the calibration it used (diagnostics)."""
        """*Force charging* on since (OPDRACHT-laden-forceren): the plan fills the battery to 100 % on
        the cheapest quarters of the horizon, then this goes off by itself."""
        from .price_forecast_source import PriceForecastSource

        self.price_forecast = PriceForecastSource(hass, entry_id, options)
        """Optional jeroen.nl forecast after the known prices (OPDRACHT-prijsvoorspelling-jeroen)."""
        # OPDRACHT-prijsverwachting: the real market prices and today's tax parts for its checks.
        self.price_forecast.actual = self._actual_market
        self.price_forecast.tax_parts = self._tax_parts
        self.profile = LoadProfile()
        self.aircos = not_from_battery(
            aircos_from_options(options, energy_key=CONF_EXCLUDED_ENERGY, climate_key=CONF_EXCLUDED_CLIMATE, list_key=CONF_EXCLUDED_AIRCOS)
        )
        """B41: the air conditioners the battery may not feed (OPDRACHT-meerdere-aircos)."""
        # Each counter once (a multi-split shares one, OPDRACHT-airco-gedeelde-meter §4). Order kept,
        # so only a list with a doubled counter changes (and the doubled profile is filled again).
        self.excluded_entity: str | None = ",".join(dict.fromkeys(a.energy_entity for a in self.aircos)) or None
        """Their energy counters (one: the counter itself, as before); a change fills the profile again."""
        self.excluded_climate: str | None = self.aircos[0].climate_entity if self.aircos else None
        self.excluded_profile = LoadProfile()
        """The air conditioners' and heat pumps' use per hour while excluded; the house profile is without it."""
        self.rare_profile = LoadProfile(sparse=True)
        """OPDRACHT-onregelmatige-verbruiker-niet-voorspellen §2: the other excluded consumers (not
        irregular), sparse: an hour only when they ran on most days."""
        self.workday_entity: str | None = options.get(CONF_WORKDAY_ENTITY)
        self.workdays: dict[date, bool] = {}
        """Day → workday (True) or not, from the Workday integration (holidays count as weekend)."""
        self.vacation_profile = LoadProfile()
        self.house_hours: dict[str, float] = {}
        """IDEE-huis-op-buitentemperatuur-zonder-meter: the house use per complete hour (UTC start →
        kWh, as learned in the profile), for the line against the outdoor temperature."""
        """B42: use per hour while on vacation (kept apart from the normal profile)."""
        self.hour: dict[str, Any] = {}
        """The hour being collected for the profile: ``start`` (ISO local), ``kwh``, ``quarters``."""
        self.reserve: list[PriceSlot] = []
        """Saved prices (§2.1): used after midnight when the source has none for now yet."""
        self._format_bad_since: datetime | None = None  # prices unreadable since (PRICE_FORMAT_GRACE)
        self.outcome: PlanOutcome | None = None
        """Round-trip efficiency of the last plan (η_in × η_out), for the solar value check."""
        self.inputs: dict[str, Any] = {}
        self.snapshots: deque[dict[str, Any]] = deque(maxlen=SNAPSHOTS)
        self.known_at: dict[date, datetime] = {}
        """Day → when its prices were first seen (the panel shows "known since hh:mm")."""
        self.by_quarter: dict[str, tuple[str, float, float | None]] = {}
        """Per quarter the plan at its start: action, cost and expected SOC at its end (%)."""
        self.ahead: dict[str, dict[str, dict[str, float]]] = {}
        """Plan against reality: per local day (ISO date) the day-ahead plan's expectations per quarter (UTC ISO)."""
        """Quarter start (ISO UTC) → (action, expected cost) of the first plan in that quarter."""
        self._listeners: list[Callable[[], None]] = []
        self._task: asyncio.Task[None] | None = None
        self._appliance_inputs: tuple[Any, Any, Any, Any] | None = None
        self._again = False
        self._reason: str | None = None  # why the next run happens (plan_execution.CHANGE_REASONS)
        self.run_reason = "start"  # why the plan being calculated runs
        self.plan_summaries: list[dict[str, Any]] = []
        """The last two plans in a few numbers (``core/plan_change``)."""
        self.plan_change: dict[str, Any] | None = None
        """The last clear change of the plan and its largest cause (§3.5 of
        OPDRACHT-temperatuurcorrectie-wh-als-kwh)."""
        self._last_actions: dict[str, str] = {}  # quarter (UTC ISO) -> action of the last plan
        self.changed_by: dict[str, str] = {}  # quarter -> reason of the last run that changed its action
        self._last_snapshot: datetime | None = None
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.planner")
        self._loaded = False
        self._save_after_load = False
        self._fill_task: asyncio.Task[None] | None = None
        self._fill_reason: str | None = None
        self._gap_hours_skipped = 0
        self.profile_repaired: list[dict[str, Any]] = []
        """OPDRACHT-profiel-uitschieter §2.3: the hours of a stored profile set back to the median at load."""
        self._fill_waits_for_plugs = False
        self.profile_fill: dict[str, Any] = {}
        """The last fill attempt (OPDRACHT-snelle-opstart §2, §5): when, hours, why none, inputs."""

    @property
    def enabled(self) -> bool:
        return bool(self.price_entity)

    # --- lifecycle --------------------------------------------------------------

    def apply_options(self, options: Mapping[str, Any]) -> None:
        """Planner settings changed without a reload (UI-7): plan again with them."""
        self.settings = planner_settings(options)
        self.curtail_mode = options.get(CONF_CURTAIL_MODE, CURTAIL_OFF)
        self.buffer = float(options.get(CONF_PLAN_BUFFER, 0.0))
        self.calibration_days = float(options.get(CONF_CALIBRATION_DAYS, DEFAULT_INTERVAL_DAYS))
        self.calibration.interval_days = self.calibration_days
        self.price_forecast.apply_options(options)
        self.async_request("settings")

    async def async_start(self) -> Callable[[], None]:
        stored = await self._store.async_load() or {}
        self._loaded = True
        await self.price_forecast.async_load()
        self.profile = LoadProfile.from_dict(stored.get("profile"))
        self.profile_repaired = self.profile.repair_outliers()
        if self.profile_repaired:
            LOGGER.info("Consumption profile: %s hour(s) far above the rest set to the median", len(self.profile_repaired))
            self._save_after_load = True
        self.hour = dict(stored.get("hour") or {})
        self.reserve = _slots_from_store(stored.get("reserve"))
        self.profile_source = str(stored.get("profile_source") or ("stored" if self.profile.mean_count else "none"))
        self.excluded_profile = LoadProfile.from_dict(stored.get("excluded_profile"))
        self.excluded_profile.sparse = False  # the air conditioners: a plain mean (0.8.493 had it sparse)
        self.rare_profile = LoadProfile.from_dict(stored.get("rare_profile"))
        self.rare_profile.sparse = True
        self.vacation_profile = LoadProfile.from_dict(stored.get("vacation_profile"))
        self.house_hours = {str(k): float(v) for k, v in (stored.get("house_hours") or {}).items() if isinstance(v, (int, float))}
        self.calibration = Calibration.from_dict(stored.get("calibration"), self.calibration_days)
        forced = stored.get("force_charge_since")
        self.force_charge_since = dt_util.parse_datetime(forced) if isinstance(forced, str) else None
        new_count = self.calibration.last_full is None
        self._calibration_tick(dt_util.utcnow())
        if new_count or self._save_after_load:
            self._save(1)  # also the start of a new calibration count, not only with the next save
        self.ahead = {str(k): v for k, v in (stored.get("ahead") or {}).items() if isinstance(v, dict)}
        # B41: a profile learned with another (or no) excluded load mixes it in: fill again.
        changed = stored.get("profile", None) is not None and stored.get("excluded_entity") != self.excluded_entity
        plugs_changed = stored.get("profile", None) is not None and stored.get("appliance_plugs", []) != self._plugs()
        # OPDRACHT-onregelmatige-verbruiker-niet-voorspellen: a consumer set to irregular (or back):
        # the excluded profile is built again from the history without (or with) it.
        irregular_changed = stored.get("profile", None) is not None and sorted(stored.get("irregular") or []) != sorted(
            self.irregular_ids()
        )
        # The other consumers moved to their own sparse profile: fill once to split them out.
        split_missing = stored.get("profile", None) is not None and bool(self.aircos) and "rare_profile" not in stored
        plugs_changed = plugs_changed or irregular_changed or split_missing
        if plugs_changed:
            LOGGER.debug("Appliance plugs changed: consumption profile filled again without them")
        if changed:
            LOGGER.debug(
                "Excluded load changed (%s → %s): consumption profile filled again", stored.get("excluded_entity"), self.excluded_entity
            )
            self.excluded_profile, self.rare_profile = LoadProfile(), LoadProfile(sparse=True)
        self.profile_fill = dict(stored.get("profile_fill") or {})
        if (self.profile.mean_count < FILL_BELOW_HOURS or changed or plugs_changed) and not self._fill_tried_lately():
            # OPDRACHT-snelle-opstart §1: in the background; the planner runs on the stored (or
            # standard) profile until the fill is in, then plans again.
            self._fill_task = self.hass.async_create_background_task(self._fill_in_background(), "zephyr: consumption profile")
        assert self.price_entity is not None
        unsubs: list[Callable[[], None]] = [
            async_track_time_change(self.hass, self._on_minute, second=10),
            async_track_state_change_event(self.hass, [self.price_entity], self._on_price_change),
            *(
                [async_track_state_change_event(self.hass, [self.price_forecast.entity], self._on_forecast_change)]
                if self.price_forecast.entity
                else []
            ),
            async_call_later(self.hass, FIRST_RUN_DELAY, self._on_first),
            self.price_forecast.async_start(),  # DynTarNL: asked every hour when installed
        ]

        def stop() -> None:
            for unsub in unsubs:
                unsub()
            if self._task is not None and not self._task.done():
                self._task.cancel()
            if self._fill_task is not None and not self._fill_task.done():
                self._fill_task.cancel()
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_PRICE_FORMAT)

        return stop

    def _fill_inputs(self) -> dict[str, Any]:
        """What a fill from the recorder depends on: with the same inputs a failed fill fails again."""
        costs = self.runtime.costs
        return {
            "import": sorted(costs.import_counters) if costs is not None else [],
            "export": sorted(costs.export_counters) if costs is not None else [],
            "solar": sorted(costs.solar_entities) if costs is not None else [],
            "battery": self._battery_entity(),
            "aircos": sorted({a.energy_entity for a in self.aircos if a.energy_entity}),
            "plugs": self._plugs(),
            "excluded": self.excluded_entity,
            "irregular": sorted(self.irregular_ids()),
        }

    def _fill_tried_lately(self) -> bool:
        """OPDRACHT-snelle-opstart §2: the same inputs were tried less than ``FILL_RETRY`` ago."""
        last = dt_util.parse_datetime(str(self.profile_fill.get("last") or ""))
        if last is None or self.profile_fill.get("inputs") != self._fill_inputs():
            return False
        if dt_util.utcnow() - last >= FILL_RETRY:
            return False
        LOGGER.debug("Consumption profile: tried at %s with the same inputs, next try after %s", last, last + FILL_RETRY)
        return True

    async def _fill_in_background(self) -> None:
        """The fill at startup, without holding up the setup (OPDRACHT-snelle-opstart §1, §4)."""
        try:
            await self._fill_profile()
            self.async_request()
            appliances = self.runtime.appliances
            if self._fill_waits_for_plugs and appliances is not None:
                # The runs of a new plug came in later: once more, so they leave the house profile.
                await appliances.async_history_ready(timeout=PLUG_HISTORY_WAIT)
                if not appliances.history_pending:
                    await self._fill_profile()
                    self.async_request()
        except asyncio.CancelledError:
            raise
        except Exception:
            LOGGER.exception("Consumption profile fill failed")

    async def _fill_profile(self) -> None:
        """First fill (§2.3): the recorder, else the cost log if the profile is still empty."""
        self._fill_reason = None
        self._gap_hours_skipped = 0
        try:
            filled = await self._learn_from_recorder()
        except Exception:  # the recorder is a nice-to-have: never block the planner
            LOGGER.exception("Consumption profile from the recorder failed")
            filled, self._fill_reason = 0, "error"
        # The cost log before B41 has no use of the excluded load: with a changed load the
        # old profile stays until the recorder (or the live hours) give a better one.
        if filled < MIN_FILL_HOURS and self.profile.mean_count == 0:
            await self._learn_from_history()
        self.profile_fill = {
            "last": dt_util.utcnow().isoformat(),
            "hours": filled,
            "reason": self._fill_reason,
            "gap_hours_skipped": self._gap_hours_skipped,
            "outliers": list(self.profile.outliers),
            "repaired": self.profile_repaired,
            "inputs": self._fill_inputs(),
        }
        self._save(10)

    async def async_reset_profile(self, refill: bool = True) -> dict[str, Any]:
        """Action ``zephyr.reset_profile`` (PT9): forget the learned consumption, optionally fill it again."""
        self.profile, self.excluded_profile, self.hour = LoadProfile(), LoadProfile(), {}
        self.rare_profile = LoadProfile(sparse=True)
        self.profile_source = "none"
        if refill:
            await self._fill_profile()
        else:
            self._save(1)
        LOGGER.info("Consumption profile reset (%s, %s hours)", self.profile_source, self.profile.mean_count)
        self.async_request("settings")
        return {"profile_source": self.profile_source, "hours": self.profile.mean_count}

    def plan_response(self) -> dict[str, Any]:
        """Action ``zephyr.get_plan``: the current plan for automations (blocks, quarters, figures)."""
        outcome = self.outcome
        if outcome is None:
            return {"state": None, "calculated_at": None, "blocks": [], "timeline": []}
        return {
            "state": str(outcome.state),
            "calculated_at": outcome.calculated_at.isoformat(),
            "summary": outcome.summary(),
            "blocks": [b.as_dict() for b in outcome.blocks],
            "why_notes": outcome.why_notes,
            "timeline": outcome.timeline(),
            # SPEC-zephyr-control Z2: where the flexible loads run (docs/API.md).
            "flexible": self.runtime.flexible.response() if self.runtime.flexible is not None else None,
            # OPDRACHT-zephyr-api-appliance-plan §1b: chosen start and costs of the planned runs.
            "appliances": self.runtime.appliances.plan_response() if self.runtime.appliances is not None else {"planned": []},
            # SPEC-zephyr-control Z5: what the loads of ZEPHYR Control reported last.
            "control": self.runtime.control_states.view() if getattr(self.runtime, "control_states", None) is not None else {},
        }

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def _current(self) -> PlanOutcome | None:
        """The own plan; right after a reload the plan of the setup before, until the first own
        plan is there (at most 15 min). Otherwise L stopped after 10 s and paused 2 min (scan #11)."""
        if self.outcome is not None:
            return self.outcome
        control = self.runtime.control
        if control is None or control.inherited_plan is None or control.inherited_until is None:
            return None
        if dt_util.utcnow() >= control.inherited_until:
            return None
        inherited: PlanOutcome = control.inherited_plan
        return inherited

    def idle_at(self, moment: datetime) -> bool:
        """The plan's step for ``moment`` expects no energy from its action: N or X with an empty
        battery, L with a full one (the planner may pick them when they cost the same as H)."""
        outcome = self._current()
        if outcome is None or outcome.state == PlanState.NO_PRICES:
            return False
        for slot, action, step in zip(outcome.slots, outcome.plan.actions, outcome.plan.steps, strict=False):
            if slot.start <= moment < slot.start + QUARTER:
                if action in (Action.DELIVER, Action.EXPORT):
                    return step.delivered < IDLE_KWH
                if action is Action.CHARGE:
                    return step.grid_charged < IDLE_KWH
                return False
        return False

    def hold_buffer_at(self, moment: datetime) -> float:
        """%-points above the minimum the engine keeps for ``moment`` (OPDRACHT-buffer-motor-levert-uit-
        buffer): the buffer, unless the plan uses it in this quarter (``buffer_used``) or has no prices."""
        outcome = self._current()
        if outcome is None or outcome.state == PlanState.NO_PRICES or outcome.battery is None:
            return 0.0
        buffer = max(outcome.battery.buffer, 0.0)
        if buffer <= 0:
            return 0.0
        for slot, action, step in zip(outcome.slots, outcome.plan.actions, outcome.plan.steps, strict=False):
            if slot.start <= moment < slot.start + QUARTER:
                if action not in (Action.DELIVER, Action.EXPORT) or step.buffer_used > 1e-6:
                    return 0.0
                return buffer
        return 0.0

    def recharge_hint_at(self, moment: datetime) -> RechargeHint | None:
        """How far to recharge below the minimum at ``moment`` (OPDRACHT-bijladen-tot-minimum-pendelt
        §5.2): what the sets use in standby until the plan next gains energy; None without a plan."""
        outcome = self._current()
        if outcome is None or outcome.state == PlanState.NO_PRICES or outcome.battery is None:
            return None
        bat = outcome.battery
        after = [st.energy_after for st in outcome.plan.steps]
        return recharge_hint(
            moment, [s.start for s in outcome.slots], outcome.energy, after, bat.drain_kw, bat.capacity_kwh, [s.buy for s in outcome.slots]
        )

    def action_at(self, moment: datetime) -> Action | None:
        """The plan's action for ``moment``: N without prices, None without a plan for that quarter."""
        outcome = self._current()
        if outcome is None:
            return None
        if outcome.state == PlanState.NO_PRICES:
            return Action.DELIVER
        for slot, action in zip(outcome.slots, outcome.plan.actions, strict=False):
            if slot.start <= moment < slot.start + QUARTER:
                return action
        return None

    # --- triggers (§5) -------------------------------------------------------------

    @callback
    def _on_forecast_change(self, _event: Any) -> None:
        self.async_request("forecast")

    @callback
    def _on_first(self, _now: datetime) -> None:
        self.async_request()

    @callback
    def _on_minute(self, now: datetime) -> None:
        self._calibration_tick(dt_util.as_utc(now))
        waiting = self.outcome is None or self.outcome.state in (PlanState.NO_PRICES, PlanState.PRICE_RESERVE)
        if waiting or dt_util.as_utc(now).minute % 15 == 0:
            self.async_request()

    @callback
    def _on_price_change(self, event: Event[EventStateChangedData]) -> None:
        old, new = event.data["old_state"], event.data["new_state"]
        if _price_key(old) != _price_key(new):
            self.async_request("prices")

    @callback
    def async_request(self, reason: str = "replan") -> None:
        """Recalculate now (once more after the running calculation if one is busy).

        ``reason`` says why (``plan_execution.CHANGE_REASONS``); kept for the quarters it changes."""
        self._reason = stronger(self._reason, reason)
        if self._task is not None and not self._task.done():
            self._again = True
            return
        self._task = self.hass.async_create_task(self._run(), "zephyr: plan")

    async def async_preview_appliance(self, runs: list[Any], replacing: str | None = None) -> bool:
        """Place ``runs`` (not stored) on the last plan, with the planned runs as they are; the
        planned runs themselves are not touched. ``replacing``: an appliance whose runs ``runs``
        would replace (``plan_appliance`` with ``replace``), left out. False: no plan yet."""
        appliances = self.runtime.appliances
        inputs = self._appliance_inputs
        if appliances is None or inputs is None:
            return False
        slots, battery, settings, prev_action = inputs
        now = dt_util.utcnow()
        key = (
            id(inputs),
            replacing,
            tuple((r.appliance, r.window_start, r.window_end, r.fixed_start, r.after, r.parts) for r in runs),
            tuple((r.appliance, r.start) for r in appliances.planned),
        )
        cached = self._previews.get(key)
        if cached is not None and time.monotonic() - cached[0] < PREVIEW_KEEP_S:
            for run, (start, details) in zip(runs, cached[1], strict=True):
                run.best_start, run.details = start, dict(details)
        else:
            kept = [r for r in appliances.planned if replacing is None or not appliances.replaceable(r, replacing, now)]
            # The planned runs stay where they were placed: only the new runs search (§2).
            existing = [dataclasses.replace(r, details=dict(r.details), fixed_start=r.fixed_start or r.best_start) for r in kept]
            async with self._appliance_lock:
                await self.hass.async_add_executor_job(
                    plan_appliances, slots, battery, now, settings, [*existing, *runs], appliances.planning_profiles(), prev_action
                )
            self._previews = {k: v for k, v in self._previews.items() if time.monotonic() - v[0] < PREVIEW_KEEP_S}
            self._previews[key] = (time.monotonic(), [(r.best_start, dict(r.details)) for r in runs])
        appliances.full_use(runs)
        return True

    async def async_wait(self) -> None:
        """Until the running (or just requested) calculation is done."""
        while self._task is not None and not self._task.done():
            await asyncio.shield(self._task)

    async def _run(self) -> None:
        while True:
            self._again = False
            self.run_reason, self._reason = self._reason or "replan", None
            try:
                await self.async_calculate()
            except Exception:
                LOGGER.exception("Planner failed")
            if not self._again:
                return

    # --- calculating ---------------------------------------------------------------

    def view(self) -> dict[str, Any]:
        """Prices and plan of today and tomorrow for the panel (SPEC-ui §3.2)."""
        assert self.price_entity is not None
        now = dt_util.utcnow()
        tz = dt_util.get_default_time_zone()
        state = price_state(self.hass, self.price_entity)
        source = market_slots(state.attributes) if state is not None else []
        prices = merge_reserve(source, self.reserve)
        self._remember_markets((p.start, p.price) for p in prices)
        outcome = self.outcome
        tomorrow = dt_util.as_local(now).date() + timedelta(days=1)
        why = None
        if outcome is not None:
            why = {"nl": reason(outcome, "nl", tz), "en": reason(outcome, "en", tz)}
        costs = self.runtime.costs
        history = costs.records_since(local_midnight(now, tz)) if costs is not None else None
        view = plan_view(
            outcome,
            prices,
            now,
            tz,
            buy=self._buy,
            sell=self._sell,
            daylight=self._daylight,
            tomorrow_known_at=self.known_at.get(tomorrow),
            reason=why,
            history=history,
            curtail_mode=self.curtail_mode,
            curtail=self.settings.curtail,
            curtail_below=self.settings.curtail_below,
        )
        chart = self.price_forecast.chart()
        if chart is not None:
            # §3.5: the forecast quarters with their band (bare market and all-in), for a dashed line.
            for slot in [*chart["slots"], *chart.get("tail", [])]:
                start = datetime.fromisoformat(slot["start"])
                slot["buy"] = round(self._buy(start, slot["market"]), 5)
                slot["buy_low"] = round(self._buy(start, slot["low"]), 5)
                slot["buy_high"] = round(self._buy(start, slot["high"]), 5)
            chart["mode"] = self.price_forecast.mode
            chart["compare"] = self.price_forecast.compare
        view["price_forecast"] = chart
        view["estimate_day"] = self._estimate_day(tz)
        # OPDRACHT-laden-forceren: on since (None: off).
        view["force_charge"] = None if self.force_charge_since is None else self.force_charge_since.isoformat()
        view["force_charge_at"] = None if self.force_charge_at is None else self.force_charge_at.isoformat()
        use = self.runtime.temperature_use
        # OPDRACHT-verbruikers-temperatuur: a heat pump the battery may feed, as an ordinary consumer in Plan Nu.
        view["consumers"] = use.plan_consumers() if use is not None and use.enabled else []
        # OPDRACHT-ui-prijsverschil-maat: the day's price difference and from when grid charging pays.
        view["spread"] = self._spread(view["quarters"], tz)
        # §3.5 of OPDRACHT-temperatuurcorrectie-wh-als-kwh: the last clear change and its cause,
        # and the expected use per day (0 kWh stands out).
        view["plan_change"] = self.plan_change
        latest = self.plan_summaries[-1] if self.plan_summaries else {}
        view["load_by_day"] = latest.get("load", {})
        # OPDRACHT-externe-laadblokken-zichtbaar-in-plan §1: the fixed blocks of another planner, also
        # without a charger consumer, as a list and per quarter.
        flexible = self.runtime.flexible
        plans = flexible.plans if flexible is not None else {}
        from .core.flexible import fixed_per_quarter, fixed_view

        names = self._flex_names()
        view["flex"] = fixed_view(plans, names)
        # OPDRACHT-ui-eigen-geplande-verbruikers: what ZEPHYR placed itself (a water heater on kWh
        # per day), apart from the fixed blocks so the panel can show it in a colour of its own.
        view["planned_loads"] = fixed_view(plans, names, fixed=False)
        per_quarter = fixed_per_quarter(plans)
        own = fixed_per_quarter(plans, fixed=False)
        if per_quarter or own:
            for item in view["quarters"]:
                start = datetime.fromisoformat(item["start"])
                if loads := per_quarter.get(start):
                    item["flex"] = loads
                if loads := own.get(start):
                    item["planned_loads"] = loads
        return view

    def _flex_names(self) -> dict[str, str | None]:
        """A flexible load's key → the name of the consumer it belongs to (its ``consumer``, a
        reservation ``reservering_<consumer id>`` made in the panel, or the key itself when it is a
        consumer's id: ZEPHYR Control plans a registered load under that id, without ``consumer``)."""
        flexible, use = self.runtime.flexible, self.runtime.temperature_use
        if flexible is None:
            return {}
        # Every large consumer (a charge point is one, but not temperature-dependent), then the
        # temperature-dependent ones; before, a reservation on a charge point showed "manual".
        control = getattr(self.runtime, "control", None)
        names: dict[str, str | None] = {c.id: c.name or None for c in getattr(control, "consumers", None) or []}
        if use is not None:
            names.update({c.id: c.name or names.get(c.id) for c in use.consumers})
        out: dict[str, str | None] = {}
        for key, req in flexible.requests.items():
            # The key itself first: a plan under a consumer's own id is that consumer.
            consumer = key if names.get(key) else req.consumer or key.removeprefix("reservering_")
            if names.get(consumer):
                out[key] = names[consumer]
        return out

    def _with_pattern_margin(self, slots: list[Any]) -> list[Any]:
        """OPDRACHT-horizon-overmorgen §1: an indicative quarter from the pattern of the day before
        carries the forecast's margin without a measurement (``DEFAULT_MARGIN``, all-in), so the
        planner only waits for it when it beats a known price by more."""
        tariffs = self.runtime.tariffs
        out = []
        for slot in slots:
            if not slot.indicative or slot.uncertainty:
                out.append(slot)
                continue
            day = dt_util.as_local(slot.start).date()
            factor = tariffs.tariffs_for(day).vat_factor if tariffs is not None else 1.21
            out.append(dataclasses.replace(slot, uncertainty=DEFAULT_MARGIN * factor))
        return out

    def _estimate_day(self, tz: Any) -> dict[str, Any] | None:
        """OPDRACHT-horizon-overmorgen §3: the day the plan estimates (its quarters are indicative,
        not in the totals), and from what: the pattern of the day before or the price forecast."""
        outcome = self.outcome
        start = None if outcome is None else outcome.indicative_from
        if start is None:
            return None
        out: dict[str, Any] = {"date": start.astimezone(tz).date().isoformat(), "from": start.astimezone(tz).isoformat()}
        if self.estimate_source == "forecast":
            chart = self.price_forecast.chart()
            out["source"] = "forecast"
            out["forecast_source"] = None if chart is None else chart.get("source")
        else:
            out["source"] = "pattern"
        return out

    def _with_forecast_margins(self, slots: list[Any]) -> list[Any]:
        """OPDRACHT-plan-wacht-op-verwachte-prijs: a forecast quarter carries how much its price may be
        off (all-in, with VAT), so the planner only waits for it when it beats a known price by more."""
        bare = self.price_forecast.margins(self._actual_market)
        tariffs = self.runtime.tariffs
        out, used = [], {}
        for slot in slots:
            day = dt_util.as_local(slot.start).date()
            margin = bare.get(day.isoformat())
            if not slot.indicative or margin is None:
                out.append(slot)
                continue
            factor = tariffs.tariffs_for(day).vat_factor if tariffs is not None else 1.21
            used[day.isoformat()] = round(margin * factor, 4)
            out.append(dataclasses.replace(slot, uncertainty=margin * factor))
        self.forecast_margins = used
        return out

    def _spread(self, quarters: list[dict[str, Any]], tz: Any) -> dict[str, Any]:
        """Per local day (today, tomorrow): the ``n`` dearest minus the ``n`` cheapest quarters, on
        known prices only (a day with a quarter without one, or from the forecast: None)."""
        from .core.spread import day_spread

        outcome = self.outcome
        battery = None if outcome is None else outcome.battery
        days: dict[str, list[tuple[float, float | None]]] = {}
        missing: set[str] = set()
        for q in quarters:
            day = datetime.fromisoformat(q["start"]).astimezone(tz).date().isoformat()
            if q.get("buy") is None or q.get("indicative"):
                missing.add(day)
                continue
            days.setdefault(day, []).append((float(q["buy"]), None if q.get("market") is None else float(q["market"])))
        today = dt_util.now(tz).date()
        out: dict[str, Any] = {}
        for name, when in (("today", today), ("tomorrow", today + timedelta(days=1))):
            key = when.isoformat()
            if battery is None or key in missing or key not in days:
                out[name] = None
                continue
            out[name] = day_spread(
                days[key],
                battery.capacity_kwh,
                battery.charge_kw,
                battery.eta_in * battery.eta_out,
                self.settings.wear_cost,
                self.settings.grid_charge_cost,
            )
        self.spread = out
        return out

    async def async_calculate(self) -> PlanOutcome | None:
        """One plan (audit §4: in steps): prices, battery and horizon; planned and flexible loads;
        the plan; with an indicative forecast what it would change; publish."""
        assert self.price_entity is not None
        now = dt_util.utcnow()
        tz = dt_util.get_default_time_zone()
        source, prices, from_reserve = await self._prices_now(now)
        markets = horizon_markets(prices, now, tz)
        self._remember_markets((p.start, p.price) for p in prices)
        previous = self.outcome
        if not markets:
            since = previous.no_prices_since if previous is not None and previous.state == PlanState.NO_PRICES else None
            self._publish(no_prices(now, since), {"price_entity": self.price_entity, "price_slots": len(prices)})
            return self.outcome
        battery = self._battery()
        if battery is None:
            return previous  # no battery data yet: try again next minute
        tariffs = self.runtime.tariffs
        assert tariffs is not None
        solar_fn, solar_source = self._solar()

        def horizon(markets_: Sequence[tuple[datetime, float, bool]]) -> list[Any]:
            return self._with_battery_sell(
                build_horizon(
                    markets_,
                    now,
                    buy=self._buy,
                    sell=self._sell,
                    load=self._load,
                    solar=solar_fn,
                    daylight=self._daylight,
                    excluded=self._excluded if self.excluded_entity else None,
                )
            )

        extension = self.price_forecast.extend(markets, now, tz)
        with_forecast = extension is not None and bool(extension.used)
        if with_forecast and self.price_forecast.mode == MODE_USE:
            assert extension is not None
            markets = extension.markets
        slots = horizon(markets)
        if with_forecast and self.price_forecast.mode == MODE_USE:
            slots = self._with_forecast_margins(slots)
            self.estimate_source = "forecast"
        else:
            self.forecast_margins = {}
            slots = self._with_pattern_margin(slots)
            self.estimate_source = "pattern"
        prev_action = previous.action if previous is not None and previous.slots else Action.DELIVER
        # Force charging: "full" outweighs any price (the layer of §3.5), and within the known
        # prices only (OPDRACHT-laden-forceren-alleen-bekende-prijzen): not on the forecast.
        known = next((i for i, s in enumerate(slots) if s.indicative), len(slots))
        settings = dataclasses.replace(
            self.settings,
            calibration_penalty=FORCE_CHARGE_PENALTY if self.force_charge else self.calibration.penalty(dt_util.utcnow()),
            calibration_by=known if self.force_charge else None,
            # OPDRACHT-buffer-bijvullen-bekende-prijzen: the buffer is a safety stock, refilled on
            # the known prices, not on a forecast that may not come.
            buffer_by=known,
            no_deliver_slots=self._rest_slots(slots),
        )
        self.used_settings = settings
        began = time.perf_counter()
        slots = await self._with_loads(slots, battery, settings, prev_action, now)
        outcome = await self.hass.async_add_executor_job(make_plan, slots, battery, now, settings, prev_action)
        # Review: ``explain`` can run the full plan again (``_skip_start_cost``), so in the executor too.
        await self.hass.async_add_executor_job(
            functools.partial(
                explain,
                outcome,
                settings,
                dt_util.get_default_time_zone(),
                indicative=with_forecast and self.price_forecast.mode == MODE_USE,
            )
        )
        self._note_force_charge(outcome, battery)
        self._note_house_temperature(outcome)
        boilers, flexible = self.runtime.boilers, self.runtime.flexible
        if boilers is not None and flexible is not None:
            outcome.why_notes.extend(boilers.short_notes(flexible.plans, requests=flexible.requests))
        if flexible is not None and any(p.fixed and p.quarters for p in flexible.plans.values()):
            # OPDRACHT-externe-laadblokken-zichtbaar-in-plan §2: what the fixed blocks (EVCC …) changed
            # in the battery plan: the same plan once more without them (only when there are some).
            from .core.flexible import without_fixed
            from .core.plan_why import flex_notes

            other = await self.hass.async_add_executor_job(
                make_plan, without_fixed(outcome.slots, flexible.plans), battery, now, settings, prev_action
            )
            outcome.why_notes.extend(flex_notes(outcome.slots, outcome.plan.steps, other.plan.steps, flexible.plans, self._flex_names()))
        self._note_bonus_window(outcome, settings)
        self._note_export_best(outcome)
        outcome.duration_s = time.perf_counter() - began
        self.price_forecast.compare = None
        if with_forecast and self.price_forecast.mode != MODE_USE:
            # Indicative (§3.4): the plan's actions stay without the forecast; what it would do with it
            # goes to the diagnostics only.
            assert extension is not None
            other = await self.hass.async_add_executor_job(make_plan, horizon(extension.markets), battery, now, settings, prev_action)
            self.price_forecast.compare = _forecast_compare(outcome, other)
        if from_reserve:
            outcome.state = PlanState.PRICE_RESERVE
        inputs = self._plan_inputs(now, source, from_reserve, solar_source, tariffs, battery, prev_action)
        self._publish(outcome, inputs)
        return outcome

    def _note_export_best(self, outcome: Any) -> None:
        """OPDRACHT-horizon-overmorgen-en-bonus-kleur: at the first export block that starts in a
        quarter with a solar bonus, an ``export_best`` note: its export price, and the best export
        price later that day (else the next) without the bonus to compare, only when that is lower."""
        rows = list(zip(outcome.slots, outcome.plan.actions, strict=False))
        for i, (slot, action) in enumerate(rows):
            if action not in (Action.EXPORT, Action.HOLD_EXPORT) or not slot.bonus_pct:
                continue
            j = i
            while j < len(rows) and rows[j][1] is action:
                j += 1

            def price(s: Any, a: Any = action) -> float:
                return float(s.battery_sell if a is Action.EXPORT else s.sell)

            sell = sum(price(s) for s, _ in rows[i:j]) / (j - i)
            day = dt_util.as_local(slot.start).date()
            later = [s for s, _ in rows[j:] if not s.bonus_pct]
            same = [s for s in later if dt_util.as_local(s.start).date() == day]
            pool = same or [s for s in later if dt_util.as_local(s.start).date() == day + timedelta(days=1)]
            best = max(pool, key=price) if pool else None
            if best is not None and price(best) >= sell:
                best = None  # a later quarter pays as much or more: no "pays most" claim, just the bonus
            outcome.why_notes.append(
                {
                    "code": "export_best",
                    "at": dt_util.as_local(slot.start).strftime("%H:%M"),
                    "sell": round(sell, 4),
                    "bonus_pct": slot.bonus_pct,
                    "compare_sell": None if best is None else round(price(best), 4),
                    "compare_at": None if best is None else dt_util.as_local(best.start).strftime("%H:%M"),
                }
            )
            return

    def _note_bonus_window(self, outcome: Any, settings: PlannerSettings) -> None:
        """OPDRACHT-zonnebonus-geen-accu-export-in-tijdvak: with export from the battery on, a
        ``no_export_bonus`` note for the first stretch ahead where the solar bonus forbids it."""
        if not settings.allow_export:
            return
        run = []
        for slot in outcome.slots:
            if slot.no_battery_export:
                run.append(slot)
            elif run:
                break
        if not run:
            return
        tariffs = self.runtime.tariffs
        outcome.why_notes.append(
            {
                "code": "no_export_bonus",
                "from": dt_util.as_local(run[0].start).strftime("%H:%M"),
                "to": dt_util.as_local(run[-1].start + timedelta(minutes=15)).strftime("%H:%M"),
                "supplier": tariffs.supplier if tariffs is not None else None,
            }
        )

    def _note_house_temperature(self, outcome: Any) -> None:
        """IDEE-huis-op-buitentemperatuur-zonder-meter: a ``house_temperature`` note when the house is
        expected to use clearly more (or less) than its profile today or tomorrow (the larger one)."""
        use = self.runtime.temperature_use
        if use is None or not use.house_on:
            return
        today = dt_util.now().date()
        found = []
        for label, day in (("today", today), ("tomorrow", today + timedelta(days=1))):
            delta = use.house_delta(day.isoformat())
            if delta is not None and abs(delta) >= HOUSE_NOTE_KWH:
                found.append((abs(delta), label, day, delta))
        if found:
            _, label, day, delta = max(found)
            outcome.why_notes.append({"code": "house_temperature", "day": label, "date": day.isoformat(), "kwh": round(delta, 1)})

    def _note_force_charge(self, outcome: Any, battery: BatteryInput) -> None:
        """``force_charge_at``: the first planned charging quarter while forced (None: none); without
        one a ``force_charge_none`` note says why (already full, or nothing planned)."""
        self.force_charge_at = None
        if not self.force_charge:
            return
        first = next(
            (slot.start for slot, action in zip(outcome.slots, outcome.plan.actions, strict=False) if action is Action.CHARGE), None
        )
        if first is not None:
            self.force_charge_at = first
            return
        usable = battery.battery().capacity_kwh
        full = usable > 0 and battery.energy_now >= usable - max(usable * 1e-6, 0.005)
        outcome.why_notes.append({"code": "force_charge_none", "cause": "full" if full else "not_planned"})

    async def _prices_now(self, now: datetime) -> tuple[list[Any], list[Any], bool]:
        """The prices of the sensor, completed from the kept reserve; whether now comes from the reserve."""
        assert self.price_entity is not None
        state = price_state(self.hass, self.price_entity)
        source = market_slots(state.attributes) if state is not None else []
        self._check_format(state, bool(source))
        self._note_known(source, now)
        reserve = remember(self.reserve, source, now)
        if [(s.start, s.price) for s in reserve] != [(s.start, s.price) for s in self.reserve]:
            self.reserve = reserve
            self._save(10)
        prices = merge_reserve(source, self.reserve)
        await self._check_days([dt_util.as_local(now).date() + timedelta(days=d) for d in range(3)])
        from_reserve = price_at(source, quarter_floor(now)) is None and price_at(prices, quarter_floor(now)) is not None
        return source, prices, from_reserve

    async def _with_loads(
        self, slots: list[Any], battery: BatteryInput, settings: PlannerSettings, prev_action: Action, now: datetime
    ) -> list[Any]:
        """The horizon with the fixed blocks (Z8), the planned appliances (B36) and the flexible loads
        (Z2) placed in it. The fixed blocks and their battery rules (Z8b) come first: they do not
        move, so an appliance is placed around them (the grid room, a battery that holds)."""
        from .core.flexible import place_all, with_battery_rules, with_breaker

        flexible = self.runtime.flexible
        requests = flexible.active(now) if flexible is not None and flexible.requests else []
        fixed = [r for r in requests if r.fixed]
        flex_plans: dict[str, Any] = {}
        if fixed:
            assert flexible is not None
            slots, flex_plans = place_all(slots, fixed, battery.grid_limits, now, flexible.plans)
            slots = with_battery_rules(slots, fixed)  # Z8b: the battery rule of fixed blocks
        # OPDRACHT-zephyr-api-appliance-plan §2: what a preview of a planned run is placed on.
        self._appliance_inputs = (slots, battery, settings, prev_action)
        appliances = self.runtime.appliances
        if appliances is not None and appliances.planned:
            # B36: best start of every planned run on the whole plan, then plan with them.
            async with self._appliance_lock:
                extra = await self.hass.async_add_executor_job(
                    self._appliance_cache.plan,
                    slots,
                    battery,
                    now,
                    settings,
                    list(appliances.planned),
                    appliances.planning_profiles(),
                    prev_action,
                )
            slots = with_appliances(slots, extra, appliances.excluded_run_energy())
            appliances.published()
        if requests:
            assert flexible is not None
            # SPEC-zephyr-control Z2: flexible loads in the cheapest quarters within the grid room,
            # then in the horizon as loads the battery does not feed.
            loose = [r for r in requests if not r.fixed]
            if loose:
                slots, more = place_all(slots, loose, battery.grid_limits, now, flexible.plans)
                flex_plans.update(more)
            control = self.runtime.control
            breaker = {c.id: c for c in control.breaker_consumers()} if control is not None else {}
            if control is not None and breaker:
                # Z8d: the sets charge less while a consumer on their breaker runs.
                slots = with_breaker(slots, flex_plans, requests, breaker, control.sets_charge_cap_kw)
            flexible.published(flex_plans, now)
        if flexible is not None and flexible.avoid:
            slots = await self._with_avoid(slots, battery, settings, prev_action, now)
        return slots

    async def _with_avoid(
        self, slots: list[Any], battery: BatteryInput, settings: PlannerSettings, prev_action: Action, now: datetime
    ) -> list[Any]:
        """OPDRACHT-zephyr-api-avoid: the expensive moments each load may be off or lower, judged
        with the whole plan (after the other loads); the plan counts with less use in the blocks
        and the same use back right after them."""
        flexible = self.runtime.flexible
        assert flexible is not None
        wishes = flexible.avoid_active(now)
        if not wishes:
            flexible.published_avoid({})
            return slots
        control = self.runtime.control
        consumers = {c.id: c for c in control.consumers} if control is not None else {}
        # A load the battery does not feed (the air conditioner in a blocked mode): its use is apart.
        apart = {w.load: bool(getattr(consumers.get(w.load), "not_from_battery", False)) for w in wishes}
        slots, plans = await self.hass.async_add_executor_job(
            self._avoid_cache.plan,
            slots,
            battery,
            now,
            settings,
            wishes,
            dt_util.get_default_time_zone(),
            prev_action,
            flexible.avoid_locked(now),
            apart,
        )
        flexible.published_avoid(plans)
        return slots

    def _plan_inputs(
        self,
        now: datetime,
        source: list[Any],
        from_reserve: bool,
        solar_source: str,
        tariffs: Any,
        battery: BatteryInput,
        prev_action: Action,
    ) -> dict[str, Any]:
        """What the plan was made from (diagnostics, ``planner.inputs``)."""
        return {
            "price_entity": self.price_entity,
            "price_slots": len(source),
            "reserve_slots": len(self.reserve),
            "price_source": "reserve" if from_reserve else "source",
            "solar_source": solar_source,
            "solar_entities": solar_entities(self.hass, self.runtime.solar.forecast_entity) if self.runtime.solar is not None else [],
            # OPDRACHT-solcast-andere-dag-nl-namen §4: kWh per day the forecast holds.
            "solar_days": self.runtime.solar.forecast_days() if self.runtime.solar is not None else {},
            "solar_forecast_source": self.runtime.solar.source if self.runtime.solar is not None else None,
            "tariffs": tariffs.tariffs_for(dt_util.as_local(now).date()).source,
            "battery": {
                "capacity_kwh": battery.capacity_kwh,
                "soc": battery.soc,
                "min_soc": battery.min_soc,
                "max_soc": battery.max_soc,
                "buffer": battery.buffer,
                "usable_kwh": round(battery.battery().capacity_kwh, 3),
                "energy_now_kwh": round(battery.energy_now, 3),
                "charge_kw": battery.charge_kw,
                "deliver_kw": battery.deliver_kw,
                # Netgrens B.6: grid charging only in the room under these (kW, share of the house).
                "grid_limits": [[round(g.kw, 3), round(g.house_share, 3)] for g in battery.grid_limits],
                # OPDRACHT-herstart-standby §3.2.3: the set's own use in every quarter.
                "self_use_w": round(battery.drain_kw * 1000, 1),
                "eta_in": battery.eta_in,
                "eta_out": battery.eta_out,
            },
            "profile_hours_learned": self.profile.mean_count,
            "profile_source": self.profile_source,
            "vacation": self._on_vacation(now),
            "day_types": {
                d.isoformat(): (WORKDAY if w else WEEKEND) for d, w in sorted(self.workdays.items()) if d >= dt_util.now().date()
            },
            "previous_action": prev_action.value,
        }

    def _check_format(self, state: State | None, parsed: bool) -> None:
        """A price sensor with a value but no readable slots is an error, not an empty list (§2.1, PT5)."""
        has_value = state is not None and state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN, "")
        if not has_value or parsed:
            self._format_bad_since = None
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_PRICE_FORMAT)
            return
        now = dt_util.utcnow()
        if self._format_bad_since is None:
            self._format_bad_since = now
        if now - self._format_bad_since >= PRICE_FORMAT_GRACE:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                ISSUE_PRICE_FORMAT,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_PRICE_FORMAT,
                translation_placeholders={"entity": str(self.price_entity)},
            )

    def _check_profile(self) -> None:
        """OPDRACHT-tweeling-soc-profiel §2.3.4: 3 days in a row > 30 % above the profile."""
        low = self.profile.too_low
        if low and not self.profile_low:
            days = self.profile.low_days()
            measured = sum(d["measured_kwh"] for d in days)
            expected = sum(d["expected_kwh"] for d in days)
            LOGGER.info("Consumption profile looks too low: %.1f kWh measured, %.1f expected", measured, expected)
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                ISSUE_PROFILE_LOW,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_PROFILE_LOW,
                translation_placeholders={"days": str(len(days)), "pct": str(round((measured / expected - 1) * 100)) if expected else "?"},
            )
        elif not low and self.profile_low:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_PROFILE_LOW)
        self.profile_low = low

    def _check_buffer(self, outcome: PlanOutcome) -> None:
        """B37: melding *buffer niet aangevuld* when the buffer is short and the plan refills it
        nowhere in the horizon (no moment where charging is cheaper than buying the shortfall
        later, and no solar), for at least 30 minutes, in Dynamic Forecasting. Gone as soon as
        the buffer is full again or the plan refills it."""
        info = outcome.buffer
        control = self.runtime.control
        forecasting = control is not None and control.engine.mode is Mode.FORECAST
        short = bool(info and info.get("short") and info.get("refill_at") is None and forecasting)
        now = dt_util.utcnow()
        if not short:
            if self.buffer_alert is not None or self._buffer_short_since is not None:
                ir.async_delete_issue(self.hass, DOMAIN, ISSUE_BUFFER)
            self._buffer_short_since, self.buffer_alert = None, None
            return
        assert info is not None
        self._buffer_short_since = self._buffer_short_since or now
        if now - self._buffer_short_since < BUFFER_ALERT_AFTER:
            return
        missing = max(float(info["kwh"]) - float(info["now_kwh"]), 0.0)
        alert = {
            "since": self._buffer_short_since.isoformat(timespec="seconds"),
            "buffer_kwh": info["kwh"],
            "now_kwh": info["now_kwh"],
            "short_kwh": round(missing, 2),
            "reason": info.get("reason", "no_cheap_moment"),
        }
        if self.buffer_alert is None:
            LOGGER.info("Buffer not refilled: %.2f of %.2f kWh, %s", info["now_kwh"], info["kwh"], alert["reason"])
        self.buffer_alert = alert
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            ISSUE_BUFFER,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_BUFFER,
            translation_placeholders={
                "now": f"{info['now_kwh']:.1f}".replace(".", ","),
                "buffer": f"{info['kwh']:.1f}".replace(".", ","),
                "short": f"{missing:.1f}".replace(".", ","),
            },
        )

    def _publish(self, outcome: PlanOutcome, inputs: dict[str, Any]) -> None:
        self.outcome = outcome
        self.inputs = inputs
        self._check_buffer(outcome)
        self._keep_ahead(outcome)
        self._note_changes(outcome)
        self._note_plan_change(outcome)
        if outcome.slots:
            first = outcome.slots[0].start.isoformat()
            if first not in self.by_quarter:
                bat, step = outcome.battery, outcome.plan.steps[0]
                soc = round(bat.floor + step.energy_after / bat.capacity_kwh * 100, 1) if bat is not None and bat.capacity_kwh > 0 else None
                self.by_quarter[first] = (outcome.action.value, round(slot_cost(outcome.slots[0], step), 5), soc)
                for key in sorted(self.by_quarter)[:-8]:
                    del self.by_quarter[key]
        if self._last_snapshot is None or outcome.calculated_at - self._last_snapshot >= SNAPSHOT_EVERY:
            self._last_snapshot = outcome.calculated_at
            self.snapshots.append(
                {
                    "time": outcome.calculated_at.isoformat(timespec="seconds"),
                    "state": outcome.state,
                    "action": outcome.action.value,
                    "price_now": round(outcome.slots[0].buy, 4) if outcome.slots else None,
                    "soc": None if outcome.battery is None else outcome.battery.soc,
                    "grid_charging": outcome.action is Action.CHARGE,
                    "slots": len(outcome.slots),
                    "indicative_from": None if outcome.indicative_from is None else outcome.indicative_from.isoformat(),
                    "price_slots": inputs.get("price_slots"),
                    "make_room_kwh": round(sum(float((b.why or {}).get("room_kwh") or 0.0) for b in outcome.blocks), 2),
                }
            )
        for listener in list(self._listeners):
            listener()

    def _note_changes(self, outcome: PlanOutcome) -> None:
        """Per quarter the reason of the last plan run that changed its action (plan against reality)."""
        actions = {slot.start.astimezone(UTC).isoformat(): a.value for slot, a in zip(outcome.slots, outcome.plan.actions, strict=False)}
        if not actions:
            return
        reason = "start" if not self._last_actions else self.run_reason
        for key, action in actions.items():
            if self._last_actions.get(key) != action:
                self.changed_by[key] = reason
        self._last_actions = actions
        first = min(actions)
        for key in sorted(k for k in self.changed_by if k < first)[:-8]:
            del self.changed_by[key]

    def _note_plan_change(self, outcome: PlanOutcome) -> None:
        """Sum up this plan; when it clearly differs from the previous one, say by what."""
        use = self.runtime.temperature_use
        on = use is not None and use.enabled

        def temperature(day: str) -> float | None:
            corr = use.corrections(day) if on and use is not None else None
            return None if corr is None else float(corr["delta_kwh"])

        summary = plan_change.summarize(
            outcome.slots,
            outcome.plan.steps,
            [a.value for a in outcome.plan.actions],
            dt_util.get_default_time_zone(),
            None if outcome.battery is None else outcome.battery.energy_now,
            self.run_reason,
            temperature,
        )
        if not summary:
            return
        previous = self.plan_summaries[-1] if self.plan_summaries else None
        change = plan_change.explain(previous, summary) if previous is not None else None
        if change is not None:
            self.plan_change = change
            LOGGER.info("Plan changed: %s", change)
        plan_change.keep(self.plan_summaries, summary)

    def _keep_ahead(self, outcome: PlanOutcome) -> None:
        """Plan against reality: every plan overwrites tomorrow's expectations; at midnight they are fixed."""
        tz = dt_util.get_default_time_zone()
        today = outcome.calculated_at.astimezone(tz).date()
        tomorrow = today + timedelta(days=1)
        expected = expectations(outcome, tomorrow, tz)
        if expected:  # only with tomorrow's real prices (not the indicative pattern)
            self.ahead[tomorrow.isoformat()] = expected
            self._save(60)
        for key in [k for k in self.ahead if k < today.isoformat()]:
            del self.ahead[key]

    # --- calibration rest and force charging -------------------------------------------

    def _rest_slots(self, slots: Sequence[HorizonSlot]) -> int:
        """Slots that start inside the calibration rest (scan #9): the engine does not deliver then."""
        since = self.calibration.resting_since
        if since is None:
            return 0
        until = since + REST_MAX
        return sum(1 for slot in slots if slot.start < until)

    @property
    def force_charge(self) -> bool:
        return self.force_charge_since is not None

    def set_force_charge(self, on: bool, reason: str = "user") -> None:
        """OPDRACHT-laden-forceren: fill the battery to 100 % on the cheapest quarters of the horizon.
        Goes off by itself once full (or after ``FORCE_CHARGE_FOR``)."""
        if on == self.force_charge:
            return
        self.force_charge_since = dt_util.utcnow() if on else None
        LOGGER.info("Force charging %s (%s)", "on" if on else "off", reason)
        control = self.runtime.control
        if control is not None:
            control.set_force_charge(on)
            control._log_event("force_charge_on" if on else "force_charge_off", reason=reason)
        self._save(1)
        self.async_request("settings")  # a plan-run reason (CHANGE_REASONS); "force_charge" raised
        for listener in list(self._listeners):
            listener()

    def _calibration_tick(self, now: datetime) -> None:
        """SPEC-planner §3.5: track the last full battery, raise the limit when due, rest at 100 %."""
        totals = self.runtime.totals()
        reports = [c.data.report for c in self.runtime.coordinators.values() if c.data is not None and c.data.report is not None]
        calibrating = any(r.calibrating for r in reports)
        was = (self.calibration.active(now), self.calibration.resting)
        event = self.calibration.update(now, totals.soc if totals.sets_online else None, calibrating)
        state = (self.calibration.active(now), self.calibration.resting)
        if self.force_charge_since is not None:
            if self.runtime.every_set_full(FORCE_CHARGE_FULL):
                self.set_force_charge(False, reason="full")
            elif now - self.force_charge_since > FORCE_CHARGE_FOR:
                self.set_force_charge(False, reason="timeout")
        control = self.runtime.control
        if control is not None:
            control.set_calibration(*state)
            control.set_force_charge(self.force_charge)
        if state[1] != was[1]:
            self.async_request()  # the rest began or ended: plan with or without it (scan #9)
        if event is not None:
            LOGGER.info("Calibration: %s (%s)", event, self.calibration.view(now))
            self._save(5)
        if state != was:
            self.async_request()

    async def async_flush(self) -> None:
        """Write the planner's memory now (unload, reload): a save still waiting on its delay would
        otherwise be lost, and the next start would load the file from before it (the profile
        hours, the price reserve and the calibration count of the last minutes)."""
        if self._loaded:
            await self._store.async_save(self._data())

    def _save(self, delay: float) -> None:
        """Save the planner's memory, but never before it was loaded.

        28-11: a save scheduled before ``async_start`` (a plan run asked for while Home Assistant
        was still starting) left a pending write, and ``Store.async_load`` returns a pending write
        instead of the file: the planner loaded its own empty start state. Every restart so lost
        the calibration count, the profile (filled again from the recorder), the price reserve and
        the expectations.
        """
        if not self._loaded:
            self._save_after_load = True
            return
        self._store.async_delay_save(self._data, delay)

    def _data(self) -> dict[str, Any]:
        return {
            "calibration": self.calibration.as_dict(),
            "force_charge_since": None if self.force_charge_since is None else self.force_charge_since.isoformat(),
            "profile": self.profile.as_dict(),
            "hour": self.hour,
            "profile_source": self.profile_source,
            "excluded_entity": self.excluded_entity,
            "appliance_plugs": self._plugs(),
            "irregular": sorted(self.irregular_ids()),
            "excluded_profile": self.excluded_profile.as_dict(),
            "rare_profile": self.rare_profile.as_dict(),
            "vacation_profile": self.vacation_profile.as_dict(),
            "house_hours": self.house_hours,
            "ahead": self.ahead,
            "reserve": [[s.start.isoformat(), s.end.isoformat(), s.price] for s in self.reserve],
            "profile_fill": self.profile_fill,
        }

    def _tax_parts(self) -> tuple[float, float]:
        """(energy tax excl. VAT, VAT rate) of today, for the forecast checks."""
        tariffs = self.runtime.tariffs
        if tariffs is None:
            return 0.09161, 0.21
        today = tariffs.tariffs_for(dt_util.now().date())
        return today.energy_tax, today.vat / 100

    def forecast_candidates(self) -> dict[str, Any]:
        """What can be chosen as the price forecast, with its quality (OPDRACHT-prijsverwachting-bronkeuze)."""
        return self.price_forecast.candidates(self._actual_market)

    def forecast_panel(self) -> dict[str, Any]:
        """The quality of the price forecast for the Diagnose tab (OPDRACHT-prijsverwachting §2.6)."""
        return self.price_forecast.panel(self._actual_market)

    def _actual_market(self, moment: datetime) -> float | None:
        """The real (Nord Pool) market price of a past quarter, from the cost log (forecast quality)."""
        costs = self.runtime.costs
        if costs is None:
            return None
        record = costs._record_looking_back(moment)  # also last month: on the 1st the quality lost its days
        if record is None or record.get("price_source") not in (None, "nordpool"):
            return None
        market = record.get("market")
        return None if market is None else float(market)


def _price_key(state: State | None) -> tuple[Any, ...]:
    """What makes new prices: the number of slots and the first start of today and tomorrow."""
    if state is None:
        return ()
    key: list[Any] = [state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN)]
    for name in ("raw_today", "raw_tomorrow", "prices_today", "prices_tomorrow"):  # Nord Pool, ENTSO-e
        items = state.attributes.get(name) or []
        first = (items[0].get("start") or items[0].get("time")) if items and isinstance(items[0], Mapping) else None
        key += [len(items), str(first)]
    return tuple(key)


def _slots_from_store(data: Any) -> list[PriceSlot]:
    out: list[PriceSlot] = []
    for item in data or []:
        try:
            start, end, price = item
            out.append(PriceSlot(datetime.fromisoformat(start), datetime.fromisoformat(end), float(price)))
        except (TypeError, ValueError):
            continue
    return out
