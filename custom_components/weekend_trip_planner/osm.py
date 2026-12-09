"""Kostenlose Ausflugsziel-Suche über OpenStreetMap (Overpass-API, kein Schlüssel).

Datenschutz: Der Standort wird für die Anfrage auf 2 Nachkommastellen (ca. 1 km)
gerundet, der User-Agent enthält nur den generischen Client-Namen. Es wird nichts
geloggt, was den Standort verrät.

Parser und Abfrage-Bau sind reine Funktionen und ohne Netz testbar.
"""

from __future__ import annotations

import asyncio
import logging
import math
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from .opening import ALWAYS, UNKNOWN, OpeningHours, parse_osm_hours
from .planner import ENVIRONMENT_DE, Place, _default_suitability

_LOGGER = logging.getLogger(__name__)

USER_AGENT = "HA-WeekendTripPlanner"
# Schnelle Spiegel zuerst; overpass-api.de ist oft überlastet (Antwort nach 30-60 s) und kommt zuletzt.
ENDPOINTS: tuple[str, ...] = (
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass-api.de/api/interpreter",
)
ROUND_DIGITS = 2
SPEED_KMH = 55.0
DETOUR_FACTOR = 1.35
MAX_RADIUS_M = 60_000
MAX_PLACES = 250
REQUEST_TIMEOUT_S = 25  # je Teilabfrage und schnellem Endpunkt
SLOW_ENDPOINT_TIMEOUT_S = 80  # letzter Ausweg overpass-api.de: antwortet oft erst nach 35-60 s
QUERY_TIMEOUT_S = 25  # Zeitlimit auf Serverseite
PART_LIMIT = 400  # höchstens so viele Elemente je Teilabfrage
PART_PAUSE_S = 1.0  # Pause zwischen Teilabfragen (Rate-Limit schonen)
SEARCH_BUDGET_S = 360.0  # Gesamtzeit einer Suche; danach keine neuen Versuche
MAX_FAILS_PER_ENDPOINT = 2  # danach wird der Endpunkt in dieser Suche übersprungen


class OsmError(Exception):
    """Suche nicht möglich (Netz, Server, Antwortformat)."""


# (Schlüssel, Wert) -> (Bezeichnung, Kategorie, Umgebung, Dauer h, Kosten, ohne Tag immer zugänglich, Rang)
_TYPES: dict[tuple[str, str], tuple[str, str, str, float, str, bool, int]] = {
    ("tourism", "attraction"): ("Sehenswürdigkeit", "culture", "outdoor", 1.5, "free", True, 2),
    ("tourism", "museum"): ("Museum", "culture", "indoor", 2.0, "low", False, 5),
    ("tourism", "zoo"): ("Zoo", "adventure", "mixed", 4.0, "medium", False, 6),
    ("tourism", "theme_park"): ("Freizeitpark", "adventure", "outdoor", 6.0, "high", False, 6),
    ("tourism", "viewpoint"): ("Aussichtspunkt", "nature", "outdoor", 1.0, "free", True, 3),
    ("tourism", "gallery"): ("Galerie", "culture", "indoor", 1.5, "low", False, 3),
    ("tourism", "aquarium"): ("Aquarium", "adventure", "indoor", 2.5, "medium", False, 5),
    ("historic", "castle"): ("Burg", "culture", "mixed", 2.5, "low", False, 6),
    ("historic", "ruins"): ("Ruine", "culture", "outdoor", 1.0, "free", True, 4),
    ("historic", "monument"): ("Denkmal", "culture", "outdoor", 0.75, "free", True, 1),
    ("historic", "fort"): ("Festung", "culture", "mixed", 2.0, "low", False, 4),
    ("historic", "archaeological_site"): ("Ausgrabungsstätte", "culture", "outdoor", 1.5, "free", True, 3),
    ("leisure", "park"): ("Park", "nature", "outdoor", 1.5, "free", True, 2),
    ("leisure", "nature_reserve"): ("Naturschutzgebiet", "nature", "outdoor", 3.0, "free", True, 4),
    ("leisure", "swimming_pool"): ("Schwimmbad", "water", "mixed", 2.5, "low", False, 3),
    ("leisure", "water_park"): ("Erlebnisbad", "water", "mixed", 4.0, "medium", False, 6),
    ("leisure", "miniature_golf"): ("Minigolf", "adventure", "outdoor", 1.5, "low", False, 3),
    ("leisure", "sauna"): ("Sauna", "wellness", "indoor", 3.0, "medium", False, 5),
    ("leisure", "spa"): ("Therme", "wellness", "indoor", 3.5, "medium", False, 6),
    ("amenity", "spa"): ("Therme", "wellness", "indoor", 3.5, "medium", False, 6),
    ("amenity", "public_bath"): ("Bad", "wellness", "indoor", 3.0, "medium", False, 4),
    ("natural", "peak"): ("Gipfel", "nature", "outdoor", 2.5, "free", True, 3),
    ("natural", "waterfall"): ("Wasserfall", "nature", "outdoor", 1.0, "free", True, 4),
    ("natural", "cave_entrance"): ("Höhle", "adventure", "mixed", 1.5, "low", False, 4),
    ("natural", "beach"): ("Strand", "water", "outdoor", 2.5, "free", True, 3),
    ("amenity", "biergarten"): ("Biergarten", "food", "outdoor", 2.0, "low", False, 3),
}
_KEY_ORDER = ("tourism", "historic", "leisure", "natural", "amenity")
_COST_ORDER = ("free", "low", "medium", "high")


