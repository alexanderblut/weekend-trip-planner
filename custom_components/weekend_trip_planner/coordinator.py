"""DataUpdateCoordinator für den Weekend Trip Planner."""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import osm
from .const import (
    CONF_CATEGORIES,
    CONF_COOLDOWN_WEEKS,
    CONF_LATITUDE,
    CONF_DESIGN_MIDNIGHT,
    CONF_LOCATION_MODE,
    CONF_LOCATION_NAME,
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
    DEFAULT_DESIGN_MIDNIGHT,
    DEFAULT_MOOD,
    DEFAULT_ONLINE_SEARCH,
    DEFAULT_REDRAW_AFTER_DONE,
    DEFAULT_TARGET_TIME,
    DOMAIN,
    LOCATION_CUSTOM,
    LOCATION_HOME,
    PLACES_FILENAME,
    ENOUGH_SUGGESTIONS,
    MAX_EXTRA_PARTS,
    SEARCH_MIN_GAP,
    SEARCH_RETRY_AFTER,
    UPDATE_INTERVAL,
)
from .opening import WEEKDAY_DE, check_opening
from .planner import (
    MAX_DAYS_AHEAD,
    NO_PLACE_DE,
    DayWeather,
    HistoryEntry,
    Place,
    PlaceError,
    Preferences,
    TripPlan,
    in_allowed_range,
    next_saturday,
    parse_place,
    parse_places,
    plan_trip,
    temperature_at,
    weather_for_date,
    weather_info,
)
from .storage import TripStore, append_place_to_file, ensure_places_file, read_places_file, remove_example_places

_LOGGER = logging.getLogger(__name__)

UNAVAILABLE_STATES = ("unavailable", "unknown")
_DRIVE_TEXT = re.compile(r"ca\. \d+ (?:Min\.|min)")


class WeekendTripCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Berechnet den Vorschlag für den gewählten Tag und die Uhrzeit."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, store: TripStore) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=UPDATE_INTERVAL,
        )
        self.store = store
        # Wurde die Stimmung in den Einstellungen geändert, soll sie gelten (nicht die alte Auswahl aus der Seite)
        conf_mood = self._settings.get(CONF_MOOD, DEFAULT_MOOD)
        if store.conf_mood is not None and store.conf_mood != conf_mood:
            store.mood = None
        store.conf_mood = conf_mood
        self.places: list[Place] = []  # eigene Orte aus der JSON-Datei
        self.place_errors: list[str] = []
        self.places_path = Path(hass.config.path(PLACES_FILENAME))
        self._lock = asyncio.Lock()
        self._search_task: asyncio.Task[None] | None = None
        self._searching = False
        self._last_attempt: datetime | None = None
        self._auto_tried: str | None = None  # Auswahl, für die schon automatisch nachgeladen wurde
        self._last_plan: TripPlan | None = None
        fail = store.last_search_fail
        self._offline = bool(fail and dt_util.utcnow() - fail < SEARCH_RETRY_AFTER)
        self._known: dict[str, Place] = {}

    # -- Einstellungen -------------------------------------------------------

    @property
    def _settings(self) -> dict[str, Any]:
        return {**self.config_entry.data, **self.config_entry.options}

    @property
    def mood(self) -> str:
        return self.store.mood or self._settings.get(CONF_MOOD, DEFAULT_MOOD)

    @property
    def maps_provider(self) -> str:
        return self._settings.get(CONF_MAPS_PROVIDER, DEFAULT_MAPS_PROVIDER)

    @property
    def online_search(self) -> bool:
        return bool(self._settings.get(CONF_ONLINE_SEARCH, DEFAULT_ONLINE_SEARCH))

    @property
    def design_midnight(self) -> bool:
        return bool(self._settings.get(CONF_DESIGN_MIDNIGHT, DEFAULT_DESIGN_MIDNIGHT))

    @property
    def preferences(self) -> Preferences:
        s = self._settings
        return Preferences(
            max_drive_time_min=int(s.get(CONF_MAX_DRIVE_TIME, DEFAULT_MAX_DRIVE_TIME)),
            categories=tuple(s.get(CONF_CATEGORIES, [])),
            mood=self.mood,
            cooldown_weeks=int(s.get(CONF_COOLDOWN_WEEKS, DEFAULT_COOLDOWN_WEEKS)),
        )

    # -- Tag und Uhrzeit -----------------------------------------------------

    @property
    def target_date(self) -> date:
        today = dt_util.now().date()
        chosen = self.store.target_date
        if chosen is not None and in_allowed_range(chosen, today):
            return chosen
        return next_saturday(today)

    @property
    def target_time(self) -> time:
        return self.store.target_time or time.fromisoformat(DEFAULT_TARGET_TIME)

    def _target_datetime(self, now: datetime) -> datetime:
        return datetime.combine(self.target_date, self.target_time.replace(second=0, microsecond=0), tzinfo=now.tzinfo)

    async def async_set_target_date(self, value: date) -> None:
        today = dt_util.now().date()
        if not in_allowed_range(value, today):
            raise ServiceValidationError(
                f"Das Datum muss zwischen heute und {MAX_DAYS_AHEAD} Tagen später liegen (Wettervorhersage)"
            )
        self.store.target_date = value
        await self._async_recompute(force=True)

    async def async_set_target_time(self, value: time) -> None:
        self.store.target_time = value.replace(second=0, microsecond=0)
        await self._async_recompute(force=True)

    # -- Orte ----------------------------------------------------------------

    async def async_load_places(self) -> None:
        """Eigene Orte laden; die Datei startet leer."""
        await self.hass.async_add_executor_job(ensure_places_file, self.places_path)
        await self.hass.async_add_executor_job(remove_example_places, self.places_path)
        places, errors = await self.hass.async_add_executor_job(read_places_file, self.places_path)
        for err in errors:
            _LOGGER.warning("Orte-Datei: %s", err)
        self.places, self.place_errors = places, errors

    async def async_reload_places(self) -> None:
        await self.async_load_places()
        await self._async_recompute(force=False)

    async def async_add_place(self, raw: dict[str, Any]) -> Place:
        """Neues Ziel in die JSON-Datei schreiben."""
        try:
            place = await self.hass.async_add_executor_job(append_place_to_file, self.places_path, raw)
        except (PlaceError, ValueError, OSError) as err:
            raise HomeAssistantError(f"Ziel konnte nicht hinzugefügt werden: {err}") from err
        await self.async_load_places()
        await self._async_recompute(force=False)
        return place

    def _custom_location(self) -> tuple[float, float] | None:
        s = self._settings
        if s.get(CONF_LOCATION_MODE, LOCATION_HOME) != LOCATION_CUSTOM:
            return None
        try:
            lat, lon = float(s[CONF_LATITUDE]), float(s[CONF_LONGITUDE])
        except (KeyError, TypeError, ValueError):
            return None
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None
        return lat, lon

    def _home(self) -> tuple[float, float] | None:
        """Standort für Suche und Fahrzeit: eigener Standort oder HA-Standort."""
        custom = self._custom_location()
        if custom is not None:
            return custom
        lat, lon = self.hass.config.latitude, self.hass.config.longitude
        if lat is None or lon is None or (lat == 0 and lon == 0):
            return None
        return float(lat), float(lon)

    def location_info(self) -> dict[str, Any]:
        """Für die Seite: Modus, Name und gerundete Koordinaten (nie die genauen)."""
        home = self._home()
        custom = self._custom_location() is not None
        rlat, rlon = osm.round_location(*home) if home else (None, None)
        name = str(self._settings.get(CONF_LOCATION_NAME) or "") if custom else ""
        return {
            "mode": "custom" if custom else "home",
            "name": name or ("Eigener Standort" if custom else "Home-Assistant-Standort"),
            "rounded_lat": rlat,
            "rounded_lon": rlon,
        }

    def _radius(self) -> int:
        return osm.radius_m_for_drive(self.preferences.max_drive_time_min)

    def _rehome(self, place: Place) -> Place:
        """Geschätzte Fahrzeit mit dem aktuellen Standort neu berechnen."""
        home = self._home()
        if not place.drive_estimated or home is None or place.lat is None or place.lon is None:
            return place
        drive = osm.estimate_drive_min(osm.haversine_km(home[0], home[1], place.lat, place.lon))
        desc = _DRIVE_TEXT.sub(f"ca. {drive} min", place.description)
        return replace(place, drive_time_min=drive, description=desc)

    def _build_known(self) -> dict[str, Place]:
        """Alle bekannten Orte: Zwischenspeicher < Favoriten < eigene Orte."""
        known: dict[str, Place] = {}
        home = self._home()
        if self.online_search and home is not None:
            raw = self.store.cache_lookup(
                osm.cache_key(*home), self._radius(), dt_util.utcnow(), allow_stale=True
            )
            if raw:
                cached, _ = _parse_dicts(raw)
                known.update({p.id: self._rehome(p) for p in cached})
        favs, _ = _parse_dicts(list(self.store.favorites.values()))
        known.update({p.id: self._rehome(p) for p in favs})
        known.update({p.id: p for p in self.places})
        return known

    # -- Online-Suche --------------------------------------------------------

    @property
    def searching(self) -> bool:
        return self._searching

    def _maybe_start_search(self, force: bool = False) -> None:
        """Höchstens eine Suche gleichzeitig; nur wenn der Zwischenspeicher fehlt oder abgelaufen ist."""
        home = self._home()
        if not self.online_search or home is None or self.searching:
            return
        now = dt_util.utcnow()
        key, radius = osm.cache_key(*home), self._radius()
        if force:
            # Nachladen auf Wunsch (fehlende Kategorien) darf sofort; nur volle Neusuchen werden gebremst
            if self._missing_categories() == [] and self._last_attempt and now - self._last_attempt < SEARCH_MIN_GAP:
                return
        else:
            if self.store.cache_lookup(key, radius, now) is not None:
                return
            fail = self.store.last_search_fail
            if fail and now - fail < SEARCH_RETRY_AFTER:
                return
        self._start_search(home, key, radius, stop_when_enough=not force)

    def _start_search(self, home: tuple[float, float], key: str, radius: int, stop_when_enough: bool) -> None:
        self._last_attempt = dt_util.utcnow()
        self._auto_tried = self.store.pick_key
        self._searching = True
        self._search_task = self.config_entry.async_create_background_task(
            self.hass, self._async_search(home, key, radius, stop_when_enough), f"{DOMAIN}_osm_search"
        )

    def _missing_categories(self) -> list[str]:
        """Noch nicht abgefragte Kategorien des Zwischenspeichers (leer = vollständig oder kein Eintrag)."""
        home = self._home()
        if not self.online_search or home is None:
            return []
        entry = self.store.cache_entry(osm.cache_key(*home), self._radius(), dt_util.utcnow(), allow_stale=True)
        known = osm.all_categories()
        return [c for c in (entry or {}).get("missing", []) if c in known]

    @staticmethod
    def _enough(plan: TripPlan | None) -> bool:
        return plan is not None and plan.main is not None and len(plan.alternatives) >= ENOUGH_SUGGESTIONS - 1

    @staticmethod
    def _alts_same_category(plan: TripPlan | None) -> bool:
        """Alle Alternativen haben dieselbe (bekannte) Kategorie -> mehr Vielfalt wäre schön."""
        cats = {getattr(getattr(a, "place", None), "category", None) for a in (plan.alternatives if plan else [])}
        return len(cats) == 1 and None not in cats

    def _maybe_continue_search(self, plan: TripPlan) -> None:
        """Auswahl geändert und zu wenig passende Orte: fehlende Kategorien nachladen (einmal je Auswahl)."""
        home = self._home()
        if self.searching or home is None or self._enough(plan) or not self._missing_categories():
            return
        if self._auto_tried == self.store.pick_key:
            return
        now = dt_util.utcnow()
        fail = self.store.last_search_fail
        if fail and now - fail < SEARCH_RETRY_AFTER:
            return
        self._start_search(home, osm.cache_key(*home), self._radius(), stop_when_enough=True)

    async def _async_search(
        self, home: tuple[float, float], key: str, radius: int, stop_when_enough: bool = True
    ) -> None:
        now = dt_util.utcnow()
        # Teilergebnis vorhanden? Dann nur die fehlenden Kategorien nachladen.
        base: list[dict[str, Any]] = []
        categories: list[str] | None = None
        entry = self.store.cache_entry(key, radius, now, allow_stale=True)
        if entry and entry.get("missing") and int(entry.get("radius_m", 0)) == radius:
            wanted = [c for c in entry["missing"] if c in osm.all_categories()]
            if wanted:
                categories, base = wanted, list(entry["places"])

        partial_seen = False
        extra = [0]

        def merged(found: list[Any]) -> list[dict[str, Any]]:
            out = {str(d.get("id")): d for d in base}
            out.update({p.id: p.to_dict() for p in found})
            return list(out.values())

        async def on_part(found: list[Any], pending: list[str]) -> bool:
            # Zwischenergebnis sofort nutzbar machen; bei genug passenden Orten Suche beenden
            nonlocal partial_seen
            partial_seen = True
            self.store.cache_put(key, radius, merged(found), dt_util.utcnow(), pending or None)
            try:
                await self._async_recompute(force=False)
            except Exception:  # noqa: BLE001
                _LOGGER.debug("Neuberechnung nach Teilergebnis fehlgeschlagen", exc_info=True)
            if not (stop_when_enough and pending and self._enough(self._last_plan)):
                return False
            if self._alts_same_category(self._last_plan) and extra[0] < MAX_EXTRA_PARTS:
                extra[0] += 1  # noch eine Kategorie für mehr Vielfalt, dann Schluss
                return False
            return True

        try:
            rlat, rlon = osm.round_location(*home)
            session = async_get_clientsession(self.hass)
            found, missing = await osm.async_search_parts(
                session, rlat, rlon, home[0], home[1], radius, categories, on_part
            )
        except osm.OsmError as err:
            _LOGGER.debug("Online-Suche nicht möglich (%s), es werden Favoriten, eigene Orte und der Zwischenspeicher genutzt", err)
            self._offline = True
            self.store.last_search_fail = now
        except Exception:  # noqa: BLE001
            _LOGGER.warning("Online-Suche fehlgeschlagen", exc_info=True)
            self._offline = True
            self.store.last_search_fail = now
        else:
            if not categories:
                self.store.clear_cache(key)
            self.store.cache_put(key, radius, merged(found), now, missing or None)
            self.store.last_search_ok = now
            self.store.last_search_fail = None
            self._offline = False
            _LOGGER.debug("Online-Suche: %d Ziele, fehlend: %s", len(found), missing or "nichts")
        self.store.schedule_save()
        self._searching = False
        try:
            await self._async_recompute(force=not partial_seen)
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Neuberechnung nach der Suche fehlgeschlagen", exc_info=True)

    # -- Wetter --------------------------------------------------------------

    async def _forecast(self, kind: str) -> list[dict[str, Any]] | None:
        entity = self._settings.get(CONF_WEATHER_ENTITY)
        if not entity:
            return None
        state = self.hass.states.get(entity)
        if state is None or state.state in UNAVAILABLE_STATES:
            return None
        try:
            resp = await self.hass.services.async_call(
                "weather",
                "get_forecasts",
                {"type": kind, "entity_id": entity},
                blocking=True,
                return_response=True,
            )
        except (HomeAssistantError, vol.Invalid) as err:
            _LOGGER.debug("Forecast (%s) von %s nicht verfügbar: %s", kind, entity, err)
            return None
        if not isinstance(resp, dict):
            return None
        forecast = (resp.get(entity) or {}).get("forecast")
        return forecast if isinstance(forecast, list) else None

    async def _weather(
        self, target: datetime, today: date
    ) -> tuple[DayWeather | None, float | None, list[dict[str, Any]]]:
        """Wetter des Zieltags, Temperatur zur Zielzeit und Kurzinfo der nächsten 7 Tage."""
        tz = dt_util.get_default_time_zone()
        daily = await self._forecast("daily")
        hourly = await self._forecast("hourly")
        days: list[dict[str, Any]] = []
        by_date: dict[date, DayWeather | None] = {}
        for i in range(MAX_DAYS_AHEAD + 1):
            d = today + timedelta(days=i)
            w = weather_for_date(daily, d, False, tz) or weather_for_date(hourly, d, True, tz)
            by_date[d] = w
            info = weather_info(w)
            days.append(
                {
                    "date": d.isoformat(),
                    "weekday": WEEKDAY_DE[d.weekday()],
                    "weekday_short": WEEKDAY_DE[d.weekday()][:2],
                    "condition": info["condition"],
                    "summary": info["summary"],
                    "temp": info["temp"],
                    "precip_probability": info["precip_probability"],
                }
            )
        w_target = by_date.get(target.date())
        if w_target is None:
            w_target = weather_for_date(daily, target.date(), False, tz) or weather_for_date(
                hourly, target.date(), True, tz
            )
        return w_target, temperature_at(hourly, target, tz), days

    # -- Planung -------------------------------------------------------------

    def _scoring_history(self, day_key: str) -> list[HistoryEntry]:
        """Historie ohne die Einträge des aktuellen Tages (sonst straft sich die Wahl selbst)."""
        pick = self.store.pick
        return [
            e
            for e in self.store.history
            if not (
                e.weekend == day_key
                and (e.kind == "suggested" or (e.kind == "visited" and e.place_id == pick))
            )
        ]

    def _reset_selection(self) -> None:
        self.store.pick, self.store.forced, self.store.done = None, False, False
        self.store.excluded = []

    def _plan(
        self, weather: DayWeather | None, target: datetime, now: datetime, day_key: str, keep: str | None
    ) -> TripPlan:
        known = list(self._known.values())

        def run(excluded: list[str], forced: str | None) -> TripPlan:
            return plan_trip(
                known,
                weather,
                self.preferences,
                self._scoring_history(day_key),
                target,
                now,
                excluded=excluded,
                hidden=self.store.hidden,
                favorites=self.store.favorites,
                keep=keep,
                forced=forced,
                maps_provider=self.maps_provider,
            )

        forced = self.store.pick if self.store.forced else None
        plan = run(self.store.excluded, forced)
        if plan.main is None and self.store.excluded:
            # alles durchgespielt: Ausschlussliste leeren, dann gibt es wieder Vorschläge
            self.store.excluded = []
            plan = run([], forced)
        return plan

    def _apply(self, plan: TripPlan, day_key: str, now: datetime) -> None:
        main = plan.main
        new_id = main.place.id if main else None
        if new_id != self.store.pick:
            self.store.pick = new_id
            self.store.done = False
            self.store.forced = False
        if main and not self.store.has_history(main.place.id, "suggested", day_key):
            self.store.add_history(main.place, "suggested", now, day_key)

    def _favorites_attrs(self, target: datetime) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        day = target.date()
        start = target.hour * 60 + target.minute
        for fid, raw in self.store.favorites.items():
            place = self._known.get(fid)
            if place is None:
                try:
                    place = parse_place(raw)
                except PlaceError:
                    continue
            chk = check_opening(place.opening_hours, day, start, place.duration_hours)
            open_at: bool | None = None if chk.status == "unknown" else chk.ok
            out.append(
                {
                    **place.to_dict(),
                    "maps_url": place.resolved_maps_url(self.maps_provider),
                    "drive_time_min": place.drive_time_min,
                    "is_favorite": True,
                    "opening_status": chk.status,
                    "opening_text": chk.text,
                    "open_at_target": open_at,
                }
            )
        return out

    async def _compute(self, force: bool) -> dict[str, Any]:
        now = dt_util.now()
        today = now.date()
        target = self._target_datetime(now)
        day_key = target.date().isoformat()
        key = target.strftime("%Y-%m-%dT%H:%M")
        if self.store.pick_key != key:
            self._reset_selection()
            self.store.pick_key = key
            force = True
        self._maybe_start_search()
        self._known = self._build_known()
        weather, temp, days = await self._weather(target, today)
        plan = self._plan(weather, target, now, day_key, None if force else self.store.pick)
        self._apply(plan, day_key, now)
        self._last_plan = plan
        self._maybe_continue_search(plan)
        self.store.schedule_save()
        return self._publish(plan, weather, temp, days, target)

    def _status(self, plan: TripPlan) -> str:
        if self.searching:
            return "searching"
        if plan.main is None and plan.hint == "nothing_open":
            return "nothing_open"
        if self._offline and self.online_search:
            return "offline"
        if plan.main is None:
            return "no_data"
        return "ok"

    def _publish(
        self,
        plan: TripPlan,
        weather: DayWeather | None,
        temp: float | None,
        days: list[dict[str, Any]],
        target: datetime,
    ) -> dict[str, Any]:
        provider = self.maps_provider
        place = None
        if plan.main:
            place = plan.main.attributes(provider)
            place["visited"] = self.store.done
        return {
            "status": self._status(plan),
            "target_date": target.date().isoformat(),
            "target_time": target.strftime("%H:%M"),
            "target_past": target < dt_util.now(),
            "max_drive_time_min": self.preferences.max_drive_time_min,
            "name": plan.main.place.name if plan.main else NO_PLACE_DE,
            "place": place,
            "alternatives": [s.attributes(provider) for s in plan.alternatives],
            "near_miss": plan.near_miss,
            "weather": weather_info(weather, temp),
            "forecast_days": days,
            "mood": self.mood,
            "offline": self._offline and self.online_search,
            "online_search": self.online_search,
            "design_midnight": self.design_midnight,
            "location": self.location_info(),
            "more_available": bool(self._missing_categories()),
            "places_count": len(self._known),
            "last_search": self.store.last_search_ok.isoformat() if self.store.last_search_ok else None,
            "place_errors": list(self.place_errors),
            "favorites": self._favorites_attrs(target),
            "hidden": [{"place_id": k, "name": v} for k, v in self.store.hidden.items()],
        }

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            async with self._lock:
                return await self._compute(force=False)
        except Exception as err:  # noqa: BLE001 - nie die Entitäten abstürzen lassen
            raise UpdateFailed(f"Planung fehlgeschlagen: {err}") from err

    async def _async_recompute(self, force: bool) -> None:
        async with self._lock:
            self.async_set_updated_data(await self._compute(force))

    # -- Aktionen ------------------------------------------------------------

    async def async_refresh_plan(self, search_again: bool = False) -> None:
        """Neuen Vorschlag mit frischer Vorhersage; optional die Online-Suche erneut starten."""
        self.store.excluded = []
        self.store.forced = False
        if search_again:
            self._maybe_start_search(force=True)
        await self._async_recompute(force=True)

    async def async_set_mood(self, mood: str) -> None:
        self.store.mood = mood
        self.store.forced = False
        await self._async_recompute(force=True)

    def _lookup(self, place_id: str) -> Place | None:
        if place_id in self._known:
            return self._known[place_id]
        raw = self.store.favorites.get(place_id)
        if raw is not None:
            try:
                return parse_place(raw)
            except PlaceError:
                return None
        return None

    async def async_reroll(self, record_skip: bool = True) -> None:
        """Neues Ziel; das bisherige wird ausgeschlossen."""
        now = dt_util.now()
        old = self._lookup(self.store.pick) if self.store.pick else None
        if old:
            if record_skip:
                self.store.add_history(old, "skipped", now, self._target_datetime(now).date().isoformat())
            self.store.excluded = [*self.store.excluded, old.id]
        self.store.forced = False
        await self._async_recompute(force=True)

    async def async_mark_done(self) -> None:
        """Ziel als besucht speichern; optional gleich einen neuen Vorschlag ziehen."""
        now = dt_util.now()
        place = self._lookup(self.store.pick) if self.store.pick else None
        if place is None:
            raise HomeAssistantError("Es gibt gerade keinen Vorschlag")
        self.store.add_history(place, "visited", now, self._target_datetime(now).date().isoformat())
        self.store.done = True
        if self._settings.get(CONF_REDRAW_AFTER_DONE, DEFAULT_REDRAW_AFTER_DONE):
            await self.async_reroll(record_skip=False)
        else:
            self.store.schedule_save()
            await self._async_recompute(force=False)

    async def async_toggle_favorite(self, place_id: str) -> bool:
        """Favorit umschalten. Gibt True zurück, wenn es jetzt ein Favorit ist."""
        place = self._lookup(place_id)
        if place is None:
            raise ServiceValidationError(f"Ein Ziel mit der ID {place_id} ist nicht bekannt")
        is_fav = self.store.toggle_favorite(place)
        self.store.schedule_save()
        await self._async_recompute(force=False)
        return is_fav

    async def async_suggest(self, place_id: str) -> None:
        """Genau dieses Ziel als Hauptvorschlag zeigen."""
        place = self._lookup(place_id)
        if place is None:
            raise ServiceValidationError(f"Ein Ziel mit der ID {place_id} ist nicht bekannt")
        self.store.hidden.pop(place_id, None)
        self.store.pick, self.store.forced, self.store.done = place_id, True, False
        self.store.excluded = [x for x in self.store.excluded if x != place_id]
        await self._async_recompute(force=False)

    async def async_hide(self, place_id: str) -> None:
        place = self._lookup(place_id)
        self.store.hide(place_id, place.name if place else place_id)
        self.store.schedule_save()
        await self._async_recompute(force=False)

    async def async_unhide(self, place_id: str) -> None:
        if not self.store.unhide(place_id):
            raise ServiceValidationError(f"Das Ziel {place_id} war nicht ausgeblendet")
        self.store.schedule_save()
        await self._async_recompute(force=False)

    async def async_reset_history(self) -> None:
        self.store.reset()
        await self.store.async_save()
        await self._async_recompute(force=True)


def _parse_dicts(raw_list: list[Any]) -> tuple[list[Place], list[str]]:
    """Gespeicherte Orte lesen; Defektes wird übersprungen."""
    return parse_places(raw_list)
