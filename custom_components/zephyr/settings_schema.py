"""The options of an installation as the panel shows them (SPEC-ui §3.4, §4.4; UI-6).

One list of fields with group, type, range, standard value and whether a
change needs a reload. The options flow of Home Assistant asks the same keys
with the same ranges; ``tests/ha/test_settings.py`` keeps the two in step.
Texts (label, short help, more help) live in the panel's translations.

``apply_changes`` checks a change from the panel (UI-7) against the same
rules as the options flow and returns the new options or the errors.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any, Final

from .const import (
    COMPARE_CBS,
    COMPARE_OFF,
    COMPARE_OWN,
    CONF_AC_PV_OUTLET,
    CONF_ALL_SETS_ACTIVE,
    CONF_BATTERY_PURCHASE,
    CONF_BATTERY_START,
    CONF_CALIBRATION_DAYS,
    CONF_COMPARE_FIXED_FEED_IN,
    CONF_COMPARE_FIXED_FEED_IN_COST,
    CONF_COMPARE_FIXED_MONTH,
    CONF_COMPARE_FIXED_SOURCE,
    CONF_COMPARE_FIXED_SUPPLY,
    CONF_COMPARE_FIXED_SUPPLY_OFFPEAK,
    CONF_COST_EXPORT_COUNTERS,
    CONF_COST_IMPORT_COUNTERS,
    CONF_CURTAIL_BELOW,
    CONF_CURTAIL_IN_SHADOW,
    CONF_CURTAIL_MODE,
    CONF_CURTAIL_SWITCH_OFF,
    CONF_EQUAL_POWER,
    CONF_EXP_PAYBACK,
    CONF_FUSE_MARGIN,
    CONF_GRID_PHASES,
    CONF_GROUP_CURRENT,
    CONF_GROUP_FUSE,
    CONF_HA_NOTIFICATIONS,
    CONF_HOUSE_COOLING_LIMIT,
    CONF_HOUSE_HEATING_LIMIT,
    CONF_HOUSE_TEMPERATURE,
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
    CONF_PLAN_ALLOW_EXPORT,
    CONF_PLAN_BUFFER,
    CONF_PLAN_BUFFER_RELEASE,
    CONF_PLAN_CHARGE_START_COST,
    CONF_PLAN_GRID_CHARGE_COST,
    CONF_PLAN_LOAD_MARGIN,
    CONF_PLAN_WEAR_COST,
    CONF_PLANNER_RTE,
    CONF_PREFERRED_SET,
    CONF_PRICE_ALL_IN,
    CONF_PRICE_ENTITY,
    CONF_PRICE_FORECAST_ANCHOR,
    CONF_PRICE_FORECAST_DAYS,
    CONF_PRICE_FORECAST_ENTITY,
    CONF_PRICE_FORECAST_EPEX,
    CONF_PRICE_FORECAST_MODE,
    CONF_PRICE_FORECAST_SOURCE,
    CONF_PRICE_FORECAST_VALUE,
    CONF_SOLAR_CAUTION,
    CONF_SOLAR_CORRECTION,
    CONF_SOLAR_ENERGY,
    CONF_SOLAR_FORECAST,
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
    CONF_TARIFF_ADVANCE_MONTH,
    CONF_TARIFF_BATTERY_TAX_RELIEF,
    CONF_TARIFF_CERTIFICATES,
    CONF_TARIFF_CONTRACT_START,
    CONF_TARIFF_COUNTRY,
    CONF_TARIFF_FACTOR,
    CONF_TARIFF_FACTOR_EXPORT,
    CONF_TARIFF_FIXED_FEED_IN,
    CONF_TARIFF_FIXED_FEED_IN_COST,
    CONF_TARIFF_FIXED_IMPORT,
    CONF_TARIFF_FIXED_MONTH,
    CONF_TARIFF_FIXED_PER_DAY,
    CONF_TARIFF_FIXED_SUPPLY,
    CONF_TARIFF_FIXED_SUPPLY_OFFPEAK,
    CONF_TARIFF_GRID_AREA,
    CONF_TARIFF_MARKUP_EXPORT,
    CONF_TARIFF_MARKUP_EXPORT_IN_SALDO,
    CONF_TARIFF_MARKUP_IMPORT,
    CONF_TARIFF_OFFPEAK_FROM,
    CONF_TARIFF_OFFPEAK_HOLIDAYS,
    CONF_TARIFF_REGION,
    CONF_TARIFF_SOLAR_BONUS,
    CONF_TARIFF_SUPPLIER,
    CONF_TARIFF_WORKDAY_ENTITY,
    CONF_UI_LANGUAGE,
    CONF_VACATION_AWAY,
    CONF_VACATION_CALENDAR,
    CONF_WORKDAY_ENTITY,
    CURTAIL_MODES,
    CURTAIL_OFF,
    CURTAIL_ZEPHYR,
    DEFAULT_MIN_POWER_RESTART_MARGIN,
    DEFAULT_PLAN_CHARGE_START_COST,
    DEFAULT_PLAN_GRID_CHARGE_COST,
    DEFAULT_PLAN_WEAR_COST,
    FORECAST_SOURCES,
    GRID_PHASES_ONE,
    GRID_PHASES_THREE,
    OFFPEAK_FROM,
    P1_SOURCE_PAIR,
    P1_SOURCE_SINGLE,
    TARIFF_COUNTRIES,
    TARIFF_FIXED,
    TARIFF_OWN,
    TARIFF_REGIONS,
    UI_LANGUAGE_HA,
    UI_LANGUAGES,
)
from .core.settings import Settings

GROUPS: Final = ("general", "battery", "sources", "tariffs", "planner", "corrections", "vacation", "house", "testing")
HIDDEN_GROUPS: Final = ("experimental",)
"""Groups the panel shows only once unlocked (Settings → Experimental); not in the settings view's ``groups``."""


