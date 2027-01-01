"""ZEPHYR: Home Assistant integration for Zendure home batteries.

Shadow mode by default (ZEPHYR computes what it would do); live control with
``switch.zephyr_control`` (M4b).
"""

from __future__ import annotations

import dataclasses
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers import translation
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .const import (
    CONF_CURTAIL_INVERTERS,
    CONF_GRID_PHASES,
    CONF_LIVE_OFF_AFTER_RESTART,
    CONF_P1_PHASE,
    CONF_P1_PHASE_EXPORT,
    CONF_PLAN_CHARGE_START_COST,
    CONF_PRICE_ALL_IN,
    CONF_PRICE_ENTITY,
    CONF_PRICE_FORECAST_ENTITY,
    CONF_PRICE_FORECAST_SOURCE,
    CONF_SOLAR_ENERGY,
    CONF_TARIFF_MARKUP_EXPORT,
    CONF_TARIFF_MARKUP_IMPORT,
    CONF_TARIFF_SUPPLIER,
    DOMAIN,
    GRID_PHASES_ONE,
    GRID_PHASES_THREE,
    LOGGER,
    OLD_CURTAIL_KEYS,
    OLD_DEFAULT_PLAN_CHARGE_START_COST,
    OLD_SOLAR_ENERGY,
    REMOVED_PRICE_WINDOW_KEYS,
    SUBENTRY_SET,
    TARIFF_OWN,
    installation_model,
)
from .coordinator import SetCoordinator
from .core.totals import CostFlows, Totals, compute_totals, cost_flows, planner_limits

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SELECT,
    Platform.SWITCH,
    Platform.DATETIME,
    Platform.BUTTON,
    Platform.NUMBER,
]

if TYPE_CHECKING:
    from .appliances import ApplianceManager
    from .control import ZephyrControl
    from .cost_recorder import CostRecorder
    from .curtail import CurtailManager
    from .elsewhere import Elsewhere
    from .energy_recorder import EnergyRecorder
    from .pack_recorder import PackRecorder
    from .planner_runner import PlanRunner
    from .prices import CoreNordPool
    from .shadow_store import ShadowStore
    from .solar_recorder import SolarRecorder
    from .stroom_devices import StroomDevices
    from .tariff_provider import TariffProvider
    from .temperature_use import TemperatureUse
    from .vacation import VacationManager


@dataclass(slots=True)
class ZephyrRuntime:
    """Runtime objects of one ZEPHYR installation."""

    coordinators: dict[str, SetCoordinator] = field(default_factory=dict)
    installation_device_id: str | None = None
    """Device id of the installation device: the parent of the set and appliance devices."""
    control: ZephyrControl | None = None
    solar: SolarRecorder | None = None
    costs: CostRecorder | None = None
    tariffs: TariffProvider | None = None
    supplier_ahead: Any = None
    """A supplier's price sensor: its prices ahead (``supplier_prices.SupplierAhead``)."""
    planner: PlanRunner | None = None
    packs: PackRecorder | None = None
    vacation: VacationManager | None = None
    energy: EnergyRecorder | None = None
    curtail: CurtailManager | None = None
    appliances: ApplianceManager | None = None
    flexible: Any = None
    """Flexible loads (``flexible.FlexibleManager``, SPEC-zephyr-control Z2)."""
    boilers: Any = None
    """Water heaters planned as kWh per day (``boiler.BoilerPlanner``)."""
    control_states: Any = None
    """What the loads of ZEPHYR Control do now (``control_loads.ControlStateListener``, Z5)."""
    prices: CoreNordPool | None = None
    """Prices from HA's own Nord Pool integration, when the price sensor is one of its sensors."""
    house: StroomDevices | None = None
    elsewhere: Elsewhere | None = None
    """The same set as a device of another integration (scan #6)."""
    set_meters: Any = None
    export_history: Any = None
    forecast_scores: Any = None
    """VOORSTEL-plan-tegen-werkelijkheid-planner D: the forecast scores per day (``forecast_scores_view``)."""
    """Last year's export per day (``payback_view.ExportHistory``), for the payback time."""
    """OPDRACHT-ac-meter-per-set: an own AC meter per set (``set_meter.SetMeters``)."""
    temperature_use: TemperatureUse | None = None
    """OPDRACHT-verbruikers-temperatuur: consumers whose use follows the outdoor temperature."""
    shadow_store: ShadowStore | None = None
    """Per-set history, events, grid rows and distributor numbers over a reload or restart (M7b)."""
    """Consumers in view on the screen Stroom (plugs of the appliances, airco)."""
    options: dict[str, Any] = field(default_factory=dict)
    """The options in use; a change of only live fields is applied without a reload (UI-7)."""
    quiet_updates: int = 0
    """Subentry updates that only change how a set is shown (name, phase): no reload for those."""
    setup: dict[str, float] = field(default_factory=dict)
    """Seconds per setup step (OPDRACHT-snelle-opstart §6), for the diagnostics."""

    def totals(self) -> Totals:
        return compute_totals((c.snapshot() for c in self.coordinators.values()), time.monotonic())

    def every_set_full(self, full: float) -> bool:
        """Every online set in use is full (``core.totals.every_set_full``); False without a set."""
        from .core.totals import every_set_full

        return bool(every_set_full((c.snapshot() for c in self.coordinators.values()), full))

    def usable_kwh(self, min_soc: float, max_soc: float) -> float:
        """Audit 3.7: the usable charge of the sets between the general limits and their own ones
        (the planner's one battery); with no own limits ``capacity × (max − min)``."""
        snapshots = [c.snapshot() for c in self.coordinators.values()]
        now = time.monotonic()
        capacity = compute_totals(snapshots, now).capacity_kwh or 0.0
        own = planner_limits(snapshots, now, min_soc, max_soc)
        span = own[1] - own[0] if own is not None else max_soc - min_soc
        return capacity * max(span, 0.0) / 100

    def cost_flows(self) -> CostFlows | None:
        """Battery and set-PV flows for the cost log (B44 T0)."""
        return cost_flows((c.snapshot() for c in self.coordinators.values()), time.monotonic())

    def stored_cost(self) -> dict[str, float | None] | None:
        """What the energy in the battery cost (the cost log's pools), with the estimated price per
        kWh out of the battery at the planner's efficiencies (charging × delivering); None without a
        cost log."""
        if self.costs is None:
            return None
        outcome = self.planner.outcome if self.planner is not None else None
        battery = outcome.battery if outcome is not None else None
        if battery is None:
            return self.costs.pools.stored_cost()
        return self.costs.pools.stored_cost(battery.eta_in, battery.eta_out)


