"""Konstanten für den Weekend Trip Planner."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from homeassistant.const import Platform

from .planner import CATEGORIES, MOODS

DOMAIN = "weekend_trip_planner"
PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.SELECT,
    Platform.BUTTON,
    Platform.DATE,
    Platform.TIME,
]

PLACES_FILENAME = "weekend_trip_planner_places.json"
# Beispieldatei für die README – wird NICHT geladen oder kopiert.
EXAMPLE_PLACES_PATH = Path(__file__).parent / "data" / "default_places.json"
STORE_KEY = f"{DOMAIN}.history"
STORE_VERSION = 1

CONF_WEATHER_ENTITY = "weather_entity"
CONF_MAX_DRIVE_TIME = "max_drive_time_min"
CONF_CATEGORIES = "categories"
CONF_MOOD = "mood"
CONF_COOLDOWN_WEEKS = "cooldown_weeks"
CONF_MAPS_PROVIDER = "maps_provider"
CONF_REDRAW_AFTER_DONE = "redraw_after_done"
CONF_ONLINE_SEARCH = "online_search"
CONF_DESIGN_MIDNIGHT = "design_midnight"
CONF_LOCATION_MODE = "location_mode"
CONF_LOCATION_SEARCH = "location_search"
CONF_LATITUDE = "latitude"
CONF_LONGITUDE = "longitude"
CONF_LOCATION_NAME = "location_name"
LOCATION_HOME = "home"
LOCATION_CUSTOM = "custom"
LOCATION_MODES = (LOCATION_HOME, LOCATION_CUSTOM)

DEFAULT_MAX_DRIVE_TIME = 60
DEFAULT_MOOD = "auto"
DEFAULT_COOLDOWN_WEEKS = 4
DEFAULT_MAPS_PROVIDER = "osm"
DEFAULT_REDRAW_AFTER_DONE = False
DEFAULT_ONLINE_SEARCH = True
DEFAULT_DESIGN_MIDNIGHT = True
DEFAULT_TARGET_TIME = "10:00"

MAPS_PROVIDERS = ("osm", "google")
UPDATE_INTERVAL = timedelta(hours=3)

CACHE_TTL = timedelta(days=7)
MAX_EXTRA_PARTS = 2  # so viele Teilabfragen darf die Suche noch für mehr Vielfalt laden
ENOUGH_SUGGESTIONS = 3  # Hauptvorschlag + 2 Alternativen: dann stoppt die Suche
CACHE_MAX_ENTRIES = 3
SEARCH_RETRY_AFTER = timedelta(minutes=30)  # nach Fehlschlag nicht früher erneut automatisch suchen
SEARCH_MIN_GAP = timedelta(minutes=5)  # manuelle Neusuche frühestens so oft

SERVICE_REFRESH = "refresh"
SERVICE_RELOAD_PLACES = "reload_places"
SERVICE_ADD_PLACE = "add_place"
SERVICE_RESET_HISTORY = "reset_history"
SERVICE_TOGGLE_FAVORITE = "toggle_favorite"
SERVICE_SUGGEST_FAVORITE = "suggest_favorite"
SERVICE_HIDE_PLACE = "hide_place"
SERVICE_UNHIDE_PLACE = "unhide_place"
SERVICE_SEARCH_LOCATION = "search_location"
SERVICE_SET_LOCATION = "set_location"
SERVICE_SET_DESIGN = "set_design"

__all__ = ["CATEGORIES", "MOODS"]