@dataclass(frozen=True, slots=True)
class Field:
    key: str
    group: str
    kind: str
    """number, bool, select, entity (one sensor), entities (several) or date (ISO, ``YYYY-MM-DD``)."""
    default: Any = None
    unit: str | None = None
    minimum: float | None = None
    maximum: float | None = None
    step: float | str | None = None
    options: tuple[str, ...] = ()
    device_class: str | None = None
    optional: bool = False
    """May be empty (removed from the options)."""
    reload: bool = False
    """A change needs a reload of the installation (sources): the panel asks first."""
    tariff: bool = False
    """Only used with own tariffs; with a supplier the table's value applies."""
    domain: str = "sensor"
    """Entity domain for entity fields."""
    multiple: bool = False
    """A select with a list value (at least one choice)."""
    show_if: tuple[str, tuple[str, ...]] | None = None
    """Only shown when another field has one of these values ("*" = filled in); hidden values are kept."""
    section: str | None = None
    """Subtab within a long group (panel only); sections appear in the order of their first field."""
    may_be_empty: bool = False
    """A multiple select that may be empty (no choice)."""

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "kind": self.kind,
            "default": self.default,
            "unit": self.unit,
            "min": self.minimum,
            "max": self.maximum,
            "step": self.step,
            "options": list(self.options),
            "device_class": self.device_class,
            "optional": self.optional,
            "reload": self.reload,
            "tariff": self.tariff,
            "domain": self.domain,
            "multiple": self.multiple,
            "may_be_empty": self.may_be_empty,
            "show_if": {"key": self.show_if[0], "values": list(self.show_if[1])} if self.show_if else None,
            "section": self.section,
        }


# Fields that only apply with a certain choice (OPDRACHT-ui-velden-voorwaarde).
_P1_SINGLE: Final = (CONF_P1_SOURCE, (P1_SOURCE_SINGLE,))
_P1_PAIR: Final = (CONF_P1_SOURCE, (P1_SOURCE_PAIR,))
_THREE_PHASES: Final = (CONF_GRID_PHASES, (GRID_PHASES_THREE,))
_ZEPHYR_CURTAILS: Final = (CONF_CURTAIL_MODE, (CURTAIL_ZEPHYR,))
_HAS_FORECAST: Final = (CONF_PRICE_FORECAST_SOURCE, ("sensor", "dyntarnl", "epex"))
_FORECAST_SENSOR: Final = (CONF_PRICE_FORECAST_SOURCE, ("sensor",))
_FIXED: Final = (CONF_TARIFF_SUPPLIER, (TARIFF_FIXED,))
_BELGIUM: Final = (CONF_TARIFF_COUNTRY, ("BE",))
_COMPARE_OWN: Final = (CONF_COMPARE_FIXED_SOURCE, (COMPARE_OWN,))
_HOUSE_HEATS: Final = (CONF_HOUSE_TEMPERATURE, ("heat", "heat_cool"))
_HOUSE_COOLS: Final = (CONF_HOUSE_TEMPERATURE, ("cool", "heat_cool"))
HOUSE_TEMPERATURE_MODES: Final = ("off", "heat", "cool", "heat_cool")

