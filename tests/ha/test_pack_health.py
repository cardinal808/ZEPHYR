"""Newer Mix firmware reports the health of each pack in ``packData``: summarised in the diagnostics."""

from __future__ import annotations

from custom_components.zephyr.diagnostics import _pack_health

OLD = {
    "sn": "X",
    "packType": 70,
    "socLevel": 74,
    "state": 2,
    "power": 5,
    "maxTemp": 2930,
    "totalVol": 2676,
    "batcur": 65534,
    "maxVol": 338,
    "minVol": 334,
    "softVersion": 4144,
}
NEW = {
    **OLD,
    "softVersion": 4147,
    "socePct": 100,
    "batSysSocPct": 15,
    "batInitRtePct": 94,
    "batRemRtePct": 59,
    "batCycleNbr": 50,
    "batRateEngkWh": 8,
    "batRemAvlEngkWh": 8,
    "curSelfDischRatePct": 3.5,
    "deepDischCountNbr": 0,
    "soc20PowerFadeRatePct": 0,
    "soc20RemPowerW": 1459,
    "soc80RemPowerW": 4019,
    "batNewField": 1,
}


def test_old_firmware_adds_nothing() -> None:
    assert _pack_health({"packData": [OLD]}) == {}


def test_new_firmware_health_per_pack_and_new_fields() -> None:
    out = _pack_health({"packData": [NEW, OLD]})
    first = out["pack_health"][0]
    assert first["pack"] == 1 and first["softVersion"] == 4147
    assert first["batRemRtePct"] == 59 and first["batCycleNbr"] == 50 and first["batRemAvlEngkWh"] == 8
    assert "sn" not in first
    assert out["pack_health"][1] == {"pack": 2, "softVersion": 4144}
    # The power at 20 % and 80 % charge is health, not an unknown field.
    assert first["soc20RemPowerW"] == 1459 and first["soc80RemPowerW"] == 4019 and first["soc20PowerFadeRatePct"] == 0
    assert out["pack_new_fields"] == ["batNewField"]
