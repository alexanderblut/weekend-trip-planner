"""Auswahl der Stimmung."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WeekendTripConfigEntry
from .coordinator import WeekendTripCoordinator
from .entity import WeekendTripEntity
from .planner import MOODS


async def async_setup_entry(
    hass: HomeAssistant, entry: WeekendTripConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([MoodSelect(entry.runtime_data)])


class MoodSelect(WeekendTripEntity, SelectEntity):
    """select.weekend_trip_mood"""

    _attr_icon = "mdi:emoticon-outline"
    _attr_options = list(MOODS)

    def __init__(self, coordinator: WeekendTripCoordinator) -> None:
        super().__init__(coordinator, "mood", "select")

    @property
    def current_option(self) -> str:
        return self.coordinator.mood

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_mood(option)
