"""Reine Planungslogik für den Weekend Trip Planner.

Dieses Modul importiert bewusst nichts aus Home Assistant, damit es ohne
HA getestet werden kann.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, tzinfo
from typing import Any
from urllib.parse import quote_plus

from .opening import (
    ALWAYS,
    WEEKDAY_DE,
    OpeningHours,
    OpeningHoursError,
    OpenCheck,
    check_opening,
)

CATEGORIES: tuple[str, ...] = (
    "nature",
    "culture",
    "wellness",
    "city",
    "food",
    "water",
    "adventure",
)
CATEGORY_DE: dict[str, str] = {
    "nature": "Natur",
    "culture": "Kultur",
    "wellness": "Wellness",
    "city": "Stadt",
    "food": "Essen",
    "water": "Wasser",
    "adventure": "Abenteuer",
}
ENVIRONMENTS: tuple[str, ...] = ("outdoor", "indoor", "mixed")
WEATHER_TAGS: tuple[str, ...] = (
    "sunny",
    "partly_cloudy",
    "cloudy",
    "rainy",
    "cold",
    "hot",
    "windy",
)
COST_LEVELS: tuple[str, ...] = ("free", "low", "medium", "high")
MOODS: tuple[str, ...] = ("auto", "active_outdoor", "relaxed_indoor", "quick_nearby")
MOOD_DE: dict[str, str] = {
    "auto": "automatisch",
    "active_outdoor": "aktiv draußen",
    "relaxed_indoor": "entspannt drinnen",
    "quick_nearby": "kurz und in der Nähe",
}
SOURCES: tuple[str, ...] = ("osm", "eigen")
ENVIRONMENT_DE: dict[str, str] = {"outdoor": "draußen", "indoor": "drinnen", "mixed": "drinnen und draußen"}
HISTORY_KINDS: tuple[str, ...] = ("suggested", "skipped", "visited")

NO_PLACE_DE = "Kein passendes Ziel"
UNKNOWN_HOURS_MALUS = 4.0
FAVORITE_BONUS = 6.0
MAX_DAYS_AHEAD = 6
MIN_SCORE = 25.0
DIVERSITY_PENALTY = 10.0
WIND_LIMIT_KMH = 40.0
COLD_BELOW = 8.0
HOT_FROM = 28.0

_RAIN_CONDITIONS = {
    "rainy",
    "pouring",
    "lightning-rainy",
    "snowy",
    "snowy-rainy",
    "hail",
    "lightning",
}
CONDITION_DE: dict[str, str] = {
    "sunny": "sonnig",
    "clear-night": "klar",
    "partlycloudy": "leicht bewölkt",
    "cloudy": "bewölkt",
    "rainy": "Regen",
    "pouring": "Starkregen",
    "lightning": "Gewitter",
    "lightning-rainy": "Gewitter mit Regen",
    "snowy": "Schnee",
    "snowy-rainy": "Schneeregen",
    "fog": "Nebel",
    "hail": "Hagel",
    "windy": "windig",
    "windy-variant": "windig und bewölkt",
    "exceptional": "außergewöhnlich",
}


class PlaceError(ValueError):
    """Ein Ziel im Katalog ist ungültig."""


# --------------------------------------------------------------------------
# Datenmodell
# --------------------------------------------------------------------------


def slugify(text: str) -> str:
    """Einfache ID aus einem Namen machen (ä -> ae usw.)."""
    text = (
        text.lower()
        .replace("ä", "ae")
        .replace("ö", "oe")
        .replace("ü", "ue")
        .replace("ß", "ss")
    )
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


@dataclass(frozen=True)
class Place:
    """Ein Ausflugsziel."""

    id: str
    name: str
    description: str
    category: str
    environment: str
    weather_suitability: tuple[str, ...]
    drive_time_min: int
    duration_hours: float
    cost_level: str
    tags: tuple[str, ...] = ()
    maps_url: str = ""
    lat: float | None = None
    lon: float | None = None
    source: str = "eigen"  # osm | eigen
    opening_hours: OpeningHours = ALWAYS
    cost_estimated: bool = False
    drive_estimated: bool = False

    def resolved_maps_url(self, provider: str = "osm") -> str:
        """Eigene Maps-URL, sonst Link aus Koordinaten, sonst Suchlink aus dem Namen."""
        if self.maps_url:
            return self.maps_url
        if self.lat is not None and self.lon is not None:
            if provider == "google":
                return f"https://www.google.com/maps/search/?api=1&query={self.lat},{self.lon}"
            return (
                f"https://www.openstreetmap.org/?mlat={self.lat}&mlon={self.lon}"
                f"#map=16/{self.lat}/{self.lon}"
            )
        query = quote_plus(self.name)
        if provider == "google":
            return f"https://www.google.com/maps/search/?api=1&query={query}"
        return f"https://www.openstreetmap.org/search?query={query}"

    def to_dict(self) -> dict[str, Any]:
        """Als JSON-fähiges Dict ausgeben (Orte-Datei und Store)."""
        data: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "environment": self.environment,
            "weather_suitability": list(self.weather_suitability),
            "drive_time_min": self.drive_time_min,
            "duration_hours": self.duration_hours,
            "cost_level": self.cost_level,
            "tags": list(self.tags),
            "maps_url": self.maps_url,
            "source": self.source,
            "opening_hours": self.opening_hours.to_json(),
        }
        if self.lat is not None and self.lon is not None:
            data["lat"], data["lon"] = self.lat, self.lon
        if self.cost_estimated:
            data["cost_estimated"] = True
        if self.drive_estimated:
            data["drive_estimated"] = True
        return data


def _default_suitability(environment: str) -> list[str]:
    if environment == "outdoor":
        return ["sunny", "partly_cloudy"]
    if environment == "indoor":
        return ["rainy", "cloudy", "cold", "hot"]
    return ["sunny", "partly_cloudy", "cloudy"]


def parse_place(raw: Mapping[str, Any]) -> Place:
    """Ein Ziel aus einem Dict bauen und prüfen. Wirft PlaceError."""
    if not isinstance(raw, Mapping):
        raise PlaceError("Eintrag ist kein Objekt")
    name = str(raw.get("name") or "").strip()
    if not name:
        raise PlaceError("Name fehlt")
    place_id = str(raw.get("id") or "").strip() or slugify(name)
    if not place_id:
        raise PlaceError(f"{name}: keine gültige ID")
    category = raw.get("category")
    if category not in CATEGORIES:
        raise PlaceError(f"{name}: ungültige Kategorie {category!r}")
    environment = raw.get("environment", "mixed")
    if environment not in ENVIRONMENTS:
        raise PlaceError(f"{name}: ungültige Umgebung {environment!r}")
    suit_raw = raw.get("weather_suitability")
    if suit_raw is None or suit_raw == []:
        suit_raw = _default_suitability(environment)
    if isinstance(suit_raw, str):
        suit_raw = [suit_raw]
    suit = tuple(dict.fromkeys(suit_raw))
    bad = [s for s in suit if s not in WEATHER_TAGS]
    if bad:
        raise PlaceError(f"{name}: ungültige Wetterlage {bad}")
    try:
        drive = int(raw.get("drive_time_min", 30))
        duration = float(raw.get("duration_hours", 3))
    except (TypeError, ValueError) as err:
        raise PlaceError(f"{name}: Fahrzeit/Dauer keine Zahl") from err
    if drive < 0 or duration <= 0:
        raise PlaceError(f"{name}: Fahrzeit/Dauer ungültig")
    cost = raw.get("cost_level", "low")
    if cost not in COST_LEVELS:
        raise PlaceError(f"{name}: ungültige Kostenstufe {cost!r}")
    tags_raw = raw.get("tags") or []
    if isinstance(tags_raw, str):
        tags_raw = [t.strip() for t in tags_raw.split(",") if t.strip()]
    lat = _num(raw.get("lat"))
    lon = _num(raw.get("lon"))
    if (lat is None) != (lon is None) or (lat is not None and not (-90 <= lat <= 90)) or (
        lon is not None and not (-180 <= lon <= 180)
    ):
        raise PlaceError(f"{name}: lat/lon ungültig")
    source = raw.get("source", "eigen")
    if source not in SOURCES:
        source = "eigen"
    try:
        hours = OpeningHours.from_value(raw.get("opening_hours"), strict=True)
    except OpeningHoursError as err:
        raise PlaceError(f"{name}: Öffnungszeiten: {err}") from err
    return Place(
        id=place_id,
        name=name,
        description=str(raw.get("description") or "").strip(),
        category=str(category),
        environment=str(environment),
        weather_suitability=suit,
        drive_time_min=drive,
        duration_hours=duration,
        cost_level=str(cost),
        tags=tuple(str(t) for t in tags_raw),
        maps_url=str(raw.get("maps_url") or "").strip(),
        lat=lat,
        lon=lon,
        source=str(source),
        opening_hours=hours,
        cost_estimated=bool(raw.get("cost_estimated", False)),
        drive_estimated=bool(raw.get("drive_estimated", False)),
    )


def parse_places(raw_list: Any) -> tuple[list[Place], list[str]]:
    """Katalog laden. Defekte Einträge werden übersprungen und gemeldet."""
    if not isinstance(raw_list, list):
        return [], ["Die Datei muss eine Liste von Zielen enthalten"]
    places: list[Place] = []
    errors: list[str] = []
    seen: set[str] = set()
    for idx, raw in enumerate(raw_list):
        try:
            place = parse_place(raw)
        except PlaceError as err:
            errors.append(f"Eintrag {idx + 1}: {err}")
            continue
        if place.id in seen:
            errors.append(f"Eintrag {idx + 1}: doppelte ID {place.id}")
            continue
        seen.add(place.id)
        places.append(place)
    return places, errors


@dataclass(frozen=True)
class Preferences:
    """Einstellungen aus Config-/Options-Flow."""

    max_drive_time_min: int = 60
    categories: tuple[str, ...] = ()
    mood: str = "auto"
    cooldown_weeks: int = 4


@dataclass(frozen=True)
class HistoryEntry:
    """Ein Verlaufseintrag (vorgeschlagen, übersprungen, besucht)."""

    place_id: str
    category: str
    kind: str
    timestamp: datetime
    weekend: str = ""

    def to_dict(self) -> dict[str, str]:
        """Für den Store serialisieren."""
        return {
            "place_id": self.place_id,
            "category": self.category,
            "kind": self.kind,
            "ts": self.timestamp.isoformat(),
            "weekend": self.weekend,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> HistoryEntry:
        """Aus dem Store lesen."""
        return cls(
            place_id=str(raw["place_id"]),
            category=str(raw.get("category", "")),
            kind=str(raw.get("kind", "suggested")),
            timestamp=datetime.fromisoformat(str(raw["ts"])),
            weekend=str(raw.get("weekend", "")),
        )


# --------------------------------------------------------------------------
# Wetter
# --------------------------------------------------------------------------


def _num(value: Any) -> float | None:
    try:
        if value is None or isinstance(value, bool):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True)
class DayWeather:
    """Klassifiziertes Tageswetter."""

    day_date: date | None
    condition: str | None
    temperature: float | None
    precip_probability: float | None
    wind_speed: float | None
    primary: str  # sunny | partly_cloudy | cloudy | rainy | unknown
    tags: frozenset[str]
    summary: str

    @property
    def known(self) -> bool:
        """Gibt es überhaupt Wetterdaten?"""
        return self.primary != "unknown"

    @property
    def is_rainy(self) -> bool:
        """Ist es ein Regentag?"""
        return "rainy" in self.tags


def classify_weather(
    condition: str | None,
    temperature: Any = None,
    precip_probability: Any = None,
    wind_speed: Any = None,
    day_date: date | None = None,
) -> DayWeather:
    """Wetter in unsere Kategorien einordnen und deutsch zusammenfassen."""
    if condition in ("unavailable", "unknown", ""):
        condition = None
    temp = _num(temperature)
    prob = _num(precip_probability)
    wind = _num(wind_speed)

    if condition is None and temp is None and prob is None:
        return DayWeather(
            day_date, None, None, None, wind, "unknown", frozenset(), "Keine Wetterdaten"
        )

    rainy = condition in _RAIN_CONDITIONS or (prob is not None and prob >= 50)
    if rainy:
        primary = "rainy"
    elif condition in ("sunny", "clear-night"):
        primary = "sunny"
    elif condition in ("partlycloudy", "windy"):
        primary = "partly_cloudy"
    else:
        primary = "cloudy"

    tags = {primary}
    if temp is not None and temp < COLD_BELOW:
        tags.add("cold")
    if condition in ("snowy", "snowy-rainy") and temp is None:
        tags.add("cold")
    if temp is not None and temp >= HOT_FROM:
        tags.add("hot")
    if condition in ("windy", "windy-variant") or (
        wind is not None and wind >= WIND_LIMIT_KMH
    ):
        tags.add("windy")

    parts: list[str] = []
    if temp is not None:
        parts.append(f"{round(temp)} °C")
    if condition:
        parts.append(CONDITION_DE.get(condition, condition))
    if prob is not None:
        parts.append(f"{round(prob)} % Regen")
    return DayWeather(
        day_date, condition, temp, prob, wind, primary, frozenset(tags), ", ".join(parts)
    )


def _entry_date(entry: Mapping[str, Any], tz: tzinfo | None) -> tuple[date, int] | None:
    raw = entry.get("datetime")
    if raw is None:
        return None
    try:
        dt = raw if isinstance(raw, datetime) else datetime.fromisoformat(str(raw))
    except ValueError:
        return None
    if tz is not None and dt.tzinfo is not None:
        dt = dt.astimezone(tz)
    return dt.date(), dt.hour


def weather_for_date(
    forecast: Sequence[Mapping[str, Any]] | None,
    target: date,
    hourly: bool = False,
    tz: tzinfo | None = None,
) -> DayWeather | None:
    """Tageswetter für ein Datum aus einer Forecast-Liste bauen.

    Daily: passender Eintrag. Hourly: Tagesstunden 9-18 Uhr zusammenfassen.
    """
    if not forecast:
        return None
    matches: list[tuple[Mapping[str, Any], int]] = []
    for entry in forecast:
        parsed = _entry_date(entry, tz)
        if parsed and parsed[0] == target:
            matches.append((entry, parsed[1]))
    if not matches:
        return None
    if not hourly:
        e = matches[0][0]
        return classify_weather(
            e.get("condition"),
            e.get("temperature"),
            e.get("precipitation_probability"),
            e.get("wind_speed"),
            target,
        )
    day_part = [e for e, h in matches if 9 <= h <= 18] or [e for e, _ in matches]
    temps = [t for t in (_num(e.get("temperature")) for e in day_part) if t is not None]
    probs = [
        p for p in (_num(e.get("precipitation_probability")) for e in day_part) if p is not None
    ]
    winds = [w for w in (_num(e.get("wind_speed")) for e in day_part) if w is not None]
    conditions = [e.get("condition") for e in day_part if e.get("condition")]
    cond: str | None = None
    if conditions:
        rainy = [c for c in conditions if c in _RAIN_CONDITIONS]
        if len(rainy) * 3 >= len(conditions):  # mind. ein Drittel der Stunden
            cond = max(set(rainy), key=rainy.count)
        else:
            cond = max(set(conditions), key=conditions.count)
    return classify_weather(
        cond,
        max(temps) if temps else None,
        max(probs) if probs else None,
        max(winds) if winds else None,
        target,
    )


def next_saturday(today: date) -> date:
    """Heute, falls Samstag, sonst der kommende Samstag."""
    return today + timedelta((5 - today.weekday()) % 7)


def in_allowed_range(target: date, today: date) -> bool:
    """Vorhersage reicht etwa eine Woche: heute bis heute + 6 Tage."""
    return today <= target <= today + timedelta(days=MAX_DAYS_AHEAD)


def temperature_at(
    hourly: Sequence[Mapping[str, Any]] | None, when: datetime, tz: tzinfo | None = None
) -> float | None:
    """Temperatur der Stundenvorhersage, die der Zeit am nächsten liegt (höchstens 3 Std. daneben)."""
    if not hourly:
        return None
    ref = when if when.tzinfo is None or tz is None else when.astimezone(tz)
    best: tuple[float, float] | None = None
    for entry in hourly:
        raw = entry.get("datetime")
        if raw is None:
            continue
        try:
            dt = raw if isinstance(raw, datetime) else datetime.fromisoformat(str(raw))
        except ValueError:
            continue
        temp = _num(entry.get("temperature"))
        if temp is None:
            continue
        if tz is not None and dt.tzinfo is not None:
            dt = dt.astimezone(tz)
        if (dt.tzinfo is None) != (ref.tzinfo is None):
            dt = dt.replace(tzinfo=ref.tzinfo)
        diff = abs((dt - ref).total_seconds())
        if diff <= 3 * 3600 and (best is None or diff < best[0]):
            best = (diff, temp)
    return best[1] if best else None


def weather_info(w: DayWeather | None, temp: float | None = None) -> dict[str, Any]:
    """Wetter als Attribut-Dict. temp überschreibt die Tagestemperatur (Stunde der Zielzeit)."""
    if w is None or not w.known:
        return {
            "condition": None,
            "condition_ha": None,
            "summary": "Keine Wetterdaten",
            "temp": None if temp is None else round(temp),
            "precip_probability": None,
        }
    use = temp if temp is not None else w.temperature
    parts: list[str] = []
    if use is not None:
        parts.append(f"{round(use)} °C")
    if w.condition:
        parts.append(CONDITION_DE.get(w.condition, w.condition))
    if w.precip_probability is not None:
        parts.append(f"{round(w.precip_probability)} % Regen")
    return {
        "condition": w.primary,
        "condition_ha": w.condition,
        "summary": ", ".join(parts) or w.summary,
        "temp": None if use is None else round(use),
        "precip_probability": None if w.precip_probability is None else round(w.precip_probability),
    }


# --------------------------------------------------------------------------
# Scoring
# --------------------------------------------------------------------------


@dataclass
class ScoredPlace:
    """Ein Ziel mit Punktzahl und Einzelanteilen."""

    place: Place
    score: float
    parts: dict[str, float] = field(default_factory=dict)


def _weather_points(place: Place, w: DayWeather | None) -> float:
    if w is None or not w.known:
        return 0.0
    suit = set(place.weather_suitability)
    env = place.environment
    pts = 0.0
    if w.is_rainy:
        if "rainy" in suit:
            pts += 25
        elif env == "indoor":
            pts += 15
        elif env == "mixed":
            pts -= 12
        else:
            pts -= 40
    else:
        if w.primary in suit:
            pts += 20
        else:
            pts -= 5
        if suit and suit <= {"rainy"}:
            pts -= 20
        if env == "outdoor" and w.primary == "sunny":
            pts += 8
        elif env == "indoor" and w.primary == "sunny":
            pts -= 6
    if "cold" in w.tags:
        if "cold" in suit:
            pts += 8
        elif env == "outdoor":
            pts -= 14
        elif env == "mixed":
            pts -= 5
    if "hot" in w.tags:
        if "hot" in suit:
            pts += 8
        elif env == "outdoor":
            pts -= 10
        elif env == "mixed":
            pts -= 3
    if "windy" in w.tags:
        if "windy" in suit:
            pts += 4
        elif env == "outdoor":
            pts -= 8
    return pts


def effective_mood(mood: str, w: DayWeather | None) -> tuple[str | None, float]:
    """Stimmung auflösen. Bei 'auto' aus dem Wetter, mit geringerem Gewicht."""
    if mood != "auto":
        return mood, 1.0
    if w is None or not w.known:
        return None, 0.0
    if w.is_rainy or "cold" in w.tags:
        return "relaxed_indoor", 0.6
    if w.primary in ("sunny", "partly_cloudy") and not ({"hot", "windy"} & w.tags):
        return "active_outdoor", 0.6
    return None, 0.0


def _mood_points(place: Place, mood: str | None, weight: float) -> float:
    if mood is None:
        return 0.0
    pts = 0.0
    if mood == "active_outdoor":
        pts += {"outdoor": 12, "mixed": 3, "indoor": -12}[place.environment]
        if place.category in ("nature", "adventure", "water"):
            pts += 5
    elif mood == "relaxed_indoor":
        pts += {"indoor": 12, "mixed": 4, "outdoor": -8}[place.environment]
        if place.category in ("wellness", "culture", "food"):
            pts += 5
    elif mood == "quick_nearby":
        if place.drive_time_min <= 30:
            pts += 15
        elif place.drive_time_min <= 45:
            pts += 5
        elif place.drive_time_min > 60:
            pts -= 10
        if place.duration_hours <= 3:
            pts += 5
    return pts * weight


def _age_days(now: datetime, ts: datetime) -> float:
    if (now.tzinfo is None) != (ts.tzinfo is None):
        now, ts = now.replace(tzinfo=None), ts.replace(tzinfo=None)
    return max((now - ts).total_seconds() / 86400, 0.0)


_KIND_MALUS = {"visited": 50.0, "skipped": 35.0, "suggested": 20.0}


def _history_points(
    place: Place, history: Sequence[HistoryEntry], cooldown_days: float, now: datetime
) -> float:
    malus = 0.0
    if cooldown_days > 0:
        for e in history:
            if e.place_id != place.id:
                continue
            age = _age_days(now, e.timestamp)
            if age >= cooldown_days:
                continue
            malus = max(malus, _KIND_MALUS.get(e.kind, 0.0) * (1 - age / cooldown_days))
    pts = -malus
    visited = skipped = 0
    recent_same_category = False
    for e in history:
        if e.category != place.category:
            continue
        age = _age_days(now, e.timestamp)
        if age <= 180:
            if e.kind == "visited":
                visited += 1
            elif e.kind == "skipped":
                skipped += 1
        if e.kind in ("visited", "suggested") and age < 14:
            recent_same_category = True
    pts += min(visited * 2, 6) - min(skipped * 2, 6)
    if recent_same_category:
        pts -= 4
    return pts


def score_places(
    places: Iterable[Place],
    weather: DayWeather | None,
    prefs: Preferences,
    history: Sequence[HistoryEntry],
    now: datetime,
    excluded: Iterable[str] = (),
    min_score: float = MIN_SCORE,
    adjust: Mapping[str, float] | None = None,
    favorites: Iterable[str] = (),
    enforce_drive: bool = True,
) -> list[ScoredPlace]:
    """Alle passenden Ziele bewerten, beste zuerst.

    adjust: zusätzliche Punkte je Ziel-ID (z. B. Abzug für unbekannte Öffnungszeiten).
    favorites: IDs der Favoriten (kleiner Bonus).
    """
    excluded_set = set(excluded)
    fav_set = set(favorites)
    adjust = adjust or {}
    mood, weight = effective_mood(prefs.mood, weather)
    cooldown_days = max(prefs.cooldown_weeks, 0) * 7
    scored: list[ScoredPlace] = []
    for place in places:
        if place.id in excluded_set:
            continue
        if enforce_drive and place.drive_time_min > prefs.max_drive_time_min:
            continue
        parts = {
            "weather": _weather_points(place, weather),
            "mood": _mood_points(place, mood, weight),
            "history": _history_points(place, history, cooldown_days, now),
            "preference": (
                (8.0 if place.category in prefs.categories else -3.0) if prefs.categories else 0.0
            ),
            # Näher dran ist minimal besser
            "distance": -5.0 * place.drive_time_min / max(prefs.max_drive_time_min, 1),
            "opening": adjust.get(place.id, 0.0),
            "favorite": FAVORITE_BONUS if place.id in fav_set else 0.0,
        }
        score = max(0.0, min(100.0, 50.0 + sum(parts.values())))
        if score >= min_score:
            scored.append(ScoredPlace(place, score, parts))
    scored.sort(key=lambda s: (-s.score, s.place.drive_time_min, s.place.name))
    return scored


# --------------------------------------------------------------------------
# Begründung
# --------------------------------------------------------------------------


def _plural_weeks(n: int) -> str:
    return "1 Woche" if n == 1 else f"{n} Wochen"


def day_label(target: date, today: date) -> str:
    """'heute', 'morgen' oder 'am Samstag'."""
    if target == today:
        return "heute"
    if target == today + timedelta(days=1):
        return "morgen"
    return f"am {WEEKDAY_DE[target.weekday()]}"


def match_word(score: float) -> str:
    """Statt Punktzahl: sehr gut | gut | geht so."""
    if score >= 75:
        return "sehr gut"
    if score >= 55:
        return "gut"
    return "geht so"


def build_reason(
    label: str,
    sp: ScoredPlace,
    weather: DayWeather | None,
    prefs: Preferences,
    history: Sequence[HistoryEntry],
    now: datetime,
) -> str:
    """Kurzer deutscher Begründungstext (ein Satz)."""
    place = sp.place
    if weather is not None and weather.known:
        temp = f" ({round(weather.temperature)} °C)" if weather.temperature is not None else ""
        tags = weather.tags
        if weather.is_rainy:
            adj = "Regnerisch"
        elif "cold" in tags:
            adj = "Kalt"
        elif "hot" in tags:
            adj = "Heiß"
        elif "windy" in tags:
            adj = "Windig"
        elif weather.primary == "sunny":
            adj = "Sonnig und mild"
        elif weather.primary == "partly_cloudy":
            adj = "Trocken und mild"
        else:
            adj = "Grau, aber trocken"
        if weather.is_rainy:
            fit = (
                "drinnen bist du gut aufgehoben"
                if place.environment == "indoor"
                else "das Ziel taugt auch bei Regen"
            )
        elif "hot" in tags and place.category == "water":
            fit = "perfekt zum Abkühlen"
        elif "hot" in tags and place.environment == "indoor":
            fit = "drinnen ist es angenehm kühl"
        elif "cold" in tags and place.environment == "indoor":
            fit = "drinnen ist es schön warm"
        elif place.environment == "outdoor":
            fit = (
                "ideal für eine Outdoor-Tour"
                if weather.primary in ("sunny", "partly_cloudy")
                else "gut für einen Tag an der frischen Luft"
            )
        elif place.environment == "indoor":
            fit = "ein entspannter Indoor-Tag"
        else:
            fit = "passt flexibel zum Wetter"
        first = f"{adj}{temp} {label} – {fit}"
    else:
        first = "Keine Wettervorhersage – dieses Ziel ist eine solide Wahl"

    extras: list[str] = []
    cat = CATEGORY_DE.get(place.category, place.category)
    last_ages = [
        _age_days(now, e.timestamp)
        for e in history
        if e.category == place.category and e.kind in ("visited", "suggested")
    ]
    if last_ages:
        weeks = int(min(last_ages) // 7)
        if weeks >= 1:
            extras.append(f"deine letzte {cat}-Empfehlung liegt {_plural_weeks(weeks)} zurück")
    else:
        extras.append(f"aus dem Bereich {cat} gab es bisher noch nichts")
    if prefs.mood != "auto":
        extras.append(f"passt zu deiner Stimmung ({MOOD_DE[prefs.mood]})")
    elif place.drive_time_min <= 25:
        extras.append(f"nur {place.drive_time_min} min Fahrt")
    text = first
    if extras:
        text += "; " + "; ".join(extras)
    return text + "."


def build_chips(
    sp: ScoredPlace,
    check: OpenCheck,
    prefs: Preferences,
    history: Sequence[HistoryEntry],
    is_favorite: bool,
    weather: DayWeather | None,
) -> list[str]:
    """Kurze Gründe als Chips (höchstens 5)."""
    chips: list[str] = []
    if weather is not None and weather.known and sp.parts.get("weather", 0) > 0:
        chips.append("Wetter passt")
    if check.status == "open" and check.closes:
        chips.append(f"Offen bis {check.closes}")
    elif check.status == "always":
        chips.append("Immer zugänglich")
    elif check.status == "unknown":
        chips.append("Öffnungszeiten unbekannt")
    elif check.status == "closed":
        chips.append("Zu deiner Zeit geschlossen")
    if prefs.mood != "auto" and sp.parts.get("mood", 0) > 0:
        chips.append("Zu deiner Stimmung")
    if is_favorite:
        chips.append("Dein Favorit")
    if not any(e.place_id == sp.place.id and e.kind == "visited" for e in history):
        chips.append("Noch nie dort")
    if sp.place.drive_time_min <= 25:
        chips.append(f"Nur {sp.place.drive_time_min} min Fahrt")
    return chips[:5]


# --------------------------------------------------------------------------
# Planung für einen Tag und eine Uhrzeit
# --------------------------------------------------------------------------


@dataclass
class Suggestion:
    """Ein Vorschlag (Haupt- oder Alternativvorschlag)."""

    place: Place
    score: float
    check: OpenCheck
    reasons: list[str]
    reason: str
    is_favorite: bool = False

    @property
    def match(self) -> str:
        return match_word(self.score)

    def attributes(self, maps_provider: str = "osm") -> dict[str, Any]:
        """Attribute eines Vorschlags (Format siehe API.md)."""
        pl = self.place
        return {
            "place_id": pl.id,
            "name": pl.name,
            "description": pl.description,
            "category": pl.category,
            "environment": pl.environment,
            "drive_time_min": pl.drive_time_min,
            "drive_estimated": pl.drive_estimated,
            "duration_hours": pl.duration_hours,
            "cost_level": pl.cost_level,
            "cost_estimated": pl.cost_estimated,
            "tags": list(pl.tags),
            "maps_url": pl.resolved_maps_url(maps_provider),
            "source": "favorit" if self.is_favorite else pl.source,
            "opening_status": self.check.status,
            "opening_text": self.check.text,
            "fits_text": self.check.fits_text,
            "match": self.match,
            "reasons": list(self.reasons),
            "reason": self.reason,
            "is_favorite": self.is_favorite,
        }


@dataclass
class TripPlan:
    """Ergebnis einer Planung."""

    main: Suggestion | None
    alternatives: list[Suggestion]
    near_miss: list[dict[str, Any]]
    hint: str  # ok | nothing_open | no_data


def _make_suggestion(
    sp: ScoredPlace,
    check: OpenCheck,
    weather: DayWeather | None,
    prefs: Preferences,
    history: Sequence[HistoryEntry],
    now: datetime,
    label: str,
    favorites: set[str],
) -> Suggestion:
    fav = sp.place.id in favorites
    return Suggestion(
        place=sp.place,
        score=sp.score,
        check=check,
        reasons=build_chips(sp, check, prefs, history, fav, weather),
        reason=build_reason(label, sp, weather, prefs, history, now),
        is_favorite=fav,
    )


ALT_MIN_SCORE = 55.0  # "gut" oder besser
ALT_MAX_GAP = 15.0  # oder höchstens so viele Punkte unter dem Hauptvorschlag


def pick_diverse_alternatives(rest: Sequence[ScoredPlace], main: ScoredPlace, count: int = 2) -> list[ScoredPlace]:
    """Alternativen mit möglichst verschiedenen Kategorien (rest ist nach Punkten absteigend sortiert).

    Nur Kandidaten mit Wortstufe "gut" oder besser bzw. höchstens ALT_MAX_GAP Punkte unter dem
    Hauptvorschlag werden für Vielfalt vorgezogen; sonst bleibt es bei der Punkte-Reihenfolge.
    Gibt es keine andere Kategorie, wird dieselbe wiederholt. Leichte Vorliebe für andere Fahrzeit.
    """
    eligible = [s for s in rest if s.score >= ALT_MIN_SCORE or main.score - s.score <= ALT_MAX_GAP]
    chosen: list[ScoredPlace] = []
    used = {main.place.category}
    for _ in range(count):
        pool = [s for s in eligible if s not in chosen]
        if not pool:
            pool = [s for s in rest if s not in chosen]
        if not pool:
            break
        fresh = [s for s in pool if s.place.category not in used]
        cands = fresh or pool
        # kleine Vorliebe für andere Fahrzeit (nur als Tie-Breaker unter fast gleichen Punkten)
        drives = [main.place.drive_time_min, *(c.place.drive_time_min for c in chosen)]
        best = max(cands, key=lambda s: s.score - (2.0 if any(abs(s.place.drive_time_min - d) <= 2 for d in drives) else 0.0))
        chosen.append(best)
        used.add(best.place.category)
    chosen.sort(key=lambda s: -s.score)
    return chosen


def plan_trip(
    places: Sequence[Place],
    weather: DayWeather | None,
    prefs: Preferences,
    history: Sequence[HistoryEntry],
    target: datetime,
    now: datetime,
    excluded: Iterable[str] = (),
    hidden: Iterable[str] = (),
    favorites: Iterable[str] = (),
    keep: str | None = None,
    forced: str | None = None,
    maps_provider: str = "osm",
) -> TripPlan:
    """Einen Hauptvorschlag und zwei Alternativen für Tag + Uhrzeit (target) berechnen.

    excluded: per Reroll ausgeschlossene IDs. hidden: dauerhaft ausgeblendete IDs.
    keep: bisheriges Ziel, das bleibt, solange es noch passt.
    forced: dieses Ziel als Hauptvorschlag erzwingen (auch wenn geschlossen).
    """
    excluded = set(excluded)
    hidden_set, fav_set = set(hidden), set(favorites)
    pool = [p for p in places if p.id not in hidden_set]
    day = target.date()
    start_min = target.hour * 60 + target.minute
    label = day_label(day, now.date())
    checks = {p.id: check_opening(p.opening_hours, day, start_min, p.duration_hours) for p in pool}
    adjust = {pid: -UNKNOWN_HOURS_MALUS for pid, c in checks.items() if c.status == "unknown"}

    if forced:
        place = next((p for p in pool if p.id == forced), None)
        if place is not None:
            scored = score_places(
                [place], weather, prefs, history, now, min_score=-1, adjust=adjust,
                favorites=fav_set, enforce_drive=False,
            )
            main = _make_suggestion(scored[0], checks[place.id], weather, prefs, history, now, label, fav_set)
            rest = score_places(
                pool, weather, prefs, history, now, {place.id, *excluded}, adjust=adjust, favorites=fav_set
            )
            alts = [
                _make_suggestion(s, checks[s.place.id], weather, prefs, history, now, label, fav_set)
                for s in pick_diverse_alternatives([r for r in rest if checks[r.place.id].ok], scored[0])
            ]
            return TripPlan(main, alts, [], "ok")

    scored = score_places(
        pool, weather, prefs, history, now, excluded, adjust=adjust, favorites=fav_set
    )
    open_c = [s for s in scored if checks[s.place.id].ok]
    near = [s for s in scored if not checks[s.place.id].ok and checks[s.place.id].near_miss][:2]
    near_miss = [
        {
            "place_id": s.place.id,
            "name": s.place.name,
            "category": s.place.category,
            "drive_time_min": s.place.drive_time_min,
            "text": checks[s.place.id].text,
            "maps_url": s.place.resolved_maps_url(maps_provider),
        }
        for s in near
    ]
    if not open_c:
        return TripPlan(None, [], near_miss, "nothing_open" if scored else "no_data")
    main_sp = next((s for s in open_c if keep and s.place.id == keep), open_c[0])
    main = _make_suggestion(main_sp, checks[main_sp.place.id], weather, prefs, history, now, label, fav_set)
    alts = [
        _make_suggestion(s, checks[s.place.id], weather, prefs, history, now, label, fav_set)
        for s in pick_diverse_alternatives([r for r in open_c if r.place.id != main_sp.place.id], main_sp)
    ]
    return TripPlan(main, alts, near_miss, "ok")
