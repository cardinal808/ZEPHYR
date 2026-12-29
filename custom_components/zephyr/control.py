"""Runs the engine in Home Assistant: P1 events in, decisions out.

Shadow mode (default): the engine computes what ZEPHYR would do with a virtual
set; nothing is sent. Live mode (``switch.zephyr_control``, M4b): the commands
go to the sets through one writer per set.
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from functools import partial
from typing import TYPE_CHECKING, Any, Final

from homeassistant.components import persistent_notification
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, STATE_UNAVAILABLE, STATE_UNKNOWN, UnitOfEnergy, UnitOfPower
from homeassistant.core import Event, EventStateChangedData, EventStateReportedData, HomeAssistant, State, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_state_report_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    AC_PV_SEEN_CHECKS,
    AC_PV_SEEN_OLD_TRUST_W,
    AC_PV_SEEN_SHARE,
    AC_PV_SEEN_W,
    CONF_ALL_SETS_ACTIVE,
    CONF_EQUAL_POWER,
    CONF_EXCLUDED_AIRCOS,
    CONF_EXCLUDED_CLIMATE,
    CONF_EXCLUDED_ENERGY,
    CONF_FUSE_MARGIN,
    CONF_GRID_PHASES,
    CONF_GROUP_CURRENT,
    CONF_GROUP_FUSE,
    CONF_HA_NOTIFICATIONS,
    CONF_MAIN_FUSE,
    CONF_MAX_CHARGE_POWER,
    CONF_MAX_DELIVER_POWER,
    CONF_MAX_GRID_IMPORT,
    CONF_MAX_SOC,
    CONF_MIN_POWER_CHARGE,
    CONF_MIN_POWER_DELIVER,
    CONF_MIN_POWER_RESTART_MARGIN,
    CONF_MIN_SOC,
    CONF_P1_CURRENT,
    CONF_P1_ENTITY,
    CONF_P1_EXPORT,
    CONF_P1_IMPORT,
    CONF_P1_PHASE,
    CONF_P1_PHASE_EXPORT,
    CONF_P1_SOURCE,
    CONF_P1_VOLTAGE,
    CONF_PEAK_MONTH_ENTITY,
    CONF_PEAK_RESERVE,
    CONF_PEAK_SHAVING,
    CONF_PEAK_TARGET,
    CONF_PREFERRED_SET,
    CONF_PRICE_ENTITY,
    CONF_SET_AC_PV_SEEN,
    CONF_SET_AC_PV_SEEN_OLD,
    CONF_SOLAR_MIN_ON,
    CONF_SOLAR_POWER,
    CONF_SOLAR_SHED,
    CONF_SOLAR_START_POWER,
    CONF_SOLAR_START_WINDOW,
    CONF_SOLAR_STOP_DELAY,
    CONF_SWAP_KWH,
    CONF_SWITCH_COUNT_THRESHOLD,
    CONF_TARGET_GRID_CHARGE,
    CONF_TARGET_GRID_DELIVER,
    CONF_TARIFF_GRID_AREA,
    CONF_TARIFF_REGION,
    DEFAULT_EXCLUDED_MODES,
    DEFAULT_MIN_POWER_RESTART_MARGIN,
    DOMAIN,
    GRID_PHASES_ONE,
    GRID_PHASES_THREE,
    LOGGER,
    P1_SOURCE_PAIR,
)
from .control_ac_pv import AcPvMixin
from .control_base import ControlBase
from .control_checks import LiveChecksMixin
from .control_history import LiveHistoryMixin
from .control_leftover import LeftoverMixin
from .control_measure import MeasureMixin
from .control_offgrid import OffgridMixin
from .core.aircos import (
    LOAD_FLOOR,
    OUTDOOR_KINDS,
    AircoConfig,
    MeterGroup,
    PowerShare,
    aircos_from_options,
    breaker_value,
    configured_power_pairs,
    meter_groups,
    meter_kind,
    meter_value,
    not_from_battery,
    shared_breaker_w,
)
from .core.calibration import SetCalibration
from .core.charge_ceiling import ChargeCeiling, packs_signature
from .core.device_table import min_power_floor, min_power_of, set_max_power
from .core.engine import Mode, SetView, StepResult, ZephyrEngine, charge_groups, fuse_groups, shared_on, within_groups
from .core.excluded_load import ExcludedLoad, ExcludedLoads, power_limit
from .core.grid_guard import NOMINAL_V, PhaseReading, headroom
from .core.grid_history import GridHistory
from .core.phase_suggest import PhaseSuggest
from .core.plan_execution import QuarterActions
from .core.self_use import (
    Measurement,
)
from .core.settings import Settings
from .core.shortfall import QUIET_CAUSES, ShortfallWatch, sample_from
from .core.small_power import ForeignChange
from .core.solar_now import CounterPower, total, watts
from .core.stroom import RegulationLog, ZeroScore
from .core.test_summary import IdleSmall
from .handover import Handover, park, take
from .language import text_language
from .log_file import FLUSH_EVERY, MAX_LINES, LogFile
from .solar_counters import solar_counter_entities, solar_counter_total
from .writer import SetWriter

if TYPE_CHECKING:
    from . import ZephyrConfigEntry, ZephyrRuntime

LIVE_HISTORY = 20
WATCH_REPORTS_FOR = 30.0
"""s after a command during which every new report of the sets is logged too."""


def _number(state: State | None) -> float | None:
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN, ""):
        return None
    try:
        return float(state.state)
    except ValueError:
        return None


def _p1_watts(state: State | None) -> float | None:
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN, ""):
        return None
    try:
        value = float(state.state)
    except ValueError:
        return None
    if state.attributes.get("unit_of_measurement") == UnitOfPower.KILO_WATT:
        value *= 1000
    return value


INHERITED_PLAN_FOR: Final = timedelta(minutes=15)
"""How long the plan of before a reload may be used while the new planner calculates (scan #11)."""


TWIN_DRIFT_LOG: Final = 0.5
START_FAILURES_ISSUE: Final = 3
"""More failed starts than this in an hour: a repair issue."""
ISSUE_START_FAILURES: Final = "start_failures"
ISSUE_AC_PV_PORT: Final = "ac_pv_port_closed"
"""OPDRACHT-mix-pv-in-ac-poort §2: the PV-IN AC port of a Mix is closed while the sun is expected."""
AC_PV_PORT_SOLAR_KW: Final = 0.2
"""%-points per hour (over at least 3 h) before a drifting twin is logged."""  # the shortfall periods per set, over a restart
"""Key in the writes store with the P1 stale and invalid events of the last 24 h."""
"""Key in the writes store with the last own limits per set (scan #17)."""


AGE_LOGGED_S = 3.0
"""A report age in the log only from this many seconds (diagnostics option B, 7-12)."""


def compact_params(params: dict[str, Any] | None, setpoint: int | None, p1: int | None) -> dict[str, Any]:
    """The reason's parameters without ``power`` = |setpoint| and ``grid`` = p1: the line says
    that already (``core.events.full_params`` puts them back)."""
    out = dict(params or {})
    if setpoint and out.get("power") == abs(setpoint):
        out.pop("power")
    if p1 is not None and out.get("grid") == p1 and setpoint is not None and setpoint < 0:
        out.pop("grid")
    return out


def _group_kind(group: MeterGroup) -> str:
    """The consumer kind of a meter group (of its first member; one meter, one kind)."""
    return group.members[0].kind if group.members else "airco"


SOLAR_NIGHT_W: Final = 15.0
"""OPDRACHT-mix3000-nacht-zon §2: below this an inverter's power is no solar (an Enphase meter shows
± 11 W at night; 14 night hours made ± 0.15 kWh a day)."""


def _solar_w(state: Any) -> float | None:
    """One inverter's power (W); a small reading (night) counts as 0. Either sign: a kWh meter on
    the inverter's group shows its production as export, negative (28-12: a user's solar was 0)."""
    if state is None:
        return None
    value = watts(state.state, state.attributes.get("unit_of_measurement"), either_sign=True)
    if value is None:
        return None
    return 0.0 if value < SOLAR_NIGHT_W else value


class ZephyrControl(AcPvMixin, LeftoverMixin, OffgridMixin, LiveHistoryMixin, MeasureMixin, LiveChecksMixin, ControlBase):
    """Owns the engine and feeds it."""

    def __init__(self, hass: HomeAssistant, entry: ZephyrConfigEntry, runtime: ZephyrRuntime) -> None:
        self.peak_days: dict[str, dict[str, float]] = {}
        """Short peaks the step filter left to the grid, per local day (kWh, holds)."""
        self._peak_day: str | None = None
        self._peak_base: tuple[float, int] | None = None
        self.hass = hass
        self.entry = entry
        self.runtime = runtime
        options = entry.options
        self.p1_pair: tuple[str, str] | None = None
        if options.get(CONF_P1_SOURCE) == P1_SOURCE_PAIR and options.get(CONF_P1_IMPORT) and options.get(CONF_P1_EXPORT):
            self.p1_pair = (options[CONF_P1_IMPORT], options[CONF_P1_EXPORT])
        self.p1_entity: str | None = None if self.p1_pair else options.get(CONF_P1_ENTITY)
        self._pair_pending: Callable[[], None] | None = None
        self.phase_entities: list[tuple[str | None, str | None]] = [
            (options.get(imp) or None, (options.get(exp) or None) if self.p1_pair else None)
            for imp, exp in zip(CONF_P1_PHASE, CONF_P1_PHASE_EXPORT, strict=True)
        ]
        if options.get(CONF_GRID_PHASES, GRID_PHASES_ONE) != GRID_PHASES_THREE:
            # One phase: the per-phase sensors are kept in the options but not used.
            self.phase_entities = [(None, None)] * len(CONF_P1_PHASE)
        """Per phase (power or import, export): optional, for the grid history (diagnostics) and the grid guard."""
        self.three_phases = options.get(CONF_GRID_PHASES, GRID_PHASES_ONE) == GRID_PHASES_THREE
        count = 3 if self.three_phases else 1
        self.current_entities: list[str | None] = [options.get(k) or None for k in CONF_P1_CURRENT[:count]]
        self.voltage_entities: list[str | None] = [options.get(k) or None for k in CONF_P1_VOLTAGE[:count]]
        """Current and voltage per phase for the grid guard (OPDRACHT-max-vermogen-en-netgrens B)."""
        self.grid_history = GridHistory(lambda: dt_util.utcnow().isoformat(timespec="seconds"))
        self.phase_suggest = PhaseSuggest()
        """OPDRACHT-sets-naam-fase §5: which phase each set is on, from its jumps (a suggestion)."""
        self.engine = ZephyrEngine(settings_from_options(entry.options), Mode.ZERO_METER)
        self._twin_cost_at: tuple[Any, tuple[float, float, float, float]] | None = None
        self.min_power_source: dict[str, str] = {}
        """MEET-W9 §7.1.7: where each smallest power comes from: ``user``, ``model`` or ``default``."""
        self.engine.update_settings(self.engine.settings.with_changes(**self._min_power(entry.options)))
        self.user_max_soc = self.engine.settings.max_soc
        self.calibration_active = False
        self.force_charge = False
        self.calibration_rest = False
        """Calibration (SPEC-planner §3.5): upper limit 100 %; at 100 % no delivering until the set calibrated."""
        self.set_calibration_watch = SetCalibration()
        """A set calibrating by itself (``socStatus`` 1): that set does not deliver (at most 2 h)."""
        self.engine.enable_twin()  # shadow mode: a virtual set carries out the commands (core/twin.py)
        self.shadow = True
        self.wanted_live = False
        """The user wants live control; the switch keeps this over restarts. A start that cannot
        go live yet (P1 or set not there) keeps it, so ZEPHYR goes on trying."""
        self.live_history: deque[dict[str, Any]] = deque(maxlen=LIVE_HISTORY)
        """Switches between live and shadow with the reason, kept over restarts (diagnostics)."""
        self._live_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.live")
        self._foreign_seen: list[dict[str, Any]] = []
        self._live_offline_issue = False
        """The warning *live without set n* is shown (raised once when live starts)."""
        self.result: StepResult | None = None
        self.log: deque[dict[str, Any]] = deque(maxlen=MAX_LINES)
        self.log_file = LogFile(hass, entry.entry_id, self.log)
        """The log over the last 48 hours, kept over restarts (log_file.py)."""
        self._listeners: list[Callable[[], None]] = []
        self._previous_mode = Mode.ZERO_METER
        self.mode_since: str | None = None
        """OPDRACHT-modus-sinds-melding-48-uur: when the mode last changed (ISO, UTC), kept over a
        restart by the mode select; None when unknown (never changed since this was added)."""
        self.writers = {key: SetWriter(hass, c) for key, c in runtime.coordinators.items()}
        for writer in self.writers.values():
            writer.may_retry = lambda: not self.shadow  # issue #585: a retry only while live
        for key, writer in self.writers.items():
            writer.on_written = partial(self._count_written, key)
            writer.on_superseded = partial(self._count_superseded, key)
        self.engine.day_of = lambda _now: dt_util.now().date().isoformat()
        self.engine.wall_of = lambda _now: time.time()
        self.engine.hour_of = lambda _now: dt_util.now().hour
        self._peak_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.peak")
        self.peak_month_entity: str | None = None
        self.peak_possible = False
        self.configure_peak(entry.options)
        self.engine.clock = lambda: dt_util.utcnow().isoformat(timespec="seconds")
        self._writes_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.writes")
        self._last_own: dict[str, dict[str, int]] = {}
        self._logged_probe_seq = 0
        self.offgrid: dict[str, dict[str, Any]] = {}
        """OPDRACHT-offgrid-stopcontact: per set the user's last socket command (wanted, pending,
        tries, failed_at, the mode reported when it failed, writes, last write)."""
        self.shortfalls: dict[str, ShortfallWatch] = {}
        self.ac_pv_seen: dict[str, dict[str, Any]] = {}
        self._ac_pv_intent: dict[str, dict[str, int]] = {}
        """OPDRACHT-mix-pv-in-ac-poort (d): per Mix the engine's last command (before the outlet)."""
        self._ac_pv_outlets: dict[str, Any] = {}
        self._ac_pv_ticked = 0.0
        """OPDRACHT-mix-pv-in-ac-poort: per Mix set the highest AC-coupled solar seen (W, when)."""
        self._ac_pv_checked = -1e9
        self._ac_pv_issue = False
        self.energy_room: dict[str, Any] | None = None
        """Issue #572: what the sets can still deliver and take (``_energy_room``), each tick."""
        self.charge_ceilings: dict[str, ChargeCeiling] = {}
        """OPDRACHT-laadmaximum-per-set-leren: per set its learned charging maximum."""
        self._message_ids: dict[str, tuple[int, int | None]] = {}
        self._writes_restored = False
        """The writes store was read (or the engine was handed over): before that nothing is saved."""
        self._set_restart: dict[str, tuple[float, str, dict[str, Any]]] = {}
        """Per set: when it last restarted or came back, why (``offline``, ``ts_back``,
        ``message_id_back``) and the values before and after (OPDRACHT-restart-rewrite-en-historie §2.1)."""
        self._report_seen: dict[str, tuple[float, int | None]] = {}
        """Per set: monotonic time and ``timestamp`` of the last new report."""
        self._restart_rewritten: dict[str, float] = {}
        self._restart_rewrites: dict[str, deque[float]] = {}
        """Per set: monotonic times of ``restart_rewrite``, for ``restart_rewrite_24h``."""
        """§2.4: per set the restart for which ZEPHYR already wrote its own limits again."""
        """OPDRACHT-set-vermogen-temperatuur: per set the periods it did less than its limit."""
        self._stuck_notified: set[str] = set()
        """Sets with a notification for a stuck shortfall (§2.2)."""
        self._shortfall_seen: dict[str, Any] = {}
        """Per set the last limits ZEPHYR wrote before the restart (scan #17)."""
        self.live_since: float | None = None
        self._loaded_at = time.monotonic()
        self._reader_power_off: set[str] = set()
        self._pv_last: dict[str, float] = {}
        """Per set the PV input of the last report (OPDRACHT-mix-4000 §3: the MPPTs starting)."""
        self._pv_started: dict[str, float] = {}
        self._pv_start_day: dict[str, Any] = {}
        """Per set the day its PV start was taken for the set's own limit once."""
        """When this control started (HA start or a reload): issue #457, the reader's one power-off."""
        self.price_entity: str | None = options.get(CONF_PRICE_ENTITY)
        self._foreign: deque[float] = deque(maxlen=20)
        self._checked_report: dict[str, int | None] = {}
        self._uncertain_seen: dict[str, int | None] = {}
        """Issue #585: the last report per set counted as an uncertain command carried out."""
        self._reverted: dict[str, bool] = {}
        self._not_applied: dict[str, dict[str, Any]] = {}
        """OPDRACHT-niet-uitgevoerd-commando: per set the command it did not carry out, and how often."""
        self._shadow_limits: dict[str, tuple[int | None, int, int]] = {}
        """Per set in shadow mode: report timestamp and limits (in, out) last seen."""
        self.foreign_in_shadow: dict[str, float] = {}
        self.foreign_changes: deque[ForeignChange] = deque(maxlen=50)
        """Every limit change by another system (OPDRACHT-klein-vermogen-vreemde-sturing)."""
        """Per set: when (monotonic) its limits last changed in shadow mode without a write of ZEPHYR."""
        self._smartmode_issues: dict[str, int] = {}
        """Per set: does the last checked report show the fall-back to smartMode 0 (one count per fall-back)."""
        self.test: dict[str, Any] | None = None
        self.tests: deque[dict[str, Any]] = deque(maxlen=10)
        """Summaries of the last write tests (MEET-W9 §6): one diagnostics download after a series."""
        self._test_started = 0.0
        self._test_seen: dict[str, int | None] = {}
        self.idle_small = IdleSmall()
        """How long and with how much import the engine stood still below ``min_power`` (MEET-W9 §7.1.7)."""
        self.p1_watts: float | None = None
        """Last P1 value (W, + import) and when it came (monotonic); read by the cost log."""
        self.p1_at: float | None = None
        self._p1_gap_since: float | None = None
        self.p1_gaps: deque[tuple[float, float]] = deque(maxlen=500)
        """Hiccups of the P1 entity: (monotonic end, length in s); kept over a reload."""
        self._test_task: asyncio.Task[None] | None = None
        # B41: loads the battery may not feed (the air conditioners while heating; OPDRACHT-meerdere-aircos).
        from .consumer_store import counted_options

        # OPDRACHT-verbruikers-dubbel-herkennen: two large consumers on one device are counted once.
        self.consumers: list[AircoConfig] = aircos_from_options(
            counted_options(hass, entry), energy_key=CONF_EXCLUDED_ENERGY, climate_key=CONF_EXCLUDED_CLIMATE, list_key=CONF_EXCLUDED_AIRCOS
        )
        """All large consumers in the list (OPDRACHT-verbruikers-temperatuur)."""
        self.aircos: list[AircoConfig] = not_from_battery(self.consumers)
        self.shared_breaker_rows: list[dict[str, Any]] = []
        self.consumer_max_w: dict[str, int] = {}
        """OPDRACHT-ui-reservering: per consumer the highest W of the last 30 days (recorder)."""
        self.breaker_sensor_w: dict[str, float] = {}
        """Z8d: per phase what the breaker's current sensors see that is not the sets."""
        """Z8d: per consumer on the sets' breaker its last reading (for the panel)."""
        """Those the battery may not feed (B41); a heat pump that may run from the battery is not here."""
        # OPDRACHT-airco-gedeelde-meter: air conditioners with the same counter (a multi-split) share
        # one load; the meter, the stored factor and the sums count it once.
        self.airco_groups: list[MeterGroup] = meter_groups(self.aircos)
        # OPDRACHT-airco-standen: each member with its own modes (the shared list only for none).
        # Issue #458: the highest estimate per kind (a charge point up to 22 kW), a measured power only
        # checked against the connection.
        connection_w = main_fuse(options) * (3 if self.three_phases else 1) * 230.0
        group_loads = {
            g.key: ExcludedLoad(
                # Audit 5.6: no shared list any more. With a climate entity each member's own modes
                # decide; without one the load is always kept off the battery (the default shows).
                () if g.all_have_climate else DEFAULT_EXCLUDED_MODES,
                has_climate=g.all_have_climate,
                modes_by_source={a.id: a.excluded_modes for a in g.members if a.climate_entity},
                max_power=power_limit((a.kind for a in g.members), connection_w),
                sanity_power=connection_w,
                combined=bool(g.extra_energy or g.extra_power),
            )
            for g in self.airco_groups
        }
        self._counter_parts: dict[str, dict[str, float]] = {}
        """#888: per meter group with more counters the last reading of each counter."""
        self._counter_sum: dict[str, float] = {}
        """#888: per meter group with more counters the sum of their steps since the start."""
        self.excluded: ExcludedLoads | None = (
            ExcludedLoads((a.id, group_loads[g.key]) for g in self.airco_groups for a in g.members) if self.aircos else None
        )
        # OPDRACHT-airco-buitenunit-stroom: meters of several counters that report one outdoor unit.
        self.power_share = PowerShare()
        # Over all large consumers with a meter: also those without a blocked mode (ordinary use).
        self.consumer_groups: list[MeterGroup] = meter_groups(self.consumers)
        self.power_share.fixed = configured_power_pairs(self.consumer_groups, self._devices_of(self.consumer_groups))
        self._power_groups: list[tuple[list[str], str]] = []
        self._apply_power_groups()
        self.excluded_energy: str | None = self.aircos[0].energy_entity if self.aircos else None
        self.excluded_climate: str | None = self.aircos[0].climate_entity if self.aircos else None
        self.airco_meter_units: dict[str, str | None] = {}
        """Per air conditioner the unit of a meter ZEPHYR does not know (W, kW, A, mA only)."""
        self._airco_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.aircos")
        # Measurement of the sets' own use (standby against awake at 0 W; SPEC-meerdere-sets V16).
        self.self_use: Measurement | None = None
        self.self_use_last: dict[str, Any] | None = None
        self._self_use_task: asyncio.Task[None] | None = None
        self._self_use_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.self_use")
        self._twin_checked = -1e9
        self._starts_checked = -1e9
        self._starts_issue = False
        self._twin_drift_logged: dict[Any, float] = {}
        from .small_power import SmallPower

        self.small_power = SmallPower(hass, self, entry.entry_id)
        """OPDRACHT-meting-klein-vermogen: the measurement with one button, and the passive count."""
        self._leftover: dict[str, Any] | None = None
        self.leftover_stopped: list[dict[str, Any]] = []
        """Commands that kept running after a restart in shadow mode and were stopped (diagnostics)."""
        # Solar the sets do not see (panel *Nu*): inverter power sensors, else an estimate from the counter.
        self.solar_power_entities: list[str] = list(options.get(CONF_SOLAR_POWER) or [])
        self.ha_notifications = bool(options.get(CONF_HA_NOTIFICATIONS, True))
        """OPDRACHT-vast-melding-lage-pack: off = no persistent notifications (the panel keeps them)."""
        self.solar_shed_entities: set[str] = set(options.get(CONF_SOLAR_SHED) or [])
        self.solar_energy: list[str] = solar_counter_entities(options)
        self.solar_counter = CounterPower()
        self.zero = ZeroScore()
        self._zero_restored = False
        """Issue #597: the stored day is merged in once per start (not at all after a hand-over)."""
        self.regulation = RegulationLog()
        """The last 10 minutes of the controller (screen Stroom)."""
        """How well the meter stayed at its target today (screen Stroom)."""
        self._zero_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.zero")
        self._watch_reports_until = 0.0
        self._last_logged_ac: list[int] | None = None
        self._last_logged_mode: str | None = None
        self.plan_execution = QuarterActions()
        """Seconds per plan action and reason per quarter, for the cost log (scan #10)."""
        self.handed_over = False
        self.inherited_plan: Any = None
        """The plan of the setup before a reload, until the planner has a new one (scan #11)."""
        self.inherited_until: datetime | None = None
        self.reload_reason: list[str] | None = None
        """The options that asked for a reload (names only), for the log at the hand-over."""
        """This setup took the control over from the previous one (reload, handover.py)."""
        self._adopt(take(hass, entry.entry_id))

    # --- lifecycle ----------------------------------------------------------

    def _adopt(self, handover: Handover | None) -> None:
        """Go on with the engine of the previous setup after a reload: same setpoint, P1, set
        states (``acMode``) and live state, so no 0 W, no relay switch and no wait for the P1."""
        if handover is None:
            return
        if set(handover.writers) != set(self.writers):
            # Other sets than before: start fresh, and the old sets to 0 W if they were live.
            if handover.live:
                self.hass.async_create_background_task(handover.zero(), "zephyr: sets changed at reload, sets to 0 W")
            return
        engine = handover.engine
        engine.abort_probe()  # §2.5: no probe runs on into the new setup
        self._logged_probe_seq = engine.probe_seq  # those are in the log already
        engine.update_settings(self.engine.settings)
        self.engine = engine
        self.user_max_soc = engine.settings.max_soc
        self._previous_mode = engine.mode
        self.p1_watts, self.p1_at = handover.p1_watts, handover.p1_at
        self.p1_gaps.extend(handover.p1_gaps)
        for key, writer in self.writers.items():
            old = handover.writers[key]
            writer.last_props, writer.last_at, writer.limits_before = old.last_props, old.last_at, old.limits_before
            writer.last_limits, writer.limits_at = old.last_limits, old.limits_at
            writer.last_ac_mode, writer.ac_mode_at = old.last_ac_mode, old.ac_mode_at
            writer.recent.extend(old.recent)
            writer.uncertain.extend(old.uncertain)
        self.live_history.extend(handover.live_history)
        if handover.zero_score is not None:
            self.zero = handover.zero_score  # issue #597: the day's score, not restored again
            self._zero_restored = True
        self.shortfalls.update(handover.shortfalls)
        self.charge_ceilings.update(handover.charge_ceilings)
        if handover.set_calibration is not None:
            self.set_calibration_watch = handover.set_calibration
        if handover.plan is not None:
            self.inherited_plan = handover.plan
            self.inherited_until = dt_util.utcnow() + INHERITED_PLAN_FOR
        self.handed_over = True
        if handover.live:
            self.shadow = False
            self.wanted_live = True
            self.live_since = handover.live_since
        LOGGER.info("ZEPHYR took over the running control after the reload (%s)", "live" if handover.live else "shadow mode")

    def _hand_over(self) -> None:
        """Unload for a reload: park the control for the next setup instead of 0 W (handover.py)."""
        live = not self.shadow
        changed = self.reload_reason or ["unknown"]
        if live:
            self.note_live("handover", "reload", changed=changed)
        self._log_event("handover", live=live, changed=changed)
        park(
            self.hass,
            self.entry.entry_id,
            Handover(
                engine=self.engine,
                live=live,
                live_since=self.live_since,
                p1_watts=self.p1_watts,
                p1_at=self.p1_at,
                p1_gaps=list(self.p1_gaps),
                writers=self.writers,
                live_history=list(self.live_history),
                zero=self._all_to_zero,
                plan=self.runtime.planner.outcome if self.runtime.planner is not None else None,
                shortfalls=dict(self.shortfalls),
                charge_ceilings=dict(self.charge_ceilings),
                set_calibration=self.set_calibration_watch,
                zero_score=self.zero,
            ),
        )
        self.shadow = True  # this setup writes nothing more

    @callback
    def _track_peaks(self) -> None:
        """Short peaks left to the grid per local day (PLANNING 1.3), 14 days in memory."""
        today = dt_util.now().date().isoformat()
        kwh, holds = self.engine.peak_kwh, self.engine.grid_filter.holds
        if self._peak_day != today or self._peak_base is None:
            self._peak_day, self._peak_base = today, (kwh, holds)
        base_kwh, base_holds = self._peak_base
        self.peak_days[today] = {"kwh": round(kwh - base_kwh, 4), "holds": holds - base_holds}
        for day in sorted(self.peak_days)[:-14]:
            del self.peak_days[day]

    def apply_options(self, options: Mapping[str, Any]) -> None:
        """Battery limits and zero-meter settings changed without a reload (UI-7)."""
        self.user_max_soc = float(_limits(options).get("max_soc", self.engine.settings.max_soc))
        limits = _limits(options)
        if self.calibration_active or self.force_charge:
            limits["max_soc"] = 100.0
        # The distributor's options too: they used to wait for a restart of ZEPHYR.
        changes = {**limits, **_distributor_options(options), **self._min_power(options)}
        self.engine.update_settings(self.engine.settings.with_changes(**changes))
        self.solar_power_entities = list(options.get(CONF_SOLAR_POWER) or [])
        self.solar_shed_entities = set(options.get(CONF_SOLAR_SHED) or [])
        self.ha_notifications = bool(options.get(CONF_HA_NOTIFICATIONS, True))
        self.configure_peak(options)

    def configure_peak(self, options: Mapping[str, Any]) -> None:
        """OPDRACHT-capaciteitstarief: quarter peak shaving, only with Belgium (Flanders) in the tariffs."""
        tariffs = self.runtime.tariffs
        active = peak_shaving_active(self.hass, options, tariffs.table if tariffs is not None else None)
        self.peak_possible = peak_shaving_possible(self.hass, options, tariffs.table if tariffs is not None else None)
        self.engine.peak.configure(active, _kw(options.get(CONF_PEAK_TARGET)))
        self.peak_month_entity = (options.get(CONF_PEAK_MONTH_ENTITY) or None) if active else None

    def peak_tariff(self) -> dict[str, Any]:
        """The capacity tariff of the chosen grid area (€/kW/year excl. VAT), else the Flemish
        average; with ``eur_per_kw_month`` incl. VAT (OPDRACHT-capaciteitstarief §4, P5b: 6 %)."""
        options = self.runtime.options
        tariffs = self.runtime.tariffs
        area = options.get(CONF_TARIFF_GRID_AREA)
        found = None
        if tariffs is not None and tariffs.table is not None and area:
            found = tariffs.table.capacity_tariff(str(area), dt_util.now().date())
        rate = float(found["eur_per_kw_year"]) if found else PEAK_TARIFF_DEFAULT
        incl = bool(found.get("incl_vat")) if found else False
        per_year = rate if incl else rate * (1 + PEAK_VAT)
        return {
            "eur_per_kw_year": round(rate, 4),
            "incl_vat": incl,
            "source": "grid_area" if found else "default",
            "area": found.get("area") if found else None,
            "eur_per_kw_month": round(per_year / 12, 4),
        }

    def peak_reserve_kwh(self, usable_kwh: float, sets: int) -> tuple[float, str]:
        """kWh the planner keeps for peaks: the setting, else 2 kWh per set (the backtest), at most
        30 % of the usable energy; 0 when peak shaving is off."""
        if not self.engine.peak.enabled:
            return 0.0, "off"
        value = _kw(self.runtime.options.get(CONF_PEAK_RESERVE))
        if self.runtime.options.get(CONF_PEAK_RESERVE) is not None and value is None:
            return 0.0, "user"  # 0 filled in on purpose
        if value is not None:
            return min(value, usable_kwh), "user"
        return self.peak_reserve_auto(usable_kwh, sets), "auto"

    def _peak_reserve_pct(self) -> float:
        """The reserve for peaks as %-points of the capacity above each set's minimum, for the engine
        (normal delivering keeps it, shaving a quarter peak uses it); 0 without peak shaving."""
        if not self.engine.peak.enabled:
            return 0.0
        totals = self.runtime.totals()
        if not totals.capacity_kwh:
            return 0.0
        settings = self.engine.settings
        usable = self.runtime.usable_kwh(settings.min_soc, settings.max_soc)
        kwh, _ = self.peak_reserve_kwh(usable, max(totals.sets_online, 1))
        return round(100 * kwh / totals.capacity_kwh, 1)

    @staticmethod
    def peak_reserve_auto(usable_kwh: float, sets: int) -> float:
        """The automatic reserve for peaks: 2 kWh per set, at most 30 % of the usable charge."""
        return min(PEAK_RESERVE_PER_SET * max(sets, 1), usable_kwh * 0.3)

    def _read_meter_peak(self) -> None:
        """The meter's month peak (kW or W), when a sensor is chosen."""
        if self.peak_month_entity is None:
            return
        state = self.hass.states.get(self.peak_month_entity)
        try:
            value = float(state.state) if state is not None else None
        except (TypeError, ValueError):
            value = None
        if value is not None and state is not None and str(state.attributes.get("unit_of_measurement", "")).lower() == "w":
            value /= 1000
        self.engine.peak.meter_month_peak_kw = value if value is not None and 0 <= value < 100 else None

    async def _restore_peak(self) -> None:
        data = await self._peak_store.async_load()
        if isinstance(data, dict) and self.engine.peak.month is None:
            self.engine.peak.restore(data)

    async def _save_peak(self, _now: datetime | None = None) -> None:
        if self.engine.peak.month is not None:
            await self._peak_store.async_save(self.engine.peak.dump())

    def refresh_min_power(self) -> None:
        """Apply the model's standard again (a set reported its model after the start)."""
        self.engine.update_settings(self.engine.settings.with_changes(**self._min_power(self.runtime.options)))

    def min_power_model(self) -> tuple[int, int, str, tuple[int, int]]:
        """(deliver, charge, source, floor) of the model of set 1 (the set that starts first at low
        demand; MEET-W9 §7.1.4). Several models: the highest standard and floor of them."""
        products = [c.product for c in sorted(self.runtime.coordinators.values(), key=lambda c: c.number)] or [""]
        values = [min_power_of(p) for p in products]
        floors = [min_power_floor(p) for p in products]
        deliver = max(v[0] for v in values)
        charge = max(v[1] for v in values)
        source = "model" if all(v[2] == "model" for v in values) else "default"
        return deliver, charge, source, (max(f[0] for f in floors), max(f[1] for f in floors))

    def _min_power(self, options: Mapping[str, Any]) -> dict[str, Any]:
        """MEET-W9 §7.1: the user's value, else the model's standard; never below the model's floor."""
        deliver, charge, source, floor = self.min_power_model()
        out: dict[str, Any] = {}
        self.min_power_source = {}
        for key, conf, auto, low in (
            ("min_power", CONF_MIN_POWER_DELIVER, deliver, floor[0]),
            ("min_power_charge", CONF_MIN_POWER_CHARGE, charge, floor[1]),
        ):
            value = _total(options.get(conf))
            if value is not None:
                out[key], self.min_power_source[conf] = max(value, low), "user"
            else:
                out[key], self.min_power_source[conf] = auto, source
        margin = options.get(CONF_MIN_POWER_RESTART_MARGIN)
        out["min_power_restart_margin"] = int(float(margin)) if margin is not None else DEFAULT_MIN_POWER_RESTART_MARGIN
        return out

    def min_power_view(self) -> dict[str, Any]:
        """Diagnostics (MEET-W9 §7.1.7): the values used and where they come from."""
        s = self.engine.settings
        deliver, charge, source, floor = self.min_power_model()
        return {
            "deliver_w": s.min_power,
            "charge_w": s.min_for(1),
            "restart_margin_w": s.min_power_restart_margin,
            "source": dict(self.min_power_source),
            "model": {"deliver_w": deliver, "charge_w": charge, "source": source, "floor_w": list(floor)},
        }

    def set_calibration(self, active: bool, rest: bool) -> None:
        """Raise the set's upper SOC limit to 100 % while a calibration is due (one flash write
        each way, cause "calibration"), and hold delivering while the set calibrates at 100 %."""
        self.calibration_rest = rest
        if active == self.calibration_active:
            return
        self.calibration_active = active
        self._full_limit("calibration")
        self._log_event("calibration_on" if active else "calibration_off", max_soc=self.engine.settings.max_soc)

    def set_force_charge(self, on: bool) -> None:
        """OPDRACHT-laden-forceren: the upper SOC limit to 100 % while *Force charging* is on."""
        if on == self.force_charge:
            return
        self.force_charge = on
        self._full_limit("force_charge")

    def _full_limit(self, cause: str) -> None:
        """100 % while a calibration is due or charging is forced, else the user's upper limit."""
        max_soc = 100.0 if self.calibration_active or self.force_charge else self.user_max_soc
        self.engine.limits_cause = cause
        self.engine.update_settings(self.engine.settings.with_changes(max_soc=max_soc))

    def async_start(self) -> Callable[[], None]:
        unsubs: list[Callable[[], None]] = []
        issue_id = "p1_missing"
        if self.p1_pair:
            unsubs.append(async_track_state_change_event(self.hass, list(self.p1_pair), self._on_pair_event))
            unsubs.append(async_track_state_report_event(self.hass, list(self.p1_pair), self._on_pair_event))
            watts = self._pair_watts()
            if watts is not None and not self.handed_over:  # handed over: the engine has the P1
                self._p1_value(watts)
            unsubs.append(self._cancel_pair_pending)
        elif self.p1_entity:
            unsubs.append(async_track_state_change_event(self.hass, [self.p1_entity], self._on_p1_changed))
            unsubs.append(async_track_state_report_event(self.hass, [self.p1_entity], self._on_p1_reported))
            watts = _p1_watts(self.hass.states.get(self.p1_entity))
            if watts is not None and not self.handed_over:  # handed over: the engine has the P1
                self._p1_value(watts)
        if self.excluded is not None:
            watched = self._airco_entities()
            unsubs.append(async_track_state_change_event(self.hass, list(watched), self._on_airco_event))
            for entity, roles in watched.items():
                for airco_id, role in roles:
                    self._airco_state(airco_id, role, self.hass.states.get(entity))
            unsubs.append(async_track_time_interval(self.hass, self._save_aircos, timedelta(minutes=5)))
            self.hass.async_create_task(self._restore_aircos(), "zephyr: restore the air conditioners")
        if self.solar_energy:
            unsubs.append(async_track_state_change_event(self.hass, self.solar_energy, self._on_solar_energy))
            self._solar_energy_total()
        if self.p1_pair or self.p1_entity:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        else:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="p1_missing",
            )
            unsubs.append(lambda: ir.async_delete_issue(self.hass, DOMAIN, issue_id))
        unsubs.append(async_track_time_interval(self.hass, self._on_tick, timedelta(seconds=1)))
        unsubs.append(async_track_time_interval(self.hass, self._save_zero, timedelta(minutes=5)))
        unsubs.append(async_track_time_interval(self.hass, self._save_peak, timedelta(minutes=5)))
        # OPDRACHT-ui-reservering: the highest power per consumer, once a day from the recorder.
        unsubs.append(async_track_time_interval(self.hass, self._refresh_max_power, timedelta(hours=24)))
        unsubs.append(async_call_later(self.hass, 60, self._refresh_max_power))
        if not self.handed_over:
            self.hass.async_create_task(self._restore_peak(), "zephyr: restore the month peaks")
        unsubs.append(self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._on_stop))
        self.hass.async_create_task(self._restore_zero(), "zephyr: restore the zero score")
        self.hass.async_create_task(self._restore_self_use(), "zephyr: restore the own-use measurement")

        async def small_power_setup() -> None:
            unsubs.extend(await self.small_power.async_setup())

        self.hass.async_create_task(small_power_setup(), "zephyr: restore the small-power measurement")
        if not self.handed_over:  # handed over: the engine still has its counters and history
            self.hass.async_create_task(self._restore_writes(), "zephyr: restore the write counters")
        else:
            self._writes_restored = True
        self.hass.async_create_task(self.log_file.async_restore(), "zephyr: restore the log")
        unsubs.append(async_track_time_interval(self.hass, self.log_file.async_flush, FLUSH_EVERY))
        if not self.handed_over:
            self.hass.async_create_task(self._restore_live_history(), "zephyr: restore the live history")
        unsubs.append(async_track_time_interval(self.hass, self._save_writes, timedelta(minutes=5)))

        def save_writes() -> None:
            self.hass.async_create_task(self._save_writes(), "zephyr: save the write counters")

        unsubs.append(save_writes)

        unsubs.append(self.log_file.flush_at_unload)
        self._apply_poll_interval()

        def stop() -> None:
            # First the hand-over or 0 W, so its log line is in the last flush (log_file.py).
            if self.entry.disabled_by is not None:
                if not self.shadow:
                    # Disabled while live: leave the sets at 0 W, not at the last power.
                    self.shadow = True
                    self.note_live("shadow", "disabled")
                    self.hass.async_create_background_task(self._all_to_zero(), "zephyr stop: sets to 0 W")
            else:
                # A reload (or a removal, async_remove_entry writes 0 W then): the next setup goes on.
                self._hand_over()
            for unsub in unsubs:
                unsub()
            # Issue #597: the tick has stopped; keep the day's score and the month peaks (a reload
            # also takes the score along in the hand-over; this is for a restart or a removal).
            self.hass.async_create_task(self._save_zero(), "zephyr: save the zero score")
            self.hass.async_create_task(self._save_peak(), "zephyr: save the month peaks")
            for writer in self.writers.values():
                writer.close()
            if self._test_task is not None and not self._test_task.done():
                self._test_task.cancel()
            if self._self_use_task is not None and not self._self_use_task.done():
                self._self_use_task.cancel()
            task = self.small_power._task
            if task is not None and not task.done():
                self.small_power._stop_reason = "reload"
                task.cancel()

        return stop

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    # --- inputs -----------------------------------------------------------------

    @callback
    def _on_solar_energy(self, _event: Event[EventStateChangedData]) -> None:
        self._solar_energy_total()

    def _solar_energy_total(self) -> None:
        """The total of the solar counters; nothing while one of them is not readable."""
        kwh = solar_counter_total(self.hass, self.solar_energy)
        if kwh is not None:
            self.solar_counter.observe(kwh, time.monotonic())

    def external_solar(self) -> tuple[float | None, bool]:
        """Solar power (W) the sets do not see, and whether it is an estimate from the counter.

        ZEPHYR's own sensors are skipped: the sets' PV is already counted from the sets.
        """
        from homeassistant.helpers import entity_registry as er

        registry = er.async_get(self.hass)
        ids = [e for e in self.solar_power_entities if (entry := registry.async_get(e)) is None or entry.platform != DOMAIN]
        if ids:
            return total([_solar_w(self.hass.states.get(e)) for e in ids]), False
        if self.solar_energy:
            return self.solar_counter.power(time.monotonic()), True
        return None, False

    def external_solar_shed(self) -> float | None:
        """Of the external solar power (W), the part on the shed (inverters chosen as shed). None without one."""
        ids = [e for e in self.solar_power_entities if e in self.solar_shed_entities]
        if not ids:
            return None
        return total([_solar_w(self.hass.states.get(e)) for e in ids])

    def _devices_of(self, groups: list[MeterGroup]) -> dict[str, str | None]:
        from homeassistant.helpers import entity_registry as er

        registry = er.async_get(self.hass)
        out: dict[str, str | None] = {}
        for group in groups:
            if group.power_entity and (entry := registry.async_get(group.power_entity)) is not None:
                out[group.power_entity] = entry.device_id
        return out

    def _apply_power_groups(self) -> None:
        groups = self.power_share.groups()
        if groups == self._power_groups:
            return
        self._power_groups = groups
        if self.excluded is not None:
            members = {g.key: [a.id for a in g.members] for g in self.consumer_groups}
            self.excluded.set_power_groups([[a for key in keys for a in members.get(key, [key])] for keys, _how in groups])
        if groups:
            LOGGER.info("Air conditioners on one outdoor unit: %s", groups)

    def _sample_power_share(self, now: float) -> None:
        """OPDRACHT-airco-buitenunit-stroom: compare the meters (W or A) of all large consumers'
        counters, also those that may run from the battery."""
        # OPDRACHT-gedeelde-meter-vals-positief: only kinds with an outdoor unit, one kind per pair, and
        # only real load as evidence (a Quooker and a waterbed idle at 0 W are not one unit).
        groups = [g for g in self.consumer_groups if g.power_entity and _group_kind(g) in OUTDOOR_KINDS]
        if len(groups) < 2:
            return
        readings: dict[str, float | None] = {}
        floors: dict[str, float] = {}
        kinds: dict[str, str] = {}
        for g in groups:
            state = self.hass.states.get(g.power_entity or "")
            unit = None if state is None else state.attributes.get("unit_of_measurement")
            kind = None if state is None else meter_kind(unit, state.attributes.get("device_class"))
            readings[g.key] = None if kind is None else meter_value(state.state, unit)  # type: ignore[union-attr]
            if kind is not None:
                floors[g.key] = LOAD_FLOOR[kind]
            kinds[g.key] = _group_kind(g)
        self.power_share.observe(now, readings, floors, kinds)
        self._apply_power_groups()

    def power_shared_with(self) -> dict[str, dict[str, Any]]:
        """Per air conditioner the others on the same outdoor unit and how that was found."""
        members = {g.key: [a.id for a in g.members] for g in self.consumer_groups}
        out: dict[str, dict[str, Any]] = {}
        for keys, how in self._power_groups:
            ids = [a for key in keys for a in members.get(key, [key])]
            for airco_id in ids:
                out[airco_id] = {"with": [o for o in ids if o != airco_id], "how": how}
        return out

    def _airco_entities(self) -> dict[str, list[tuple[str, str]]]:
        """Entity → (meter group, role) for every entity of every meter group. The climate of each
        member is its own role ``climate:<id>``; counter and meters belong to the group once."""
        out: dict[str, list[tuple[str, str]]] = {}
        for group in self.airco_groups:
            for role, entity in (
                ("energy", group.energy_entity),
                ("meter", group.power_entity),
                ("voltage", group.voltage_entity),
                *((f"climate:{airco_id}", climate) for airco_id, climate in group.climates),
                # #888: the other counters and power meters of the same consumer.
                *((f"energy:{e}", e) for e in group.extra_energy),
                *((f"extra_power:{e}", e) for e in group.extra_power),
            ):
                if entity:
                    out.setdefault(entity, []).append((group.key, role))
        return out

    @callback
    def _on_airco_event(self, event: Event[EventStateChangedData]) -> None:
        for airco_id, role in self._airco_entities().get(event.data["entity_id"], []):
            self._airco_state(airco_id, role, event.data["new_state"])

    def _airco_state(self, airco_id: str, role: str, state: State | None) -> None:
        source = ""
        if role.startswith("climate:"):
            role, source = "climate", role.removeprefix("climate:")
        elif role.startswith("energy:"):
            role, source = "energy", role.removeprefix("energy:")
        elif role.startswith("extra_power:"):
            role, source = "extra_power", role.removeprefix("extra_power:")
        if self.excluded is None or airco_id not in self.excluded.loads:
            return
        load = self.excluded.loads[airco_id]
        now = time.monotonic()
        away = state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN, "")
        if role == "energy":
            if away:
                return
            assert state is not None
            try:
                kwh = float(state.state)
            except ValueError:
                return
            if state.attributes.get("unit_of_measurement") == UnitOfEnergy.WATT_HOUR:
                kwh /= 1000
            group = next((g for g in self.airco_groups if g.key == airco_id), None)
            if group is not None and group.extra_energy:
                kwh = self._counters_added(group, source or group.energy_entity, kwh)
            load.observe_counter(kwh, now)
        elif role == "extra_power":
            assert source
            if away:
                load.observe_extra(source, None, now)
                return
            assert state is not None
            unit = state.attributes.get("unit_of_measurement")
            if meter_kind(unit, state.attributes.get("device_class")) != "power":
                load.observe_extra(source, None, now)  # only W or kW add up without a power factor
                return
            load.observe_extra(source, meter_value(state.state, unit), now)
        elif role == "climate":
            if away:
                load.observe_climate(None, None, now, source)
                return
            assert state is not None
            action = state.attributes.get("hvac_action")
            load.observe_climate(state.state, None if action is None else str(action), now, source)
        elif role == "meter":
            if away:
                load.observe_meter(None, now)
                return
            assert state is not None
            unit = state.attributes.get("unit_of_measurement")
            kind = meter_kind(unit, state.attributes.get("device_class"))
            load.set_meter(kind)
            if kind is None:
                self.airco_meter_units[airco_id] = None if unit is None else str(unit)
                return
            self.airco_meter_units.pop(airco_id, None)
            load.observe_meter(meter_value(state.state, unit), now)
        elif role == "voltage":
            volts = None if away or state is None else meter_value(state.state, None)
            load.observe_voltage(volts, now)

    def _counters_added(self, group: MeterGroup, entity: str, kwh: float) -> float:
        """#888: the sum of the steps of all counters of a meter group, as one counter. A counter's
        first reading and a reset only set its reference."""
        parts = self._counter_parts.setdefault(group.key, {})
        previous = parts.get(entity)
        parts[entity] = kwh
        if previous is not None and kwh > previous:
            self._counter_sum[group.key] = self._counter_sum.get(group.key, 0.0) + kwh - previous
        return self._counter_sum.get(group.key, 0.0)

    async def _restore_aircos(self) -> None:
        data = await self._airco_store.async_load() or {}
        if self.excluded is None:
            return
        keys = {g.key for g in self.airco_groups}
        for airco_id, value in (data.get("power_factor") or {}).items():
            # Per meter group: the stored value of its first air conditioner.
            load = self.excluded.loads.get(airco_id) if airco_id in keys else None
            if load is not None and isinstance(value, int | float):
                load.power_factor = min(max(float(value), 0.6), 1.0)

    async def _save_aircos(self, _now: datetime | None = None) -> None:
        if self.excluded is None:
            return
        factors = {
            g.key: self.excluded.loads[g.key].power_factor for g in self.airco_groups if g.power_entity and g.key in self.excluded.loads
        }
        if factors:
            await self._airco_store.async_save({"power_factor": factors})

    def airco_meter_kinds(self) -> dict[str, str | None]:
        """Per air conditioner what its meter is: ``power``, ``current``, ``bad_unit`` or None."""
        out: dict[str, str | None] = {}
        for airco in self.aircos:
            if not airco.power_entity:
                out[airco.id] = None
            elif airco.id in self.airco_meter_units:
                out[airco.id] = "bad_unit"
            else:
                state = self.hass.states.get(airco.power_entity)
                unit = None if state is None else state.attributes.get("unit_of_measurement")
                out[airco.id] = meter_kind(unit, None if state is None else state.attributes.get("device_class"))
        return out

    @callback
    def _on_p1_changed(self, event: Event[EventStateChangedData]) -> None:
        self._on_p1(event.data["new_state"])

    @callback
    def _on_p1_reported(self, event: Event[EventStateReportedData]) -> None:
        self._on_p1(event.data["new_state"])

    # Two sensors (import and export, as the DSMR integration gives them). One telegram
    # updates both, one after the other: wait a moment so we see the pair, not half of it.
    PAIR_SETTLE = 0.2

    @callback
    def _on_pair_event(self, _event: Event[Any]) -> None:
        if self._pair_pending is None:
            self._pair_pending = async_call_later(self.hass, self.PAIR_SETTLE, self._on_pair_settled)

    @callback
    def _on_pair_settled(self, _now: datetime) -> None:
        self._pair_pending = None
        watts = self._pair_watts()
        if watts is None:
            return
        self._p1_value(watts)
        self.async_step()

    @callback
    def _cancel_pair_pending(self) -> None:
        if self._pair_pending is not None:
            self._pair_pending()
            self._pair_pending = None

    def _pair_watts(self) -> float | None:
        assert self.p1_pair is not None
        imported = _p1_watts(self.hass.states.get(self.p1_pair[0]))
        exported = _p1_watts(self.hass.states.get(self.p1_pair[1]))
        if imported is None or exported is None:
            return None
        return imported - exported

    @property
    def p1_description(self) -> str | None:
        if self.p1_pair:
            return f"{self.p1_pair[0]} - {self.p1_pair[1]}"
        return self.p1_entity

    @callback
    def _on_p1(self, state: State | None) -> None:
        watts = _p1_watts(state)
        if watts is None:
            # A hiccup (unavailable, unknown): the last value holds until p1_stale_after (§7.1).
            if self._p1_gap_since is None:
                self._p1_gap_since = time.monotonic()
            return
        self._p1_value(watts)
        self.async_step()

    def _p1_value(self, watts: float) -> None:
        now = time.monotonic()
        if self._p1_gap_since is not None:
            self.p1_gaps.append((now, now - self._p1_gap_since))
            self._p1_gap_since = None
        self.p1_watts, self.p1_at = watts, now
        self.engine.p1_reported(now, watts)
        phase_watts = self._phase_watts()
        self.grid_history.add(now, watts, phase_watts)
        if self.three_phases:
            self.phase_suggest.phases(now, phase_watts)

    def _phases(self) -> list[PhaseReading]:
        """Current, power and voltage per phase for the grid guard; one phase: the P1 total."""
        watts = self._phase_watts() if self.three_phases else [self.p1_watts]
        out = []
        for index, (current, voltage) in enumerate(zip(self.current_entities, self.voltage_entities, strict=True)):
            out.append(
                PhaseReading(
                    current=_number(self.hass.states.get(current)) if current else None,
                    power=watts[index] if index < len(watts) else None,
                    voltage=_number(self.hass.states.get(voltage)) if voltage else None,
                )
            )
        return out

    def grid_room(self) -> dict[str, Any]:
        """SPEC-zephyr-control Z4: what other loads (ZEPHYR Control) may still use now.

        ``headroom_w``: W more from the grid within the main fuse, the maximum import and the peak
        target, after the house and the batteries as they are now (ZEPHYR lowers grid charging
        first when it gets tight). ``surplus_w``: solar the house does not use (what goes to the
        grid plus what the batteries charge from it), as battery − grid."""
        engine = self.engine
        grid = self.p1_watts
        battery = sum(v.report.ac_exchange for v in self._views() if v.report is not None and v.online)
        peak = engine.peak
        peak_room = peak.room_w(time.time(), grid) if peak.enabled and grid is not None else None
        total, per_phase = headroom(self._phases(), grid, engine.grid_guard.limit_a, engine.settings.max_grid_import, peak_room)
        return {
            "headroom_w": total,
            "phases_w": per_phase,
            "surplus_w": None if grid is None else round(max(0.0, battery - grid)),
            "grid_w": None if grid is None else round(grid),
            "battery_w": round(battery),
            # The state of charge now, averaged over the batteries by capacity (Control's *battery now*).
            "battery_soc": self.runtime.totals().soc,
            "limits": {
                "fuse_a": engine.grid_guard.fuse_a,
                "margin": engine.grid_guard.margin,
                "max_import_w": engine.settings.max_grid_import,
                "peak_room_w": None if peak_room is None else round(peak_room),
            },
        }

    def _phase_watts(self) -> list[float | None]:
        out: list[float | None] = []
        for power, export in self.phase_entities:
            value = _p1_watts(self.hass.states.get(power)) if power else None
            if value is not None and export:
                back = _p1_watts(self.hass.states.get(export))
                value = None if back is None else value - back
            out.append(value)
        return out

    def p1_gaps_view(self, now: float) -> dict[str, Any]:
        """Short P1 hiccups (invalid state, then a value again), for control.p1_profile."""
        day = [length for at, length in self.p1_gaps if now - at <= 86400]
        return {
            "invalid_1h": len([1 for at, _ in self.p1_gaps if now - at <= 3600]),
            "invalid_24h": len(day),
            "invalid_longest_24h_s": round(max(day), 1) if day else None,
            "invalid_now": self._p1_gap_since is not None,
        }

    @callback
    def _on_tick(self, _now: datetime) -> None:
        self.async_step()  # also when P1 is silent: staleness and timers
        if self._leftover is not None:
            self._check_leftover(time.monotonic())

    # --- live mode (PLAN-M4b §2.2) ---------------------------------------------

    @property
    def deliberate_grid_charge(self) -> bool:
        """ZEPHYR charges from the grid on purpose now (live only): plan, fast charge or reserve."""
        return not self.shadow and self.engine.deliberate_grid_charge

    def on_cost_quarter(self) -> None:
        """OPEN 2.13, shadow mode: price the grid of the closed quarter for the current system and the
        twin (with that quarter's import and export price), and value the battery content."""
        engine = self.engine
        costs = self.runtime.costs
        if engine.twin_summary() is None or costs is None or not costs.current:
            return
        record = costs.current[-1]
        start, buy, sell = record.get("start"), record.get("buy"), record.get("sell")
        tallies = (
            engine.tally_measured.import_wh,
            engine.tally_measured.export_wh,
            engine.tally_virtual.import_wh,
            engine.tally_virtual.export_wh,
        )
        last, self._twin_cost_at = self._twin_cost_at, (start, tallies)
        if last is None or start == last[0] or buy is None or sell is None:
            return  # the first quarter after a start (no tally to compare with), or not a new one
        d = [(now - before) / 1000 for now, before in zip(tallies, last[1], strict=True)]
        engine.add_twin_cost(d[0] * buy - d[1] * sell, d[2] * buy - d[3] * sell)
        day = str(start)[:10]
        buys = [float(r["buy"]) for r in costs.current if str(r.get("start", ""))[:10] == day and r.get("buy") is not None]
        etas = [e for e in (c.eta("out") for c in (self.runtime.energy.counters.sets.values() if self.runtime.energy else [])) if e]
        eta = sum(etas) / len(etas) if etas else TWIN_VALUE_ETA
        engine.twin_content_value = sum(buys) / len(buys) * eta if buys else None

    def _views(self) -> list[SetView]:
        energy = self.runtime.energy
        counters = energy.counters.sets if energy is not None else {}

        def eta(serial: str, direction: str) -> float | None:
            counter = counters.get(serial)
            return counter.eta(direction) if counter is not None else None

        wall = dt_util.utcnow()

        def calibrating(key: str, c: Any) -> bool:
            online = bool(c.data and c.data.online)
            report = c.data.report if online else None
            return self.set_calibration_watch.update(key, report is not None and report.calibrating, wall, report, online)

        views = [
            SetView(
                key=key,
                number=c.number,
                report=c.data.report if c.data else None,
                calibrating=calibrating(key, c),
                online=bool(c.data and c.data.online),
                capacity_kwh=c.data.capacity.capacity_kwh if c.data and c.data.capacity else 0.0,
                phase=c.phase,
                enabled=c.own.use,
                own_max_charge=c.own.max_charge,
                own_max_deliver=c.own.max_deliver,
                own_min_soc=c.own.min_soc,
                own_max_soc=c.own.max_soc,
                fuse_group=c.own.group,
                cap=self.shortfalls[key].cap() if key in self.shortfalls else None,
                charge_ceiling=self.charge_ceilings[key].learned_w() if key in self.charge_ceilings else None,
                deliver_ceiling=self._deliver_ceiling(key),
                eta_charge=eta(c.serial, "in"),
                eta_deliver=eta(c.serial, "out"),
                cycles=self._cycles(c),
            )
            for key, c in self.runtime.coordinators.items()
        ]
        self._log_calibration()
        return views

    def _cycles(self, coordinator: Any) -> float | None:
        """The set's full cycles as its sensor shows them; None without counters."""
        energy = self.runtime.energy
        if energy is None:
            return None
        try:
            from .sensor import _cycles_of

            cycles = _cycles_of(coordinator, self.runtime, energy, self.entry)
        except Exception:  # pragma: no cover - a missing counter must never stop the control
            return None
        return None if cycles is None else cycles.value

    def _log_calibration(self) -> None:
        """OPDRACHT-kalibratie-duur-vastleggen §4: a set's own calibration begins, goes on or ends."""
        events = self.set_calibration_watch.take_events()
        for event, key, details in events:
            c = self.runtime.coordinators.get(key)
            self._log_event(event, set=c.number if c is not None else None, **details)
        if any(e == "set_calibration_start" or e == "set_calibration_end" for e, _, _ in events):
            self.hass.async_create_task(self._save_writes(), "zephyr: save the calibration periods")

    def _excluded_by(self) -> list[list[str]]:
        """[id, kind] of the consumers kept out of the battery now (OPDRACHT-ui-verbruiker-naam-per-soort §2)."""
        if self.excluded is None:
            return []
        return [[a.id, a.kind] for a in self.aircos if a.id in self.excluded.loads and self.excluded.loads[a.id].active()]

    def calibration_periods(self, key: str) -> list[dict[str, Any]]:
        return list(self.set_calibration_watch.periods.get(key, []))

    def _watch_twin(self, now: float) -> None:
        """Shadow mode, every 10 min: the twin drains the sets' own use, and a drifting twin is logged (§A)."""
        if now - self._twin_checked < 600:
            return
        self._twin_checked = now
        costs = self.runtime.costs
        if costs is not None:
            try:
                self.engine.twin_self_use_w = float(costs.self_use_w()[0] or 0.0)
            except Exception:  # never let a missing estimate stop the controller
                LOGGER.debug("Twin: own use not available", exc_info=True)
                self.engine.twin_self_use_w = 0.0
        summary = self.engine.twin_summary() or {}
        for item in summary.get("sets") or []:
            drift = item.get("drift_pct_per_h")
            if drift is not None and abs(drift) > TWIN_DRIFT_LOG and now - self._twin_drift_logged.get(item.get("set"), -1e9) > 3600:
                self._twin_drift_logged[item.get("set")] = now
                self._log_event("twin_drift", set=item.get("set"), drift_pct_per_h=drift)

    def _watch_ac_pv(self, now: float) -> None:
        """OPDRACHT-mix-pv-in-ac-poort (a, c): per Mix the highest AC-coupled solar seen and the
        port; a repair while a port is closed and the plan expects sun now (or the set had AC solar)."""
        if now - self._ac_pv_checked < 60:
            return
        self._ac_pv_checked = now
        closed: list[int] = []
        daylight = self._solar_expected_kw() > 0
        for key, c in self.runtime.coordinators.items():
            report = c.data.report if c.data and c.data.online else None
            if report is None or report.ac_pv_switch is None:
                continue
            seen = self.ac_pv_seen.setdefault(key, {"max_w": 0.0, "at": None, "peak_w": 0.0, "run": []})
            watts = float(report.ac_pv_power or 0.0)
            seen["peak_w"] = max(float(seen.get("peak_w") or 0.0), round(watts))
            # mix-4000 §2: a short peak (a set waking at night: out − in without pack) is no AC
            # solar. It counts when it holds for AC_PV_SEEN_CHECKS checks, while the plan expects sun.
            run: list[float] = seen.setdefault("run", [])
            # 14-12: relative to what the packs do too (a balance error grows with the power).
            pack_w = float(report.charge_power_ac) + float(report.deliver_power_ac)
            if watts >= max(AC_PV_SEEN_W, AC_PV_SEEN_SHARE * pack_w) and daylight:
                run.append(watts)
                del run[:-AC_PV_SEEN_CHECKS]
            else:
                run.clear()
            held = min(run) if len(run) >= AC_PV_SEEN_CHECKS else 0.0
            if held > seen["max_w"]:
                seen["max_w"], seen["at"] = round(held), dt_util.utcnow().isoformat(timespec="seconds")
                self._keep_ac_pv_seen(key, seen["max_w"])
            # OPDRACHT-mix-4000-vermogen-en-meldingen §2: the port is closed by default; only a set
            # with an inverter on it (seen, or said by the user) is worth a repair.
            if not report.ac_pv_switch and self.ac_pv_inverter(key):
                closed.append(c.number)
        if closed and self._solar_expected_kw() > AC_PV_PORT_SOLAR_KW:
            if not self._ac_pv_issue:
                LOGGER.warning("PV-IN AC port closed on set(s) %s while sun is expected", closed)
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                ISSUE_AC_PV_PORT,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_AC_PV_PORT,
                translation_placeholders={"sets": ", ".join(str(n) for n in sorted(closed))},
            )
            self._ac_pv_issue = True
        elif self._ac_pv_issue and not closed:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_AC_PV_PORT)
            self._ac_pv_issue = False

    def ac_pv_inverter(self, key: str) -> bool | None:
        """An inverter on the set's PV-IN AC port: the user's choice, else (automatic) whether AC
        solar of 100 W or more was ever seen (also before a restart). None: not a set with that port."""
        c = self.runtime.coordinators.get(key)
        if c is None:
            return None
        report = c.data.report if c.data is not None else None
        stored = self._ac_pv_stored(c)
        if (report is None or report.ac_pv_switch is None) and stored is None:
            return None
        choice = c.own.ac_pv_inverter
        if choice != "auto":
            return choice == "yes"
        seen = max(float(stored or 0), float(self.ac_pv_seen.get(key, {}).get("max_w") or 0))
        return seen >= AC_PV_SEEN_W

    def _ac_pv_stored(self, c: Any) -> float | None:
        """The AC solar kept in the set: the held value, else an old single reading of at least
        ``AC_PV_SEEN_OLD_TRUST_W`` (a lower one may have been a peak at waking)."""
        if c.subentry_id not in self.entry.subentries:
            return None
        data = self.entry.subentries[c.subentry_id].data
        if data.get(CONF_SET_AC_PV_SEEN) is not None:
            return float(data[CONF_SET_AC_PV_SEEN])
        old = data.get(CONF_SET_AC_PV_SEEN_OLD)
        if old is None:
            return None
        return float(old) if float(old) >= AC_PV_SEEN_OLD_TRUST_W else 0.0

    def _keep_ac_pv_seen(self, key: str, watts: float) -> None:
        """Keep the AC solar seen over a restart: written once when it first reaches 100 W, and
        then only for a clearly higher one (a subentry write is not free)."""
        c = self.runtime.coordinators.get(key)
        if c is None or c.subentry_id not in self.entry.subentries or watts < AC_PV_SEEN_W:
            return
        sub = self.entry.subentries[c.subentry_id]
        stored = float(self._ac_pv_stored(c) or 0)
        if stored >= AC_PV_SEEN_W and watts < stored * 1.5:
            return
        self.runtime.quiet_updates += 1
        if not self.hass.config_entries.async_update_subentry(self.entry, sub, data={**sub.data, CONF_SET_AC_PV_SEEN: round(watts)}):
            self.runtime.quiet_updates -= 1

    def _solar_expected_kw(self) -> float:
        """kW of solar the plan expects in the running quarter (0 without a plan)."""
        planner = self.runtime.planner
        outcome = planner.outcome if planner is not None else None
        if outcome is None or not outcome.slots:
            return 0.0
        now = dt_util.utcnow()
        quarter = now.replace(minute=now.minute - now.minute % 15, second=0, microsecond=0)
        slot = next((s for s in outcome.slots if s.start == quarter), None)
        return 0.0 if slot is None else slot.solar_kwh * 4

    def ac_pv_view(self, key: str) -> dict[str, Any] | None:
        """For the diagnostics: the port, the AC solar now and the highest seen since the start."""
        c = self.runtime.coordinators.get(key)
        report = c.data.report if c is not None and c.data else None
        if report is None or report.ac_pv_switch is None:
            return None
        return {
            "port": "open" if report.ac_pv_switch else "closed",
            "coupling_state": report.ac_coupling_state,
            "ac_pv_w": report.ac_pv_power,
            "pack_w": round(report.pack_power_ac, 1),
            "seen": self.ac_pv_seen.get(key),
            # The trial *let the AC solar through* (d, b): what it does now.
            "outlet": self.ac_pv_outlet_view(key, time.monotonic()),
        }

    def _watch_starts(self, now: float) -> None:
        """OPDRACHT-SPOED-live-800plus-starts §3: a repair issue above 3 failed starts in the last
        hour (all sets together); gone again when it is 3 or fewer."""
        if now - self._starts_checked < 30:
            return
        self._starts_checked = now
        failed = self.engine.distributor.failed_last_hour(now)
        total = sum(failed.values())
        if total > START_FAILURES_ISSUE:
            numbers = sorted(c.number for key, c in self.runtime.coordinators.items() if key in failed)
            if not self._starts_issue:
                LOGGER.warning("%s failed starts of the sets in the last hour", total)
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                ISSUE_START_FAILURES,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_START_FAILURES,
                translation_placeholders={"count": str(total), "sets": ", ".join(str(n) for n in numbers)},
            )
            self._starts_issue = True
        elif self._starts_issue:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_START_FAILURES)
            self._starts_issue = False

    def _watch_shortfalls(self, now: float) -> None:
        """Every new report: does the set do less than its own limit (heat)? Log start and end."""
        s = self.engine.settings
        for key, c in self.runtime.coordinators.items():
            report = c.data.report if c.data and c.data.online else None
            if report is None or self._shortfall_seen.get(key) == report.timestamp:
                continue
            self._shortfall_seen[key] = report.timestamp
            self.phase_suggest.report(key, now, report.ac_exchange)
            watch = self.shortfalls.setdefault(key, ShortfallWatch())
            ceiling = self.charge_ceilings.setdefault(key, ChargeCeiling())
            ceiling.check_packs(packs_signature(p.serial for p in report.packs) if report.packs else None)
            versions = [str(p.firmware) for p in report.packs if p.firmware is not None]
            ceiling.check_firmware(",".join(versions) if versions else None)
            deliver = ceiling.deliver_side()
            learned_before, deliver_before = ceiling.learned_w(), deliver.learned_w()
            watch.set_limit_w = ceiling.reference_w()
            watch.update(sample_from(report, now, dt_util.utcnow().isoformat(timespec="seconds"), s.min_soc, s.max_soc))
            ended = watch.ended
            if ended is not None and ended.direction > 0:
                ceiling.note(
                    dt_util.now().date().isoformat(),
                    ended.sum_w / ended.count if ended.count else None,
                    ended.cause,
                    ended.temp_max[0],
                    ended.pv_max_w,
                )
            elif ended is not None and ended.direction < 0:
                # Delivering: the set's AC output; solar in the set does not limit it.
                deliver.note(
                    dt_util.now().date().isoformat(),
                    ended.sum_w / ended.count if ended.count else None,
                    ended.cause,
                    ended.temp_max[0],
                    0.0,
                )
            ceiling.observe(now, float(report.grid_input_power) if report.input_limit > 0 else 0.0)
            deliver.observe(now, float(report.output_home_power) if report.output_limit > 0 else 0.0)
            for side, before, cap, forgot in (
                ("charge", learned_before, report.charge_max_limit, ceiling),
                ("deliver", deliver_before, report.inverse_max_power, deliver),
            ):
                learned = forgot.learned_w()
                if (learned is None) != (before is None) or (learned is not None and before is not None and abs(learned - before) >= 25):
                    self._log_event(
                        "charge_ceiling",
                        set=c.number,
                        side=side,
                        learned_w=None if learned is None else round(learned),
                        limit_w=cap,
                        forgotten=forgot.forgotten if learned is None else None,
                    )
            for kind, period in (("start", watch.started), ("end", watch.ended)):
                if period is not None:
                    info = period.as_dict()
                    self._log_event(
                        "shortfall",
                        set=c.number,
                        phase=kind,
                        direction=info["direction"],
                        limit_w=info["limit_w"],
                        low_w=info["low_w"],
                        mean_w=info["mean_w"],
                        soc=info["soc_end"],
                        inv_temp_c=info["inv_temp_max_c"],
                        pack_temp_c=info["pack_temp_max_c"],
                        cause=info["cause"],
                    )
            if watch.became_stuck is not None:
                p = watch.became_stuck
                # §2.5: to judge later whether "full battery + start from standby" is the pattern.
                self._log_event(
                    "shortfall",
                    set=c.number,
                    phase="stuck",
                    measured_w=round(p.sum_w / max(p.count, 1)),
                    asked_w=None if p.asked_w is None else round(p.asked_w),
                    soc=report.soc,
                    max_soc=s.max_soc,
                    from_standby=p.from_standby,
                    packs=p.packs_start,
                )
            self._notify_stuck(key, c, watch, report, now)

    STUCK_NOTIFY_S: Final = 600.0

    def _notify_stuck(self, key: str, c: Any, watch: ShortfallWatch, report: Any, now: float) -> None:
        """OPDRACHT-set-hangt-tekort-en-herstart §2.2: after 10 min ``stuck`` a notification in HA;
        it goes away when the period ends (the set does what it is asked again)."""
        p = watch.period
        notification_id = f"{DOMAIN}_stuck_{key}"
        # OPDRACHT-vast-melding-lage-pack: only a set that seems stuck (no known cause such as a near
        # empty pack) gets it, and not when the user turned ZEPHYR's notifications in HA off.
        if p is None or not p.stuck or p.cause in QUIET_CAUSES or not self.ha_notifications:
            if key in self._stuck_notified:
                self._stuck_notified.discard(key)
                persistent_notification.async_dismiss(self.hass, notification_id)
            return
        if key in self._stuck_notified or now - p.start_at < self.STUCK_NOTIFY_S:
            return
        self._stuck_notified.add(key)
        measured = report.output_home_power if p.direction < 0 else report.grid_input_power
        values = {
            "name": c.display_name,
            "min": round((now - p.start_at) / 60),
            "w": round(measured),
            "asked": round(p.asked_w or p.limit_w),
        }
        if text_language(self.hass, self.entry.options).startswith("nl"):
            title = "ZEPHYR: set lijkt vast te zitten"
            text = (
                "{name} {verb} al {min} min {w} W terwijl ZEPHYR {asked} W vraagt. De set lijkt vast te zitten. "
                "Herstart de set: zet hem uit met de knop (6 s ingedrukt houden), wacht 3 minuten en zet hem weer aan."
            ).format(verb="levert" if p.direction < 0 else "laadt", **values)
        else:
            title = "ZEPHYR: set seems stuck"
            text = (
                "{name} has been {verb} {w} W for {min} min while ZEPHYR asks {asked} W. The set seems stuck. "
                "Restart the set: off with the button (6 s), wait 3 minutes, on again."
            ).format(verb="delivering" if p.direction < 0 else "charging", **values)
        persistent_notification.async_create(self.hass, text, title=title, notification_id=notification_id)
        self._log_event("shortfall", set=c.number, phase="notified", **{k: v for k, v in values.items() if k != "name"})

    # --- the step ---------------------------------------------------------------

    @callback
    def async_step(self) -> None:
        now = time.monotonic()
        if self.shadow:
            self._watch_limits_in_shadow(now)
            self._watch_twin(now)
        self._watch_shortfalls(now)
        self._watch_starts(now)
        self._watch_ac_pv(now)
        self.watch_live_offline()
        views = self._views()
        self.energy_room = self._energy_room(views)
        plan_action = None
        plan_idle = False
        hold_buffer = 0.0
        recharge = None
        planner = self.runtime.planner
        if self.engine.mode is Mode.FORECAST and planner is not None:
            plan_action = planner.action_at(dt_util.utcnow())
            plan_idle = plan_action is not None and planner.idle_at(dt_util.utcnow())
            hold_buffer = planner.hold_buffer_at(dt_util.utcnow())
            recharge = planner.recharge_hint_at(dt_util.utcnow())
        self._sample_power_share(now)
        excluded = self.excluded.power(now) if self.excluded is not None else 0.0
        if self.excluded is not None:
            self.engine.aligner.max_w = self.excluded.max_power() or self.engine.aligner.max_w
        self._track_peaks()
        self._read_meter_peak()
        curtail = self.runtime.curtail
        self.engine.count_commands = self.shadow  # live: counted once the set accepted the write
        self.engine.shared_breaker_w = self._read_shared_breaker()
        self.engine.block_rule = self._block_rule()
        self.engine.block_rule_per_set = self._block_rule_per_set()
        self.engine.no_battery_export = self._no_battery_export()
        self.engine.peak_reserve_pct = self._peak_reserve_pct()
        result = self.engine.step(
            now,
            views,
            discharge_blocked=self.calibration_rest,
            plan_action=plan_action,
            excluded_load=excluded,
            export_blocked=curtail.export_blocked if curtail is not None else None,
            phases=self._phases(),
            report_age=self._report_age(now),
            hold_buffer=hold_buffer,
            recharge_hint=recharge,
        )
        self._log_probe()
        if not self.shadow:
            self._check_reports(now)
        if not self.shadow:
            for command in result.commands:
                writer = self.writers.get(command.key)
                if writer is not None:
                    writer.send(self._ac_pv_adjust(command.key, command.props, now), command.kinds)
            self._ac_pv_tick(now)
        if result.mode_finished:
            LOGGER.debug("Fast mode finished, back to %s", self._previous_mode)
            if self._previous_mode is not self.engine.mode:
                self.mode_since = dt_util.utcnow().isoformat()
            self.engine.set_mode(self._previous_mode, now)
        previous = self.result
        self.result = result
        for event in self.engine.aligner.take_events():
            # OPDRACHT-niet-uit-accu-sync-met-p1 §4: a start or stop of the excluded load, its
            # base and how far the meter and the P1 were apart.
            self._log_event(event.pop("event"), **event)
        self.idle_small.add(time.monotonic(), result.reason.code.value == "idle_small", result.grid_power)
        self.plan_execution.add(dt_util.utcnow(), None if plan_action is None else plan_action.value, result.reason.code.value, plan_idle)
        for key, target in result.targets.items():
            coordinator = self.runtime.coordinators.get(key)
            if coordinator is not None:
                coordinator.zephyr_w = target
        self._zero_step(now, result, excluded)
        report = self._report_info(now)
        if result.commands:
            self._watch_reports_until = now + WATCH_REPORTS_FOR
        changed = result.commands or previous is None or (previous.setpoint, previous.reason) != (result.setpoint, result.reason)
        # After a command, also every new report of the sets for a while: how fast they follow.
        watching = now < self._watch_reports_until and report.get("ac") != self._last_logged_ac
        if changed or watching:
            self._last_logged_ac = report.get("ac")
            p1 = None if result.grid_power is None else round(result.grid_power)
            mode = result.mode.value
            log_mode = mode != self._last_logged_mode
            self._last_logged_mode = mode
            commands = [{"set": self.runtime.coordinators[c.key].number, "kind": c.kind, **c.props} for c in result.commands]
            self.log_file.add(
                {
                    "time": dt_util.utcnow().isoformat(timespec="seconds"),
                    # Compact (diagnostics option B, 7-12): the mode only when it changed, no
                    # empty commands, params without what the line already says, report ages
                    # only when old. ``events_from_log`` fills them back in.
                    **({"mode": mode} if log_mode else {}),
                    "p1": p1,
                    "battery": None if result.battery_power is None else round(result.battery_power),
                    **(
                        {
                            "p1_measured": None if result.measured_grid_power is None else round(result.measured_grid_power),
                            "battery_real": round(sum(v.report.ac_exchange for v in views if v.report and v.online)),
                            **(self.engine.twin_alignment(now) or {}),
                            **({"soc_twin": round(soc, 1)} if (soc := self.engine.twin_soc()) is not None else {}),
                        }
                        if self.engine.twin_enabled
                        else {}
                    ),
                    "setpoint": result.setpoint,
                    "reason": result.reason.code.value,
                    **({"reason_params": params} if (params := compact_params(result.reason.params, result.setpoint, p1)) else {}),
                    **({"excluded": round(self.engine.excluded_now)} if self.engine.excluded_now else {}),
                    # OPDRACHT-niet-uit-accu-sync-met-p1 §4: the meter as given next to what was used.
                    **(
                        {"excluded_raw": round(self.engine.excluded_raw)}
                        if self.engine.excluded_raw and round(self.engine.excluded_raw) != round(self.engine.excluded_now)
                        else {}
                    ),
                    **({"excluded_by": self._excluded_by()} if self.engine.excluded_now else {}),
                    **({"commands": commands, "sent": not self.shadow} if commands else {}),
                    **report,
                    **({} if changed else {"report_only": True}),
                }
            )
        for listener in list(self._listeners):
            listener()

    def _report_age(self, now: float) -> float | None:
        """s since the oldest last good read of the sets (for the P1 probe: the sets' side is fresh)."""
        ages = [now - c.health.last_success for c in self.runtime.coordinators.values() if c.health.last_success is not None]
        return max(ages) if ages else None

    def _log_probe(self) -> None:
        """OPDRACHT-p1-stil-in-balans: a probe resolved by this engine in the log, with its result.

        §2.5: probes restored after a restart are counted but not logged again."""
        seq = self.engine.probe_seq
        if seq != self._logged_probe_seq and self.engine._probes:
            self._logged_probe_seq = seq
            extra = {"fixed": True} if self.engine.last_probe_fixed else {}
            self._log_event("p1_probe", result=self.engine._probes[-1][1], step=self.engine.settings.p1_probe_step, **extra)

    def _report_info(self, now: float) -> dict[str, Any]:
        """Per decision: what the sets report on the AC side and how old that is.

        ``report_age_s``: since the last good read; ``content_age_s``: since the report's
        content last changed (a read can bring the same values again). Seen 28-11: the
        reported power stayed for up to 37 s after a command while P1 had already moved.
        """
        grid_in = home_out = 0
        calibrating: list[int] = []
        read_age: float | None = None
        content_age: float | None = None
        for coordinator in self.runtime.coordinators.values():
            data = coordinator.data
            if data is None or data.report is None or not data.online:
                continue
            grid_in += round(data.report.grid_input_power)
            home_out += round(data.report.output_home_power)
            calibrating.append(int(data.report.calibrating))
            if coordinator.health.last_success is not None:
                age = now - coordinator.health.last_success
                read_age = age if read_age is None else max(read_age, age)
            if coordinator.report_changed_at is not None:
                age = now - coordinator.report_changed_at
                content_age = age if content_age is None else max(content_age, age)
        return {
            "ac": [grid_in, home_out],
            # Only when old (diagnostics option B): a fresh report is the normal case.
            **({"report_age_s": round(read_age, 1)} if read_age is not None and read_age >= AGE_LOGGED_S else {}),
            **({"content_age_s": round(content_age, 1)} if content_age is not None and content_age >= AGE_LOGGED_S else {}),
            # socStatus per set, only when one calibrates (6-12: was the set calibrating while stuck?)
            **({"soc_status": calibrating} if any(calibrating) else {}),
        }

    @staticmethod
    def _reported(views: list[SetView], kind: str) -> list[int]:
        """What each online set can do at most (W): its report and its model; 2400 without either. A set
        that reports 0 counts as 0 (blocked by someone else), not as the default. Within the set's own
        maximum (B24), and 0 for a set that is not used (*Set gebruiken* off), as the engine does."""
        out = []
        for v in views:
            if v.report is None or not v.online:
                continue
            if not v.enabled:
                out.append(0)
                continue
            value = v.report.charge_max_limit if kind == "charge" else v.report.inverse_max_power
            limit = round(set_max_power(v.report.product, value, kind))
            own = v.own_max_charge if kind == "charge" else v.own_max_deliver
            if own is not None:
                limit = min(limit, round(own))
            if kind == "charge" and v.charge_ceiling is not None:
                limit = min(limit, round(v.charge_ceiling))  # OPDRACHT-laadmaximum-per-set-leren
            if kind == "deliver" and v.deliver_ceiling is not None:
                limit = min(limit, round(v.deliver_ceiling))
            out.append(limit)
        return out

    def auto_power_parts(self) -> dict[str, list[int]]:
        """The automatic total maximum per direction, as its parts (one per online set)."""
        views = self._views()
        return {"charge": self._reported(views, "charge"), "deliver": self._reported(views, "deliver")}

    def _charge_kw(self, views: list[SetView]) -> float:
        limits = self._reported(views, "charge")
        settings_max = self.engine.settings.max_charge_power
        total = float(sum(limits))
        if settings_max is not None:
            total = min(total, float(settings_max))
        return total / 1000

    def _deliver_kw(self, views: list[SetView]) -> float:
        limits = self._reported(views, "deliver")
        settings_max = self.engine.settings.max_deliver_power
        total = float(sum(limits))
        if settings_max is not None:
            total = min(total, float(settings_max))
        return total / 1000

    async def _refresh_max_power(self, _now: Any = None) -> None:
        """The highest hourly max (W) of every large consumer's power meter over the last 30 days
        (OPDRACHT-ui-reservering: the default power of a reservation)."""
        from . import planner_const

        if "recorder" not in self.hass.config.components:
            return
        ids = {c.id: c.power_entity for c in self.consumers if c.power_entity}
        if not ids:
            return
        end = dt_util.utcnow()
        try:
            found = await planner_const.max_statistics(self.hass, end - timedelta(days=30), end, list(set(ids.values())))
        except Exception as err:  # the recorder is a nice-to-have
            LOGGER.debug("Highest power of the large consumers: %s", err)
            return
        self.consumer_max_w = {cid: round(found[entity]) for cid, entity in ids.items() if entity in found}

    def _deliver_ceiling(self, key: str) -> float | None:
        """OPDRACHT-laadmaximum-per-set-leren: the set's learned delivering maximum."""
        ceiling = self.charge_ceilings.get(key)
        return None if ceiling is None or ceiling.deliver is None else ceiling.deliver.learned_w()

    DEFAULT_ETA: Final = 0.93

    def _energy_room(self, views: list[SetView]) -> dict[str, Any] | None:
        """Issue #572: kWh the online sets can still deliver (above the floor) and take (until the
        ceiling), per set and in total, in the batteries; the AC side with the learned efficiency.
        None when no set reports."""
        sets: dict[str, dict[str, Any]] = {}
        for v in views:
            if not (v.online and v.enabled) or v.report is None or not v.capacity_kwh:
                continue
            bounds = self.engine.soc_bounds(v)
            if bounds is None:
                continue
            floor, ceil = bounds
            available = max(0.0, v.report.soc - floor) / 100 * v.capacity_kwh
            to_full = max(0.0, ceil - v.report.soc) / 100 * v.capacity_kwh
            eta_out, eta_in = v.eta_deliver or self.DEFAULT_ETA, v.eta_charge or self.DEFAULT_ETA
            sets[v.key] = {
                "available_kwh": round(available, 3),
                "to_full_kwh": round(to_full, 3),
                "floor_soc": floor,
                "ceil_soc": ceil,
                "available_ac_kwh": round(available * eta_out, 3),
                "to_full_ac_kwh": round(to_full / max(eta_in, 0.5), 3),
                "capacity_kwh": v.capacity_kwh,
            }
        if not sets:
            return None
        total = {
            k: round(sum(x[k] for x in sets.values()), 3) for k in ("available_kwh", "to_full_kwh", "available_ac_kwh", "to_full_ac_kwh")
        }
        planner = self.runtime.planner
        buffer = planner.buffer if planner is not None else 0.0
        if buffer > 0:
            kept = sum(min(buffer, x["ceil_soc"] - x["floor_soc"]) / 100 * x["capacity_kwh"] for x in sets.values())
            total["above_buffer_kwh"] = round(max(0.0, total["available_kwh"] - kept), 3)
        return {**total, "sets": sets}

    def _no_battery_export(self) -> bool:
        """OPDRACHT-zonnebonus-geen-accu-export-in-tijdvak: the planner's quarter of now says the
        solar bonus (not for the battery) runs. Without a plan: no restriction (no X without one)."""
        planner = self.runtime.planner
        outcome = planner.outcome if planner is not None else None
        if outcome is None or not outcome.slots:
            return False
        now = dt_util.utcnow()
        quarter = now.replace(minute=now.minute - now.minute % 15, second=0, microsecond=0)
        slot = next((s for s in outcome.slots if s.start == quarter), None)
        return bool(slot is not None and slot.no_battery_export)

    def _block_rule(self) -> tuple[str, float] | None:
        """Z8b: the battery rule of the fixed block (``plan_flexible``) running now."""
        flexible = self.runtime.flexible
        if flexible is None or not flexible.requests:
            return None
        from .core.flexible import active_charge_cap_w

        now = dt_util.utcnow()
        return active_charge_cap_w(flexible.active(now), now)

    def _block_rule_per_set(self) -> float | None:
        """OPDRACHT-suggesties S3: the per-set limit of the fixed block running now."""
        flexible = self.runtime.flexible
        if flexible is None or not flexible.requests:
            return None
        from .core.flexible import active_charge_cap_per_set_w

        return active_charge_cap_per_set_w(flexible.active(dt_util.utcnow()), dt_util.utcnow())

    def breaker_consumers(self) -> list[AircoConfig]:
        """Z8d: the large consumers on the sets' breaker (only with a filled-in group fuse); the
        breaker's own current sensors work live only (the planner knows the consumers' blocks)."""
        if self.engine.settings.group_fuse is None:
            return []
        return [c for c in self.consumers if c.sets_breaker and c.power_entity]

    def breaker_appliances(self) -> list[Any]:
        """OPDRACHT-verbruiker-automaat-sets-opslaan §2: the appliances on the sets' breaker (with a
        power sensor; not one merged into a large consumer that is already counted)."""
        manager = self.runtime.appliances
        if self.engine.settings.group_fuse is None or manager is None:
            return []
        counted = {c.power_entity for c in self.breaker_consumers()}
        return [a for a in manager.appliances.values() if a.sets_breaker and a.power_entity and a.power_entity not in counted]

    def _read_shared_breaker(self) -> dict[str, float]:
        """Z8d: per phase the measured W of the consumers on the sets' breaker. A meter without a
        value counts 0 W (and shows as stale)."""
        total: dict[str, float] = {}
        rows: list[dict[str, Any]] = []
        for c in [*self.breaker_consumers(), *self.breaker_appliances()]:
            state = self.hass.states.get(c.power_entity or "")
            unit = None if state is None else state.attributes.get("unit_of_measurement")
            kind = None if state is None else meter_kind(unit, state.attributes.get("device_class"))
            value = None if state is None or kind is None else meter_value(state.state, unit)
            volts = None
            if kind == "current" and c.voltage_entity and (vs := self.hass.states.get(c.voltage_entity)) is not None:
                volts = meter_value(vs.state, None)
            per = shared_breaker_w(c, value or 0.0, kind, volts)
            for phase, w in per.items():
                total[phase] = total.get(phase, 0.0) + w
            rows.append(
                {"id": c.id, "name": c.name, "w": round(sum(per.values())), "phases": breaker_value(c.sets_breaker), "stale": value is None}
            )
        self.shared_breaker_rows = rows
        sensed = self._breaker_sensors_w()
        self.breaker_sensor_w = sensed
        for phase, w in sensed.items():
            total[phase] = max(total.get(phase, 0.0), w)  # the same load seen twice: the larger
        return total

    def _breaker_sensors_w(self) -> dict[str, float]:
        """Z8d: per phase what is on the sets' breaker that is not the sets: the current sensor of
        that phase × 230 V, less the AC power of the sets on that phase (a set with an unknown phase
        is not taken off: careful). A sensor without a value: that phase is left out."""
        if self.engine.settings.group_fuse is None:
            return {}
        options = self.entry.options
        out: dict[str, float] = {}
        views = [v for v in self._views() if v.report is not None]
        for phase, key in zip(("L1", "L2", "L3"), CONF_GROUP_CURRENT, strict=True):
            entity = options.get(key)
            state = self.hass.states.get(entity) if entity else None
            if state is None:
                continue
            amps = meter_value(state.state, state.attributes.get("unit_of_measurement"))
            if amps is None:
                continue
            sets_w = 0.0
            for v in views:
                if v.phase == phase and v.report is not None:
                    sets_w += max(float(v.report.grid_input_power or 0.0), float(v.report.output_home_power or 0.0))
            out[phase] = max(0.0, abs(amps) * NOMINAL_V - sets_w)
        return out

    def shared_breaker_view(self) -> dict[str, Any] | None:
        """Z8d for the panel: the consumers on the sets' breaker and what the sets may still charge
        per phase. None without such consumers or without a group fuse."""
        s = self.engine.settings
        rows = self.shared_breaker_rows
        if s.group_fuse is None or not (self.breaker_consumers() or self.breaker_appliances() or self.breaker_sensor_w):
            return None
        cap = s.group_fuse * NOMINAL_V * s.fuse_margin / 100
        shared = self.engine.shared_breaker_w
        room = {p: round(max(0.0, cap - shared.get(p, 0.0))) for p in ("L1", "L2", "L3")}
        limited = self.sets_charge_cap_kw(shared)
        return {
            "fuse_a": s.group_fuse,
            "margin": s.fuse_margin,
            "cap_w": round(cap),
            "consumers": rows,
            "sensors_w": {p: round(w) for p, w in self.breaker_sensor_w.items()},
            "shared_w": {p: round(w) for p, w in shared.items()},
            "charge_room_w": room,
            "limiting": limited is not None and limited < self.power_limits_kw()[0] - 0.001,
        }

    def sets_charge_cap_kw(self, shared_w: Mapping[str, float]) -> float | None:
        """Z8d: the sets' charge kW (as ``power_limits_kw``) with ``shared_w`` per phase on their
        breaker; None when that changes nothing to look at (no group fuse or nothing shared)."""
        s = self.engine.settings
        if s.group_fuse is None or not any(w > 0 for w in shared_w.values()):
            return None
        views = self._views()
        charge = self._charge_kw(views)
        online = [v for v in views if v.report is not None and v.online]
        if len(online) > 1:
            groups = charge_groups(fuse_groups(online, s.group_fuse, s.fuse_margin), online, shared_w)
            if groups:
                charges = dict(zip((v.key for v in online), self._reported(online, "charge"), strict=True))
                charge = min(charge, sum(within_groups(charges, groups).values()) / 1000)
        else:
            phase = online[0].phase if online else None
            group = s.group_fuse * NOMINAL_V * s.fuse_margin / 100 - shared_on(shared_w, [phase])
            charge = min(charge, max(0.0, group) / 1000)
        return charge

    def charge_kw_per_set(self) -> dict[str, float]:
        """kW each online set in use can charge at most (as ``_reported``), by set key (27-12: the
        planner's charge curve)."""
        views = [v for v in self._views() if v.report is not None and v.online]
        return {v.key: kw / 1000 for v, kw in zip(views, self._reported(views, "charge"), strict=True)}

    def deliver_kw_per_set(self) -> dict[str, float]:
        """kW each online set in use can deliver at most (as ``_reported``), by set key (27-12: the
        planner's deliver curve)."""
        views = [v for v in self._views() if v.report is not None and v.online]
        return {v.key: kw / 1000 for v, kw in zip(views, self._reported(views, "deliver"), strict=True)}

    def power_limits_kw(self) -> tuple[float, float]:
        """(charge, deliver) kW of the online sets within the settings, for the planner."""
        views = self._views()
        charge, deliver = self._charge_kw(views), self._deliver_kw(views)
        s = self.engine.settings
        online = [v for v in views if v.report is not None and v.online]
        if len(online) > 1:
            # The sets' circuits, both directions, as the engine limits them (OPDRACHT-groepszekering-per-fase):
            # per circuit (by phase when nothing is filled in) within its fuse.
            groups = fuse_groups(online, s.group_fuse, s.fuse_margin)
            if groups:
                charges = dict(zip((v.key for v in online), self._reported(online, "charge"), strict=True))
                delivers = dict(zip((v.key for v in online), self._reported(online, "deliver"), strict=True))
                charge = min(charge, sum(within_groups(charges, groups).values()) / 1000)
                deliver = min(deliver, sum(within_groups(delivers, groups).values()) / 1000)
        elif s.group_fuse is not None:
            group = s.group_fuse * NOMINAL_V * s.fuse_margin / 100 / 1000  # one set: only a filled-in group fuse
            charge, deliver = min(charge, group), min(deliver, group)
        return charge, deliver


