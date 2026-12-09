"""Ortssuche (Nominatim): Parser, Rundung, Fehlerfälle, Ratenbegrenzung – ohne echtes Netz."""

from __future__ import annotations

import asyncio

import aiohttp
import pytest

from wtp import geocode

# eingefrorene Antwort (jsonv2), neutrale Orte
FROZEN = [
    {"lat": "52.5170365", "lon": "13.3888599", "display_name": "Berlin, Deutschland", "name": "Berlin"},
    {"lat": "52.5201", "lon": "13.4012", "display_name": "Mitte, Berlin, 10117, Deutschland"},  # gleicher Rasterpunkt
    {"lat": "48.1371", "lon": "11.5754", "display_name": "München, Bayern, Deutschland"},
    {"lat": "kaputt", "lon": "1", "display_name": "Kaputt"},
    {"lat": "91", "lon": "1", "display_name": "Außerhalb"},
    "text",
    {"lat": "50.1", "lon": "8.6", "display_name": "A, B, C, D, E"},
    {"lat": "53.55", "lon": "9.99", "display_name": "Hamburg, Deutschland"},
    {"lat": "51.34", "lon": "12.37", "display_name": "Leipzig, Sachsen, Deutschland"},
    {"lat": "50.94", "lon": "6.96", "display_name": "Köln, Nordrhein-Westfalen, Deutschland"},
]


def test_parse_rounds_dedupes_and_caps():
    res = geocode.parse_nominatim(FROZEN)
    assert len(res) == 5
    assert res[0] == {"name": "Berlin, Deutschland", "latitude": 52.52, "longitude": 13.39}
    assert all(set(r) == {"name", "latitude", "longitude"} for r in res)
    # Zweiter Berlin-Treffer rundet auf (52.52, 13.40) und ist ein eigener Punkt
    assert (52.52, 13.4) in [(r["latitude"], r["longitude"]) for r in res]
    assert not any(r["name"] in ("Kaputt", "Außerhalb") for r in res)
    assert res[3]["name"] == "A, B, C"  # Name auf 3 Teile gekürzt


@pytest.mark.parametrize("data", [None, {}, "x", 5, [], [None], [{"lat": 1}]])
def test_parse_garbage(data):
    assert geocode.parse_nominatim(data) == []


def test_validate_location_rounds_and_checks():
    assert geocode.validate_location(52.5243, "13.3989", "  Mitte   Berlin ") == {
        "latitude": 52.52, "longitude": 13.4, "name": "Mitte Berlin"}
    for lat, lon in [(91, 0), (0, 181), ("x", 1), (None, 1), (0, 0)]:
        with pytest.raises(ValueError):
            geocode.validate_location(lat, lon)


class Resp:
    def __init__(self, status=200, payload=None, exc=None):
        self.status, self._p, self._e = status, payload, exc

    async def __aenter__(self):
        if self._e:
            raise self._e
        return self

    async def __aexit__(self, *a):
        return False

    async def json(self, content_type=None):
        return self._p


class Session:
    def __init__(self, *resps):
        self.resps, self.calls = list(resps), []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append({"url": url, "params": params, "headers": headers})
        return self.resps.pop(0)


@pytest.fixture(autouse=True)
def _fast(monkeypatch):
    monkeypatch.setattr(geocode, "MIN_INTERVAL_S", 0)


def run(session, q="Berlin"):
    return asyncio.run(geocode.async_search_location(session, q))


def test_search_request_shape_and_result(caplog):
    s = Session(Resp(payload=FROZEN))
    with caplog.at_level("DEBUG"):
        res = run(s, "  Berlin   Mitte ")
    call = s.calls[0]
    assert call["url"] == geocode.NOMINATIM_URL and call["headers"]["User-Agent"] == "HA-WeekendTripPlanner"
    assert call["params"] == {"q": "Berlin Mitte", "format": "jsonv2", "limit": "5", "accept-language": "de"}
    assert len(res) == 5
    assert "Berlin" not in caplog.text  # nichts im Log


@pytest.mark.parametrize(
    "resp,part",
    [
        (Resp(exc=asyncio.TimeoutError()), "zu lange"),
        (Resp(exc=aiohttp.ClientConnectionError()), "nicht erreichbar"),
        (Resp(status=429), "Pause"),
        (Resp(status=503), "nicht erreichbar"),
        (Resp(payload=[]), "kein Ort"),
    ],
)
def test_search_errors_have_german_messages(resp, part):
    with pytest.raises(geocode.GeocodeError, match=part):
        run(Session(resp))


def test_short_query_rejected_without_request():
    s = Session()
    with pytest.raises(geocode.GeocodeError):
        run(s, " a ")
    assert s.calls == []


def test_requests_are_spaced_by_min_interval(monkeypatch):
    monkeypatch.setattr(geocode, "MIN_INTERVAL_S", 0.2)
    import time

    s = Session(Resp(payload=FROZEN), Resp(payload=FROZEN))

    async def two():
        t = time.monotonic()
        await geocode.async_search_location(s, "Berlin")
        await geocode.async_search_location(s, "Berlin")
        return time.monotonic() - t

    assert asyncio.run(two()) >= 0.19
