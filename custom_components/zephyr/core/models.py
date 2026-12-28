"""Data models for one Zendure set, as read from the local zenSDK API."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum, StrEnum


class AcMode(IntEnum):
    """Direction of the AC side, as written to and reported by the set."""

    CHARGE = 1
    DELIVER = 2


class PackState(IntEnum):
    """State of the battery as a whole or of a single pack."""

    STANDBY = 0
    CHARGING = 1
    DELIVERING = 2


class GridReverse(IntEnum):
    """Export of surplus solar power to the grid (see TOETS-gridreverse)."""

    OFF = 0
    ALLOWED = 1
    BLOCKED = 2


class SetStatus(StrEnum):
    """Derived status of a set (SPEC-basis §3.3, SPEC-entiteiten §3)."""

    OFFLINE = "offline"
    FAULT = "fault"
    CALIBRATING = "calibrating"
    BYPASS = "bypass"
    STANDBY = "standby"
    CHARGING = "charging"
    DISCHARGING = "discharging"
    FULL = "full"
    EMPTY = "empty"


@dataclass(frozen=True, slots=True)
class PackReport:
    """One battery pack, values already scaled to SI units."""

    serial: str
    pack_type: int
    soc: float
    """State of charge in %."""
    state: PackState | None
    power: float
    """Battery-side power in W, signed: + charging, − delivering."""
    max_temperature: float | None
    """Highest cell temperature in °C."""
    voltage: float | None
    """Pack voltage in V."""
    current: float | None
    """Pack current in A, signed: + charging, − delivering."""
    cell_voltage_max: float | None
    cell_voltage_min: float | None
    firmware: int | None


@dataclass(frozen=True, slots=True)
class SetReport:
    """One report of a set, interpreted and scaled.

    All power values are in W. ``battery_power_ac`` and
    ``battery_power_dc`` follow the ZEPHYR sign convention.
    """

    serial: str
    product: str
    timestamp: int | None

    soc: float
    """Average state of charge in %."""

    grid_input_power: float
    """AC power the set takes from the house wiring (charging), W ≥ 0."""
    output_home_power: float
    """AC power the set delivers to the house wiring, W ≥ 0."""
    charge_power_ac: float
    """`outputPackPower`: AC-side charging power, W ≥ 0."""
    deliver_power_ac: float
    """`packInputPower`: AC-side delivering power, W ≥ 0."""
    solar_power: float
    solar_power_inputs: tuple[float, ...]
    offgrid_power: float

    ac_exchange: float
    """What the set exchanges with the house wiring (``gridInputPower − outputHomePower``): + taking,
    − giving. The P1 sees this: everything that balances against the P1 uses it. It includes what
    the set passes through to its off-grid socket from the grid (OPDRACHT-offgrid-niet-als-laden).
    Includes solar from the set's own PV inputs (SPEC-basis §3.1)."""
    battery_power_ac: float
    """Charging (+) or delivering (−) of the battery on the AC side: ``ac_exchange`` minus what the
    off-grid socket uses (a negative ``gridOffPower`` feeds in and is not subtracted). A fridge on
    the off-grid socket fed from the grid is not charging; fed from the battery it is delivering.
    For status, sensors, totals and the flow."""
    battery_power_dc: float | None
    """Sum of the packs' battery-side power: + charging, − delivering."""

    ac_mode: AcMode | None
    input_limit: int
    output_limit: int
    smart_mode: int | None
    ac_status: int | None
    """0 off, 1 delivering, 2 charging (state of the AC relay)."""
    pack_state: PackState | None

    min_soc: float | None
    """Minimum SOC stored on the set, in %."""
    max_soc: float | None
    """Maximum SOC stored on the set, in %."""

    charge_max_limit: int | None
    inverse_max_power: int | None
    grid_reverse: GridReverse | None
    reverse_state: int | None

    bypass: bool
    calibrating: bool
    soc_limit_charge_stopped: bool
    soc_limit_discharge_stopped: bool
    fault: bool
    fault_level: int
    """Undocumented severity reported by the set; informative only (see ``fault``)."""
    heating: bool

    enclosure_temperature: float | None
    remaining_discharge_minutes: int | None
    """Minutes the set reports until empty; None when unknown."""
    battery_voltage: float | None
    rssi: int | None
    pack_count: int
    packs: tuple[PackReport, ...] = field(default_factory=tuple)
    grid_off_mode: int | None = None
    """``gridOffMode`` of the off-grid socket: 0 on, 1 economic, 2 off; None when the set has none."""
    message_id: int | None = None
    """``messageId`` of the report: counts up; a drop means the set restarted."""
    ac_pv_switch: int | None = None
    """``pvacSwitch`` of a SolarFlow Mix: 1 the PV-IN AC port (an inverter coupled on the AC side)
    is open, 0 closed; None when the set has no such port."""
    ac_coupling_state: int | None = None
    """``acCouplingState`` of a SolarFlow Mix, as reported (meaning not documented)."""
    pass_value: int = 0
    """``pass`` as reported (1 solar through, 3 the off-grid socket fed from the grid, 2 not known)."""
    stale_power: bool = False
    """OPDRACHT-na-herstart-ha-bevroren-rapport: ``outputHomePower`` more than the set can give
    (packs + solar + grid), seen frozen for 15 min after a 0 W command while exporting. Its power
    is then taken from the packs, and a ``pass`` with it is no bypass."""
    offgrid_inflow: float = 0.0
    """W coming in through the off-grid socket (28-12: an inverter on the socket of a 2400 AC+;
    ``gridOffPower`` negative). Counted in ``solar_power`` too: solar at the set, not via the house."""
    ac_pv_power: float | None = None
    """OPDRACHT-mix-pv-in-ac-poort (a): estimated W of the inverter on the PV-IN AC port, from the
    set's balance (what goes out and into the pack minus what comes from the grid and the pack).
    It passes through the set: in ``output_home_power`` and ``ac_exchange``, not in ``solar_power``.
    None without the port."""

    @property
    def pack_power_ac(self) -> float:
        """W into (+) or out of (−) the packs: without the AC-coupled solar passing through."""
        return self.charge_power_ac - self.deliver_power_ac

    @property
    def max_pack_temperature(self) -> float | None:
        """Highest temperature over all packs, in °C."""
        temps = [p.max_temperature for p in self.packs if p.max_temperature is not None]
        return max(temps) if temps else None