def _limits(options: Mapping[str, Any]) -> dict[str, Any]:
    defaults = Settings()
    return {
        CONF_MAX_CHARGE_POWER: _total(options.get(CONF_MAX_CHARGE_POWER)),
        CONF_MAX_DELIVER_POWER: _total(options.get(CONF_MAX_DELIVER_POWER)),
        **_solar(options),
        CONF_MAIN_FUSE: main_fuse(options),
        CONF_FUSE_MARGIN: float(options.get(CONF_FUSE_MARGIN, defaults.fuse_margin)),
        CONF_MAX_GRID_IMPORT: _total(options.get(CONF_MAX_GRID_IMPORT)),
        CONF_GROUP_FUSE: _amps(options.get(CONF_GROUP_FUSE)),
        CONF_MIN_SOC: float(options.get(CONF_MIN_SOC, defaults.min_soc)),
        CONF_MAX_SOC: float(options.get(CONF_MAX_SOC, defaults.max_soc)),
        CONF_TARGET_GRID_DELIVER: float(options.get(CONF_TARGET_GRID_DELIVER, defaults.target_grid_deliver)),
        CONF_TARGET_GRID_CHARGE: float(options.get(CONF_TARGET_GRID_CHARGE, defaults.target_grid_charge)),
    }


def _distributor_options(options: Mapping[str, Any]) -> dict[str, Any]:
    """The distributor's options (OPDRACHT-verdeler-opties, -voorkeursset); live, like the limits."""
    preferred = str(options.get(CONF_PREFERRED_SET) or "")
    return {
        CONF_SWAP_KWH: float(options.get(CONF_SWAP_KWH, Settings().swap_kwh)),
        CONF_ALL_SETS_ACTIVE: bool(options.get(CONF_ALL_SETS_ACTIVE, False)),
        CONF_EQUAL_POWER: bool(options.get(CONF_EQUAL_POWER, False)),
        CONF_PREFERRED_SET: int(preferred) if preferred.isdigit() and int(preferred) > 0 else None,
    }


