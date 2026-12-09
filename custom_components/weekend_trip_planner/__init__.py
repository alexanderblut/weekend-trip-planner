"""Weekend Trip Planner: Ausflugsvorschlag für einen frei gewählten Tag und eine Uhrzeit."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_LATITUDE,
    CONF_DESIGN_MIDNIGHT,
    CONF_LOCATION_MODE,
    CONF_LOCATION_NAME,
    CONF_LONGITUDE,
    DOMAIN,
    LOCATION_CUSTOM,
    LOCATION_HOME,
    PLATFORMS,
    SERVICE_ADD_PLACE,
    SERVICE_HIDE_PLACE,
    SERVICE_REFRESH,
    SERVICE_RELOAD_PLACES,
    SERVICE_RESET_HISTORY,
    SERVICE_SEARCH_LOCATION,
    SERVICE_SET_DESIGN,
    SERVICE_SET_LOCATION,
    SERVICE_SUGGEST_FAVORITE,
    SERVICE_TOGGLE_FAVORITE,
    SERVICE_UNHIDE_PLACE,
)
from .coordinator import WeekendTripCoordinator
from .geocode import GeocodeError, async_search_location, validate_location
from .planner import CATEGORIES, COST_LEVELS, ENVIRONMENTS, WEATHER_TAGS
from .storage import TripStore

_LOGGER = logging.getLogger(__name__)

PANEL_URL_PATH = "ausfluege"
PANEL_ELEMENT = "weekend-trip-planner-panel"
PANEL_STATIC_URL = f"/{DOMAIN}_static"
PANEL_FRONTEND_DIR = Path(__file__).parent / "frontend"
PANEL_JS = "weekend-trip-planner-panel.js"
_PANEL_KEY = f"{DOMAIN}_panel"

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type WeekendTripConfigEntry = ConfigEntry[WeekendTripCoordinator]

ADD_PLACE_SCHEMA = vol.Schema(
    {
        vol.Optional("id"): cv.string,
        vol.Required("name"): cv.string,
        vol.Optional("description", default=""): cv.string,
        vol.Required("category"): vol.In(CATEGORIES),
        vol.Optional("environment", default="mixed"): vol.In(ENVIRONMENTS),
        vol.Optional("weather_suitability", default=[]): vol.All(
            cv.ensure_list, [vol.In(WEATHER_TAGS)]
        ),
        vol.Optional("drive_time_min", default=30): vol.All(vol.Coerce(int), vol.Range(min=0, max=600)),
        vol.Optional("duration_hours", default=3): vol.All(vol.Coerce(float), vol.Range(min=0.25, max=48)),
        vol.Optional("cost_level", default="low"): vol.In(COST_LEVELS),
        vol.Optional("tags", default=[]): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional("maps_url", default=""): cv.string,
        vol.Optional("opening_hours"): vol.Any(None, cv.string, dict),
        vol.Optional("lat"): vol.Coerce(float),
        vol.Optional("lon"): vol.Coerce(float),
    }
)
PLACE_ID_SCHEMA = vol.Schema({vol.Required("place_id"): cv.string})
REFRESH_SCHEMA = vol.Schema({vol.Optional("search_again", default=False): cv.boolean})

SEARCH_LOCATION_SCHEMA = vol.Schema({vol.Required("query"): cv.string})
SET_DESIGN_SCHEMA = vol.Schema({vol.Required("midnight"): cv.boolean})

SET_LOCATION_SCHEMA = vol.Schema(
    {
        vol.Optional("latitude"): vol.Coerce(float),
        vol.Optional("longitude"): vol.Coerce(float),
        vol.Optional("name", default=""): cv.string,
        vol.Optional("use_home", default=False): cv.boolean,
    }
)

# Entitäten aus Version 0.1.0 (Samstag/Sonntag), die beim Start aufgeräumt werden
_OLD_KEYS = (
    "saturday", "sunday", "reroll_saturday", "reroll_sunday",
    "mark_saturday_done", "mark_sunday_done",
)


def _coordinators(hass: HomeAssistant) -> list[WeekendTripCoordinator]:
    return [
        entry.runtime_data
        for entry in hass.config_entries.async_entries(DOMAIN)
        if getattr(entry, "runtime_data", None) is not None
    ]


def _require_coordinators(hass: HomeAssistant) -> list[WeekendTripCoordinator]:
    coordinators = _coordinators(hass)
    if not coordinators:
        raise HomeAssistantError("Der Weekend Trip Planner ist nicht eingerichtet")
    return coordinators


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Dienste registrieren (einmalig, unabhängig von Config Entries)."""

    async def handle_refresh(call: ServiceCall) -> None:
        for coordinator in _require_coordinators(hass):
            await coordinator.async_refresh_plan(call.data["search_again"])

    async def handle_reload_places(call: ServiceCall) -> None:
        for coordinator in _require_coordinators(hass):
            await coordinator.async_reload_places()

    async def handle_add_place(call: ServiceCall) -> None:
        coordinators = _require_coordinators(hass)
        # Die Orte-Datei liegt im Config-Ordner und ist für alle Einträge dieselbe.
        await coordinators[0].async_add_place(dict(call.data))
        for other in coordinators[1:]:
            await other.async_reload_places()

    async def handle_reset_history(call: ServiceCall) -> None:
        for coordinator in _require_coordinators(hass):
            await coordinator.async_reset_history()

    async def handle_toggle_favorite(call: ServiceCall) -> None:
        for coordinator in _require_coordinators(hass):
            await coordinator.async_toggle_favorite(call.data["place_id"])

    async def handle_suggest_favorite(call: ServiceCall) -> None:
        for coordinator in _require_coordinators(hass):
            await coordinator.async_suggest(call.data["place_id"])

    async def handle_hide_place(call: ServiceCall) -> None:
        for coordinator in _require_coordinators(hass):
            await coordinator.async_hide(call.data["place_id"])

    async def handle_unhide_place(call: ServiceCall) -> None:
        for coordinator in _require_coordinators(hass):
            await coordinator.async_unhide(call.data["place_id"])

    async def handle_search_location(call: ServiceCall) -> ServiceResponse:
        try:
            results = await async_search_location(async_get_clientsession(hass), call.data["query"])
        except GeocodeError as err:
            raise ServiceValidationError(str(err)) from err
        return {"results": results}

    async def handle_set_location(call: ServiceCall) -> None:
        coordinators = _require_coordinators(hass)
        if call.data["use_home"]:
            changes: dict[str, Any] = {CONF_LOCATION_MODE: LOCATION_HOME}
            drop = (CONF_LATITUDE, CONF_LONGITUDE, CONF_LOCATION_NAME)
        else:
            if "latitude" not in call.data or "longitude" not in call.data:
                raise ServiceValidationError("Bitte Breitengrad und Längengrad angeben oder use_home verwenden.")
            try:
                loc = validate_location(call.data["latitude"], call.data["longitude"], call.data["name"])
            except ValueError as err:
                raise ServiceValidationError(str(err)) from err
            changes = {
                CONF_LOCATION_MODE: LOCATION_CUSTOM,
                CONF_LATITUDE: loc["latitude"],
                CONF_LONGITUDE: loc["longitude"],
                CONF_LOCATION_NAME: loc["name"],
            }
            drop = ()
        for coordinator in coordinators:
            entry = coordinator.config_entry
            options = {k: v for k, v in entry.options.items() if k not in drop}
            options.update(changes)
            if options != dict(entry.options):  # löst das Neuladen des Eintrags aus
                hass.config_entries.async_update_entry(entry, options=options)

    async def handle_set_design(call: ServiceCall) -> None:
        for coordinator in _require_coordinators(hass):
            entry = coordinator.config_entry
            options = dict(entry.options)
            options[CONF_DESIGN_MIDNIGHT] = call.data["midnight"]
            if options != dict(entry.options):  # löst das Neuladen des Eintrags aus
                hass.config_entries.async_update_entry(entry, options=options)

    hass.services.async_register(DOMAIN, SERVICE_REFRESH, handle_refresh, schema=REFRESH_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_SEARCH_LOCATION, handle_search_location,
        schema=SEARCH_LOCATION_SCHEMA, supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(DOMAIN, SERVICE_SET_LOCATION, handle_set_location, schema=SET_LOCATION_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_SET_DESIGN, handle_set_design, schema=SET_DESIGN_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_RELOAD_PLACES, handle_reload_places)
    hass.services.async_register(DOMAIN, SERVICE_ADD_PLACE, handle_add_place, schema=ADD_PLACE_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_RESET_HISTORY, handle_reset_history)
    hass.services.async_register(DOMAIN, SERVICE_TOGGLE_FAVORITE, handle_toggle_favorite, schema=PLACE_ID_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_SUGGEST_FAVORITE, handle_suggest_favorite, schema=PLACE_ID_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_HIDE_PLACE, handle_hide_place, schema=PLACE_ID_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_UNHIDE_PLACE, handle_unhide_place, schema=PLACE_ID_SCHEMA)
    return True


def _integration_version() -> str:
    try:
        return str(json.loads((Path(__file__).parent / "manifest.json").read_text("utf-8")).get("version", "0"))
    except (OSError, ValueError):
        return "0"


async def _async_register_panel(hass: HomeAssistant) -> None:
    """Seitenleisten-Panel „Ausflüge“ einmalig anmelden (kein Eingriff in configuration.yaml)."""
    if hass.data.get(_PANEL_KEY):
        return
    try:
        await hass.http.async_register_static_paths(
            [StaticPathConfig(PANEL_STATIC_URL, str(PANEL_FRONTEND_DIR), False)]
        )
    except RuntimeError:
        # Pfad ist schon registriert (z. B. nach Neuladen) – ist unkritisch.
        _LOGGER.debug("Statischer Pfad %s war schon registriert", PANEL_STATIC_URL)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL_PATH,
        webcomponent_name=PANEL_ELEMENT,
        sidebar_title="Ausflüge",
        sidebar_icon="mdi:map-marker-path",
        module_url=f"{PANEL_STATIC_URL}/{PANEL_JS}?v={await hass.async_add_executor_job(_integration_version)}",
        embed_iframe=False,
        require_admin=False,
        handle_safe_area=True,
    )
    hass.data[_PANEL_KEY] = True


