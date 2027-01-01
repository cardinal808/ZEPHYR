"""Sensors: per set and totals (read-only in M2)."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    MATCH_ALL,
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_utc_time_change
from homeassistant.util import dt as dt_util

from . import ZephyrConfigEntry, ZephyrRuntime
from .const import CONF_SET_CYCLES_BEFORE, DOMAIN, LOGGER
from .control import ZephyrControl
from .coordinator import SetCoordinator, SetData
from .core.cycles import Cycles, set_cycles, total_cycles
from .core.engine import Action, Mode, ReasonCode
from .core.forecast_plan import ACTION_KEYS, PlanOutcome, PlanState, reason
from .core.models import PackReport, SetStatus
from .core.record_throttle import PowerThrottle, RssiThrottle, SlowThrottle
from .core.totals import Totals, pack_power
from .cost_recorder import CostRecorder
from .energy_recorder import EnergyRecorder
from .entity import (
    InstallationIds,
    ZephyrApplianceEntity,
    ZephyrControlEntity,
    ZephyrFlexibleEntity,
    ZephyrSetEntity,
    ZephyrTotalEntity,
    installation_device,
)
from .language import text_language
from .planner_runner import PlanRunner

StateValue = float | int | str | None


# Quality scale ``parallel-updates``: no limit. The entities only read from the coordinators.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class ZephyrSetSensorDescription(SensorEntityDescription):
    value_fn: Callable[[SetData], StateValue]


@dataclass(frozen=True, kw_only=True)
class ZephyrTotalSensorDescription(SensorEntityDescription):
    value_fn: Callable[[Totals], StateValue]


def _r(fn: Callable[[SetData], StateValue]) -> Callable[[SetData], StateValue]:
    """Guard against a missing report."""

    def wrapped(data: SetData) -> StateValue:
        return fn(data) if data.report is not None else None

    return wrapped


SET_SENSORS: tuple[ZephyrSetSensorDescription, ...] = (
    ZephyrSetSensorDescription(
        key="state_of_charge",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_r(lambda d: d.report.soc if d.report else None),
    ),
    ZephyrSetSensorDescription(
        key="power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=_r(lambda d: d.report.battery_power_ac if d.report else None),
    ),
    ZephyrSetSensorDescription(
        # #781: what goes into (+) or out of (−) the packs, as ``energy_charged`` / ``_discharged``
        # count it; with DC solar ``power`` (the AC exchange) stays ~0 while the packs charge.
        key="pack_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=_r(lambda d: pack_power(d.report) if d.report else None),
    ),
    ZephyrSetSensorDescription(
        key="charge_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,  # recorder: ``power`` (+ charging / − delivering) is enough
        value_fn=_r(lambda d: max(d.report.battery_power_ac, 0.0) if d.report else None),
    ),
    ZephyrSetSensorDescription(
        key="discharge_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,  # recorder: ``power`` (+ charging / − delivering) is enough
        value_fn=_r(lambda d: max(-d.report.battery_power_ac, 0.0) if d.report else None),
    ),
    ZephyrSetSensorDescription(
        key="solar_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=_r(lambda d: d.report.solar_power if d.report else None),
    ),
    ZephyrSetSensorDescription(
        key="status",
        device_class=SensorDeviceClass.ENUM,
        options=[s.value for s in SetStatus],
        value_fn=lambda d: d.status.value,
    ),
    ZephyrSetSensorDescription(
        key="capacity",
        device_class=SensorDeviceClass.ENERGY_STORAGE,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=lambda d: d.capacity.capacity_kwh if d.capacity else None,
    ),
    ZephyrSetSensorDescription(
        key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_r(lambda d: d.report.max_pack_temperature if d.report else None),
    ),
    # OPDRACHT-sensor-omvormertemperatuur: the inverter itself (hyperTmp), as the panel shows it.
    ZephyrSetSensorDescription(
        key="inverter_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_r(lambda d: d.report.enclosure_temperature if d.report else None),
    ),
    ZephyrSetSensorDescription(
        key="offgrid_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        entity_registry_enabled_default=False,
        value_fn=_r(lambda d: d.report.offgrid_power if d.report else None),
    ),
    ZephyrSetSensorDescription(
        key="device_min_soc",
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=_r(lambda d: d.report.min_soc if d.report else None),
    ),
    ZephyrSetSensorDescription(
        key="device_max_soc",
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=_r(lambda d: d.report.max_soc if d.report else None),
    ),
    ZephyrSetSensorDescription(
        key="rssi",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=_r(lambda d: d.report.rssi if d.report else None),
    ),
)

TOTAL_SENSORS: tuple[ZephyrTotalSensorDescription, ...] = (
    ZephyrTotalSensorDescription(
        key="state_of_charge",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda t: t.soc,
    ),
    ZephyrTotalSensorDescription(
        key="energy_stored",
        device_class=SensorDeviceClass.ENERGY_STORAGE,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda t: t.energy_kwh,
    ),
    ZephyrTotalSensorDescription(
        key="capacity",
        device_class=SensorDeviceClass.ENERGY_STORAGE,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=lambda t: t.capacity_kwh,
    ),
    ZephyrTotalSensorDescription(
        key="power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda t: t.power,
    ),
    ZephyrTotalSensorDescription(
        key="pack_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda t: t.pack_power,
    ),
    ZephyrTotalSensorDescription(
        key="charge_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda t: t.charge_power,
    ),
    ZephyrTotalSensorDescription(
        key="discharge_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda t: t.discharge_power,
    ),
    ZephyrTotalSensorDescription(
        key="solar_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda t: t.solar_power,
    ),
    ZephyrTotalSensorDescription(key="sets_online", state_class=SensorStateClass.MEASUREMENT, value_fn=lambda t: t.sets_online),
)


AC_SOLAR_SENSOR: Final = ZephyrSetSensorDescription(
    key="ac_solar_power",
    device_class=SensorDeviceClass.POWER,
    native_unit_of_measurement=UnitOfPower.WATT,
    state_class=SensorStateClass.MEASUREMENT,
    suggested_display_precision=0,
    value_fn=_r(lambda d: d.report.ac_pv_power if d.report else None),
)
"""OPDRACHT-sensor-ac-zon-mix: the estimated W of an inverter on a Mix's PV-IN AC port, from the set's
balance (``ac_pv_power``). Not measured, and not in ``solar_power`` (the set's own DC solar): it
passes through the set. Only for a set that has the port."""


def _has_ac_pv_port(coordinator: SetCoordinator) -> bool:
    report = coordinator.data.report if coordinator.data is not None else None
    return report is not None and report.ac_pv_switch is not None


async def async_setup_entry(hass: HomeAssistant, entry: ZephyrConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    runtime = entry.runtime_data
    async_add_entities(ZephyrTotalSensor(runtime, entry, d) for d in TOTAL_SENSORS)
    assert runtime.control is not None
    async_add_entities(ZephyrControlSensor(runtime, entry, d) for d in CONTROL_SENSORS)
    from .peak_entities import ZephyrMonthPeakSensor, ZephyrQuarterPeakSensor, peak_possible

    if peak_possible(runtime):  # OPDRACHT-capaciteitstarief: only in Flanders
        async_add_entities([ZephyrQuarterPeakSensor(runtime, entry), ZephyrMonthPeakSensor(runtime, entry)])
    if runtime.planner is not None:
        async_add_entities(ZephyrPlanSensor(runtime.planner, entry, d) for d in PLAN_SENSORS)
    if runtime.costs is not None:
        async_add_entities(
            ZephyrCostSensor(runtime.costs, entry, kind, period) for kind in ("costs", "savings", *SPLIT_KINDS) for period in COST_PERIODS
        )
        async_add_entities([ZephyrPlanCheckSensor(runtime.costs, entry)])
        from .forecast_scores_view import PRICE_SOURCES

        async_add_entities(ZephyrForecastScoreSensor(runtime, entry, kind) for kind in (*PRICE_SOURCES, "solar", "load"))
        async_add_entities(ZephyrStoredCostSensor(runtime, entry, key) for key in STORED_COST_KEYS)
    energy = runtime.energy
    if energy is not None:
        with_solar = any(
            c.data is not None and c.data.report is not None and c.data.report.solar_power_inputs for c in runtime.coordinators.values()
        )
        async_add_entities(ZephyrEnergyTotalSensor(energy, entry, key) for key in ENERGY_TOTALS if key != "solar" or with_solar)
        async_add_entities([ZephyrCyclesTotalSensor(runtime, energy, entry)])
    appliances = runtime.appliances
    if appliances is not None:
        for appliance in appliances.appliances.values():
            async_add_entities(
                [
                    ZephyrAppliancePlannedSensor(appliances, appliance, entry, "planned", "sensor"),
                    ZephyrApplianceBestStartSensor(appliances, appliance, entry, "best_start", "sensor"),
                ],
                config_subentry_id=appliance.id,
            )
    single = len(runtime.coordinators) == 1
    if not single:
        _enable_per_set_power(hass, runtime)
    for subentry_id, coordinator in runtime.coordinators.items():
        try:
            if energy is not None:
                report = coordinator.data.report if coordinator.data is not None else None
                async_add_entities(
                    (
                        ZephyrSetEnergySensor(coordinator, entry, energy, counter)
                        for counter in ENERGY_SET_SENSORS
                        if counter != "solar" or (report is not None and report.solar_power_inputs)
                    ),
                    config_subentry_id=subentry_id,
                )
            if energy is not None:
                async_add_entities([ZephyrSetCyclesSensor(coordinator, entry, runtime, energy)], config_subentry_id=subentry_id)
            _add_pack_sensors(coordinator, entry, async_add_entities, subentry_id)
            async_add_entities(
                [
                    *(ZephyrSetSensor(coordinator, entry, d, single) for d in SET_SENSORS),
                    *([ZephyrSetSensor(coordinator, entry, AC_SOLAR_SENSOR, single)] if _has_ac_pv_port(coordinator) else []),
                    ZephyrSetSetpointSensor(coordinator, entry, runtime.control, single),
                    ZephyrSetRoomSensor(coordinator, entry, runtime.control, "energy_available"),
                    ZephyrSetRoomSensor(coordinator, entry, runtime.control, "energy_to_full"),
                    ZephyrSetCounterSensor(coordinator, entry, runtime.control, "write_count"),
                    ZephyrSetCounterSensor(coordinator, entry, runtime.control, "switch_count"),
                    ZephyrSetCounterSensor(coordinator, entry, runtime.control, "status_switch_count"),
                ],
                config_subentry_id=subentry_id,
            )
        except Exception:
            LOGGER.exception("Sensors of set %s could not be added", coordinator.number)
    _flexible_entities(runtime, entry, async_add_entities)


def _flexible_entities(runtime: ZephyrRuntime, entry: ZephyrConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """SPEC-zephyr-control Z3: per flexible load the power its plan has now (also for new loads)."""
    flexible = runtime.flexible
    if flexible is None:
        return

    def add(load: str) -> None:
        async_add_entities([ZephyrFlexiblePowerSensor(runtime, entry, load)])

    for load in list(flexible.requests):
        add(load)
    entry.async_on_unload(flexible.async_on_new_load(add))

    def add_feedback(load: str) -> None:
        async_add_entities([ZephyrPlanFeedbackSensor(runtime, entry, load)])

    entry.async_on_unload(flexible.async_on_new_fixed_load(add_feedback))


class ZephyrFlexiblePowerSensor(ZephyrFlexibleEntity, SensorEntity):
    """W the plan has for the flexible load in this quarter (0: not now)."""

    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"blocks"})  # audit #19: a new plan every quarter

    def __init__(self, runtime: ZephyrRuntime, entry: ZephyrConfigEntry, load: str) -> None:
        super().__init__(runtime, entry, load, "target_power", "sensor")

    @property
    def native_value(self) -> float:
        return round(self._flexible.power_now(self._load))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        plan = self._flexible.plans.get(self._load)
        request = self._flexible.requests.get(self._load)
        return {
            "blocks": plan.blocks() if plan is not None else [],
            "kwh": round(plan.kwh, 3) if plan is not None else 0.0,
            "need_kwh": request.energy_kwh if request is not None else 0.0,
            "reachable": plan.reachable if plan is not None else False,
            "deadline": request.deadline.isoformat() if request is not None else None,
        } | self._control_attributes()


class ZephyrPlanFeedbackSensor(ZephyrFlexibleEntity, SensorEntity):
    """IDEE-evcc-plan-in-zephyr Z9: € a fixed plan of another planner costs more than ZEPHYR's own
    choice for the same kWh (0: not cheaper, or less than ``SAVING_SHOW_EUR``), with the cheaper
    blocks and the conflicts with the grid limit."""

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_native_unit_of_measurement = "EUR"
    _attr_suggested_display_precision = 2
    _unrecorded_attributes = frozenset({"best", "conflicts"})

    def __init__(self, runtime: ZephyrRuntime, entry: ZephyrConfigEntry, load: str) -> None:
        super().__init__(runtime, entry, load, "plan_feedback", "sensor")

    def _data(self) -> dict[str, Any] | None:
        plan = self._flexible.plans.get(self._load)
        return plan.feedback() if plan is not None and plan.fixed else None

    @property
    def native_value(self) -> float | None:
        data = self._data()
        if data is None:
            return None
        return data["saving"] if data["best"] is not None else 0.0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self._data() or {}
        return {
            "cost": data.get("cost"),
            "solar_kwh": data.get("solar_kwh"),
            "best": data.get("best"),
            "conflicts": data.get("conflicts", []),
        }


POWER_KEYS = frozenset(
    {
        "power",
        "ac_solar_power",
        "pack_power",
        "charge_power",
        "discharge_power",
        "solar_power",
        "offgrid_power",
        "setpoint",
        "grid_power",
        "grid_headroom",
        "solar_surplus",
    }
)
"""Recorder §2.3: these write a new state only by the rules of ``PowerThrottle``."""
PER_SET_SINGLE_OFF = frozenset({"power", "pack_power", "charge_power", "discharge_power", "setpoint"})
"""Recorder §2.5: with one set these duplicate the total: diagnostic and off by default."""


def _enable_per_set_power(hass: HomeAssistant, runtime: Any) -> list[str]:
    """OPDRACHT-set1-vermogenssensor-uit: with one set ZEPHYR turned the set's power sensors off
    (§2.5); a second set came later, so the first set's stay off and its *RTE (set)* and standby
    have no statistics. With two or more sets: on again, but only those ZEPHYR turned off itself
    (``disabled_by`` integration), never one the user turned off. HA reloads the entry for them."""
    registry = er.async_get(hass)
    enabled: list[str] = []
    for coordinator in runtime.coordinators.values():
        for key in PER_SET_SINGLE_OFF:
            entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{coordinator.serial}_{key}")
            entry = registry.async_get(entity_id) if entity_id else None
            if entry is not None and entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION:
                registry.async_update_entity(entry.entity_id, disabled_by=None)
                enabled.append(entry.entity_id)
    if enabled:
        LOGGER.info("More than one set: the per-set power sensors turned on again (%s)", len(enabled))
    return enabled


class ZephyrSetSensor(ZephyrSetEntity, SensorEntity):
    entity_description: ZephyrSetSensorDescription

    def __init__(
        self, coordinator: SetCoordinator, entry: ZephyrConfigEntry, description: ZephyrSetSensorDescription, single: bool = False
    ) -> None:
        super().__init__(coordinator, entry, description.key, "sensor")
        self.entity_description = description
        key = description.key
        self._throttle = PowerThrottle() if key in POWER_KEYS else None
        self._rssi = RssiThrottle() if key == "rssi" else None
        self._rssi_value: float | None = None
        self._was_available: bool | None = None
        if single and key in PER_SET_SINGLE_OFF:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
            self._attr_entity_registry_enabled_default = False

    @callback
    def _handle_coordinator_update(self) -> None:
        now = time.monotonic()
        data = self.coordinator.data
        value = self.entity_description.value_fn(data) if data is not None else None
        if self.available != self._was_available:
            # Online/offline always shows at once, whatever the throttle says.
            self._was_available = self.available
            if self._throttle is not None:
                self._throttle.written(None if value is None else float(value), now)
            super()._handle_coordinator_update()
            return
        if self._rssi is not None:
            write, self._rssi_value = self._rssi.value(None if value is None else float(value), now)
            if write:
                self.async_write_ha_state()
            return
        if self._throttle is not None and not self._throttle.should_write(None if value is None else float(value), now):
            return
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        if self.entity_description.key == "status":
            return self.coordinator.data is not None  # status shows "offline" itself
        return super().available

    @property
    def native_value(self) -> StateValue:
        if self._rssi is not None:
            return None if self._rssi_value is None else round(self._rssi_value)
        data = self.coordinator.data
        return self.entity_description.value_fn(data) if data is not None else None


class ZephyrTotalSensor(ZephyrTotalEntity, SensorEntity):
    entity_description: ZephyrTotalSensorDescription

    def __init__(self, runtime: ZephyrRuntime, entry: ZephyrConfigEntry, description: ZephyrTotalSensorDescription) -> None:
        super().__init__(runtime, entry, description.key, "sensor")
        self.entity_description = description
        self._throttle = PowerThrottle() if description.key in POWER_KEYS else None

    @callback
    def _handle_update(self) -> None:
        if self._throttle is not None:
            value = self.entity_description.value_fn(self._runtime.totals())
            if not self._throttle.should_write(None if value is None else float(value), time.monotonic()):
                return
        super()._handle_update()

    @property
    def native_value(self) -> StateValue:
        return self.entity_description.value_fn(self._runtime.totals())


# --- control loop (M3: shadow mode) ---------------------------------------------


@dataclass(frozen=True, kw_only=True)
class ZephyrControlSensorDescription(SensorEntityDescription):
    value_fn: Callable[[ZephyrControl], StateValue]
    attrs_fn: Callable[[ZephyrControl], dict[str, Any] | None] = lambda c: None


def _language(control: ZephyrControl) -> str:
    return text_language(control.hass, control.entry.options)


def _runner_language(runner: Any) -> str:
    entry = runner.hass.config_entries.async_get_entry(runner.entry_id)
    return text_language(runner.hass, entry.options if entry is not None else {})


def _room(c: ZephyrControl, key: str) -> float | None:
    room = c.energy_room
    return None if room is None else room.get(key)


CONTROL_SENSORS: tuple[ZephyrControlSensorDescription, ...] = (
    # Issue #572: what the batteries can still deliver (above the minimum) and take (until the maximum).
    ZephyrControlSensorDescription(
        key="energy_available",
        device_class=SensorDeviceClass.ENERGY_STORAGE,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda c: _room(c, "available_kwh"),
        attrs_fn=lambda c: {k: _room(c, k) for k in ("above_buffer_kwh", "available_ac_kwh") if _room(c, k) is not None},
    ),
    ZephyrControlSensorDescription(
        key="energy_to_full",
        device_class=SensorDeviceClass.ENERGY_STORAGE,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda c: _room(c, "to_full_kwh"),
        attrs_fn=lambda c: {k: _room(c, k) for k in ("to_full_ac_kwh",) if _room(c, k) is not None},
    ),
    # SPEC-zephyr-control Z4: what other loads may still use now (ZEPHYR Control, docs/API.md).
    ZephyrControlSensorDescription(
        key="grid_headroom",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda c: c.grid_room()["headroom_w"],
        attrs_fn=lambda c: {k: v for k, v in c.grid_room().items() if k in ("phases_w", "grid_w", "battery_w", "battery_soc", "limits")},
    ),
    ZephyrControlSensorDescription(
        key="solar_surplus",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda c: c.grid_room()["surplus_w"],
    ),
    ZephyrControlSensorDescription(
        key="setpoint",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda c: c.result.setpoint if c.result else None,
    ),
    ZephyrControlSensorDescription(
        key="grid_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        # A copy of the user's own P1 sensor, which the recorder keeps already (recorder §2.1).
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda c: c.result.grid_power if c.result else None,
    ),
    ZephyrControlSensorDescription(
        key="action",
        device_class=SensorDeviceClass.ENUM,
        options=[a.value for a in Action],
        value_fn=lambda c: c.result.action.value if c.result else None,
    ),
    ZephyrControlSensorDescription(
        key="reason",
        # Recorder §2.2: the state is the code (a new state only when the decision changes); the
        # text with its numbers is an attribute that is not recorded.
        device_class=SensorDeviceClass.ENUM,
        options=[code.value for code in ReasonCode],
        value_fn=lambda c: c.result.reason.code.value if c.result else None,
        attrs_fn=lambda c: {"text": c.result.reason.text(_language(c)), "params": dict(c.result.reason.params)} if c.result else None,
    ),
    ZephyrControlSensorDescription(
        key="control",
        device_class=SensorDeviceClass.ENUM,
        options=["shadow", "active"],
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: "shadow" if c.shadow else "active",
    ),
)


class ZephyrControlSensor(ZephyrControlEntity, SensorEntity):
    entity_description: ZephyrControlSensorDescription
    _unrecorded_attributes = frozenset({"text", "params", "phases_w", "grid_w", "battery_w", "battery_soc", "limits"})

    def __init__(self, runtime: ZephyrRuntime, entry: ZephyrConfigEntry, description: ZephyrControlSensorDescription) -> None:
        super().__init__(runtime, entry, description.key, "sensor")
        self.entity_description = description
        self._throttle = PowerThrottle() if description.key in POWER_KEYS else None

    @callback
    def _handle_update(self) -> None:
        if self._throttle is not None:
            value = self.entity_description.value_fn(self._control)
            if not self._throttle.should_write(None if value is None else float(value), time.monotonic()):
                return
        super()._handle_update()

    def _fingerprint(self) -> object:
        # The reason: a new state only when the code changes, not with every number in its text;
        # and when the language of the text changes (OPDRACHT-taal-instelling).
        if self.entity_description.key == "reason":
            return (self.state, _language(self._control))
        return super()._fingerprint()

    @property
    def native_value(self) -> StateValue:
        return self.entity_description.value_fn(self._control)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        return self.entity_description.attrs_fn(self._control)


class ZephyrSetSetpointSensor(ZephyrSetEntity, SensorEntity):
    """What ZEPHYR would command this set (in shadow mode not sent)."""

    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: SetCoordinator, entry: ZephyrConfigEntry, control: ZephyrControl, single: bool = False) -> None:
        super().__init__(coordinator, entry, "setpoint", "sensor")
        self._control = control
        self._throttle = PowerThrottle()
        self._was_available: bool | None = None
        if single:  # recorder §2.5: the same as sensor.zephyr_setpoint
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
            self._attr_entity_registry_enabled_default = False

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._control.async_add_listener(self._on_control))

    @callback
    def _handle_coordinator_update(self) -> None:
        """The control loop decides when to write, not the set's report; only online/offline is written at once."""
        if self.available != self._was_available:
            self._was_available = self.available
            self.async_write_ha_state()

    @callback
    def _on_control(self) -> None:
        value = self._value()
        if value != self._attr_native_value and self._throttle.should_write(None if value is None else float(value), time.monotonic()):
            self.async_write_ha_state()

    def _value(self) -> int | None:
        result = self._control.result
        return result.targets.get(self.coordinator.subentry_id) if result else None

    @property
    def native_value(self) -> int | None:
        self._attr_native_value = self._value()
        return self._attr_native_value


class ZephyrSetRoomSensor(ZephyrSetEntity, SensorEntity):
    """Issue #572: kWh this set can still deliver (``energy_available``) or take (``energy_to_full``),
    between the SOC limits that apply to it (attributes ``floor_soc``, ``ceil_soc``)."""

    _attr_device_class = SensorDeviceClass.ENERGY_STORAGE
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator: SetCoordinator, entry: ZephyrConfigEntry, control: ZephyrControl, key: str) -> None:
        super().__init__(coordinator, entry, key, "sensor")
        self._control = control
        self._field = "available" if key == "energy_available" else "to_full"
        self._written: tuple[Any, Any] | None = None
        """The value and attributes last written: a control update writes only on a change."""

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._control.async_add_listener(self._on_control))

    def _set(self) -> dict[str, Any] | None:
        room = self._control.energy_room
        return None if room is None else room["sets"].get(self.coordinator.subentry_id)

    @callback
    def _on_control(self) -> None:
        # The comparison was with ``_attr_native_value``, which ``native_value`` had just set:
        # never a change, so the value only followed the next set report (flaky #572 test).
        if (self.native_value, self.extra_state_attributes) != self._written:
            self.async_write_ha_state()

    @callback
    def async_write_ha_state(self) -> None:
        self._written = (self.native_value, self.extra_state_attributes)
        super().async_write_ha_state()

    @property
    def native_value(self) -> float | None:
        data = self._set()
        self._attr_native_value = None if data is None else data[f"{self._field}_kwh"]
        return self._attr_native_value

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        data = self._set()
        if data is None:
            return None
        return {"floor_soc": data["floor_soc"], "ceil_soc": data["ceil_soc"], f"{self._field}_ac_kwh": data[f"{self._field}_ac_kwh"]}


