"""Ortssuche über OpenStreetMap Nominatim (kostenlos, kein Schlüssel).

Regeln des Dienstes: generischer User-Agent, höchstens 1 Anfrage pro Sekunde, nur auf
ausdrückliche Nutzeraktion (keine Autovervollständigung). Der eingegebene Text und die
Treffer werden nicht geloggt. Koordinaten werden auf 2 Nachkommastellen (ca. 1 km) gerundet.
Der Parser ist eine reine Funktion und ohne Netz testbar.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Mapping
from typing import Any

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "HA-WeekendTripPlanner"
MAX_RESULTS = 5
ROUND_DIGITS = 2
REQUEST_TIMEOUT_S = 10
MIN_INTERVAL_S = 1.0
MAX_QUERY_LEN = 120

_lock: asyncio.Lock | None = None
_last_request = 0.0


class GeocodeError(Exception):
    """Ortssuche nicht möglich; die Meldung ist für Nutzer gedacht (Deutsch)."""


def _short_name(display: str) -> str:
    parts = [p.strip() for p in display.split(",") if p.strip()]
    text = ", ".join(parts[:3]) if parts else display.strip()
    return text[:90]


def parse_nominatim(data: Any) -> list[dict[str, Any]]:
    """Nominatim-Antwort (jsonv2) in bis zu 5 Treffer umwandeln. Wirft nie."""
    if not isinstance(data, list):
        return []
    out: list[dict[str, Any]] = []
    seen: set[tuple[float, float]] = set()
    for item in data:
        if not isinstance(item, Mapping):
            continue
        try:
            lat, lon = float(item["lat"]), float(item["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            continue
        key = (round(lat, ROUND_DIGITS), round(lon, ROUND_DIGITS))
        name = _short_name(str(item.get("display_name") or item.get("name") or ""))
        if key in seen or not name:
            continue
        seen.add(key)
        out.append({"name": name, "latitude": key[0], "longitude": key[1]})
        if len(out) >= MAX_RESULTS:
            break
    return out


async def async_search_location(session: Any, query: str) -> list[dict[str, Any]]:
    """Ort oder Adresse suchen. Wirft GeocodeError mit verständlicher Meldung."""
    import aiohttp

    global _lock, _last_request
    query = " ".join(str(query or "").split())
    if len(query) < 2:
        raise GeocodeError("Bitte gib einen Ort oder eine Adresse ein.")
    query = query[:MAX_QUERY_LEN]
    if _lock is None:
        _lock = asyncio.Lock()
    params = {"q": query, "format": "jsonv2", "limit": str(MAX_RESULTS), "accept-language": "de"}
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    async with _lock:
        wait = MIN_INTERVAL_S - (time.monotonic() - _last_request)
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            async with session.get(
                NOMINATIM_URL, params=params, headers=headers, timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_S)
            ) as resp:
                status = resp.status
                data = await resp.json(content_type=None) if status == 200 else None
        except (TimeoutError, asyncio.TimeoutError) as err:
            raise GeocodeError("Die Ortssuche hat zu lange gedauert. Bitte später noch einmal versuchen.") from err
        except (aiohttp.ClientError, ValueError) as err:
            raise GeocodeError("Die Ortssuche ist gerade nicht erreichbar (keine Verbindung zu OpenStreetMap).") from err
        finally:
            _last_request = time.monotonic()
    if status == 429:
        raise GeocodeError("OpenStreetMap bittet um eine Pause. Bitte in einer Minute noch einmal versuchen.")
    if status != 200:
        raise GeocodeError("Die Ortssuche ist gerade nicht erreichbar.")
    results = parse_nominatim(data)
    if not results:
        raise GeocodeError("Dazu wurde kein Ort gefunden.")
    return results


def validate_location(latitude: Any, longitude: Any, name: Any = None) -> dict[str, Any]:
    """Eigenen Standort prüfen und gerundet (ca. 1 km) für die Einstellungen aufbereiten."""
    try:
        lat, lon = float(latitude), float(longitude)
    except (TypeError, ValueError) as err:
        raise ValueError("Breiten- und Längengrad müssen Zahlen sein.") from err
    if not (-90 <= lat <= 90):
        raise ValueError("Der Breitengrad muss zwischen -90 und 90 liegen.")
    if not (-180 <= lon <= 180):
        raise ValueError("Der Längengrad muss zwischen -180 und 180 liegen.")
    if lat == 0 and lon == 0:
        raise ValueError("Bitte einen echten Standort angeben.")
    return {
        "latitude": round(lat, ROUND_DIGITS),
        "longitude": round(lon, ROUND_DIGITS),
        "name": " ".join(str(name or "").split())[:90],
    }