_S = Settings()

FIELDS: Final[tuple[Field, ...]] = (
    Field(CONF_MIN_SOC, "battery", "number", _S.min_soc, "%", 5, 50, 1),
    Field(CONF_MAX_SOC, "battery", "number", _S.max_soc, "%", 70, 100, 1),
    # OPDRACHT-max-vermogen-en-netgrens A: total of all sets, empty = what the sets report.
    Field(CONF_MAX_CHARGE_POWER, "battery", "number", None, "W", 0, 10000, 10, optional=True),
    Field(CONF_MAX_DELIVER_POWER, "battery", "number", None, "W", 0, 10000, 10, optional=True),
    # MEET-W9 §7.1: smallest power per direction (empty = the model's standard), and the restart margin. Live.
    Field(CONF_MIN_POWER_DELIVER, "battery", "number", None, "W", 20, 300, 5, optional=True),
    Field(CONF_MIN_POWER_CHARGE, "battery", "number", None, "W", 20, 300, 5, optional=True),
    Field(CONF_MIN_POWER_RESTART_MARGIN, "battery", "number", DEFAULT_MIN_POWER_RESTART_MARGIN, "W", 0, 200, 5),
    # OPDRACHT-verdeler-voorkeursset: the set that works first ("1", "2"…); the choices are the sets.
    Field(CONF_PREFERRED_SET, "battery", "select", None, optional=True),
    # OPDRACHT-verdeler-opties §2: several sets swap only at this difference in kWh (and ≥ 5 points).
    Field(CONF_SWAP_KWH, "battery", "number", _S.swap_kwh, "kWh", 0, 5, 0.1),
    # §4: all sets at once (each at least min_power), and the same power for each.
    Field(CONF_ALL_SETS_ACTIVE, "battery", "bool", False),
    Field(CONF_EQUAL_POWER, "battery", "bool", False),
    Field(CONF_AC_PV_OUTLET, "battery", "bool", False),
    # OPDRACHT-schakelingen-op-vermogen: the power from which a set counts as charging or delivering. Live.
    Field(CONF_SWITCH_COUNT_THRESHOLD, "battery", "number", _S.switch_count_threshold, "W", 5, 200, 1),
    Field(CONF_P1_SOURCE, "sources", "select", P1_SOURCE_SINGLE, options=(P1_SOURCE_SINGLE, P1_SOURCE_PAIR), reload=True, section="meter"),
    Field(CONF_P1_ENTITY, "sources", "entity", device_class="power", optional=True, reload=True, show_if=_P1_SINGLE, section="meter"),
    Field(CONF_P1_IMPORT, "sources", "entity", device_class="power", optional=True, reload=True, show_if=_P1_PAIR, section="meter"),
    Field(CONF_P1_EXPORT, "sources", "entity", device_class="power", optional=True, reload=True, show_if=_P1_PAIR, section="meter"),
    Field(
        CONF_GRID_PHASES, "sources", "select", GRID_PHASES_ONE, options=(GRID_PHASES_ONE, GRID_PHASES_THREE), reload=True, section="meter"
    ),
    # OPDRACHT-doel-net-instelbaar: the grid target the controller aims for, live (no reload).
    Field(CONF_TARGET_GRID_DELIVER, "sources", "number", _S.target_grid_deliver, "W", -200, 200, 1, section="meter"),
    Field(CONF_TARGET_GRID_CHARGE, "sources", "number", _S.target_grid_charge, "W", -500, 100, 1, section="meter"),
    *(
        Field(key, "sources", "entity", device_class="power", optional=True, reload=True, show_if=_THREE_PHASES, section="meter")
        for key in CONF_P1_PHASE
    ),
    *(
        Field(key, "sources", "entity", device_class="power", optional=True, reload=True, show_if=_P1_PAIR, section="meter")
        for key in CONF_P1_PHASE_EXPORT
    ),
    # OPDRACHT-max-vermogen-en-netgrens B: the grid guard while charging from the grid. Live.
    # Empty = by the connection: 1 × 35 A on one phase, 3 × 25 A on three (the usual NL connections; 1-12).
    Field(CONF_MAIN_FUSE, "sources", "number", None, "A", 6, 100, 1, optional=True, section="meter"),
    Field(CONF_FUSE_MARGIN, "sources", "number", _S.fuse_margin, "%", 50, 100, 1, section="meter"),
    Field(CONF_MAX_GRID_IMPORT, "sources", "number", None, "W", 1000, 50000, 10, optional=True, section="meter"),
    Field(CONF_GROUP_FUSE, "sources", "number", None, "A", 6, 63, 1, optional=True, section="meter"),
    # Z8d: the current per phase of the sets' breaker; what is not the sets is room taken.
    # L2/L3 only with a three-phase connection, like the P1 phase sensors.
    *(
        Field(
            key,
            "sources",
            "entity",
            device_class="current",
            optional=True,
            show_if=None if index == 0 else _THREE_PHASES,
            section="meter",
        )
        for index, key in enumerate(CONF_GROUP_CURRENT)
    ),
    *(
        Field(
            key,
            "sources",
            "entity",
            device_class=device_class,
            optional=True,
            reload=True,
            show_if=None if index == 0 else _THREE_PHASES,
            section="meter",
        )
        for keys, device_class in ((CONF_P1_CURRENT, "current"), (CONF_P1_VOLTAGE, "voltage"))
        for index, key in enumerate(keys)
    ),
    Field(CONF_PRICE_ENTITY, "sources", "entity", optional=True, reload=True, section="prices"),
    # OPDRACHT-prijsbron-all-in-dubbel: a Nord Pool/ENTSO-E sensor with VAT or a margin in it.
    Field(CONF_PRICE_ALL_IN, "sources", "bool", False, reload=True, section="prices"),
    Field(CONF_SOLAR_FORECAST, "sources", "entity", optional=True, reload=True, section="solar"),
    Field(
        CONF_SOLAR_CAUTION, "sources", "select", "off", options=("off", "caution_light", "caution_careful"), reload=True, section="solar"
    ),
    Field(CONF_SOLAR_CORRECTION, "sources", "bool", False, reload=True, section="solar"),
    # OPDRACHT-prijsverwachting-bronkeuze: where the forecast comes from; the panel lists what it found.
    Field(CONF_PRICE_FORECAST_SOURCE, "sources", "select", "off", options=FORECAST_SOURCES, reload=True, section="prices"),
    Field(
        CONF_PRICE_FORECAST_ENTITY,
        "sources",
        "entity",
        optional=True,
        reload=True,
        domain="sensor",
        show_if=_FORECAST_SENSOR,
        section="prices",
    ),
    Field(
        CONF_PRICE_FORECAST_MODE,
        "sources",
        "select",
        "indicative",
        options=("off", "indicative", "use"),
        show_if=_HAS_FORECAST,
        section="prices",
    ),
    Field(CONF_PRICE_FORECAST_DAYS, "sources", "number", 1, "d", 0, 2, 1, show_if=_HAS_FORECAST, section="prices"),
    Field(CONF_PRICE_FORECAST_VALUE, "sources", "select", "low", options=("low", "mid"), show_if=_HAS_FORECAST, section="prices"),
    Field(CONF_PRICE_FORECAST_ANCHOR, "sources", "bool", False, show_if=_HAS_FORECAST, section="prices"),
    # EpexPredictor as an extra forecast, only measured (compare_all); asks its public API when on.
    Field(CONF_PRICE_FORECAST_EPEX, "sources", "bool", False, section="prices"),
    Field(CONF_SOLAR_ENERGY, "sources", "entities", device_class="energy", optional=True, reload=True, section="solar"),
    Field(CONF_SOLAR_POWER, "sources", "entities", device_class="power", optional=True, section="solar"),
    # Where each inverter lies (roof or shed) for the house picture; chosen per sensor in the list above.
    Field(CONF_SOLAR_SHED, "sources", "entities", device_class="power", optional=True, section="solar"),
    # OPDRACHT-zonneladen-instelbaar: charging from solar starts and stops calmly; 0 = off. Live (1-12: under Sources → Solar).
    Field(CONF_SOLAR_START_POWER, "sources", "number", _S.solar_start_power, "W", 0, 1000, 10, section="solar"),
    Field(CONF_SOLAR_START_WINDOW, "sources", "number", _S.solar_start_window, "s", 0, 300, 5, section="solar"),
    Field(CONF_SOLAR_STOP_DELAY, "sources", "number", _S.solar_stop_delay, "s", 0, 300, 5, section="solar"),
    Field(CONF_SOLAR_MIN_ON, "sources", "number", round(_S.solar_min_on / 60), "min", 0, 30, 1, section="solar"),
    # IDEE-huis-op-buitentemperatuur-zonder-meter: the house itself against the outdoor temperature.
    Field(CONF_HOUSE_TEMPERATURE, "corrections", "select", "off", options=HOUSE_TEMPERATURE_MODES, reload=True),
    Field(CONF_HOUSE_HEATING_LIMIT, "corrections", "number", 16.0, "°C", 10, 22, 0.5, reload=True, show_if=_HOUSE_HEATS),
    Field(CONF_HOUSE_COOLING_LIMIT, "corrections", "number", 22.0, "°C", 18, 28, 0.5, reload=True, show_if=_HOUSE_COOLS),
    Field(CONF_COST_IMPORT_COUNTERS, "sources", "entities", device_class="energy", optional=True, reload=True, section="counters"),
    Field(CONF_COST_EXPORT_COUNTERS, "sources", "entities", device_class="energy", optional=True, reload=True, section="counters"),
    # OPDRACHT-tarieven-land-netgebied: country first (filters the suppliers); in Belgium region and grid area.
    Field(CONF_TARIFF_COUNTRY, "tariffs", "select", None, options=TARIFF_COUNTRIES, optional=True),
    Field(CONF_TARIFF_REGION, "tariffs", "select", None, options=TARIFF_REGIONS, optional=True, show_if=_BELGIUM),
    Field(CONF_TARIFF_GRID_AREA, "tariffs", "select", None, optional=True, show_if=_BELGIUM),
    Field(CONF_TARIFF_SUPPLIER, "tariffs", "select", TARIFF_OWN),
    # OPDRACHT-capaciteitstarief: quarter peak shaving, only in Belgium (Flanders); live.
    Field(CONF_PEAK_SHAVING, "tariffs", "bool", False, show_if=_BELGIUM),
    Field(CONF_PEAK_TARGET, "tariffs", "number", None, "kW", 2.5, 25, 0.1, optional=True, show_if=_BELGIUM),
    Field(CONF_PEAK_RESERVE, "tariffs", "number", None, "kWh", 0, 20, 0.1, optional=True, show_if=_BELGIUM),
    Field(CONF_PEAK_MONTH_ENTITY, "tariffs", "entity", device_class="power", optional=True, show_if=_BELGIUM),
    # P4: own margins, € excl. VAT; empty = the value in the central table for the chosen supplier.
    Field(CONF_TARIFF_MARKUP_IMPORT, "tariffs", "number", None, "€/kWh", -1, 1, "any", optional=True, tariff=True),
    Field(CONF_TARIFF_MARKUP_EXPORT, "tariffs", "number", None, "€/kWh", -1, 1, "any", optional=True, tariff=True),
    Field(CONF_TARIFF_MARKUP_EXPORT_IN_SALDO, "tariffs", "number", None, "€/kWh", -1, 1, "any", optional=True, tariff=True),
    # VERZOEK-zephyr-kern-0.16-opties: the supplier's bonus percentage as on the bill (only where it has one).
    Field(CONF_TARIFF_SOLAR_BONUS, "tariffs", "number", None, "%", 0, 100, 0.1, optional=True, tariff=True),
    # Core 0.14: start of the dynamic contract at this address, for a solar bonus capped per delivery
    # year. Shown only with such a supplier (``show_if`` filled in by the view from the table).
    Field(CONF_TARIFF_CONTRACT_START, "tariffs", "date", None, optional=True, show_if=(CONF_TARIFF_SUPPLIER, ())),
    # Belgium (core 0.13): certificates for green power and CHP; empty = the table's value.
    Field(CONF_TARIFF_CERTIFICATES, "tariffs", "number", None, "€/kWh", 0, 0.2, "any", optional=True, tariff=True, show_if=_BELGIUM),
    # 28-12 (VERZOEK-zephyr-eigen-contract-be): the rest of a Belgian contract, excl. VAT; empty =
    # the table's value. A fixed price for use: factor 0, the energy price in the import margin.
    Field(CONF_TARIFF_FIXED_IMPORT, "tariffs", "bool", False, optional=True, tariff=True, show_if=_BELGIUM),
    Field(CONF_TARIFF_FACTOR, "tariffs", "number", None, None, 0, 3, "any", optional=True, tariff=True, show_if=_BELGIUM),
    Field(CONF_TARIFF_FACTOR_EXPORT, "tariffs", "number", None, None, 0, 3, "any", optional=True, tariff=True, show_if=_BELGIUM),
    Field(CONF_TARIFF_FIXED_PER_DAY, "tariffs", "number", None, "€/dag", 0, 5, "any", optional=True, tariff=True, show_if=_BELGIUM),
    # V18 (core 0.9.0): a fixed or variable contract, the amounts per kWh as on the tariff sheet.
    Field(CONF_TARIFF_FIXED_SUPPLY, "tariffs", "number", None, "€/kWh", 0, 2, "any", optional=True, show_if=_FIXED),
    Field(CONF_TARIFF_FIXED_SUPPLY_OFFPEAK, "tariffs", "number", None, "€/kWh", 0, 2, "any", optional=True, show_if=_FIXED),
    Field(CONF_TARIFF_OFFPEAK_FROM, "tariffs", "select", "23", options=OFFPEAK_FROM, show_if=_FIXED),
    # Public holidays off-peak all day too (a fixed contract only): the Dutch list or a Workday sensor.
    Field(CONF_TARIFF_OFFPEAK_HOLIDAYS, "tariffs", "select", "off", options=("off", "holidays_nl", "workday"), show_if=_FIXED),
    Field(
        CONF_TARIFF_WORKDAY_ENTITY,
        "tariffs",
        "entity",
        optional=True,
        domain="binary_sensor",
        show_if=_FIXED,
    ),
    Field(CONF_TARIFF_FIXED_FEED_IN, "tariffs", "number", None, "€/kWh", -1, 2, "any", optional=True, show_if=_FIXED),
    Field(CONF_TARIFF_FIXED_FEED_IN_COST, "tariffs", "number", None, "€/kWh", 0, 1, "any", optional=True, show_if=_FIXED),
    Field(CONF_TARIFF_FIXED_MONTH, "tariffs", "number", None, "€", -200, 500, 0.01, optional=True),
    # #886: a fixed contract to compare with (Besparing, the bill); not with a fixed contract itself
    # (``show_if`` filled in by the settings view: every supplier but the fixed contract).
    # Core 0.22: the supplier corrects the double energy tax on battery export (automatic = the table).
    Field(CONF_TARIFF_BATTERY_TAX_RELIEF, "tariffs", "select", "auto", options=("auto", "yes", "no")),
    # OPDRACHT-vergelijk-vast-contract-cbs-standaard: the CBS average by default, own amounts or off.
    Field(CONF_COMPARE_FIXED_SOURCE, "tariffs", "select", COMPARE_CBS, options=(COMPARE_CBS, COMPARE_OWN, COMPARE_OFF)),
    Field(CONF_COMPARE_FIXED_SUPPLY, "tariffs", "number", None, "€/kWh", 0, 2, "any", optional=True, show_if=_COMPARE_OWN),
    Field(CONF_COMPARE_FIXED_SUPPLY_OFFPEAK, "tariffs", "number", None, "€/kWh", 0, 2, "any", optional=True, show_if=_COMPARE_OWN),
    Field(CONF_COMPARE_FIXED_FEED_IN, "tariffs", "number", None, "€/kWh", -1, 2, "any", optional=True, show_if=_COMPARE_OWN),
    Field(CONF_COMPARE_FIXED_FEED_IN_COST, "tariffs", "number", None, "€/kWh", 0, 1, "any", optional=True, show_if=_COMPARE_OWN),
    Field(CONF_COMPARE_FIXED_MONTH, "tariffs", "number", None, "€", -200, 500, 0.01, optional=True, show_if=_COMPARE_OWN),
    Field(CONF_TARIFF_ADVANCE_MONTH, "tariffs", "number", None, "€", 0, 2000, 0.01, optional=True),
    Field(CONF_PLAN_WEAR_COST, "planner", "number", DEFAULT_PLAN_WEAR_COST, "€/kWh", 0, 0.5, 0.001, section="plan"),
    Field(CONF_PLAN_GRID_CHARGE_COST, "planner", "number", DEFAULT_PLAN_GRID_CHARGE_COST, "€/kWh", 0, 0.5, 0.001, section="plan"),
    Field(CONF_PLAN_CHARGE_START_COST, "planner", "number", DEFAULT_PLAN_CHARGE_START_COST, "€", 0, 1, 0.001, section="plan"),
    Field(CONF_PLAN_ALLOW_EXPORT, "planner", "bool", False, section="plan"),
    Field(CONF_PLAN_LOAD_MARGIN, "planner", "number", 0, "%", 0, 50, 1, section="plan"),
    Field(CONF_PLAN_BUFFER, "planner", "number", 0, "%", 0, 50, 1, section="plan"),
    Field(CONF_PLAN_BUFFER_RELEASE, "planner", "number", 8, "h", 0, 24, 1, section="plan"),
    Field(CONF_PLANNER_RTE, "planner", "number", None, "%", 50, 96, 1, optional=True, section="plan"),
    Field(CONF_CALIBRATION_DAYS, "battery", "number", 21, "d", 0, 90, 1),
    Field(CONF_WORKDAY_ENTITY, "sources", "entity", optional=True, reload=True, domain="binary_sensor", section="counters"),
    Field(CONF_CURTAIL_MODE, "planner", "select", CURTAIL_OFF, options=CURTAIL_MODES, reload=True, section="curtail"),
    # OPDRACHT-afknijpen-meerdere-omvormers: the list itself is edited in the panel (zephyr/curtail/inverters).
    Field(CONF_CURTAIL_BELOW, "planner", "number", 0.0, "€/kWh", 0, 0.5, "any", reload=True, show_if=_ZEPHYR_CURTAILS, section="curtail"),
    Field(CONF_CURTAIL_SWITCH_OFF, "planner", "bool", False, reload=True, show_if=_ZEPHYR_CURTAILS, section="curtail"),
    Field(CONF_CURTAIL_IN_SHADOW, "planner", "bool", False, reload=True, show_if=_ZEPHYR_CURTAILS, section="curtail"),
    Field(CONF_VACATION_AWAY, "vacation", "bool", False, reload=True),
    Field(CONF_VACATION_CALENDAR, "vacation", "entity", optional=True, reload=True, domain="calendar"),
    # OPDRACHT-vast-melding-lage-pack: ZEPHYR's notifications in HA (not the repairs). Live.
    Field(CONF_HA_NOTIFICATIONS, "general", "bool", True),
    # OPDRACHT-taal-instelling: one language for the whole ZEPHYR (texts it makes itself, the panel). Live.
    Field(CONF_UI_LANGUAGE, "general", "select", UI_LANGUAGE_HA, options=UI_LANGUAGES),
    # The payback time (out of *Experimental* 25-12): under Battery. The panel hides the price and the
    # start date while the switch is off (``show_if`` knows only strings).
    Field(CONF_EXP_PAYBACK, "battery", "bool", False),
    Field(CONF_BATTERY_PURCHASE, "battery", "number", None, "€", 0, 100000, 1, optional=True),
    Field(CONF_BATTERY_START, "battery", "date", None, optional=True),
)