def round_location(lat: float, lon: float) -> tuple[float, float]:
    """Standort für die Anfrage auf ca. 1 km runden."""
    return round(float(lat), ROUND_DIGITS), round(float(lon), ROUND_DIGITS)


def radius_m_for_drive(max_drive_min: float) -> int:
    """Suchradius aus der maximalen Fahrzeit (Luftlinie), auf ganze km aufgerundet."""
    km = max(max_drive_min, 5) / 60 * SPEED_KMH / DETOUR_FACTOR
    return min(int(math.ceil(km)) * 1000, MAX_RADIUS_M)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def estimate_drive_min(km: float) -> int:
    """Fahrzeit-Schätzung: Luftlinie x 1,35 bei 55 km/h (Landstraße)."""
    return max(1, round(km * DETOUR_FACTOR / SPEED_KMH * 60))


def cache_key(lat: float, lon: float) -> str:
    """Schlüssel des Zwischenspeichers: gerundeter Standort."""
    rlat, rlon = round_location(lat, lon)
    return f"{rlat:.{ROUND_DIGITS}f},{rlon:.{ROUND_DIGITS}f}"


def build_query(lat: float, lon: float, radius_m: int, categories: tuple[str, ...] | None = None) -> str:
    """Overpass-Abfrage (Standort gerundet), optional nur für bestimmte Kategorien."""
    rlat, rlon = round_location(lat, lon)
    by_key: dict[str, list[str]] = {}
    for (key, value), info in _TYPES.items():
        if categories is None or info[1] in categories:
            by_key.setdefault(key, []).append(value)
    around = f"(around:{int(radius_m)},{rlat:.{ROUND_DIGITS}f},{rlon:.{ROUND_DIGITS}f})"
    blocks = []
    for key in _KEY_ORDER:
        if key not in by_key:
            continue
        values = "|".join(by_key[key])
        blocks.append(f'nwr{around}["{key}"~"^({values})$"]["name"]["access"!~"^(private|no)$"];')
    return f"[out:json][timeout:{QUERY_TIMEOUT_S}];(" + "".join(blocks) + f");out center tags {PART_LIMIT};"


def all_categories() -> list[str]:
    cats: list[str] = []
    for info in _TYPES.values():
        if info[1] not in cats:
            cats.append(info[1])
    return cats


def build_queries(
    lat: float, lon: float, radius_m: int, categories: Iterable[str] | None = None
) -> list[tuple[str, str]]:
    """Teilabfragen je Kategorie (kleiner = zuverlässiger): [(Kategorie, Abfrage)]."""
    wanted = set(categories) if categories is not None else None
    return [(c, build_query(lat, lon, radius_m, (c,))) for c in all_categories() if wanted is None or c in wanted]


def _element_coords(el: Mapping[str, Any]) -> tuple[float, float] | None:
    try:
        if "lat" in el and "lon" in el:
            return float(el["lat"]), float(el["lon"])
        center = el.get("center")
        if isinstance(center, Mapping):
            return float(center["lat"]), float(center["lon"])
    except (KeyError, TypeError, ValueError):
        return None
    return None


def _classify(tags: Mapping[str, Any]) -> tuple[str, str, str, float, str, bool, int] | None:
    for key in _KEY_ORDER:
        value = tags.get(key)
        if isinstance(value, str) and (key, value) in _TYPES:
            return _TYPES[(key, value)]
    return None


