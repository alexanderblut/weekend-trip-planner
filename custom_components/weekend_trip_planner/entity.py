"""Gemeinsame Basisklasse."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import WeekendTripCoordinator


class WeekendTripEntity(CoordinatorEntity[WeekendTripCoordinator]):
    """Basis für alle Entitäten der Integration."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: WeekendTripCoordinator, key: str, platform: str) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_translation_key = key
        # Feste, vorhersagbare Entity-IDs: sensor.weekend_trip_saturday usw.
        self.entity_id = f"{platform}.weekend_trip_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name="Weekend Trip Planner",
            entry_type=DeviceEntryType.SERVICE,
        )