def _solar(options: Mapping[str, Any]) -> dict[str, Any]:
    """The thresholds of charging from solar (OPDRACHT-zonneladen-instelbaar); minimum on-time in minutes."""
    defaults = Settings()
    out: dict[str, Any] = {
        CONF_SOLAR_START_POWER: int(float(options.get(CONF_SOLAR_START_POWER, defaults.solar_start_power))),
        CONF_SOLAR_START_WINDOW: float(options.get(CONF_SOLAR_START_WINDOW, defaults.solar_start_window)),
        CONF_SOLAR_STOP_DELAY: float(options.get(CONF_SOLAR_STOP_DELAY, defaults.solar_stop_delay)),
    }
    minutes = options.get(CONF_SOLAR_MIN_ON)
    out[CONF_SOLAR_MIN_ON] = defaults.solar_min_on if minutes is None else float(minutes) * 60
    return out


def main_fuse(options: Mapping[str, Any]) -> float:
    """The main fuse in A per phase: as filled in, else by the connection (1 × 35 A, 3 × 25 A)."""
    value = _amps(options.get(CONF_MAIN_FUSE))
    if value is not None:
        return value
    return 25.0 if options.get(CONF_GRID_PHASES, GRID_PHASES_ONE) == GRID_PHASES_THREE else 35.0


