"""Uhrzeit des Ausflugs."""

from __future__ import annotations

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WeekendTripConfigEntry
from .entity import WeekendTripEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: WeekendTripConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([TripTime(entry.runtime_data)])


class TripTime(WeekendTripEntity, TimeEntity):
    """time.weekend_trip_time: Startzeit, Standard 10:00."""

    _attr_icon = "mdi:clock-start"

    def __init__(self, coordinator) -> None:  # noqa: ANN001
        super().__init__(coordinator, "time", "time")

    @property
    def native_value(self) -> time:
        return self.coordinator.target_time

    async def async_set_value(self, value: time) -> None:
        await self.coordinator.async_set_target_time(value)
