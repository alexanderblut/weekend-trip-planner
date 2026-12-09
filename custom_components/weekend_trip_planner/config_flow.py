"""Config Flow und Options Flow."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_CATEGORIES,
    CONF_DESIGN_MIDNIGHT,
    CONF_COOLDOWN_WEEKS,
    CONF_LATITUDE,
    CONF_LOCATION_MODE,
    CONF_LOCATION_NAME,
    CONF_LOCATION_SEARCH,
    CONF_LONGITUDE,
    CONF_MAPS_PROVIDER,
    CONF_MAX_DRIVE_TIME,
    CONF_MOOD,
    CONF_ONLINE_SEARCH,
    CONF_REDRAW_AFTER_DONE,
    CONF_WEATHER_ENTITY,
    DEFAULT_COOLDOWN_WEEKS,
    DEFAULT_MAPS_PROVIDER,
    DEFAULT_MAX_DRIVE_TIME,
    DEFAULT_MOOD,
    DEFAULT_DESIGN_MIDNIGHT,
    DEFAULT_ONLINE_SEARCH,
    DEFAULT_REDRAW_AFTER_DONE,
    DOMAIN,
    LOCATION_CUSTOM,
    LOCATION_HOME,
    LOCATION_MODES,
    MAPS_PROVIDERS,
)
from .geocode import GeocodeError, async_search_location, validate_location
from .planner import CATEGORIES, MOODS


def _select(options: tuple[str, ...], key: str, multiple: bool = False) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=list(options),
            multiple=multiple,
            mode=selector.SelectSelectorMode.DROPDOWN,
            translation_key=key,
        )
    )


def _base_schema(defaults: dict[str, Any]) -> dict[Any, Any]:
    """Felder, die beim Einrichten und in den Optionen vorkommen."""
    return {
        vol.Required(
            CONF_WEATHER_ENTITY, default=defaults.get(CONF_WEATHER_ENTITY, vol.UNDEFINED)
        ): selector.EntitySelector(selector.EntitySelectorConfig(domain="weather")),
        vol.Required(
            CONF_MAX_DRIVE_TIME, default=defaults.get(CONF_MAX_DRIVE_TIME, DEFAULT_MAX_DRIVE_TIME)
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=10, max=300, step=5, unit_of_measurement="min", mode=selector.NumberSelectorMode.BOX
            )
        ),
        vol.Optional(
            CONF_CATEGORIES, default=defaults.get(CONF_CATEGORIES, list(CATEGORIES))
        ): _select(CATEGORIES, "category", multiple=True),
        vol.Required(CONF_MOOD, default=defaults.get(CONF_MOOD, DEFAULT_MOOD)): _select(
            MOODS, "mood"
        ),
        vol.Required(
            CONF_ONLINE_SEARCH, default=defaults.get(CONF_ONLINE_SEARCH, DEFAULT_ONLINE_SEARCH)
        ): selector.BooleanSelector(),
        vol.Required(
            CONF_LOCATION_MODE, default=defaults.get(CONF_LOCATION_MODE, LOCATION_HOME)
        ): _select(LOCATION_MODES, "location_mode"),
        vol.Optional(CONF_LOCATION_SEARCH): selector.TextSelector(),
        vol.Optional(
            CONF_LATITUDE, description={"suggested_value": defaults.get(CONF_LATITUDE)}
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(min=-90, max=90, step=0.01, mode=selector.NumberSelectorMode.BOX)
        ),
        vol.Optional(
            CONF_LONGITUDE, description={"suggested_value": defaults.get(CONF_LONGITUDE)}
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(min=-180, max=180, step=0.01, mode=selector.NumberSelectorMode.BOX)
        ),
    }


def _options_schema(defaults: dict[str, Any]) -> vol.Schema:
    schema = _base_schema(defaults)
    schema.update(
        {
            vol.Required(
                CONF_COOLDOWN_WEEKS, default=defaults.get(CONF_COOLDOWN_WEEKS, DEFAULT_COOLDOWN_WEEKS)
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0, max=52, step=1, unit_of_measurement="Wochen", mode=selector.NumberSelectorMode.BOX
                )
            ),
            vol.Required(
                CONF_MAPS_PROVIDER, default=defaults.get(CONF_MAPS_PROVIDER, DEFAULT_MAPS_PROVIDER)
            ): _select(MAPS_PROVIDERS, "maps_provider"),
            vol.Required(
                CONF_REDRAW_AFTER_DONE,
                default=defaults.get(CONF_REDRAW_AFTER_DONE, DEFAULT_REDRAW_AFTER_DONE),
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_DESIGN_MIDNIGHT, default=defaults.get(CONF_DESIGN_MIDNIGHT, DEFAULT_DESIGN_MIDNIGHT)
            ): selector.BooleanSelector(),
        }
    )
    return vol.Schema(schema)


def _clean(user_input: dict[str, Any]) -> dict[str, Any]:
    cleaned = dict(user_input)
    for key in (CONF_MAX_DRIVE_TIME, CONF_COOLDOWN_WEEKS):
        if key in cleaned:
            cleaned[key] = int(cleaned[key])
    return cleaned


class _LocationFlowMixin:
    """Standort-Auswahl: HA-Standort, eigene Koordinaten oder Ortssuche (OpenStreetMap Nominatim)."""

    _pending: dict[str, Any]
    _hits: list[dict[str, Any]]

    async def _handle_input(self, user_input: dict[str, Any], step_id: str, defaults: dict[str, Any]) -> ConfigFlowResult:
        data = _clean(user_input)
        query = str(data.pop(CONF_LOCATION_SEARCH, "") or "").strip()
        errors: dict[str, str] = {}
        if data.get(CONF_LOCATION_MODE) == LOCATION_CUSTOM:
            if query:
                try:
                    self._hits = await async_search_location(async_get_clientsession(self.hass), query)
                except GeocodeError:
                    errors[CONF_LOCATION_SEARCH] = "search_failed"
                else:
                    self._pending = data
                    return await self.async_step_pick_location()
            else:
                try:
                    loc = validate_location(data.get(CONF_LATITUDE), data.get(CONF_LONGITUDE), data.get(CONF_LOCATION_NAME))
                except ValueError:
                    errors[CONF_LATITUDE] = "invalid_location"
                else:
                    data.update({CONF_LATITUDE: loc["latitude"], CONF_LONGITUDE: loc["longitude"], CONF_LOCATION_NAME: loc["name"]})
        else:
            for key in (CONF_LATITUDE, CONF_LONGITUDE, CONF_LOCATION_NAME):
                data.pop(key, None)
        if errors:
            return self.async_show_form(
                step_id=step_id, data_schema=self._schema({**defaults, **user_input}), errors=errors
            )
        return self._finish(data)

    async def async_step_pick_location(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            hit = self._hits[int(user_input["hit"])]
            data = dict(self._pending)
            data.update({CONF_LATITUDE: hit["latitude"], CONF_LONGITUDE: hit["longitude"], CONF_LOCATION_NAME: hit["name"]})
            return self._finish(data)
        options = [
            selector.SelectOptionDict(value=str(i), label=f"{h['name']} ({h['latitude']:.2f}, {h['longitude']:.2f})")
            for i, h in enumerate(self._hits)
        ]
        schema = vol.Schema(
            {vol.Required("hit", default="0"): selector.SelectSelector(
                selector.SelectSelectorConfig(options=options, mode=selector.SelectSelectorMode.LIST)
            )}
        )
        return self.async_show_form(step_id="pick_location", data_schema=schema)


class WeekendTripPlannerConfigFlow(_LocationFlowMixin, ConfigFlow, domain=DOMAIN):
    """Einrichtung über die Oberfläche."""

    VERSION = 1

    @staticmethod
    def _schema(defaults: dict[str, Any]) -> vol.Schema:
        return vol.Schema(_base_schema(defaults))

    def _finish(self, data: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(title="Weekend Trip Planner", data=data)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is not None:
            return await self._handle_input(user_input, "user", {})
        return self.async_show_form(step_id="user", data_schema=self._schema({}))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: Any) -> WeekendTripPlannerOptionsFlow:
        return WeekendTripPlannerOptionsFlow()


class WeekendTripPlannerOptionsFlow(_LocationFlowMixin, OptionsFlow):
    """Alles nachträglich änderbar."""

    @staticmethod
    def _schema(defaults: dict[str, Any]) -> vol.Schema:
        return _options_schema(defaults)

    def _finish(self, data: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(title="", data=data)

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        current = {**self.config_entry.data, **self.config_entry.options}
        if user_input is not None:
            return await self._handle_input(user_input, "init", current)
        return self.async_show_form(step_id="init", data_schema=self._schema(current))