def _kw(value: Any) -> float | None:
    try:
        kw = float(value)
    except (TypeError, ValueError):
        return None
    return kw if kw > 0 else None


def peak_shaving_active(hass: HomeAssistant, options: Mapping[str, Any], table: Any) -> bool:
    """OPDRACHT-capaciteitstarief: on, and the tariffs are Belgian in Flanders (the region, else the
    grid area's region; neither chosen counts as Flanders). Wallonia and Brussels have no capacity tariff."""
    return bool(options.get(CONF_PEAK_SHAVING)) and peak_shaving_possible(hass, options, table)


def peak_shaving_possible(hass: HomeAssistant, options: Mapping[str, Any], table: Any) -> bool:
    """The tariffs are Belgian in Flanders: the switch can be turned on (OPDRACHT-capaciteitstarief)."""
    from .websocket_api import tariff_country

    if tariff_country(hass, options, table) != "BE":
        return False
    region = options.get(CONF_TARIFF_REGION) or None
    area = options.get(CONF_TARIFF_GRID_AREA)
    if region is None and area and table is not None:
        region = table.grid_area_region(area)
    return region in (None, "VL")


def _amps(value: Any) -> float | None:
    try:
        amps = float(value)
    except (TypeError, ValueError):
        return None
    return amps if amps > 0 else None


