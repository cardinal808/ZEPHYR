"""``switch.zephyr_control``: ZEPHYR controls the battery (live) or only computes (shadow).

Off by default (PLAN-M4b §2.2, L3, L5). After a restart of Home Assistant or a reload,
the switch comes back on only when the option "Live control off after a restart" is
disabled; during the test phase that option is on, so the user confirms every time.

What the user wants (live or not) is kept apart from the state: a start that cannot go
live yet keeps trying and does not turn the wish off, also not over a next restart.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.restore_state import ExtraStoredData, RestoredExtraData, RestoreEntity

from . import ZephyrConfigEntry, ZephyrRuntime
from .const import CONF_LIVE_OFF_AFTER_RESTART, DOMAIN, LOGGER
from .control_offgrid import OffgridMixin
from .coordinator import SetCoordinator
from .core.zensdk import GRID_OFF_OFF
from .elsewhere import ISSUE_LIVE_WAITS, integration_title
from .entity import ZephyrControlEntity, ZephyrSetEntity, ZephyrVacationEntity
from .registry_compat import device_by_identifier, device_subentries, move_device_to_subentry
from .vacation import VacationManager

# Quality scale ``parallel-updates``: no limit (0), as Home Assistant already chose for entities
# without a sync update. HA's limit also queues service calls (turn_off, set_value, press) per
# platform: with 1, turning off live control would wait for another switch, like the off-grid
# socket with its check after 15 s. The writer itself already sends commands to a set one by one.
PARALLEL_UPDATES = 0

RESUME_EVERY = timedelta(seconds=5)
RESUME_FOR = timedelta(minutes=10)
"""After a restart live control comes back as soon as it can: every 5 s for this long, then
a repair issue and every 30 s until it can (or the user switches off)."""
RESUME_SLOW = timedelta(seconds=30)


async def async_setup_entry(hass: HomeAssistant, entry: ZephyrConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    entities: list[SwitchEntity] = [ZephyrControlSwitch(entry.runtime_data, entry)]
    if entry.runtime_data.vacation is not None:
        entities.append(ZephyrVacationSwitch(entry.runtime_data.vacation, entry))
    from .peak_entities import ZephyrPeakSwitch, peak_possible

    if entry.runtime_data.planner is not None:
        entities.append(ZephyrForceChargeSwitch(entry.runtime_data, entry))
    if peak_possible(entry.runtime_data):  # OPDRACHT-capaciteitstarief: only in Flanders
        entities.append(ZephyrPeakSwitch(entry.runtime_data, entry))
    async_add_entities(entities)
    # OPDRACHT-offgrid-stopcontact-entiteit: only for a set that reports an off-grid socket. Under
    # the set's subentry (SPOED set-entiteiten-verdwenen): without it the set's device got linked to
    # the main entry too, and with that HA could drop the set's other entities.
    for key, coordinator in entry.runtime_data.coordinators.items():
        report = coordinator.data.report if coordinator.data is not None else None
        if report is not None and report.grid_off_mode is not None:
            _offgrid_back_to_subentry(hass, entry, key, coordinator)
            async_add_entities([ZephyrOffgridSwitch(key, coordinator, entry)], config_subentry_id=key)


def _offgrid_back_to_subentry(hass: HomeAssistant, entry: ZephyrConfigEntry, subentry_id: str, coordinator: SetCoordinator) -> None:
    """0.8.671–0.8.674 added the off-grid switch without its subentry: move it to the set's subentry
    and unlink the set's device from the main entry again, when nothing else of ZEPHYR uses that link."""
    entities = er.async_get(hass)
    entity_id = entities.async_get_entity_id("switch", DOMAIN, f"{coordinator.serial}_off_grid_socket")
    old = entities.async_get(entity_id) if entity_id else None
    if old is not None and old.config_entry_id == entry.entry_id and old.config_subentry_id != subentry_id:
        entities.async_update_entity(old.entity_id, config_subentry_id=subentry_id)
    devices = dr.async_get(hass)
    device = device_by_identifier(devices, (DOMAIN, coordinator.serial), entry.entry_id)
    if device is None or None not in device_subentries(device, entry.entry_id):
        return  # under its set (on HA ≥ 2026.8 a device has one subentry): nothing to repair
    if any(
        e.config_entry_id == entry.entry_id and e.config_subentry_id is None
        for e in er.async_entries_for_device(entities, device.id, include_disabled_entities=True)
    ):
        return  # something else of ZEPHYR still uses the link with the entry itself
    move_device_to_subentry(devices, device.id, entry.entry_id, subentry_id)
    LOGGER.info("Off-grid socket switch of a set moved back under the set's subentry")