def _remove_panel(hass: HomeAssistant) -> None:
    if hass.data.pop(_PANEL_KEY, None):
        frontend.async_remove_panel(hass, PANEL_URL_PATH, warn_if_unknown=False)


async def async_setup_entry(hass: HomeAssistant, entry: WeekendTripConfigEntry) -> bool:
    """Eintrag einrichten."""
    store = TripStore(hass, entry.entry_id)
    await store.async_load()
    coordinator = WeekendTripCoordinator(hass, entry, store)
    await coordinator.async_load_places()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    _remove_old_entities(hass, entry)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    try:
        await _async_register_panel(hass)
    except Exception:  # noqa: BLE001 - die Oberfläche darf die Integration nie am Start hindern
        _LOGGER.exception("Seitenleisten-Panel „Ausflüge“ konnte nicht angemeldet werden")
    return True


def _remove_old_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Entitäten der Version 0.1.0 aus der Registry entfernen (sonst bleiben sie „nicht verfügbar“)."""
    registry = er.async_get(hass)
    old = {f"{entry.entry_id}_{key}" for key in _OLD_KEYS}
    for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if reg_entry.unique_id in old:
            registry.async_remove(reg_entry.entity_id)


async def _async_options_updated(hass: HomeAssistant, entry: WeekendTripConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: WeekendTripConfigEntry) -> bool:
    """Eintrag entladen."""
    # Das Panel bleibt beim Entladen/Neuladen (z. B. nach Standort- oder Optionsänderung) bestehen,
    # sonst springt die offene Seite kurz weg und Dialoge schließen sich. Entfernt wird es erst
    # in async_remove_entry.
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.store.async_save()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: WeekendTripConfigEntry) -> None:
    """Eintrag wurde gelöscht: Panel entfernen, wenn kein anderer Eintrag übrig ist."""
    remaining = [e for e in hass.config_entries.async_entries(DOMAIN) if e.entry_id != entry.entry_id]
    if not remaining:
        _remove_panel(hass)