def _total(value: Any) -> int | None:
    """A total maximum from the options: None (empty) or 0 = automatic."""
    try:
        watts = int(float(value))
    except (TypeError, ValueError):
        return None
    return watts if watts > 0 else None


PEAK_TARIFF_DEFAULT: Final = 56.0
"""€/kW/year excl. VAT without a chosen grid area: about the Flemish average (VREG 2025)."""
PEAK_VAT: Final = 0.06
"""Belgian VAT on electricity for households, also on the capacity tariff (P5b)."""
PEAK_RESERVE_PER_SET: Final = 2.0
"""kWh per set kept for peaks by default (backtest on Fluvius open data, §11)."""

TWIN_VALUE_ETA: Final = 0.9
"""Efficiency to value the battery content with until the sets have a measured one."""


LIVE_SETTING_KEYS: Final = (CONF_MIN_SOC, CONF_MAX_SOC, CONF_TARGET_GRID_DELIVER, CONF_TARGET_GRID_CHARGE, CONF_SWITCH_COUNT_THRESHOLD)


def settings_from_options(options: Mapping[str, Any]) -> Settings:
    """Settings with the values the user chose in the options."""
    changes: dict[str, Any] = {key: float(options[key]) for key in LIVE_SETTING_KEYS if key in options}
    for key in (CONF_MAX_CHARGE_POWER, CONF_MAX_DELIVER_POWER):
        changes[key] = _total(options.get(key))
    changes.update(_solar(options))
    changes.update(_distributor_options(options))
    changes.update(
        {k: v for k, v in _limits(options).items() if k in (CONF_MAIN_FUSE, CONF_FUSE_MARGIN, CONF_MAX_GRID_IMPORT, CONF_GROUP_FUSE)}
    )
    return Settings().with_changes(**changes)
