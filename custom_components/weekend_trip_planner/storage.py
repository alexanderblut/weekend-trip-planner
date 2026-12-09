"""Speicher: Historie (Store) und Orte-Datei im Config-Ordner."""

from __future__ import annotations

import json
import logging
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import CACHE_MAX_ENTRIES, CACHE_TTL, STORE_KEY, STORE_VERSION
from .planner import HistoryEntry, Place, parse_place, parse_places

_LOGGER = logging.getLogger(__name__)

HISTORY_LIMIT = 500

DEFAULT_PLACES_PATH = Path(__file__).parent / "data" / "default_places.json"
BACKUP_SUFFIX = ".bak-0.1.0"


# --- Orte-Datei (blockierend, nur im Executor aufrufen) ---------------------


def ensure_places_file(path: Path) -> bool:
    """Legt eine leere Orte-Datei (`[]`) an, falls sie fehlt. Es werden keine Vorgaben kopiert.

    Gibt True zurück, wenn neu angelegt wurde.
    """
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("[]\n", encoding="utf-8")
    return True


def remove_example_places(path: Path, defaults_path: Path = DEFAULT_PLACES_PATH) -> int:
    """Einmal-Migration: unveränderte Beispielorte aus Version 0.1.0 entfernen.

    Nur Einträge, deren id und kompletter Inhalt dem Beispiel entsprechen. Vorher wird eine
    Sicherung `<datei>.bak-0.1.0` geschrieben (nicht überschrieben). Fehler werden nur geloggt.
    Gibt die Zahl entfernter Orte zurück.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        examples = {e["id"]: e for e in json.loads(defaults_path.read_text(encoding="utf-8"))}
    except (OSError, ValueError, KeyError, TypeError):
        return 0
    if not isinstance(data, list):
        return 0
    kept = [
        e for e in data
        if not (isinstance(e, dict) and e.get("id") in examples and e == examples[e["id"]])
    ]
    removed = len(data) - len(kept)
    if not removed:
        return 0
    try:
        backup = path.with_name(path.name + BACKUP_SUFFIX)
        if not backup.exists():
            backup.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(kept, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)
    except OSError as err:
        _LOGGER.warning("Beispielorte konnten nicht entfernt werden: %s", err)
        return 0
    _LOGGER.info("%d Beispielorte aus %s entfernt (Sicherung: %s)", removed, path.name, backup.name)
    return removed


def read_places_file(path: Path) -> tuple[list[Place], list[str]]:
    """Orte-Datei lesen. Fehler werden als Liste zurückgegeben, nicht geworfen."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [], [f"Datei {path.name} nicht gefunden"]
    except (OSError, ValueError) as err:
        return [], [f"Datei {path.name} nicht lesbar: {err}"]
    return parse_places(raw)


def append_place_to_file(path: Path, raw_place: dict[str, Any]) -> Place:
    """Neues Ziel prüfen und an die JSON-Datei anhängen. Wirft PlaceError/ValueError."""
    place = parse_place(raw_place)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        data = []
    if not isinstance(data, list):
        raise ValueError("Die Orte-Datei enthält keine Liste")
    if any(isinstance(e, dict) and e.get("id") == place.id for e in data):
        raise ValueError(f"Diesen Ort gibt es schon (Name oder ID „{place.id}“ ist vergeben). Bitte einen anderen Namen wählen.")
    data.append(place.to_dict())
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return place


# --- Historie / Zustand -------------------------------------------------------


