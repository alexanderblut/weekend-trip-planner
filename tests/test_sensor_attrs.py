"""Der Hauptsensor muss alle Attribute weitergeben, die die Seite braucht."""
from __future__ import annotations

from unittest.mock import MagicMock

from custom_components.weekend_trip_planner.sensor import SuggestionSensor


def test_suggestion_sensor_exposes_location_and_more_available() -> None:
    sensor = SuggestionSensor.__new__(SuggestionSensor)
    sensor.coordinator = MagicMock()
    sensor.coordinator.data = {
        "status": "ok",
        "location": {"mode": "home", "name": "Test", "rounded_lat": 52.52, "rounded_lon": 13.4},
        "more_available": True,
    }
    attrs = sensor.extra_state_attributes
    assert attrs["location"]["mode"] == "home"
    assert attrs["more_available"] is True


def test_suggestion_sensor_defaults_without_data() -> None:
    sensor = SuggestionSensor.__new__(SuggestionSensor)
    sensor.coordinator = MagicMock()
    sensor.coordinator.data = None
    attrs = sensor.extra_state_attributes
    assert attrs["location"] is None
    assert attrs["more_available"] is False


def test_suggestion_sensor_exposes_design_flag() -> None:
    sensor = SuggestionSensor.__new__(SuggestionSensor)
    sensor.coordinator = MagicMock()
    sensor.coordinator.data = {"status": "ok", "design_midnight": False}
    assert sensor.extra_state_attributes["design_midnight"] is False
    sensor.coordinator.data = None
    assert sensor.extra_state_attributes["design_midnight"] is True  # Standard: Mitternacht
