"""Sensoren: Vorschlag und Favoriten."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WeekendTripConfigEntry
from .entity import WeekendTripEntity
from .planner import NO_PLACE_DE


async def async_setup_entry(
    hass: HomeAssistant, entry: WeekendTripConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([SuggestionSensor(coordinator), FavoritesSensor(coordinator)])


class SuggestionSensor(WeekendTripEntity, SensorEntity):
    """sensor.weekend_trip_suggestion: Zustand = Zielname, Details in den Attributen."""

    _attr_icon = "mdi:map-marker-star"

    def __init__(self, coordinator) -> None:  # noqa: ANN001
        super().__init__(coordinator, "suggestion", "sensor")

    @property
    def native_value(self) -> str:
        return (self.coordinator.data or {}).get("name", NO_PLACE_DE)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        d = self.coordinator.data or {}
        return {
            "status": d.get("status", "no_data"),
            "target_date": d.get("target_date"),
            "target_time": d.get("target_time"),
            "target_past": d.get("target_past", False),
            "max_drive_time_min": d.get("max_drive_time_min"),
            "place": d.get("place"),
            "alternatives": d.get("alternatives", []),
            "near_miss": d.get("near_miss", []),
            "weather": d.get("weather"),
            "forecast_days": d.get("forecast_days", []),
            "mood": d.get("mood"),
            "offline": d.get("offline", False),
            "online_search": d.get("online_search", True),
            "design_midnight": d.get("design_midnight", True),
            "places_count": d.get("places_count", 0),
            "last_search": d.get("last_search"),
            "place_errors": d.get("place_errors", []),
            "location": d.get("location"),
            "more_available": d.get("more_available", False),
        }


class FavoritesSensor(WeekendTripEntity, SensorEntity):
    """sensor.weekend_trip_favorites: Zustand = Anzahl, Attribut places = Favoriten."""

    _attr_icon = "mdi:heart"
    _attr_native_unit_of_measurement = None

    def __init__(self, coordinator) -> None:  # noqa: ANN001
        super().__init__(coordinator, "favorites", "sensor")

    @property
    def native_value(self) -> int:
        return len((self.coordinator.data or {}).get("favorites", []))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        d = self.coordinator.data or {}
        return {
            "places": d.get("favorites", []),
            "hidden": d.get("hidden", []),
            "target_date": d.get("target_date"),
            "target_time": d.get("target_time"),
        }
