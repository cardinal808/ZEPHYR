"""The set's own charge limit (chargeMaxLimit) on the user's request: zephyr/sets/charge_max."""

from __future__ import annotations

from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant

from custom_components.zephyr.const import DOMAIN
from custom_components.zephyr.core.zensdk import ZenSdkError, validate_command

from .conftest import FakeSets
from .test_live import _switch
from .test_offgrid import _report, coordinator_key
from .test_shadow import _install_with_p1, _p1


async def _send(client: Any, **msg: Any) -> dict[str, Any]:
    await client.send_json_auto_id(msg)
    return await client.receive_json()


def test_the_charge_limit_is_written_alone_and_never_the_inverter_limit() -> None:
    validate_command({"chargeMaxLimit": 2400})
    with pytest.raises(ZenSdkError):
        validate_command({"chargeMaxLimit": 2400, "acMode": 1})
    with pytest.raises(ZenSdkError):
        validate_command({"inverseMaxPower": 2400})


async def test_raising_the_charge_limit_on_request(
    hass: HomeAssistant, fake_sets: FakeSets, freezer: FrozenDateTimeFactory, hass_ws_client: Any
) -> None:
    await _install_with_p1(hass, fake_sets)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    key = coordinator_key(entry)
    client = await hass_ws_client(hass)
    # Shadow mode: nothing written.
    reply = await _send(client, type="zephyr/sets/charge_max", set_id=key, w=1500)
    assert reply["error"]["code"] == "shadow" and not [w for _, w in fake_sets.writes if "chargeMaxLimit" in w]
    await _p1(hass, freezer, 300)
    await _switch(hass, True)
    await _report(hass, fake_sets, freezer, 5, chargeMaxLimit=1200)
    coordinator = entry.runtime_data.coordinators[key]
    model = coordinator.power_limits()["charge"]["model"]
    assert model and model > 1200
    reply = await _send(client, type="zephyr/sets/charge_max", set_id=key, w=model + 100)
    assert reply["error"]["code"] == "too_high"
    before = len(fake_sets.writes)
    reply = await _send(client, type="zephyr/sets/charge_max", set_id=key)  # the model's maximum
    assert reply["success"] is True
    assert [w for _, w in fake_sets.writes[before:] if "chargeMaxLimit" in w] == [{"chargeMaxLimit": model}]
    # The set reports it: ZEPHYR's own change on request, not "by another system".
    changed_at = coordinator.limit_changed_at  # the 1200 W from before (another system)
    await _report(hass, fake_sets, freezer, 5, chargeMaxLimit=model)
    assert coordinator.events[-1][1] == "max_limit_own" and coordinator.limit_changed_at == changed_at
    assert coordinator.own_charge_limit is None
    # Already so: nothing written again.
    before = len(fake_sets.writes)
    assert (await _send(client, type="zephyr/sets/charge_max", set_id=key))["success"] is True
    assert not [w for _, w in fake_sets.writes[before:] if "chargeMaxLimit" in w]