def _cost(default: str, fee: Any) -> tuple[str, bool]:
    """Kostenstufe aus dem fee-Tag; ohne Tag wird nach Typ geschätzt (estimated=True)."""
    fee_s = str(fee).strip().lower() if fee is not None else ""
    if fee_s == "no":
        return "free", False
    if fee_s == "yes":
        level = default if default != "free" else "low"
        return level, False
    return default, True


def place_from_element(el: Mapping[str, Any], home_lat: float, home_lon: float) -> Place | None:
    """Ein Overpass-Element in ein Ziel umwandeln. Gibt None zurück, wenn es nicht taugt."""
    tags = el.get("tags")
    if not isinstance(tags, Mapping):
        return None
    name = str(tags.get("name") or "").strip()
    kind = _classify(tags)
    coords = _element_coords(el)
    el_type, el_id = el.get("type"), el.get("id")
    if not name or kind is None or coords is None or el_type not in ("node", "way", "relation") or el_id is None:
        return None
    if str(tags.get("access", "")).lower() in ("private", "no"):
        return None
    label, category, environment, duration, cost_default, open_air, _rank = kind
    if label == "Schwimmbad" and not (tags.get("opening_hours") or tags.get("website")):
        return None  # Namen von Privat- und Hotelpools ohne Angaben überspringen
    lat, lon = coords
    drive = estimate_drive_min(haversine_km(home_lat, home_lon, lat, lon))
    cost, cost_estimated = _cost(cost_default, tags.get("fee"))
    raw_hours = tags.get("opening_hours")
    hours: OpeningHours
    if isinstance(raw_hours, str) and raw_hours.strip():
        hours = parse_osm_hours(raw_hours)
    else:
        hours = ALWAYS if open_air else UNKNOWN
    return Place(
        id=f"osm_{str(el_type)[0]}{el_id}",
        name=name,
        description=f"{label} · ca. {drive} min · {ENVIRONMENT_DE[environment]}",
        category=category,
        environment=environment,
        weather_suitability=tuple(_default_suitability(environment)),
        drive_time_min=drive,
        duration_hours=duration,
        cost_level=cost,
        tags=(label.lower(),),
        lat=round(lat, 5),
        lon=round(lon, 5),
        source="osm",
        opening_hours=hours,
        cost_estimated=cost_estimated,
        drive_estimated=True,
    )


def parse_overpass(data: Any, home_lat: float, home_lon: float) -> list[Place]:
    """Overpass-Antwort in Ziele umwandeln. Wirft nie; Unbrauchbares wird übersprungen."""
    elements = data.get("elements") if isinstance(data, Mapping) else None
    if not isinstance(elements, list):
        return []
    ranked: list[tuple[int, int, Place]] = []
    seen: set[tuple[str, int, int]] = set()
    for el in elements:
        try:
            place = place_from_element(el, home_lat, home_lon) if isinstance(el, Mapping) else None
        except Exception:  # noqa: BLE001 - ein defektes Element darf nie die Suche kippen
            place = None
        if place is None or place.lat is None or place.lon is None:
            continue
        key = (place.name.lower(), round(place.lat * 500), round(place.lon * 500))
        if key in seen:
            continue
        seen.add(key)
        kind = _classify_label(place)
        ranked.append((-kind, place.drive_time_min, place))
    ranked.sort(key=lambda t: (t[0], t[1], t[2].name))
    return [p for _, _, p in ranked[:MAX_PLACES]]


def _classify_label(place: Place) -> int:
    for (label, _c, _e, _d, _k, _o, rank) in _TYPES.values():
        if label.lower() in place.tags:
            return rank
    return 0


async def _fetch_part(session: Any, url: str, query: str, timeout: Any) -> list[Any]:
    """Eine Teilabfrage an einen Endpunkt. Wirft OsmError mit kurzem Grund."""
    import aiohttp

    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    try:
        async with session.post(url, data={"data": query}, headers=headers, timeout=timeout) as resp:
            if resp.status != 200:
                raise OsmError(f"HTTP {resp.status}")
            data = await resp.json(content_type=None)
    except (TimeoutError, asyncio.TimeoutError) as err:
        raise OsmError("Zeitüberschreitung") from err
    except (aiohttp.ClientError, ValueError) as err:
        # u. a. HTTP 200 mit HTML-Fehlerseite (Server ohne Datenbank) -> kein JSON
        reason = "keine gültige Antwort" if isinstance(err, ValueError) else type(err).__name__
        raise OsmError(reason) from err
    if not isinstance(data, Mapping) or not isinstance(data.get("elements"), list):
        raise OsmError("unerwartete Antwort")
    remark = str(data.get("remark") or "").lower()
    if not data["elements"] and ("error" in remark or "timed out" in remark or "out of memory" in remark):
        raise OsmError("Server überlastet")
    return data["elements"]


