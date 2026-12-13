"""The diagnostics as a zip from the panel (same content as HA's download, packed)."""

from __future__ import annotations

import io
import json
import zipfile
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from .conftest import FakeSets
from .test_planner import PRICE, _set_prices, _setup, _test_day  # noqa: F401 (_test_day: autouse)


async def test_the_diagnostics_come_as_a_zip_for_admins(
    hass: HomeAssistant,
    fake_sets: FakeSets,
    freezer: FrozenDateTimeFactory,
    hass_client_no_auth: Any,
    hass_admin_user: Any,
    hass_read_only_user: Any,
) -> None:
    from custom_components.zephyr.diagnostics import async_get_config_entry_diagnostics
    from custom_components.zephyr.panel import DiagnosticsZipView

    assert await async_setup_component(hass, "http", {})
    hass.http.register_view(DiagnosticsZipView())
    _set_prices(hass)
    entry = await _setup(hass, fake_sets, freezer, (9, 0), price_entity=PRICE)
    http = await hass_client_no_auth()

    async def token(user: Any) -> dict[str, str]:
        refresh = await hass.auth.async_create_refresh_token(user, "https://example.com/app")
        return {"Authorization": f"Bearer {hass.auth.async_create_access_token(refresh)}"}

    response = await http.get("/api/zephyr/diagnostics.zip", headers=await token(hass_admin_user))
    assert response.status == 200 and response.content_type == "application/zip"
    assert "zephyr-diagnostics-" in response.headers["Content-Disposition"]
    body = await response.read()
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        (name,) = archive.namelist()
        assert name.startswith("zephyr-diagnostics-") and name.endswith(".json")
        content = json.loads(archive.read(name))
    assert content["integration"]["domain"] == "zephyr" and "version" in content["home_assistant"]
    direct = await async_get_config_entry_diagnostics(hass, entry)
    assert set(content["data"]) == set(direct)
    sizes = content["data"]["sizes_kb"]
    assert list(sizes) == sorted(sizes, key=lambda k: -sizes[k]) and "sets" in sizes  # largest first
    assert len(body) < len(json.dumps(content)) / 3  # packed
    assert (await http.get("/api/zephyr/diagnostics.zip", headers=await token(hass_read_only_user))).status == 403
    assert (await http.get("/api/zephyr/diagnostics.zip")).status == 401