type ZephyrConfigEntry = ConfigEntry[ZephyrRuntime]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_TEST_COMMAND = "test_command"
SERVICE_MEASURE_SMALL_POWER = "measure_small_power"
TEST_COMMAND_SCHEMA = vol.Schema(
    {
        vol.Required("power"): vol.All(vol.Coerce(int), vol.Range(min=-4000, max=4000)),
        vol.Optional("duration", default=60): vol.All(vol.Coerce(float), vol.Range(min=1, max=60)),
    }
)

SERVICE_EXPORT_COSTS = "export_costs"
EXPORT_COSTS_SCHEMA = vol.Schema({vol.Optional("start"): cv.date, vol.Optional("end"): cv.date})

SERVICE_REPAIR_DAY = "repair_day"
REPAIR_DAY_SCHEMA = vol.Schema(
    {
        vol.Required("date"): cv.date,
        vol.Optional("counters", default="solar"): vol.In(("solar", "grid", "all")),
        vol.Optional("mode", default="statistics"): vol.In(("statistics", "estimate")),
    }
)

SERVICE_RECALCULATE = "recalculate"
PLAN_AVOID_SCHEMA = vol.Schema(
    {
        vol.Required("load"): vol.All(cv.string, vol.Length(min=1, max=64)),
        vol.Required("power_w"): vol.All(vol.Coerce(float), vol.Range(min=1, max=50000)),
        vol.Optional("max_block_min", default=60): vol.All(vol.Coerce(int), vol.Range(min=15, max=24 * 60)),
        vol.Optional("max_day_min", default=120): vol.All(vol.Coerce(int), vol.Range(min=15, max=24 * 60)),
        vol.Optional("min_gap_min", default=30): vol.All(vol.Coerce(int), vol.Range(min=0, max=24 * 60)),
        vol.Optional("min_saving_eur", default=0.05): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
        vol.Optional("action", default="off"): vol.In(["off", "lower"]),
        vol.Optional("lower_c", default=2.0): vol.All(vol.Coerce(float), vol.Range(min=0, max=10)),
        vol.Optional("earliest"): cv.datetime,
        vol.Optional("deadline"): cv.datetime,
    }
)
"""OPDRACHT-zephyr-api-avoid: the expensive moments a load may be off or lower."""

PLAN_FLEXIBLE_SCHEMA = vol.Schema(
    {
        vol.Required("load"): vol.All(cv.string, vol.Length(min=1, max=64)),
        # Required without ``fixed_blocks`` (checked in the action).
        vol.Optional("energy_kwh"): vol.All(vol.Coerce(float), vol.Range(min=0, max=200)),
        vol.Optional("deadline"): cv.datetime,
        vol.Optional("max_w"): vol.All(vol.Coerce(float), vol.Range(min=0, max=50000)),
        vol.Optional("min_w", default=0): vol.All(vol.Coerce(float), vol.Range(min=0, max=50000)),
        vol.Optional("earliest"): cv.datetime,
        vol.Optional("step_w", default=0): vol.All(vol.Coerce(float), vol.Range(min=0, max=50000)),
        vol.Optional("interruptible", default=True): cv.boolean,
        vol.Optional("min_block_min", default=15): vol.All(vol.Coerce(int), vol.Range(min=15, max=240)),
        vol.Optional("source", default="any"): vol.In(["any", "solar_only"]),
        # IDEE-evcc-plan-in-zephyr Z8: blocks planned by another planner (EVCC); ZEPHYR does not move them.
        vol.Optional("fixed_blocks"): vol.All(
            cv.ensure_list,
            vol.Length(max=192),
            [
                vol.Schema(
                    {
                        vol.Required("start"): cv.datetime,
                        vol.Required("end"): cv.datetime,
                        vol.Required("power_w"): vol.All(vol.Coerce(float), vol.Range(min=0, max=50000)),
                    }
                )
            ],
        ),
        vol.Optional("origin"): vol.All(cv.string, vol.Length(max=32)),
        vol.Optional("consumer"): vol.All(cv.string, vol.Length(max=64)),
        # Z8b: what the batteries do in the fixed blocks.
        vol.Optional("battery"): vol.In(["free", "no_charge", "hold", "limit"]),
        vol.Optional("battery_max_charge_w"): vol.All(vol.Coerce(float), vol.Range(min=0, max=50000)),
        vol.Optional("battery_max_charge_a"): vol.All(vol.Coerce(float), vol.Range(min=0, max=63)),
        # OPDRACHT-suggesties S3: the limit per set in W (no rounding through A).
        vol.Optional("battery_max_charge_w_per_set"): vol.All(vol.Coerce(float), vol.Range(min=0, max=50000)),
    }
)
REGISTER_LOAD_SCHEMA = vol.Schema(
    {
        vol.Required("load"): vol.All(cv.string, vol.Length(min=1, max=64)),
        vol.Required("kind"): vol.In(["airco", "heat_pump", "ev", "quooker", "other"]),
        vol.Required("energy_entity"): cv.entity_id,
        vol.Optional("power_entity"): cv.entity_id,
        vol.Optional("not_from_battery"): cv.boolean,
        vol.Optional("name"): vol.All(cv.string, vol.Length(max=64)),
        # Z8d: on the sets' breaker; "none" clears it.
        vol.Optional("sets_breaker"): vol.In(["none", "L1", "L2", "L3", "all"]),
    }
)
PLAN_APPLIANCE_SCHEMA = vol.Schema(
    {
        vol.Required("appliance"): cv.string,
        vol.Optional("runs", default=1): vol.All(vol.Coerce(int), vol.Range(min=1, max=5)),
        vol.Optional("start_after"): cv.datetime,
        vol.Optional("done_before"): cv.datetime,
        vol.Optional("fixed_start"): cv.datetime,
        # OPDRACHT-apparaat-duur: this run's own duration (the chosen program), in minutes.
        vol.Optional("minutes"): vol.All(vol.Coerce(int), vol.Range(min=1, max=24 * 60)),
        vol.Optional("preview", default=False): cv.boolean,
        vol.Optional("replace", default=False): cv.boolean,
    }
)
SERVICE_RESET_PROFILE = "reset_profile"
RESET_PROFILE_SCHEMA = vol.Schema({vol.Optional("refill", default=True): cv.boolean})
SERVICE_GET_PLAN = "get_plan"
API_VERSION = 1
"""The contract with other integrations (docs/API.md). A new field is no new version; removing or
changing the meaning of one is (with a period in which the old version is still served)."""
API_FEATURES = (
    "get_plan",
    "plan_appliance",
    "clear_appliance",
    "appliance_start_event",
    "plan_flexible",
    "plan_changed_event",
    "grid_headroom",
    "register_load",
    "list_appliances",
    "appliance_plan",
    "appliance_preview",
    "fixed_blocks",
    "plan_feedback",
    "plan_view",
    "fixed_block_battery",
    "fixed_block_release",
    "list_consumers",
    "plan_avoid",
    "appliance_replace",
    "appliance_minutes",
    "add_appliance",
)
"""What this ZEPHYR offers under ``API_VERSION``; new parts of the contract add a feature."""