class ZephyrControlSwitch(ZephyrControlEntity, SwitchEntity, RestoreEntity):
    _attr_icon = "mdi:battery-sync"

    def __init__(self, runtime: ZephyrRuntime, entry: ZephyrConfigEntry) -> None:
        super().__init__(runtime, entry, "control", "switch")
        self._entry = entry
        self._resume_unsub: Callable[[], None] | None = None
        self._resume_since: float | None = None
        self._resume_slow = False

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        extra = await self.async_get_last_extra_data()
        stored = extra.as_dict().get("wanted_live") if extra is not None else None
        wanted = stored if isinstance(stored, bool) else last is not None and last.state == STATE_ON
        if not wanted:
            return  # a new installation, or shadow mode before: stay in shadow mode
        if not self._control.shadow:
            return  # live already: the control was handed over at a reload (handover.py)
        self._control.wanted_live = True
        # ``live_off_after_restart`` is no setting any more (migration 1.10); it stays readable for
        # development, where a test keeps live control off after a restart on purpose.
        issue_id = "live_off_after_restart"
        self._control.watch_leftover(issue_id if self._entry.options.get(CONF_LIVE_OFF_AFTER_RESTART, False) else "waiting_to_resume")
        if self._entry.options.get(CONF_LIVE_OFF_AFTER_RESTART, False):
            ir.async_create_issue(
                self.hass, DOMAIN, issue_id, is_fixable=False, severity=ir.IssueSeverity.WARNING, translation_key=issue_id
            )
            return
        # Live before the restart: live again as soon as the P1 reports and the sets are online.
        self._resume_since = time.monotonic()
        self._resume_slow = False
        self._resume_unsub = async_track_time_interval(self.hass, self._try_resume, RESUME_EVERY)
        self.async_on_remove(self._stop_resume)
        await self._try_resume()

    async def _try_resume(self, _now: Any = None) -> None:
        if not self._control.shadow or not self._control.wanted_live:
            self._stop_resume()
            return
        blockers = self._control.live_blockers(fresh=True)
        self._ask_elsewhere()
        if not blockers:
            try:
                await self._control.async_set_live(True, reason="resumed")
            except Exception as err:
                LOGGER.debug("Live control not resumed yet: %s", err)
                return
            LOGGER.info("Live control resumed after the restart")
            ir.async_delete_issue(self.hass, DOMAIN, "live_not_resumed")
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_LIVE_WAITS)
            self._stop_resume()
            self.async_write_ha_state()
            return
        if not self._resume_slow and self._resume_since is not None and time.monotonic() - self._resume_since > RESUME_FOR.total_seconds():
            # Not given up: a set or P1 that comes back later still gets live control back.
            LOGGER.warning("Live control not resumed after the restart yet, trying on: %s", "; ".join(blockers))
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                "live_not_resumed",
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="live_not_resumed",
                translation_placeholders={"reasons": "; ".join(blockers)},
            )
            self._control.note_live("not_resumed", "blocked", blockers=blockers)
            self._resume_slow = True
            if self._resume_unsub is not None:
                self._resume_unsub()
            self._resume_unsub = async_track_time_interval(self.hass, self._try_resume, RESUME_SLOW)

    @callback
    def _ask_elsewhere(self) -> None:
        """SPOED-paneel-loopt-vast (17-12): live was on before the restart and waits for another
        integration that is not confirmed as only reading. Say so in Home Assistant, with the
        confirmation as its fix, so it can be solved without the panel."""
        elsewhere = self._control.runtime.elsewhere
        blocking = elsewhere.blockers if elsewhere is not None else []
        if not blocking:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_LIVE_WAITS)
            return
        integrations = sorted({f["integration"] for f in blocking})
        sets = ", ".join(str(n) for n in sorted({f["set"] for f in blocking}))
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            ISSUE_LIVE_WAITS,
            is_fixable=True,
            data={"integrations": ",".join(integrations), "sets": sets},
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_LIVE_WAITS,
            translation_placeholders={
                "sets": sets,
                "integrations": ", ".join(integration_title(self.hass, d) for d in integrations),
            },
        )

    @callback
    def _stop_resume(self) -> None:
        if self._resume_unsub is not None:
            self._resume_unsub()
            self._resume_unsub = None
        self._resume_since = None
        ir.async_delete_issue(self.hass, DOMAIN, ISSUE_LIVE_WAITS)  # live again, or not wanted any more
        self._resume_slow = False

    @property
    def is_on(self) -> bool:
        return not self._control.shadow

    @property
    def extra_restore_state_data(self) -> ExtraStoredData:
        return RestoredExtraData({"wanted_live": self._control.wanted_live})

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        last = self._control.last_shadow
        return {
            "blockers": self._control.live_blockers() if self._control.shadow else [],
            "wanted_live": self._control.wanted_live,
            "resuming": self._resume_unsub is not None,
            "last_shadow_at": None if last is None else last["time"],
            "last_shadow_reason": None if last is None else last["reason"],
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._stop_resume()
        ir.async_delete_issue(self.hass, DOMAIN, "live_off_after_restart")
        ir.async_delete_issue(self.hass, DOMAIN, "live_not_resumed")
        await self._control.async_set_live(True)
        self._control.wanted_live = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._stop_resume()
        self._control.wanted_live = False
        await self._control.async_set_live(False)
        self.async_write_ha_state()


class ZephyrVacationSwitch(ZephyrVacationEntity, SwitchEntity):
    """``switch.zephyr_vacation`` (B42): away; the planner uses the standby use and learns apart."""

    _attr_icon = "mdi:airplane"

    def __init__(self, vacation: VacationManager, entry: ZephyrConfigEntry) -> None:
        super().__init__(vacation, entry, "vacation", "switch")

    @property
    def is_on(self) -> bool:
        return self._vacation.active()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self._vacation.state
        return {
            "until": None if state.until is None else state.until.isoformat(),
            "automatic": state.auto,
            "since": None if state.started is None else state.started.isoformat(),
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._vacation.set_manual(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._vacation.set_manual(False)


class ZephyrForceChargeSwitch(SwitchEntity):
    """``switch.zephyr_force_charge`` (OPDRACHT-laden-forceren): fill the battery to 100 % on the
    cheapest quarters of the horizon, whatever the gain; goes off by itself once full."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "force_charge"
    _attr_icon = "mdi:battery-charging-high"

    def __init__(self, runtime: ZephyrRuntime, entry: ZephyrConfigEntry) -> None:
        from .entity import installation_device

        self._runtime = runtime
        self._attr_unique_id = f"{entry.entry_id}_force_charge"
        self.entity_id = "switch.zephyr_force_charge"
        self._attr_device_info = installation_device(entry)

    async def async_added_to_hass(self) -> None:
        planner = self._runtime.planner
        if planner is not None:
            self.async_on_remove(planner.async_add_listener(self.async_write_ha_state))

    @property
    def is_on(self) -> bool:
        planner = self._runtime.planner
        return planner is not None and planner.force_charge

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        planner = self._runtime.planner
        since = None if planner is None else planner.force_charge_since
        return {"since": None if since is None else since.isoformat()}

    async def async_turn_on(self, **kwargs: Any) -> None:
        if self._runtime.planner is not None:
            self._runtime.planner.set_force_charge(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        if self._runtime.planner is not None:
            self._runtime.planner.set_force_charge(False)


class ZephyrOffgridSwitch(ZephyrSetEntity, SwitchEntity):
    """OPDRACHT-offgrid-stopcontact-entiteit: the off-grid socket of a set, for automations (a fan
    on the inverter temperature, say). The state is what the set reports (*eco* counts as on);
    switching goes the panel's way: only live, within the set's flash limit, checked after 15 s."""

    def __init__(self, key: str, coordinator: SetCoordinator, entry: ZephyrConfigEntry) -> None:
        super().__init__(coordinator, entry, "off_grid_socket", "switch")
        self._key = key
        self._runtime = entry.runtime_data

    def _mode(self) -> int | None:
        data = self.coordinator.data
        return data.report.grid_off_mode if data is not None and data.report is not None else None

    @property
    def is_on(self) -> bool | None:
        mode = self._mode()
        return None if mode is None else mode != GRID_OFF_OFF

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        mode = self._mode()
        control = self._runtime.control
        state = control.offgrid.get(self._key, {}) if control is not None else {}
        return {
            "mode": None if mode is None else OffgridMixin.OFFGRID_MODES.get(mode, str(mode)),
            "pending": state.get("pending"),
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._switch("on")

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._switch("off")

    async def _switch(self, mode: str) -> None:
        control = self._runtime.control
        if control is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="offgrid_not_supported")
        why = await control.async_set_offgrid(self._key, mode, source="switch")
        if why is not None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key=f"offgrid_{why}")
        self.async_write_ha_state()