def _host(url: str) -> str:
    return url.split("//", 1)[-1].split("/", 1)[0]


async def async_search(session: Any, lat: float, lon: float, home_lat: float, home_lon: float, radius_m: int) -> list[Place]:
    """Wie async_search_parts, liefert aber nur die Orte."""
    places, _missing = await async_search_parts(session, lat, lon, home_lat, home_lon, radius_m)
    return places


async def async_search_parts(
    session: Any,
    lat: float,
    lon: float,
    home_lat: float,
    home_lon: float,
    radius_m: int,
    categories: Iterable[str] | None = None,
    on_part: Callable[[list[Place], list[str]], Any] | None = None,
) -> tuple[list[Place], list[str]]:
    """Eine Suche in mehreren kleinen Teilabfragen (je Kategorie), nacheinander.

    Je Teilabfrage werden die Endpunkte der Reihe nach probiert (zuletzt erfolgreicher
    zuerst, Endpunkte mit wiederholten Fehlern werden übersprungen). Klappt mindestens
    eine Teilabfrage, wird das Teilergebnis genutzt. Wirft OsmError nur, wenn alles
    fehlschlägt. lat/lon = gerundeter Anfrage-Mittelpunkt, home_* = genauer Standort
    (nur lokal für die Fahrzeit). Im Log steht höchstens eine Zeile mit Endpunkt+Grund.

    categories = nur diese Kategorien suchen (Nachladen). on_part(orte_bisher, noch_offen)
    wird nach jeder fertigen Kategorie aufgerufen (Zwischenergebnis; sync oder async).
    Gibt on_part True zurück, werden die restlichen Kategorien nicht mehr abgefragt.
    Rückgabe: (Orte, Kategorien ohne Ergebnis: Fehler oder wegen vorzeitigem Stopp).
    """
    import aiohttp

    fast = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_S)
    slow = aiohttp.ClientTimeout(total=SLOW_ENDPOINT_TIMEOUT_S)
    parts = build_queries(lat, lon, radius_m, categories)
    loop = asyncio.get_running_loop()
    started = loop.time()
    fails: dict[str, int] = {}
    reasons: dict[str, str] = {}
    preferred: str | None = None
    elements: dict[tuple[Any, Any], Any] = {}
    ok_parts: list[str] = []
    failed_parts: list[str] = []
    skipped: list[str] = []
    for index, (category, query) in enumerate(parts):
        if index:
            await asyncio.sleep(PART_PAUSE_S)
        order = sorted(ENDPOINTS, key=lambda u: 0 if u == preferred else 1)  # stabil: sonst Reihenfolge der Liste
        usable = [u for u in order if fails.get(u, 0) < MAX_FAILS_PER_ENDPOINT]
        done = False
        for url in usable:
            if loop.time() - started > SEARCH_BUDGET_S:
                reasons.setdefault("Zeitbudget", "aufgebraucht")
                break
            try:
                found = await _fetch_part(session, url, query, slow if url == ENDPOINTS[-1] else fast)
            except OsmError as err:
                fails[url] = fails.get(url, 0) + 1
                reasons[_host(url)] = str(err)
                continue
            for el in found:
                if isinstance(el, Mapping):
                    elements[(el.get("type"), el.get("id"))] = el
            preferred = url
            done = True
            break
        (ok_parts if done else failed_parts).append(category)
        if done and on_part is not None:
            pending = [c for c, _q in parts[index + 1 :]] + failed_parts
            result = on_part(parse_overpass({"elements": list(elements.values())}, home_lat, home_lon), pending)
            if asyncio.iscoroutine(result):
                result = await result
            if result is True:
                skipped = [c for c, _q in parts[index + 1 :]]
                break
    reason_text = "; ".join(f"{h}: {r}" for h, r in reasons.items()) or "kein Endpunkt erreichbar"
    if not ok_parts:
        _LOGGER.warning("Overpass-Suche fehlgeschlagen (%s)", reason_text)
        raise OsmError(reason_text)
    if failed_parts:
        _LOGGER.warning(
            "Overpass-Suche nur teilweise erfolgreich, es fehlen: %s (%s)", ", ".join(failed_parts), reason_text
        )
    return parse_overpass({"elements": list(elements.values())}, home_lat, home_lon), failed_parts + skipped