def _planners(hass: HomeAssistant) -> list[PlanRunner]:
    planners = [
        e.runtime_data.planner
        for e in hass.config_entries.async_loaded_entries(DOMAIN)
        if e.runtime_data.planner is not None and e.runtime_data.planner.enabled
    ]
    if not planners:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_planner")
    return planners


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Actions of ZEPHYR (registered once, act on the loaded installation)."""

    async def test_command(call: ServiceCall) -> None:
        entries = [e for e in hass.config_entries.async_loaded_entries(DOMAIN) if e.runtime_data.control is not None]
        if not entries:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")
        for entry in entries:
            control = entry.runtime_data.control
            assert control is not None
            await control.async_test_command(call.data["power"], call.data["duration"])

    async_register_admin_service(hass, DOMAIN, SERVICE_TEST_COMMAND, test_command, schema=TEST_COMMAND_SCHEMA)

    async def measure_small_power(call: ServiceCall) -> None:
        """OPDRACHT-meting-klein-vermogen: the series of small powers with one call (shadow mode only)."""
        entries = [e for e in hass.config_entries.async_loaded_entries(DOMAIN) if e.runtime_data.control is not None]
        if not entries:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")
        for entry in entries:
            control = entry.runtime_data.control
            assert control is not None
            refused = await control.small_power.async_start()
            if refused:
                first = refused[0]
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key=f"small_power_{first['code']}",
                    translation_placeholders={k: str(v) for k, v in first.items() if k != "code"},
                )

    async_register_admin_service(hass, DOMAIN, SERVICE_MEASURE_SMALL_POWER, measure_small_power)

    async def export_costs(call: ServiceCall) -> ServiceResponse:
        """All stored quarters of the period as CSV in config/zephyr/ (default: this month)."""
        entries = [e for e in hass.config_entries.async_loaded_entries(DOMAIN) if e.runtime_data.costs is not None]
        if not entries:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")
        costs = entries[0].runtime_data.costs
        assert costs is not None
        end: date = call.data.get("end") or costs.period("today")[1]
        start: date = call.data.get("start") or end.replace(day=1)
        if start > end:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="export_period")
        result = await costs.async_export(start, end)
        return {"path": str(result["path"]), "rows": int(result["rows"])}

    async_register_admin_service(
        hass, DOMAIN, SERVICE_EXPORT_COSTS, export_costs, schema=EXPORT_COSTS_SCHEMA, supports_response=SupportsResponse.OPTIONAL
    )

    async def repair_day(call: ServiceCall) -> ServiceResponse:
        """Rebuild the counter values of one day in the cost log (OPDRACHT-teller-dag-corrigeren)."""
        entries = [e for e in hass.config_entries.async_loaded_entries(DOMAIN) if e.runtime_data.costs is not None]
        if not entries:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")
        costs = entries[0].runtime_data.costs
        assert costs is not None
        try:
            result: ServiceResponse = await costs.async_repair_day(call.data["date"], call.data["counters"], call.data["mode"])
        except ValueError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="repair_day", translation_placeholders={"reason": str(err)}
            ) from err
        return result

    async_register_admin_service(
        hass, DOMAIN, SERVICE_REPAIR_DAY, repair_day, schema=REPAIR_DAY_SCHEMA, supports_response=SupportsResponse.OPTIONAL
    )

    async def recalculate(call: ServiceCall) -> None:
        """Make a new plan now (the panel and automations; otherwise every quarter)."""
        for planner in _planners(hass):
            planner.async_request()

    hass.services.async_register(DOMAIN, SERVICE_RECALCULATE, recalculate)

    async def reset_profile(call: ServiceCall) -> ServiceResponse:
        """Forget the learned consumption (PT9); by default fill it again from the recorder."""
        result: dict[str, Any] = {}
        for planner in _planners(hass):
            result = await planner.async_reset_profile(call.data["refill"])
        return result

    async_register_admin_service(
        hass, DOMAIN, SERVICE_RESET_PROFILE, reset_profile, schema=RESET_PROFILE_SCHEMA, supports_response=SupportsResponse.OPTIONAL
    )

    async def get_plan(call: ServiceCall) -> ServiceResponse:
        """The current plan (blocks, quarters, figures) for automations and templates."""
        response: ServiceResponse = _planners(hass)[0].plan_response()
        return response

    hass.services.async_register(DOMAIN, SERVICE_GET_PLAN, get_plan, supports_response=SupportsResponse.ONLY)

    async def get_plan_view(call: ServiceCall) -> ServiceResponse:
        """The panel's card *Prijzen en plan* (feature ``plan_view``): what ``zephyr/plan`` gives,
        through the contract, for ZEPHYR Control's panel (docs/API.md)."""
        response: ServiceResponse = _planners(hass)[0].view()
        return response

    hass.services.async_register(DOMAIN, "get_plan_view", get_plan_view, supports_response=SupportsResponse.ONLY)

    async def get_api(call: ServiceCall) -> ServiceResponse:
        """The contract with other integrations (ZEPHYR Control, docs/API.md): its version and features."""
        from homeassistant.loader import async_get_integration

        integration = await async_get_integration(hass, DOMAIN)
        return {"api_version": API_VERSION, "zephyr_version": str(integration.version), "features": list(API_FEATURES)}

    hass.services.async_register(DOMAIN, "get_api", get_api, supports_response=SupportsResponse.ONLY)

    def _appliance(name: str) -> tuple[Any, Any]:
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            manager = entry.runtime_data.appliances
            if manager is not None and (appliance := manager.by_name(name)) is not None:
                return manager, appliance
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_appliance", translation_placeholders={"name": name})

    async def plan_appliance(call: ServiceCall) -> ServiceResponse:
        """Announce runs of an appliance (B36); the planner advises the best start.

        The answer has per run the chosen start and costs (OPDRACHT-zephyr-api-appliance-plan),
        after the planner placed it. ``preview``: the same answer, nothing stored."""
        manager, appliance = _appliance(call.data["appliance"])
        args = (
            appliance.id,
            call.data.get("runs", 1),
            call.data.get("start_after"),
            call.data.get("done_before"),
            call.data.get("fixed_start"),
            call.data.get("minutes"),
        )
        planner = manager.entry.runtime_data.planner
        replace = bool(call.data.get("replace"))
        if call.data.get("preview"):
            runs = manager.new_runs(*args)
            if planner is None or not await planner.async_preview_appliance(runs, appliance.id if replace else None):
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_planner")
            return {"preview": True, "planned": [manager.run_view(r) for r in runs]}
        added = manager.plan(
            args[0], args[1], start_after=args[2], done_before=args[3], fixed_start=args[4], replace=replace, minutes=args[5]
        )
        if planner is not None:
            await planner.async_wait()
        return {"planned": [manager.run_view(r) for r in added]}

    from .appliances import appliance_entities

    async def get_appliances(call: ServiceCall) -> ServiceResponse:
        """OPDRACHT-zephyr-api-appliances: the planned appliances, by their stable id."""
        out: list[Any] = []
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            manager = entry.runtime_data.appliances
            if manager is not None:
                out.extend(appliance_entities(hass, entry, manager.contract_list()))
        return {"appliances": out}

    hass.services.async_register(DOMAIN, "get_appliances", get_appliances, supports_response=SupportsResponse.ONLY)

    async def add_appliance(call: ServiceCall) -> ServiceResponse:
        """IDEE-apparaat-zonder-vermogenssensor (feature ``add_appliance``): another integration (ZEPHYR
        Control) makes an appliance ZEPHYR can plan per run, without a meter: the kind's profile, or
        the run's kWh and duration it gives. An appliance of that name already there is returned as
        it is (the user's settings stay); the user can change a new one in the panel."""
        from types import MappingProxyType

        from homeassistant.config_entries import ConfigSubentry

        from .const import (
            CONF_APPLIANCE_KIND,
            CONF_APPLIANCE_NAME,
            CONF_APPLIANCE_PLANNABLE,
            CONF_APPLIANCE_RUN_KWH,
            CONF_APPLIANCE_RUN_MINUTES,
            CONF_APPLIANCE_TIME_MODE,
            SUBENTRY_APPLIANCE,
        )

        name = str(call.data["name"]).strip()
        entries = list(hass.config_entries.async_loaded_entries(DOMAIN))
        for entry in entries:
            manager = entry.runtime_data.appliances
            if manager is not None and (found := manager.by_name(name)) is not None:
                return {"appliance_id": found.id, "created": False}
        if not entries or not name:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_appliance", translation_placeholders={"name": name})
        data: dict[str, Any] = {
            CONF_APPLIANCE_NAME: name,
            CONF_APPLIANCE_KIND: call.data["kind"],
            CONF_APPLIANCE_PLANNABLE: True,
            CONF_APPLIANCE_TIME_MODE: "cheapest",
        }
        if call.data.get("run_kwh"):
            data[CONF_APPLIANCE_RUN_KWH] = float(call.data["run_kwh"])
        if call.data.get("run_minutes"):
            data[CONF_APPLIANCE_RUN_MINUTES] = int(call.data["run_minutes"])
        subentry = ConfigSubentry(data=MappingProxyType(data), subentry_type=SUBENTRY_APPLIANCE, title=name, unique_id=None)
        hass.config_entries.async_add_subentry(entries[0], subentry)
        return {"appliance_id": subentry.subentry_id, "created": True}

    from .core.appliances import KINDS

    async_register_admin_service(
        hass,
        DOMAIN,
        "add_appliance",
        add_appliance,
        schema=vol.Schema(
            {
                vol.Required("name"): vol.All(str, vol.Length(min=1, max=60)),
                vol.Optional("kind", default="other"): vol.In(KINDS),
                vol.Optional("run_kwh"): vol.All(vol.Coerce(float), vol.Range(min=0.01, max=20)),
                vol.Optional("run_minutes"): vol.All(vol.Coerce(int), vol.Range(min=1, max=24 * 60)),
            }
        ),
        supports_response=SupportsResponse.ONLY,
    )

    async def get_consumers(call: ServiceCall) -> ServiceResponse:
        """OPDRACHT-zephyr-api-consumers-list: the large consumers, so another integration can see
        what ZEPHYR knows before it registers a load (feature ``list_consumers``)."""
        from .control_loads import contract_consumers

        out: list[Any] = []
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            out.extend(contract_consumers(hass, entry))
        return {"consumers": out}

    hass.services.async_register(DOMAIN, "get_consumers", get_consumers, supports_response=SupportsResponse.ONLY)

    async def clear_appliance(call: ServiceCall) -> None:
        manager, appliance = _appliance(call.data["appliance"])
        manager.clear(appliance.id)

    hass.services.async_register(
        DOMAIN, "plan_appliance", plan_appliance, schema=PLAN_APPLIANCE_SCHEMA, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(DOMAIN, "clear_appliance", clear_appliance, schema=vol.Schema({vol.Required("appliance"): cv.string}))

    def _flexible() -> tuple[Any, Any]:
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            if entry.runtime_data.flexible is not None and entry.runtime_data.planner is not None:
                return entry.runtime_data.flexible, entry.runtime_data.planner
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_planner")

    def _flexible_request(data: Mapping[str, Any], now: datetime) -> Any:
        """The request of ``zephyr.plan_flexible``: flexible (energy, deadline, max_w), or fixed blocks."""
        from .core.flexible import FlexRequest, fixed_energy

        blocks = tuple((dt_util.as_utc(b["start"]), dt_util.as_utc(b["end"]), float(b["power_w"])) for b in data.get("fixed_blocks") or [])
        if any(start >= end for start, end, _ in blocks):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="block_order")
        blocks = tuple(sorted(b for b in blocks if b[2] > 0))
        if not blocks and any(data.get(k) is None for k in ("energy_kwh", "deadline", "max_w")):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="flexible_fields")
        deadline = dt_util.as_utc(data["deadline"]) if data.get("deadline") else max(end for _, end, _ in blocks)
        if blocks:
            deadline = max(deadline, *(end for _, end, _ in blocks))
        if deadline <= now:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="deadline_past")
        min_w = float(data.get("min_w", 0))
        max_w = float(data["max_w"]) if data.get("max_w") is not None else max(w for _, _, w in blocks)
        if min_w > max_w:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="min_above_max")
        req = FlexRequest(
            load=data["load"],
            energy_kwh=0.0,
            deadline=deadline,
            max_w=max_w,
            min_w=min_w,
            earliest=dt_util.as_utc(data["earliest"]) if data.get("earliest") else None,
            step_w=float(data.get("step_w", 0)),
            interruptible=bool(data.get("interruptible", True)),
            min_block_min=int(data.get("min_block_min", 15)),
            source=data.get("source", "any"),
            fixed_blocks=blocks,
            origin=data.get("origin"),
            consumer=_consumer_of(data.get("consumer"), fixed=bool(blocks)),
        )
        energy = float(data["energy_kwh"]) if data.get("energy_kwh") is not None else fixed_energy(req, now, deadline)
        battery, limit_w, per_set_w = _battery_rule(data, fixed=bool(blocks))
        return dataclasses.replace(
            req, energy_kwh=energy, battery=battery, battery_max_charge_w=limit_w, battery_max_charge_w_per_set=per_set_w
        )

    def _battery_rule(data: Mapping[str, Any], *, fixed: bool) -> tuple[str, float | None, float | None]:
        """Z8b: ``battery`` only with fixed blocks; ``limit`` needs W (total), W per set or A (per
        set on its phase: A × 230 V). Per set: each set at most that, the total their sum
        (OPDRACHT-suggesties S3; before, A was turned into one total and one set could take more)."""
        battery = data.get("battery") or "free"
        if battery == "free":
            return "free", None, None
        if not fixed:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="battery_needs_blocks")
        if battery != "limit":
            return battery, None, None
        if data.get("battery_max_charge_w") is not None:
            return battery, float(data["battery_max_charge_w"]), None
        per_set = None
        if data.get("battery_max_charge_w_per_set") is not None:
            per_set = float(data["battery_max_charge_w_per_set"])
        elif data.get("battery_max_charge_a") is not None:
            per_set = float(data["battery_max_charge_a"]) * 230.0
        if per_set is not None:
            sets = 1
            for entry in hass.config_entries.async_loaded_entries(DOMAIN):
                sets = max(1, len(entry.runtime_data.coordinators))
            return battery, per_set * sets, per_set
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="battery_limit_value")

    def _consumer_of(asked: str | None, *, fixed: bool) -> str | None:
        """The large consumer a request is: the one asked, else (fixed blocks: a charge point
        planned by EVCC) the only charge point."""
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            control = entry.runtime_data.control
            consumers = list(control.consumers) if control is not None else []
            if asked:
                return asked if any(c.id == asked for c in consumers) else None
            if not fixed:
                return None
            chargers = [c.id for c in consumers if c.kind == "ev"]
            return chargers[0] if len(chargers) == 1 else None
        return None

    async def plan_flexible(call: ServiceCall) -> ServiceResponse:
        """SPEC-zephyr-control Z2: an amount of energy before a deadline; the answer is its placement."""
        manager, planner = _flexible()
        now = dt_util.utcnow()
        req = _flexible_request(call.data, now)
        manager.request(req)
        await planner.async_wait()
        plan = manager.plans.get(req.load)
        return (
            plan.as_dict()
            if plan is not None
            else {"load": req.load, "blocks": [], "kwh": 0.0, "need_kwh": req.energy_kwh, "cost": 0.0, "reachable": False}
        )

    async def clear_flexible(call: ServiceCall) -> None:
        manager, _planner = _flexible()
        manager.clear(call.data["load"])

    hass.services.async_register(
        DOMAIN, "plan_flexible", plan_flexible, schema=PLAN_FLEXIBLE_SCHEMA, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(DOMAIN, "clear_flexible", clear_flexible, schema=vol.Schema({vol.Required("load"): cv.string}))

    async def plan_avoid(call: ServiceCall) -> ServiceResponse:
        """OPDRACHT-zephyr-api-avoid: the blocks where less use of the load pays, with the battery plan."""
        from .core.avoid import AvoidRequest

        manager, planner = _flexible()
        data = call.data
        earliest = dt_util.as_utc(data["earliest"]) if data.get("earliest") else None
        deadline = dt_util.as_utc(data["deadline"]) if data.get("deadline") else None
        if deadline is not None and deadline <= dt_util.utcnow():
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="deadline_past")
        wish = AvoidRequest(
            load=data["load"],
            power_w=float(data["power_w"]),
            max_block_min=int(data["max_block_min"]),
            max_day_min=int(data["max_day_min"]),
            min_gap_min=int(data["min_gap_min"]),
            min_saving_eur=float(data["min_saving_eur"]),
            action=data["action"],
            lower_c=float(data["lower_c"]),
            earliest=earliest,
            deadline=deadline,
        )
        manager.request_avoid(wish)
        await planner.async_wait()
        view: dict[str, Any] = manager.avoid_view(wish.load)
        return view

    async def clear_avoid(call: ServiceCall) -> None:
        manager, _planner = _flexible()
        manager.clear_avoid(call.data["load"])

    hass.services.async_register(DOMAIN, "plan_avoid", plan_avoid, schema=PLAN_AVOID_SCHEMA, supports_response=SupportsResponse.OPTIONAL)
    hass.services.async_register(DOMAIN, "clear_avoid", clear_avoid, schema=vol.Schema({vol.Required("load"): cv.string}))

    def _entry() -> Any:
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            return entry
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")

    async def register_load(call: ServiceCall) -> ServiceResponse:
        """SPEC-zephyr-control Z5: a device Control drives becomes a large consumer of ZEPHYR."""
        from .control_loads import register_load as register
        from .core.control_loads import LoadRegistration

        nfb = call.data.get("not_from_battery")
        req = LoadRegistration(
            load=call.data["load"],
            kind=call.data["kind"],
            energy_entity=call.data["energy_entity"],
            power_entity=call.data.get("power_entity"),
            not_from_battery=None if nfb is None else bool(nfb),
            name=call.data.get("name"),
            sets_breaker=call.data.get("sets_breaker"),
        )
        return register(hass, _entry(), req)

    async def unregister_load(call: ServiceCall) -> ServiceResponse:
        from .control_loads import unregister_load as unregister

        return unregister(hass, _entry(), call.data["load"])

    async_register_admin_service(
        hass, DOMAIN, "register_load", register_load, schema=REGISTER_LOAD_SCHEMA, supports_response=SupportsResponse.OPTIONAL
    )
    async_register_admin_service(
        hass,
        DOMAIN,
        "unregister_load",
        unregister_load,
        schema=vol.Schema({vol.Required("load"): cv.string}),
        supports_response=SupportsResponse.OPTIONAL,
    )
    from .websocket_api import async_setup as async_setup_websocket

    async_setup_websocket(hass)
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry[Any]) -> bool:
    """1.2: live control stays on after a restart by default (the test-phase setting is turned off once).

    1.4: grid connection (one or three phases), from the per-phase sensors already filled in.

    1.6: the solar production counter becomes a list (``solar_energy_entities``).

    1.7: the curtailed inverter becomes a list (``curtail_inverters``).

    1.3 (P4): energy tax and VAT come from the central table, the solar bonus from the supplier;
    the margins are overrides (empty = the table's value). With a supplier the old margin fields
    (always stored, often 0) are dropped, so the table applies; own tariffs keep theirs."""
    if entry.version > 1:
        return False
    if entry.minor_version < 2:
        options = {**entry.options, CONF_LIVE_OFF_AFTER_RESTART: False}
        hass.config_entries.async_update_entry(entry, options=options, minor_version=2)
    if entry.minor_version < 3:
        options = dict(entry.options)
        for key in ("tariff_energy_tax", "tariff_vat", "tariff_solar_bonus"):
            options.pop(key, None)
        if options.get(CONF_TARIFF_SUPPLIER, TARIFF_OWN) != TARIFF_OWN:
            options.pop(CONF_TARIFF_MARKUP_IMPORT, None)
            options.pop(CONF_TARIFF_MARKUP_EXPORT, None)
        hass.config_entries.async_update_entry(entry, options=options, minor_version=3)
    if entry.minor_version < 4:
        # 1.4: grid connection; who already filled in per-phase sensors has three phases.
        options = dict(entry.options)
        if CONF_GRID_PHASES not in options:
            filled = any(options.get(k) for k in (*CONF_P1_PHASE, *CONF_P1_PHASE_EXPORT))
            options[CONF_GRID_PHASES] = GRID_PHASES_THREE if filled else GRID_PHASES_ONE
        hass.config_entries.async_update_entry(entry, options=options, minor_version=4)
    if entry.minor_version < 5:
        # 1.5 (0.8.152): zero-meter control no longer has a price window or a reserve (1-12).
        options = {k: v for k, v in entry.options.items() if k not in REMOVED_PRICE_WINDOW_KEYS}
        hass.config_entries.async_update_entry(entry, options=options, minor_version=5)
    if entry.minor_version < 6:
        # 1.6 (OPDRACHT-zonteller-meerdere): the solar counter becomes a list of counters.
        options = {k: v for k, v in entry.options.items() if k != OLD_SOLAR_ENERGY}
        old = entry.options.get(OLD_SOLAR_ENERGY)
        if old and CONF_SOLAR_ENERGY not in options:
            options[CONF_SOLAR_ENERGY] = [old] if isinstance(old, str) else list(old)
        hass.config_entries.async_update_entry(entry, options=options, minor_version=6)
    if entry.minor_version < 7:
        # 1.7 (OPDRACHT-afknijpen-meerdere-omvormers): the one switch / limit becomes a list.
        from .core.curtail_inverters import from_legacy

        options = {k: v for k, v in entry.options.items() if k not in OLD_CURTAIL_KEYS}
        if CONF_CURTAIL_INVERTERS not in options:
            items = from_legacy(entry.options)
            if items:
                options[CONF_CURTAIL_INVERTERS] = items
        hass.config_entries.async_update_entry(entry, options=options, minor_version=7)
    if entry.minor_version < 8:
        # 1.8 (OPDRACHT-prijsverwachting-bronkeuze): the forecast source becomes a choice; a chosen
        # sensor keeps working (a DynTarNL sensor there still means DynTarNL).
        from .core.price_forecast import source_from_entity

        options = dict(entry.options)
        options.setdefault(CONF_PRICE_FORECAST_SOURCE, source_from_entity(options.get(CONF_PRICE_FORECAST_ENTITY)))
        hass.config_entries.async_update_entry(entry, options=options, minor_version=8)
    if entry.minor_version < 9:
        # 1.9 (#701): the cost per charge start became €0.01. The HA options window stores every
        # default it shows, so €0.02 stood there for whoever saved it once; as the old default it
        # goes (an own choice of exactly €0.02 is then the new default too).
        options = dict(entry.options)
        if options.get(CONF_PLAN_CHARGE_START_COST) == OLD_DEFAULT_PLAN_CHARGE_START_COST:
            options.pop(CONF_PLAN_CHARGE_START_COST)
        hass.config_entries.async_update_entry(entry, options=options, minor_version=9)
    if entry.minor_version < 10:
        # 1.10: *live control off after a restart* had no place in the panel any more since the Testing
        # group went (8-12); whoever had it on was stuck in shadow mode after every restart. Dropped.
        options = dict(entry.options)
        options.pop(CONF_LIVE_OFF_AFTER_RESTART, None)
        hass.config_entries.async_update_entry(entry, options=options, minor_version=10)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ZephyrConfigEntry) -> bool:
    """Set up ZEPHYR: one reader per set, then the entities."""
    # The installation device must exist before set devices refer to it.
    # Its name is translated (*ZEPHYR Applicatie*); the cache must hold the device texts first.
    await translation.async_get_translations(hass, hass.config.language, "device", {DOMAIN})
    installation = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        translation_key="installation",
        manufacturer="ZEPHYR",
        model=installation_model(hass.config.language),
    )
    # OPDRACHT-ui-verbruikers-een-lijst step 3: once, the large consumers become subentries (same ids).
    from .consumer_store import migrate as migrate_consumers

    migrate_consumers(hass, entry)
    runtime = ZephyrRuntime(options=dict(entry.options))
    runtime.installation_device_id = installation.id
    began = mark = time.monotonic()

    def lap(step: str) -> None:
        """OPDRACHT-snelle-opstart §6: how long each setup step took."""
        nonlocal mark
        now = time.monotonic()
        runtime.setup[step] = round(runtime.setup.get(step, 0.0) + now - mark, 2)
        mark = now

    for subentry in entry.subentries.values():
        if subentry.subentry_type != SUBENTRY_SET:
            continue
        coordinator = SetCoordinator(hass, entry, subentry)
        await coordinator.async_refresh()  # never raises; an unreachable set starts offline
        runtime.coordinators[subentry.subentry_id] = coordinator
    lap("sets")
    from .control import ZephyrControl

    runtime.control = ZephyrControl(hass, entry, runtime)
    from .cost_recorder import CostRecorder
    from .prices import CoreNordPool
    from .tariff_provider import TariffProvider

    runtime.prices = CoreNordPool(
        hass,
        entry.options.get(CONF_PRICE_ENTITY),
        lambda: runtime.planner.async_request("prices") if runtime.planner is not None else None,
    )
    entry.async_on_unload(await runtime.prices.async_start())
    lap("prices")
    runtime.tariffs = TariffProvider(hass, entry.entry_id, dict(entry.options))
    if entry.options.get(CONF_PRICE_ALL_IN):
        from .prices import set_all_in

        entry.async_on_unload(set_all_in(entry.options.get(CONF_PRICE_ENTITY), runtime.tariffs.tariffs_for))
    from .price_sources import async_load_convert, supplier_platform
    from .prices import set_convert

    entry.async_on_unload(await async_load_convert(hass, entry))  # a sensor with VAT or in cents

    def forget_convert() -> None:
        set_convert(entry.options.get(CONF_PRICE_ENTITY), None, None)

    entry.async_on_unload(forget_convert)

    if (platform := supplier_platform(hass, entry.options.get(CONF_PRICE_ENTITY))) is not None:
        # A supplier's all-in sensor (Tibber …): now from the sensor, ahead from Tibber's own prices
        # or EnergyZero (OPDRACHT-prijsbron-all-in-dubbel, new decision).
        from .prices import set_supplier
        from .supplier_prices import SupplierAhead

        runtime.supplier_ahead = SupplierAhead(hass, entry.options[CONF_PRICE_ENTITY], runtime.tariffs.tariffs_for, platform)
        entry.async_on_unload(set_supplier(entry.options[CONF_PRICE_ENTITY], runtime.supplier_ahead))
        entry.async_on_unload(runtime.supplier_ahead.async_start())
    runtime.costs = CostRecorder(hass, entry.entry_id, dict(entry.options), runtime, runtime.tariffs)
    runtime.tariffs.export_since = runtime.costs.export_since  # core 0.14: the solar bonus cap
    runtime.tariffs.export_days = runtime.costs.export_days  # 29-12: an option for no feed-in
    runtime.tariffs.bonus_since = runtime.costs.bonus_since  # core 0.15: the cap in euros
    from .consumer_store import counted_options
    from .planner_runner import PlanRunner

    planner = PlanRunner(hass, entry.entry_id, counted_options(hass, entry), runtime)
    runtime.planner = planner if planner.enabled else None
    from .vacation import VacationManager

    runtime.vacation = VacationManager(hass, entry.entry_id, dict(entry.options))
    entry.async_on_unload(await runtime.vacation.async_start())
    if runtime.planner is not None:
        entry.async_on_unload(
            runtime.vacation.async_add_listener(lambda: runtime.planner.async_request("settings") if runtime.planner is not None else None)
        )
    lap("vacation")
    from .appliances import ApplianceManager

    runtime.appliances = ApplianceManager(hass, entry)
    entry.async_on_unload(
        await runtime.appliances.async_start(runtime.planner.async_request if runtime.planner is not None else lambda: None)
    )
    lap("appliances")
    from .flexible import FlexibleManager

    runtime.flexible = FlexibleManager(hass, entry.entry_id)
    # Z8e: the meter of a load's consumer tells when it is done.
    runtime.flexible.consumers = lambda: list(runtime.control.consumers) if runtime.control is not None else []
    entry.async_on_unload(
        await runtime.flexible.async_start(lambda: runtime.planner.async_request("settings") if runtime.planner is not None else None)
    )
    from .boiler import BoilerPlanner

    runtime.boilers = BoilerPlanner(hass, entry.entry_id, runtime)
    entry.async_on_unload(await runtime.boilers.async_start())
    from .control_loads import ControlStateListener

    runtime.control_states = ControlStateListener(hass)
    entry.async_on_unload(runtime.control_states.async_start())
    from .stroom_devices import StroomDevices

    runtime.house = StroomDevices(hass, entry.entry_id, runtime)
    entry.async_on_unload(await runtime.house.async_start())
    from .energy_recorder import EnergyRecorder

    runtime.energy = EnergyRecorder(hass, entry.entry_id, runtime)
    entry.async_on_unload(await runtime.energy.async_start())
    from .set_meter import CONF_SET_METER, SetMeters

    def _replan_for_meters() -> None:
        if runtime.planner is not None:
            runtime.planner.async_request("settings")

    runtime.set_meters = SetMeters(hass, runtime.coordinators, runtime.control._log_event, entry.entry_id, _replan_for_meters)
    await runtime.set_meters.async_load()
    for key, coordinator in runtime.coordinators.items():
        if coordinator.subentry_id in entry.subentries:
            runtime.set_meters.load(key, entry.subentries[coordinator.subentry_id].data.get(CONF_SET_METER))
    entry.async_on_unload(runtime.set_meters.async_start())
    lap("house")
    entry.runtime_data = runtime
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    from . import foreign

    # Not removed at an unload: made again at the next start, HA would forget an *Ignore*
    # (OPDRACHT-melding-alleen-lezen-elke-herstart); ``check`` removes it once the cause is gone.
    foreign.check(hass, entry.options)
    from .elsewhere import Elsewhere

    runtime.elsewhere = Elsewhere(hass, runtime, entry.entry_id)
    await runtime.elsewhere.async_load()
    entry.async_on_unload(runtime.elsewhere.async_start())
    lap("elsewhere")
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    lap("platforms")
    entry.async_on_unload(runtime.control.async_start())
    from .shadow_store import ShadowStore

    runtime.shadow_store = ShadowStore(hass, entry.entry_id, runtime)
    # A handed-over engine (reload) keeps its own distributor; after a restart it comes from storage.
    # Read back in a task (OPDRACHT-tweeling-drift-dagtotalen §C: 11.8 s of the start-up at one tester).
    # The first save comes only after SAVE_EVERY, long after the restore.
    entry.async_create_task(
        hass, runtime.shadow_store.async_restore(distributor_too=not runtime.control.handed_over), "zephyr: shadow data"
    )
    entry.async_on_unload(runtime.shadow_store.async_start())
    lap("shadow")
    entry.async_on_unload(await runtime.tariffs.async_start())
    entry.async_on_unload(await runtime.costs.async_start())
    entry.async_on_unload(runtime.costs.async_add_listener(runtime.control.on_cost_quarter))
    lap("costs")
    from .price_sources import async_schedule as price_source_checks

    for unsub in price_source_checks(hass, entry):
        entry.async_on_unload(unsub)

    from .curtail import CurtailManager

    runtime.curtail = CurtailManager(hass, dict(entry.options), runtime, entry.entry_id)
    entry.async_on_unload(await runtime.curtail.async_start())
    from .pack_recorder import PackRecorder

    runtime.packs = PackRecorder(hass, entry.entry_id, runtime)
    entry.async_on_unload(await runtime.packs.async_start())
    from .solar_recorder import SolarRecorder

    runtime.solar = SolarRecorder(hass, entry.entry_id, dict(entry.options))

    def sets_solar() -> float | None:
        costs, energy = runtime.costs, runtime.energy
        if costs is None or energy is None or not costs.solar_from_sets():
            return None
        return float(energy.counters.totals.get("solar") or 0.0)

    runtime.solar.sets_total = sets_solar

    def sets_energy() -> float | None:
        energy = runtime.energy
        if energy is None:
            return None
        value = energy.counters.totals.get("solar")
        return None if value is None else float(value)

    runtime.solar.sets_energy = sets_energy
    if runtime.solar.enabled:
        entry.async_on_unload(await runtime.solar.async_start())
    from .temperature_use import TemperatureUse

    runtime.temperature_use = TemperatureUse(hass, entry.entry_id, counted_options(hass, entry), runtime)
    if runtime.temperature_use.enabled:
        entry.async_on_unload(await runtime.temperature_use.async_start())
    lap("recorders")
    if runtime.planner is not None:
        entry.async_on_unload(await runtime.planner.async_start())
    lap("planner")
    from .panel import async_register_panel

    await async_register_panel(hass, entry.entry_id)
    lap("panel")
    runtime.setup["total"] = round(time.monotonic() - began, 2)
    LOGGER.debug("Setup took %.1f s: %s", runtime.setup["total"], runtime.setup)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ZephyrConfigEntry) -> bool:
    from .panel import async_remove_panel

    async_remove_panel(hass, entry.entry_id, final=entry.disabled_by is not None)
    if entry.runtime_data.shadow_store is not None:
        await entry.runtime_data.shadow_store.async_save()
    if entry.runtime_data.costs is not None:
        await entry.runtime_data.costs.async_save()
    if entry.runtime_data.appliances is not None:
        await entry.runtime_data.appliances.async_flush()  # the scanned plugs (OPDRACHT-snelle-opstart §3)
    if entry.runtime_data.planner is not None:
        await entry.runtime_data.planner.async_flush()  # not on a delayed timer (release test)
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ZephyrConfigEntry) -> None:
    from .handover import take
    from .panel import async_remove_panel

    handover = take(hass, entry.entry_id)
    if handover is not None and handover.live:
        # Removed while live: the unload parked the control for a reload; the sets go to 0 W now.
        await handover.zero()

    async_remove_panel(hass, entry.entry_id, final=True)
    # Removed for good: ZEPHYR's repairs go too (an unload keeps them, so HA keeps an *Ignore*).
    registry = ir.async_get(hass)
    for domain, issue_id in list(registry.issues):
        if domain == DOMAIN:
            ir.async_delete_issue(hass, DOMAIN, issue_id)