class ZephyrSetCounterSensor(ZephyrSetEntity, SensorEntity):
    """Writes (RAM + flash) of this set over the last 24 hours (B33), or its switches today.

    In shadow mode the writes are what ZEPHYR would send. ``switch_count``: how often the set went
    charging or delivering today, by its measured power (OPDRACHT-schakelingen-op-vermogen; the
    number to compare with other solutions). ``status_switch_count``: the changes of what the set
    reports today (``acStatus``, else packState), kept to watch.
    """

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset(
        {"ram_1h", "ram_24h", "flash_1h", "flash_24h", "skipped_1h", "skipped_24h", "flash_paused", "relay_1h", "relay_24h", "sent"}
        | {"last_24h", "to_charge", "to_deliver", "commanded", "commanded_24h", "status_switches_24h", "full_idle_24h", "source"}
        | {f"flash_{cause}_24h" for cause in ("standby", "soc_limits", "startup", "grid_reverse", "test")}
    )

    def __init__(self, coordinator: SetCoordinator, entry: ZephyrConfigEntry, control: ZephyrControl, key: str) -> None:
        super().__init__(coordinator, entry, key, "sensor")
        self._control = control
        self._key = key
        self._throttle = SlowThrottle()  # recorder §2.6: at most once per 5 min
        self._was_available: bool | None = None

    @callback
    def _handle_coordinator_update(self) -> None:
        """Only the control loop, through the throttle, writes; online/offline at once."""
        if self.available != self._was_available:
            self._was_available = self.available
            self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._control.async_add_listener(self._on_control))

    def _counts(self) -> dict[str, Any]:
        return self._control.engine.counters(time.monotonic()).get(self.coordinator.subentry_id, {})

    @callback
    def _on_control(self) -> None:
        value = self._value(self._counts())
        if value != self._attr_native_value and self._throttle.should_write(value, time.monotonic()):
            self.async_write_ha_state()

    def _value(self, counts: dict[str, Any]) -> int | None:
        if self._key == "write_count":
            return int(counts.get("ram_24h", 0)) + int(counts.get("flash_24h", 0))
        if self._key == "status_switch_count":
            return counts.get("status_switches_today")  # None (unknown) before the set reported a status
        return counts.get("power_switches_today")  # None (unknown) before the first report

    @property
    def native_value(self) -> int | None:
        self._attr_native_value = self._value(self._counts())
        return self._attr_native_value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        counts = self._counts()
        if self._key == "write_count":
            keys: tuple[str, ...] = ("ram_1h", "ram_24h", "flash_1h", "flash_24h", "skipped_1h", "skipped_24h", "flash_paused")
            causes = {k: v for k, v in counts.items() if k.startswith("flash_") and k.endswith("_24h") and k != "flash_24h"}
            return {k: counts.get(k, 0) for k in keys} | causes | {"sent": not self._control.shadow}
        if self._key == "status_switch_count":
            return {
                "source": counts.get("status_source"),
                "last_24h": counts.get("status_switches_24h"),
                "full_idle_24h": counts.get("relay_full_idle_24h"),
            }
        by_dir: Any = counts.get("power_switches_by_dir_today") or {}
        return {
            "source": "power",
            "last_24h": counts.get("power_switches_24h"),
            "to_charge": by_dir.get("to_charge", 0),
            "to_deliver": by_dir.get("to_deliver", 0),
            "commanded": counts.get("power_switches_commanded_today", 0),
            "commanded_24h": counts.get("relay_commanded_24h", 0),
            "status_switches_24h": counts.get("status_switches_24h"),
        }


