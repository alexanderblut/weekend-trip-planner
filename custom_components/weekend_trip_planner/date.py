"""Datum des Ausflugs."""

from __future__ import annotations

from datetime import date

from homeassistant.components.date import DateEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WeekendTripConfigEntry
from .entity import WeekendTripEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: WeekendTripConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([TripDate(entry.runtime_data)])


class TripDate(WeekendTripEntity, DateEntity):
    """date.weekend_trip_day: Standard nächster Samstag, erlaubt heute bis heute + 6 Tage."""

    _attr_icon = "mdi:calendar-star"

    def __init__(self, coordinator) -> None:  # noqa: ANN001
        super().__init__(coordinator, "day", "date")

    @property
    def native_value(self) -> date:
        return self.coordinator.target_date

    async def async_set_value(self, value: date) -> None:
        await self.coordinator.async_set_target_date(value)
