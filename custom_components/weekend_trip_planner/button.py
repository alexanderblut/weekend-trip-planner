"""Buttons: neu würfeln und als besucht markieren."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WeekendTripConfigEntry
from .entity import WeekendTripEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: WeekendTripConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([RerollButton(coordinator), DoneButton(coordinator)])


class RerollButton(WeekendTripEntity, ButtonEntity):
    """button.weekend_trip_reroll"""

    _attr_icon = "mdi:dice-multiple"

    def __init__(self, coordinator) -> None:  # noqa: ANN001
        super().__init__(coordinator, "reroll", "button")

    async def async_press(self) -> None:
        await self.coordinator.async_reroll()


class DoneButton(WeekendTripEntity, ButtonEntity):
    """button.weekend_trip_mark_done"""

    _attr_icon = "mdi:check-circle-outline"

    def __init__(self, coordinator) -> None:  # noqa: ANN001
        super().__init__(coordinator, "mark_done", "button")

    async def async_press(self) -> None:
        await self.coordinator.async_mark_done()