BY_KEY: Final = {f.key: f for f in FIELDS}


def is_modified(field: Field, options: dict[str, Any]) -> bool:
    """The user changed this field (it is in the options and differs from the standard value)."""
    if field.key not in options:
        return False
    value = options[field.key]
    if field.kind == "number" and value is not None and field.default is not None:
        return abs(float(value) - float(field.default)) > 1e-9
    return bool(value != field.default and not (field.optional and value in (None, "", [])))


_ENTITY_ID: Final = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")
_EMPTY: Final[tuple[Any, ...]] = (None, "", [])


def _number(field: Field, value: Any) -> tuple[float | None, str | None]:
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return None, "not_a_number"
    try:
        number = float(value)
    except ValueError:
        return None, "not_a_number"
    if not math.isfinite(number):
        return None, "not_a_number"
    if (field.minimum is not None and number < field.minimum - 1e-9) or (field.maximum is not None and number > field.maximum + 1e-9):
        return None, "out_of_range"
    if isinstance(field.step, int | float) and field.step > 0:
        base = field.minimum or 0.0
        steps = (number - base) / field.step
        if abs(steps - round(steps)) > 1e-6:
            return None, "off_step"
        number = round(base + round(steps) * field.step, 6)
    return number, None


def _check(
    field: Field,
    value: Any,
    suppliers: Iterable[str],
    entity_ok: Callable[[str], bool],
    choices: Mapping[str, Iterable[str]] | None = None,
    kept: Any = None,
) -> tuple[Any, str | None]:
    """The value to store for one field, or an error code. ``kept``: the stored value; an entity in
    it is not checked again (REVIEW-audit-consistentie A2: one gone from HA does not block the field)."""
    if field.kind == "number":
        return _number(field, value)
    if field.kind == "date":
        try:
            return date.fromisoformat(str(value)).isoformat(), None
        except ValueError:
            return None, "not_a_date"
    if field.kind == "bool":
        return (value, None) if isinstance(value, bool) else (None, "not_a_bool")
    if field.kind == "select":
        if field.options:
            allowed = set(field.options)
        elif choices is not None and field.key in choices:
            allowed = set(choices[field.key])
        else:
            allowed = set(suppliers)
        if field.multiple:
            if not isinstance(value, list) or (not value and not field.may_be_empty):
                return None, "choose_one"
            if any(not isinstance(v, str) or v not in allowed for v in value):
                return None, "unknown_choice"
            return [o for o in field.options if o in value], None
        return (value, None) if isinstance(value, str) and value in allowed else (None, "unknown_choice")
    ids = value if field.kind == "entities" else [value]
    stored = set(kept) if isinstance(kept, list) else {kept} if isinstance(kept, str) else set()
    if not isinstance(ids, list) or any(not isinstance(e, str) for e in ids):
        return None, "not_an_entity"
    for entity_id in ids:
        if not _ENTITY_ID.match(entity_id) or entity_id.split(".", 1)[0] != field.domain:
            return None, "not_an_entity"
        if not entity_ok(entity_id) and entity_id not in stored:
            return None, "entity_missing"
    if field.kind == "entities":
        return list(dict.fromkeys(ids)), None
    return value, None


