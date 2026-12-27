"""``datetime.zephyr_vacation_until`` (B42): the end of a vacation; at that moment it switches off.
``datetime.zephyr_vacation_from`` (27-12): the start of a planned vacation; at that moment it switches on."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.datetime import DateTimeEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ZephyrConfigEntry
from .entity import ZephyrVacationEntity
from .vacation import VacationManager

# Quality scale ``parallel-updates``: no limit (0), as Home Assistant already chose for entities
# without a sync update. HA's limit also queues service calls (turn_off, set_value, press) per
# platform: with 1, turning off live control would wait for another switch, like the off-grid
# socket with its check after 15 s. The writer itself already sends commands to a set one by one.
PARALLEL_UPDATES = 0


async def async_setup_entry(hass: HomeAssistant, entry: ZephyrConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    if entry.runtime_data.vacation is not None:
        async_add_entities(
            [ZephyrVacationUntil(entry.runtime_data.vacation, entry), ZephyrVacationFrom(entry.runtime_data.vacation, entry)]
        )


class ZephyrVacationUntil(ZephyrVacationEntity, DateTimeEntity):
    _attr_icon = "mdi:calendar-end"

    def __init__(self, vacation: VacationManager, entry: ZephyrConfigEntry) -> None:
        super().__init__(vacation, entry, "vacation_until", "datetime")

    @property
    def native_value(self) -> datetime | None:
        return self._vacation.state.until

    async def async_set_value(self, value: datetime) -> None:
        self._vacation.set_until(value)


class ZephyrVacationFrom(ZephyrVacationEntity, DateTimeEntity):
    _attr_icon = "mdi:calendar-start"

    def __init__(self, vacation: VacationManager, entry: ZephyrConfigEntry) -> None:
        super().__init__(vacation, entry, "vacation_from", "datetime")

    @property
    def native_value(self) -> datetime | None:
        return self._vacation.state.start

    async def async_set_value(self, value: datetime) -> None:
        self._vacation.set_start(value)