async def _async_options_updated(hass: HomeAssistant, entry: ZephyrConfigEntry) -> None:
    """Apply settings live; reload only for sources or anything that is not a known live setting (SPEC-ui §3.4)."""
    from .settings_schema import BY_KEY

    runtime = entry.runtime_data
    new = dict(entry.options)
    changed = {k for k in set(new) | set(runtime.options) if new.get(k) != runtime.options.get(k)}
    if not changed and runtime.quiet_updates > 0:
        # Name or phase of a set from the panel (zephyr/sets/update): applied already.
        runtime.quiet_updates -= 1
        return
    from .const import CONF_TARIFF_OPTIONS

    live_extra = {CONF_TARIFF_OPTIONS}  # core 0.16: the supplier's options, applied live
    if not changed or any(k not in live_extra and (k not in BY_KEY or BY_KEY[k].reload) for k in changed):
        # No option changed (a set was added or renamed) or a source changed: start again.
        # The running control is handed over (handover.py); the log keeps why.
        if runtime.control is not None:
            runtime.control.reload_reason = sorted(changed) or ["sets"]
        await hass.config_entries.async_reload(entry.entry_id)
        return
    runtime.options = new
    from . import foreign

    foreign.check(hass, new)
    if runtime.control is not None:
        runtime.control.apply_options(new)
    if runtime.tariffs is not None:
        runtime.tariffs.apply_options(new)
        if runtime.costs is not None:
            # #886: the fixed contract to compare with changed: the stored quarters again.
            entry.async_create_background_task(hass, runtime.costs.async_fill_compare(), "zephyr: the fixed contract to compare with")
    if runtime.planner is not None:
        runtime.planner.apply_options(new)