def cross_errors(options: Mapping[str, Any]) -> str | None:
    """Rules over several fields, the same as the options flow (and B41: a climate entity needs the counter)."""
    if options.get(CONF_P1_SOURCE, P1_SOURCE_SINGLE) == P1_SOURCE_PAIR:
        if not (options.get(CONF_P1_IMPORT) and options.get(CONF_P1_EXPORT)):
            return "p1_pair_incomplete"
        if options[CONF_P1_IMPORT] == options[CONF_P1_EXPORT]:
            return "p1_pair_same"
    elif not options.get(CONF_P1_ENTITY):
        return "p1_missing"
    # A climate entity without the counter is hidden in the panel and not used (control.py), so it is
    # kept rather than refused; the options flow of HA still asks for the counter.
    return None


@dataclass(frozen=True, slots=True)
class ChangeResult:
    options: dict[str, Any]
    errors: dict[str, str]
    """Per field key, or ``base`` for a rule over several fields."""
    changed: tuple[str, ...]

    @property
    def reload(self) -> bool:
        return any(BY_KEY[k].reload for k in self.changed)


def apply_changes(
    options: Mapping[str, Any],
    changes: Mapping[str, Any],
    reset: Iterable[str] = (),
    *,
    suppliers: Iterable[str] = (TARIFF_OWN,),
    entity_ok: Callable[[str], bool] = lambda _e: True,
    choices: Mapping[str, Iterable[str]] | None = None,
) -> ChangeResult:
    """New options after ``changes`` (key → value) and ``reset`` (keys back to the standard value).

    An empty value of an optional field removes it, like the options flow does.
    """
    data = dict(options)
    errors: dict[str, str] = {}
    supplier_keys = list(suppliers)
    for key in reset:
        if key not in BY_KEY:
            errors[key] = "unknown_key"
        else:
            data.pop(key, None)
    for key, value in changes.items():
        field = BY_KEY.get(key)
        if field is None:
            errors[key] = "unknown_key"
            continue
        if value in _EMPTY and not (field.kind == "select" and field.multiple):
            if field.optional:
                data.pop(key, None)
            else:
                errors[key] = "required"
            continue
        stored, error = _check(field, value, supplier_keys, entity_ok, choices, options.get(key))
        if error is not None:
            errors[key] = error
        else:
            data[key] = stored
    if not errors and (base := cross_errors(data)) is not None:
        errors["base"] = base
    changed = tuple(k for k in BY_KEY if data.get(k) != options.get(k))
    return ChangeResult(data if not errors else dict(options), errors, changed if not errors else ())
