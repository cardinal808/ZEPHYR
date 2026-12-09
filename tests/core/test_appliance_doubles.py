"""OPDRACHT-apparaat-en-grote-verbruiker-dubbel: the same appliance in both lists counts once."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.zephyr.core.aircos import AircoConfig, appliance_doubles
from custom_components.zephyr.core.forecast_plan import HorizonSlot, with_appliances
from custom_components.zephyr.core.load_profile import HourEnergy, profile_from_history

T0 = datetime(2026, 11, 26, 10, 0, tzinfo=UTC)
Q = timedelta(minutes=15)


def _consumer(cid: str, energy: str, power: str | None = None) -> AircoConfig:
    return AircoConfig(id=cid, name=cid, energy_entity=energy, power_entity=power, kind="other")


def test_the_same_entity_or_device_is_a_double() -> None:
    consumers = [_consumer("boiler", "sensor.boiler_kwh"), _consumer("dish", "sensor.dish_kwh", "sensor.dish_w")]
    assert {a: c.id for a, c in appliance_doubles({"a1": "sensor.dish_w"}, consumers).items()} == {"a1": "dish"}
    # Another entity of the same plug (HA device): also the same appliance.
    devices = {"sensor.plug_w": "dev1", "sensor.dish_kwh": "dev1", "sensor.boiler_kwh": "dev2"}
    assert {a: c.id for a, c in appliance_doubles({"a1": "sensor.plug_w"}, consumers, devices).items()} == {"a1": "dish"}
    # Different meters, different devices: none.
    assert appliance_doubles({"a1": "sensor.washer_w"}, consumers, devices) == {}


def test_a_doubled_run_is_planned_as_excluded_load() -> None:
    slots = [HorizonSlot(T0 + i * Q, 0.1, 0.2, 0.05, 0.1, 0.0, False) for i in range(2)]
    out = with_appliances(slots, {T0: 0.5, T0 + Q: 0.3}, {T0: 0.5})
    assert out[0].load_kwh == pytest.approx(0.1) and out[0].excluded_kwh == pytest.approx(0.5)
    assert out[1].load_kwh == pytest.approx(0.4) and out[1].excluded_kwh == 0.0


def test_the_excluded_profile_leaves_out_the_doubled_runs() -> None:
    hour = HourEnergy(T0, import_kwh=2.0, export_kwh=0.0, solar_kwh=0.0, battery_kwh=0.0, excluded_kwh=1.2, double_kwh=1.0)
    assert hour.house_kwh == pytest.approx(0.8)  # total − the run once
    assert profile_from_history([hour], excluded=True).mean == pytest.approx(0.2)