COST_PERIODS = ("today", "month", "year")
SPLIT_KINDS: Final = {
    "costs_no_battery": "cost_no_battery",
    "savings_trade": "savings_trade",
    "savings_solar_via_battery": "savings_solar_via_battery",
}
"""26-12: the split of the summary as sensors of their own (in the statistics): the costs without
a battery, and the battery's saving split in trade and stored solar used later."""


class ZephyrCostSensor(InstallationIds, SensorEntity):
    """Costs or savings of today, this month or this year (B38). € incl. VAT, without fixed costs."""

    _unrecorded_attributes = frozenset({MATCH_ALL})  # recorder §2.8: the summary changes every quarter

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_native_unit_of_measurement = "EUR"
    _attr_state_class = SensorStateClass.TOTAL
    _attr_suggested_display_precision = 2

    def __init__(self, costs: CostRecorder, entry: ZephyrConfigEntry, kind: str, period: str) -> None:
        self._costs = costs
        self._kind = kind
        self._period = period
        key = f"{kind}_{period}"
        if kind in SPLIT_KINDS:
            # The split: this month on, today and this year to switch on when wanted.
            self._attr_entity_registry_enabled_default = period == "month"
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self.entity_id = f"sensor.zephyr_{key}"
        self._attr_device_info = installation_device(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._costs.async_add_listener(self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()

    @property
    def native_value(self) -> float | None:
        summary = self._costs.summary(self._period)
        if self._kind in SPLIT_KINDS:
            value = summary.as_dict().get(SPLIT_KINDS[self._kind])
        else:
            value = summary.cost if self._kind == "costs" else summary.savings
        return None if value is None else round(value, 2)

    @property
    def last_reset(self) -> datetime:
        first, _ = self._costs.period(self._period)
        return dt_util.start_of_local_day(first)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self._kind in SPLIT_KINDS:
            return None  # the whole summary is on the costs and savings sensors
        data = self._costs.summary(self._period).as_dict()
        in_use = self._costs.tariffs.tariffs_for(dt_util.now().date())
        # Core 0.19: the fields that are an indication from comparison sites, not the supplier's own.
        extra: dict[str, Any] = {
            "tariffs": in_use.source,
            "tariffs_estimated": list(in_use.estimated),
            # Core 0.20: the indications the comparison sites disagree on.
            "tariffs_estimated_open": list(in_use.estimated_open),
        }
        if self._kind == "savings":
            # OPDRACHT-besparing-zon: the saving split; solar and total only with a solar counter.
            extra.update({"solar": data["savings_solar"], "battery": data["savings_battery"], "total": data["savings_total"]})
        return {**data, **extra}


class ZephyrForecastScoreSensor(InstallationIds, SensorEntity):
    """Yesterday's forecast error of one source (VOORSTEL-plan-tegen-werkelijkheid-planner D): a
    price forecast (mean absolute error a day ahead, €/kWh bare), the solar forecast (kWh per hour)
    or the use against the day-ahead plan (kWh per quarter). In the statistics, so a source can be
    followed over months. Only the price forecast in use, solar and use are on by default."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, runtime: ZephyrRuntime, entry: ZephyrConfigEntry, kind: str) -> None:
        assert runtime.costs is not None
        self._runtime = runtime
        self._kind = kind
        key = f"forecast_error_{kind}"
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self.entity_id = f"sensor.zephyr_{key}"
        self._attr_device_info = installation_device(entry)
        if kind in ("solar", "load"):
            self._attr_native_unit_of_measurement = "kWh"
            self._attr_suggested_display_precision = 3
        else:
            self._attr_native_unit_of_measurement = "EUR/kWh"
            self._attr_suggested_display_precision = 4
            planner = runtime.planner
            uses = planner.price_forecast.uses if planner is not None else None
            self._attr_entity_registry_enabled_default = kind == uses

    async def async_added_to_hass(self) -> None:
        assert self._runtime.costs is not None
        self.async_on_remove(self._runtime.costs.async_add_listener(self.async_write_ha_state))

    def _item(self) -> dict[str, Any] | None:
        from .forecast_scores_view import scores_of

        day = scores_of(self._runtime).yesterday() or {}
        if self._kind in ("solar", "load"):
            return day.get(self._kind)
        return ((day.get("price") or {}).get(self._kind) or {}).get("1")

    @property
    def native_value(self) -> float | None:
        item = self._item()
        if item is None:
            return None
        key = {"solar": "mae_kwh_h", "load": "mae_kwh_q"}.get(self._kind, "mae")
        return float(item[key])

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        return self._item()


class ZephyrPlanCheckSensor(InstallationIds, SensorEntity):
    """Plan against reality of yesterday (VOORSTEL-plan-tegen-werkelijkheid-planner A): the costs
    measured minus what the day-ahead plan expected (€; + = dearer than planned). The attributes
    are the day's check: use, solar, import, export and costs expected and measured, the absolute
    errors and the quarters not executed."""

    _unrecorded_attributes = frozenset({MATCH_ALL})
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_native_unit_of_measurement = "EUR"
    # No state class: Home Assistant allows only ``total`` with money, and a day's difference is no total.
    _attr_suggested_display_precision = 2
    _attr_translation_key = "plan_check_yesterday"

    def __init__(self, costs: CostRecorder, entry: ZephyrConfigEntry) -> None:
        self._costs = costs
        self._attr_unique_id = f"{entry.entry_id}_plan_check_yesterday"
        self.entity_id = "sensor.zephyr_plan_check_yesterday"
        self._attr_device_info = installation_device(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._costs.async_add_listener(self.async_write_ha_state))

    def _check(self) -> dict[str, Any] | None:
        from .core.plan_check import day_check

        day = (dt_util.now().date() - timedelta(days=1)).isoformat()
        total = self._costs.days.get(day)
        return None if total is None else day_check(day, total)

    @property
    def native_value(self) -> float | None:
        check = self._check()
        cost = (check or {}).get("cost")
        return None if not cost else round(float(cost["diff"]), 2)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        return self._check()


STORED_COST_KEYS = ("stored_energy_cost", "stored_energy_price", "stored_energy_price_out")


class ZephyrStoredCostSensor(InstallationIds, SensorEntity):
    """What the energy in the battery cost, from the cost log's pools (grid energy at the all-in
    price it was bought at, solar at the export price given up): the total (€), the price per kWh
    charged (€/kWh) and an estimate of the price per kWh out of the battery (÷ the planner's
    efficiencies of charging and delivering). Updated at the end of each quarter."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, runtime: ZephyrRuntime, entry: ZephyrConfigEntry, key: str) -> None:
        assert runtime.costs is not None
        self._runtime = runtime
        self._costs = runtime.costs
        self._key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self.entity_id = f"sensor.zephyr_{key}"
        self._attr_device_info = installation_device(entry)
        if key == "stored_energy_cost":
            # MONETARY allows only state class TOTAL, which this value (up and down) is not: none.
            self._attr_device_class = SensorDeviceClass.MONETARY
            self._attr_native_unit_of_measurement = "EUR"
            self._attr_suggested_display_precision = 2
        else:
            self._attr_native_unit_of_measurement = "EUR/kWh"
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_suggested_display_precision = 3

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._costs.async_add_listener(self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()

    def _view(self) -> dict[str, float | None]:
        return self._runtime.stored_cost() or {}

    @property
    def native_value(self) -> float | None:
        view = self._view()
        if self._key == "stored_energy_cost":
            return round(float(view.get("cost") or 0.0), 2)
        value = view.get("avg_out" if self._key == "stored_energy_price_out" else "avg")
        return None if value is None else round(value, 4)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        view = self._view()
        if self._key == "stored_energy_price_out":
            # An estimate: the price per kWh charged ÷ the planner's round trip (charging × delivering).
            return {
                "estimate": True,
                "round_trip": view.get("round_trip"),
                "eta_in": view.get("eta_in"),
                "eta_out": view.get("eta_out"),
                "price_charged": view.get("avg"),
            }
        return {k: view.get(k) for k in ("kwh", "solar_kwh", "grid_kwh", "solar_cost", "grid_cost")}


# --- planner (M5, SPEC-planner §4) ------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class ZephyrPlanSensorDescription(SensorEntityDescription):
    value_fn: Callable[[PlanRunner, PlanOutcome], StateValue | datetime]
    attrs_fn: Callable[[PlanRunner, PlanOutcome], dict[str, Any] | None] = lambda r, o: None


def _plan_carried_out(runner: PlanRunner) -> tuple[bool, bool]:
    """Issue #588: (shadow, executed). ``shadow``: ZEPHYR does not write to the sets. ``executed``:
    live and in Dynamic forecasting, so the sets follow this plan."""
    control = runner.runtime.control
    if control is None:
        return True, False
    return control.shadow, not control.shadow and control.engine.mode is Mode.FORECAST


def _plan_action_attrs(runner: PlanRunner, outcome: PlanOutcome) -> dict[str, Any]:
    shadow, executed = _plan_carried_out(runner)
    return {
        "code": outcome.action.value,
        "blocks": [b.as_dict() for b in outcome.blocks[:24]],
        "timeline": outcome.timeline(),
        "indicative_from": None if outcome.indicative_from is None else outcome.indicative_from.isoformat(),
        "shadow": shadow,
        "executed": executed,
    }


def _round(value: float, digits: int = 2) -> float:
    return round(value, digits)


def _slot_now(outcome: PlanOutcome) -> Any:
    """The plan's quarter running now (None before the plan reaches it, or an indicative one)."""
    now = dt_util.utcnow()
    slot = next((s for s in outcome.slots if s.start <= now < s.start + timedelta(minutes=15)), None)
    return None if slot is None or slot.indicative else slot


def _price_now(outcome: PlanOutcome, field: str) -> float | None:
    """1-1-2027: the all-in price of the running quarter (or hour, for a supplier that bills per
    hour) as the planner uses it, with VAT, energy tax and the supplier's markup, for the Energy
    dashboard ("use an entity with the current price")."""
    slot = _slot_now(outcome)
    return None if slot is None else round(float(getattr(slot, field)), 5)


def _price_attrs(outcome: PlanOutcome) -> dict[str, Any] | None:
    slot = _slot_now(outcome)
    return None if slot is None else {"market": round(slot.market, 5), "quarter": slot.start.isoformat()}


PRICE_KEYS: Final = ("price_import_now", "price_export_now")


PLAN_SENSORS: tuple[ZephyrPlanSensorDescription, ...] = (
    ZephyrPlanSensorDescription(
        key="plan_action",
        device_class=SensorDeviceClass.ENUM,
        options=list(ACTION_KEYS.values()),
        value_fn=lambda r, o: ACTION_KEYS[o.action],
        attrs_fn=_plan_action_attrs,
    ),
    ZephyrPlanSensorDescription(
        key="plan_state",
        device_class=SensorDeviceClass.ENUM,
        options=list(PlanState.ALL),
        value_fn=lambda r, o: o.state,
        attrs_fn=lambda r, o: {
            "no_prices_since": None if o.no_prices_since is None else o.no_prices_since.isoformat(),
            "buffer": o.buffer,
            "buffer_not_refilled": r.buffer_alert is not None,
        },
    ),
    ZephyrPlanSensorDescription(
        key="plan_reason",
        value_fn=lambda r, o: reason(o, _runner_language(r), dt_util.get_default_time_zone())[:255],
    ),
    ZephyrPlanSensorDescription(
        key="planned_grid_charge",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=lambda r, o: _round(o.planned_grid_charge_kwh, 3),
        attrs_fn=lambda r, o: {"cost": _round(o.planned_grid_charge_cost)},
    ),
    ZephyrPlanSensorDescription(
        key="planned_export",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=lambda r, o: _round(o.planned_export_kwh, 3),
        attrs_fn=lambda r, o: {"revenue": _round(o.planned_export_revenue)},
    ),
    ZephyrPlanSensorDescription(
        key="battery_empty_at",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda r, o: o.empty_at,
    ),
    ZephyrPlanSensorDescription(
        key="price_import_now",
        native_unit_of_measurement="EUR/kWh",
        suggested_display_precision=3,
        value_fn=lambda r, o: _price_now(o, "buy"),
        attrs_fn=lambda r, o: _price_attrs(o),
    ),
    ZephyrPlanSensorDescription(
        key="price_export_now",
        native_unit_of_measurement="EUR/kWh",
        suggested_display_precision=3,
        value_fn=lambda r, o: _price_now(o, "sell"),
        attrs_fn=lambda r, o: _price_attrs(o),
    ),
    ZephyrPlanSensorDescription(
        key="plan_calculated_at",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda r, o: o.calculated_at,
        attrs_fn=lambda r, o: {"duration_s": round(o.duration_s, 3), "expected_cost": _round(o.expected_cost, 3)},
    ),
)


class ZephyrPlanSensor(InstallationIds, SensorEntity):
    """What the planner would do (shadow: calculated and shown, not carried out yet)."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _unrecorded_attributes = frozenset({"blocks", "timeline"})
    entity_description: ZephyrPlanSensorDescription

    def __init__(self, runner: PlanRunner, entry: ZephyrConfigEntry, description: ZephyrPlanSensorDescription) -> None:
        self._runner = runner
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_translation_key = description.key
        self.entity_id = f"sensor.zephyr_{description.key}"
        self._attr_device_info = installation_device(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._runner.async_add_listener(self.async_write_ha_state))
        if self.entity_description.key in PRICE_KEYS:
            # The price changes at every quarter, before the planner's run at :10 s.
            self.async_on_remove(async_track_utc_time_change(self.hass, self._on_quarter, minute=(0, 15, 30, 45), second=1))
        control = self._runner.runtime.control
        if self.entity_description.key == "plan_action" and control is not None:
            # Issue #588: also after a switch live/shadow or another mode, not only on a new plan.
            # The control step runs every few seconds: write only when the pair changes.
            shown = _plan_carried_out(self._runner)

            def on_control() -> None:
                nonlocal shown
                now = _plan_carried_out(self._runner)
                if now != shown and self._runner.outcome is not None:
                    shown = now
                    self.async_write_ha_state()

            self.async_on_remove(control.async_add_listener(on_control))

    @callback
    def _on_quarter(self, _now: datetime) -> None:
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        return self._runner.outcome is not None

    @property
    def native_value(self) -> Any:
        outcome = self._runner.outcome
        return None if outcome is None else self.entity_description.value_fn(self._runner, outcome)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        outcome = self._runner.outcome
        return None if outcome is None else self.entity_description.attrs_fn(self._runner, outcome)


# --- own energy counters (SPEC-tellers T1) ---------------------------------------

ENERGY_SET_SENSORS: dict[str, tuple[str, bool]] = {
    "charged": ("energy_charged", False),
    "discharged": ("energy_discharged", False),
    "solar": ("solar_energy", False),
    "offgrid": ("offgrid_energy", True),
    "dc_charged": ("dc_energy_charged", True),
    "dc_discharged": ("dc_energy_discharged", True),
    "grid_input": ("grid_input_energy", True),
    "output_home": ("output_home_energy", True),
}
"""Counter → (entity key, diagnostic and disabled by default)."""

ENERGY_TOTALS: dict[str, str] = {"charged": "energy_charged", "discharged": "energy_discharged", "solar": "solar_energy"}


class _EnergySensorBase(SensorEntity):
    _unrecorded_attributes = frozenset({"estimated_kwh", "last_gap"})
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_suggested_display_precision = 2
    _attr_should_poll = False
    _energy: EnergyRecorder
    _last_value: float | None = None

    def _value(self) -> float | None:
        raise NotImplementedError

    @property
    def native_value(self) -> float | None:
        value = self._value()
        return None if value is None else round(value, 3)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._energy.async_add_listener(self._handle_energy))

    @callback
    def _handle_energy(self) -> None:
        value = self.native_value
        if value != self._last_value:  # write only when the rounded state moves (recorder)
            self._last_value = value
            self.async_write_ha_state()


class ZephyrSetEnergySensor(ZephyrSetEntity, _EnergySensorBase):
    """An own energy counter of one set."""

    def __init__(self, coordinator: SetCoordinator, entry: ZephyrConfigEntry, energy: EnergyRecorder, counter: str) -> None:
        key, diagnostic = ENERGY_SET_SENSORS[counter]
        super().__init__(coordinator, entry, key, "sensor")
        self._energy = energy
        self._counter = counter
        if diagnostic:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
            self._attr_entity_registry_enabled_default = False

    @property
    def available(self) -> bool:
        return self._value() is not None

    def _value(self) -> float | None:
        return self._energy.set_kwh(self.coordinator.serial, self._counter)

    @callback
    def _handle_coordinator_update(self) -> None:
        """The counters, not the coordinator, decide when to write."""

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        counter = self._energy.counters.sets.get(self.coordinator.serial)
        if counter is None:
            return None
        attrs: dict[str, Any] = {"estimated_kwh": round(counter.estimated[self._counter], 3)}
        if counter.gaps:
            attrs["last_gap"] = counter.gaps[-1]
        return attrs


class ZephyrEnergyTotalSensor(InstallationIds, _EnergySensorBase):
    """An own energy counter of the installation: the increases of all sets."""

    _attr_has_entity_name = True

    def __init__(self, energy: EnergyRecorder, entry: ZephyrConfigEntry, counter: str) -> None:
        key = ENERGY_TOTALS[counter]
        self._energy = energy
        self._counter = counter
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self.entity_id = f"sensor.zephyr_{key}"
        self._attr_device_info = installation_device(entry)

    def _value(self) -> float | None:
        return self._energy.counters.totals[self._counter]


# --- packs and cycles (OPDRACHT-sensoren-pack-cycli) -------------------------------------


@dataclass(frozen=True, kw_only=True)
class PackSensorKind:
    key: str
    value_fn: Callable[[PackReport], float | None]
    unit: str
    device_class: SensorDeviceClass | None = None
    precision: int | None = None
    diagnostic: bool = False


PACK_SENSORS: tuple[PackSensorKind, ...] = (
    PackSensorKind(key="soc", value_fn=lambda p: p.soc, unit=PERCENTAGE, device_class=SensorDeviceClass.BATTERY, precision=0),
    PackSensorKind(
        key="temperature", value_fn=lambda p: p.max_temperature, unit=UnitOfTemperature.CELSIUS, device_class=SensorDeviceClass.TEMPERATURE
    ),
    PackSensorKind(
        key="cell_min",
        value_fn=lambda p: p.cell_voltage_min,
        unit=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        precision=3,
        diagnostic=True,
    ),
    PackSensorKind(
        key="cell_max",
        value_fn=lambda p: p.cell_voltage_max,
        unit=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        precision=3,
        diagnostic=True,
    ),
    PackSensorKind(
        key="cell_delta",
        value_fn=lambda p: (
            None if p.cell_voltage_min is None or p.cell_voltage_max is None else round((p.cell_voltage_max - p.cell_voltage_min) * 1000)
        ),
        unit=UnitOfElectricPotential.MILLIVOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        diagnostic=True,
    ),
)


def _add_pack_sensors(
    coordinator: SetCoordinator, entry: ZephyrConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback, subentry_id: str
) -> None:
    """Sensors per pack, also for a pack that turns up later (a removed pack goes unavailable)."""
    known: set[str] = set()

    @callback
    def add_new() -> None:
        data = coordinator.data
        report = data.report if data is not None else None
        if report is None:
            return
        new = [(i + 1, p.serial) for i, p in enumerate(report.packs) if p.serial and p.serial not in known]
        if not new:
            return
        known.update(serial for _, serial in new)
        async_add_entities(
            [ZephyrPackSensor(coordinator, entry, serial, number, kind) for number, serial in new for kind in PACK_SENSORS],
            config_subentry_id=subentry_id,
        )

    add_new()
    entry.async_on_unload(coordinator.async_add_listener(add_new))


class ZephyrPackSensor(ZephyrSetEntity, SensorEntity):
    """One value of one battery pack, under the device of its set. Unique on the pack's serial, so
    it keeps its entity when the order of ``packData`` changes; the number is the order at first sight."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: SetCoordinator, entry: ZephyrConfigEntry, serial: str, number: int, kind: PackSensorKind) -> None:
        super().__init__(coordinator, entry, f"pack_{kind.key}", "sensor")
        self._serial = serial
        self._kind = kind
        self._attr_unique_id = f"{serial}_{kind.key}"
        self.entity_id = f"sensor.zephyr_set_{coordinator.number}_pack_{number}_{kind.key}"
        self._attr_translation_placeholders = {"pack": str(number)}
        self._attr_native_unit_of_measurement = kind.unit
        self._attr_device_class = kind.device_class
        self._attr_suggested_display_precision = kind.precision
        self._attr_extra_state_attributes = {"pack": number, "serial_end": f"…{serial[-4:]}"}
        if kind.diagnostic:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
            self._attr_entity_registry_enabled_default = False
        self._written: tuple[bool, float | None] | None = None

    def _pack(self) -> PackReport | None:
        data = self.coordinator.data
        report = data.report if data is not None else None
        if report is None:
            return None
        return next((p for p in report.packs if p.serial == self._serial), None)

    @property
    def available(self) -> bool:
        return super().available and self._pack() is not None

    @property
    def native_value(self) -> float | None:
        pack = self._pack()
        return None if pack is None else self._kind.value_fn(pack)

    @callback
    def _handle_coordinator_update(self) -> None:
        state = (self.available, self.native_value)
        if state != self._written:  # write only on a change (recorder)
            self._written = state
            super()._handle_coordinator_update()


def _cycles_of(coordinator: SetCoordinator, runtime: ZephyrRuntime, energy: EnergyRecorder, entry: ZephyrConfigEntry) -> Cycles | None:
    """Delivered on the battery side when the set reports it, else on the AC side."""
    data = coordinator.data
    capacity = data.capacity.capacity_kwh if data is not None and data.capacity is not None else 0.0
    dc = energy.set_kwh(coordinator.serial, "dc_discharged")
    delivered = dc if dc else energy.set_kwh(coordinator.serial, "discharged")
    settings = runtime.control.engine.settings if runtime.control is not None else None
    if settings is None:
        return None
    subentry = entry.subentries.get(coordinator.subentry_id)
    offset = float((subentry.data if subentry is not None else {}).get(CONF_SET_CYCLES_BEFORE) or 0.0)
    return set_cycles(delivered, capacity, settings.min_soc, settings.max_soc, offset)


def _cycles_attrs(cycles: Cycles | None) -> dict[str, Any] | None:
    if cycles is None:
        return None
    return {
        "delivered_kwh": round(cycles.delivered_kwh, 3),
        "usable_kwh": round(cycles.usable_kwh, 3),
        "offset": round(cycles.offset, 1),
    }


class _CyclesBase(SensorEntity):
    _attr_state_class = SensorStateClass.TOTAL  # not total_increasing: a new min/max SOC may lower it a little
    _attr_suggested_display_precision = 1
    _attr_should_poll = False
    _energy: EnergyRecorder
    _last: float | None = None

    def _cycles(self) -> Cycles | None:
        raise NotImplementedError

    @property
    def native_value(self) -> float | None:
        cycles = self._cycles()
        value = None if cycles is None else cycles.value
        return None if value is None else round(value, 2)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        return _cycles_attrs(self._cycles())

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._energy.async_add_listener(self._handle_energy))

    @callback
    def _handle_energy(self) -> None:
        value = self.native_value
        if value != self._last:
            self._last = value
            self.async_write_ha_state()


class ZephyrSetCyclesSensor(ZephyrSetEntity, _CyclesBase):
    """Cycles of one set: delivered ÷ usable capacity, plus the cycles before ZEPHYR."""

    def __init__(self, coordinator: SetCoordinator, entry: ZephyrConfigEntry, runtime: ZephyrRuntime, energy: EnergyRecorder) -> None:
        super().__init__(coordinator, entry, "cycles", "sensor")
        self._runtime = runtime
        self._energy = energy
        self._entry = entry

    def _cycles(self) -> Cycles | None:
        return _cycles_of(self.coordinator, self._runtime, self._energy, self._entry)

    @property
    def available(self) -> bool:
        return self._cycles() is not None

    @callback
    def _handle_coordinator_update(self) -> None:
        """The counters, not the coordinator, decide when to write."""


class ZephyrCyclesTotalSensor(InstallationIds, _CyclesBase):
    """Cycles of the whole battery, weighted over the sets by their usable capacity."""

    _attr_has_entity_name = True

    def __init__(self, runtime: ZephyrRuntime, energy: EnergyRecorder, entry: ZephyrConfigEntry) -> None:
        self._runtime = runtime
        self._energy = energy
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_cycles"
        self._attr_translation_key = "cycles_total"
        self.entity_id = "sensor.zephyr_cycles"
        self._attr_device_info = installation_device(entry)

    def _cycles(self) -> Cycles | None:
        sets = [
            c
            for c in (_cycles_of(k, self._runtime, self._energy, self._entry) for k in self._runtime.coordinators.values())
            if c is not None
        ]
        return total_cycles(sets)


# --- planned appliances (B36) ------------------------------------------------------------


class ZephyrAppliancePlannedSensor(ZephyrApplianceEntity, SensorEntity):
    """Number of planned runs; attributes: windows and expected energy."""

    _unrecorded_attributes = frozenset({MATCH_ALL})

    _attr_icon = "mdi:washing-machine"

    @property
    def native_value(self) -> int:
        return len(self.manager.runs_of(self.appliance.id))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        runs = self.manager.runs_of(self.appliance.id)
        return {
            "windows": [[r.window_start.isoformat(), r.window_end.isoformat()] for r in runs],
            "kwh_per_run": round(sum(self.appliance.profile()) / 60000, 3),
            "minutes": len(self.appliance.profile()),
            "profile": self.appliance.profile_source,
            "runs_seen": len(self.appliance.runs),
        }


class ZephyrApplianceBestStartSensor(ZephyrApplianceEntity, SensorEntity):
    """Advised start of the next planned run."""

    _unrecorded_attributes = frozenset({MATCH_ALL})

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:clock-start"

    def _next(self) -> Any:
        runs = [r for r in self.manager.runs_of(self.appliance.id) if r.best_start is not None]
        return min(runs, key=lambda r: r.best_start or r.window_start) if runs else None

    @property
    def native_value(self) -> datetime | None:
        run = self._next()
        return None if run is None else run.best_start

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        run = self._next()
        if run is None:
            return None
        return {**run.details, "starts": [r.best_start.isoformat() for r in self.manager.runs_of(self.appliance.id) if r.best_start]}
