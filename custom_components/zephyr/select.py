"""Mode of the installation."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import ExtraStoredData, RestoredExtraData, RestoreEntity

from . import ZephyrConfigEntry, ZephyrRuntime
from .core.engine import Mode, mode_options
from .entity import ZephyrControlEntity

# Quality scale ``parallel-updates``: no limit (0), as Home Assistant already chose for entities
# without a sync update. HA's limit also queues service calls (turn_off, set_value, press) per
# platform: with 1, turning off live control would wait for another switch, like the off-grid
# socket with its check after 15 s. The writer itself already sends commands to a set one by one.
PARALLEL_UPDATES = 0


async def async_setup_entry(hass: HomeAssistant, entry: ZephyrConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([ZephyrModeSelect(entry.runtime_data, entry)])


class ZephyrModeSelect(ZephyrControlEntity, SelectEntity, RestoreEntity):
    def __init__(self, runtime: ZephyrRuntime, entry: ZephyrConfigEntry) -> None:
        super().__init__(runtime, entry, "mode", "select")
        # Dynamic Forecasting only when the planner runs (a price sensor is chosen).
        self._attr_options = [m.value for m in mode_options(runtime.planner is not None)]

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        extra = await self.async_get_last_extra_data()
        since = (extra.as_dict() if extra is not None else {}).get("mode_since")
        if last is not None and last.state in self._attr_options:
            mode = Mode(last.state)
            # A fast mode does not survive a restart: its goal was tied to that moment.
            if mode not in (Mode.FAST_CHARGE, Mode.FAST_DISCHARGE):
                # The moment it was chosen stays (a restart is no new choice); unknown stays unknown.
                self._control.async_set_mode(mode, since=since if isinstance(since, str) else None)
                if not isinstance(since, str):
                    self._control.mode_since = None

    @property
    def extra_restore_state_data(self) -> ExtraStoredData:
        """OPDRACHT-modus-sinds-melding-48-uur: when the mode last changed, kept over a restart."""
        return RestoredExtraData({"mode_since": self._control.mode_since})

    @property
    def current_option(self) -> str:
        return self._control.engine.mode.value

    async def async_select_option(self, option: str) -> None:
        self._control.async_set_mode(Mode(option))
        self.async_write_ha_state()