class TripStore:
    """Persistenter Zustand: Historie, Eingaben, aktuelle Wahl, Favoriten, Zwischenspeicher."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict[str, Any]] = Store(hass, STORE_VERSION, f"{STORE_KEY}.{entry_id}")
        self.history: list[HistoryEntry] = []
        self.mood: str | None = None
        self.conf_mood: str | None = None  # Stimmung aus den Einstellungen, zuletzt gesehen
        self.target_date: date | None = None  # None = nächster Samstag
        self.target_time: time | None = None  # None = 10:00
        self.pick: str | None = None
        self.pick_key: str = ""  # "2026-12-12T10:00": für welchen Termin die Wahl gilt
        self.forced: bool = False
        self.done: bool = False
        self.excluded: list[str] = []
        self.favorites: dict[str, dict[str, Any]] = {}
        self.hidden: dict[str, str] = {}
        self.osm_cache: dict[str, dict[str, Any]] = {}
        self.last_search_fail: datetime | None = None
        self.last_search_ok: datetime | None = None

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.mood = data.get("mood")
        self.conf_mood = data.get("conf_mood")
        self.target_date = _parse_date(data.get("target_date"))
        self.target_time = _parse_time(data.get("target_time"))
        self.pick = data.get("pick") or None
        self.pick_key = str(data.get("pick_key") or "")
        self.forced = bool(data.get("forced", False))
        self.done = bool(data.get("done", False))
        excluded = data.get("excluded")
        self.excluded = [str(x) for x in excluded] if isinstance(excluded, list) else []
        favorites = data.get("favorites")
        if isinstance(favorites, dict):
            self.favorites = {str(k): v for k, v in favorites.items() if isinstance(v, dict)}
        hidden = data.get("hidden")
        if isinstance(hidden, dict):
            self.hidden = {str(k): str(v) for k, v in hidden.items()}
        cache = data.get("osm_cache")
        if isinstance(cache, dict):
            self.osm_cache = {str(k): v for k, v in cache.items() if isinstance(v, dict)}
        self.last_search_fail = _parse_dt(data.get("last_search_fail"))
        self.last_search_ok = _parse_dt(data.get("last_search_ok"))
        for raw in data.get("history", []):
            try:
                self.history.append(HistoryEntry.from_dict(raw))
            except (KeyError, ValueError, TypeError):
                _LOGGER.debug("Defekter Historieneintrag übersprungen: %s", raw)

    def _as_dict(self) -> dict[str, Any]:
        return {
            "mood": self.mood,
            "conf_mood": self.conf_mood,
            "target_date": self.target_date.isoformat() if self.target_date else None,
            "target_time": self.target_time.strftime("%H:%M") if self.target_time else None,
            "pick": self.pick,
            "pick_key": self.pick_key,
            "forced": self.forced,
            "done": self.done,
            "excluded": self.excluded,
            "favorites": self.favorites,
            "hidden": self.hidden,
            "osm_cache": self.osm_cache,
            "last_search_fail": self.last_search_fail.isoformat() if self.last_search_fail else None,
            "last_search_ok": self.last_search_ok.isoformat() if self.last_search_ok else None,
            "history": [e.to_dict() for e in self.history[-HISTORY_LIMIT:]],
        }

    def schedule_save(self) -> None:
        """Verzögert speichern."""
        self._store.async_delay_save(self._as_dict, 2)

    async def async_save(self) -> None:
        await self._store.async_save(self._as_dict())

    # -- Historie --

    def add_history(self, place: Place, kind: str, when: datetime, key: str) -> None:
        self.history.append(HistoryEntry(place.id, place.category, kind, when, key))
        del self.history[:-HISTORY_LIMIT]

    def has_history(self, place_id: str, kind: str, key: str) -> bool:
        return any(
            e.place_id == place_id and e.kind == kind and e.weekend == key for e in self.history
        )

    def reset(self) -> None:
        """Historie und aktuelle Wahl löschen (Favoriten, Ausgeblendete und Zwischenspeicher bleiben)."""
        self.history.clear()
        self.pick, self.pick_key, self.forced, self.done = None, "", False, False
        self.excluded = []

    # -- Favoriten / Ausgeblendete --

    def toggle_favorite(self, place: Place) -> bool:
        """Favorit umschalten. Gibt True zurück, wenn es jetzt ein Favorit ist."""
        if place.id in self.favorites:
            del self.favorites[place.id]
            return False
        self.favorites[place.id] = place.to_dict()
        return True

    def hide(self, place_id: str, name: str) -> None:
        self.hidden[place_id] = name

    def unhide(self, place_id: str) -> bool:
        return self.hidden.pop(place_id, None) is not None

    # -- Zwischenspeicher der Online-Suche --

    def cache_entry(
        self, key: str, radius_m: int, now: datetime, allow_stale: bool = False
    ) -> dict[str, Any] | None:
        """Jüngster Eintrag für denselben gerundeten Standort mit mindestens diesem Radius."""
        best: dict[str, Any] | None = None
        for k, entry in self.osm_cache.items():
            if k.split("|")[0] != key:
                continue
            ts = _parse_dt(entry.get("ts"))
            if ts is None or int(entry.get("radius_m", 0)) < radius_m:
                continue
            if not allow_stale and _age(now, ts) > CACHE_TTL:
                continue
            if best is None or _parse_dt(best.get("ts")) < ts:  # type: ignore[operator]
                best = entry
        if best is None or not isinstance(best.get("places"), list):
            return None
        return best

    def cache_lookup(
        self, key: str, radius_m: int, now: datetime, allow_stale: bool = False
    ) -> list[dict[str, Any]] | None:
        """Orte aus dem Zwischenspeicher (auch Teilergebnisse gelten CACHE_TTL; Nachladen nur auf Wunsch oder bei Bedarf)."""
        entry = self.cache_entry(key, radius_m, now, allow_stale)
        return entry["places"] if entry else None

    def cache_put(
        self,
        key: str,
        radius_m: int,
        places: list[dict[str, Any]],
        now: datetime,
        missing: list[str] | None = None,
    ) -> None:
        """missing = noch fehlende Kategorien (leer/None = vollständig)."""
        entry: dict[str, Any] = {"ts": now.isoformat(), "radius_m": radius_m, "places": places}
        if missing:
            entry["missing"] = list(missing)
        self.osm_cache[f"{key}|{radius_m}"] = entry
        if len(self.osm_cache) > CACHE_MAX_ENTRIES:
            oldest = sorted(self.osm_cache, key=lambda k: str(self.osm_cache[k].get("ts")))
            for k in oldest[: len(self.osm_cache) - CACHE_MAX_ENTRIES]:
                del self.osm_cache[k]

    def clear_cache(self, key: str | None = None) -> None:
        if key is None:
            self.osm_cache.clear()
        else:
            for k in [k for k in self.osm_cache if k.split("|")[0] == key]:
                del self.osm_cache[k]


def _age(now: datetime, ts: datetime) -> timedelta:
    if (now.tzinfo is None) != (ts.tzinfo is None):
        now, ts = now.replace(tzinfo=None), ts.replace(tzinfo=None)
    return now - ts


def _parse_dt(raw: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(raw)) if raw else None
    except ValueError:
        return None


def _parse_date(raw: Any) -> date | None:
    try:
        return date.fromisoformat(str(raw)) if raw else None
    except ValueError:
        return None


def _parse_time(raw: Any) -> time | None:
    try:
        return time.fromisoformat(str(raw)) if raw else None
    except ValueError:
        return None
