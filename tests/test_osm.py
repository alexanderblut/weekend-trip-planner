"""OSM/Overpass: Abfrage, Parser und Netzwerkverhalten (ohne echtes Netz)."""

from __future__ import annotations

import asyncio
import json
from datetime import date
from pathlib import Path

import aiohttp
import pytest

from wtp import osm
from wtp import planner as p

SAMPLE = json.loads((Path(__file__).parent / "data" / "overpass_sample.json").read_text("utf-8"))
HOME = (52.5243, 13.3989)  # ungerundeter Standort (nur lokal)
SAT = date(2026, 12, 12)


def parsed():
    return {pl.name: pl for pl in osm.parse_overpass(SAMPLE, *HOME)}


# --- Standort & Abfrage ---------------------------------------------------


def test_round_location_two_decimals():
    assert osm.round_location(52.5243, 13.3989) == (52.52, 13.40)
    assert osm.round_location(-33.8688, 151.2093) == (-33.87, 151.21)


def test_query_contains_only_rounded_location():
    q = osm.build_query(52.5243, 13.3989, 40000)
    assert "52.52,13.40" in q
    assert "52.5243" not in q and "13.3989" not in q
    assert "around:40000" in q and q.startswith("[out:json]")
    for key in ("tourism", "historic", "leisure", "natural", "amenity"):
        assert f'["{key}"~' in q


def test_cache_key_is_rounded():
    assert osm.cache_key(52.5243, 13.3989) == osm.cache_key(52.5201, 13.4012) == "52.52,13.40"


def test_radius_from_drive_time():
    assert osm.radius_m_for_drive(60) == 41000
    assert osm.radius_m_for_drive(30) == 21000
    assert osm.radius_m_for_drive(300) == osm.MAX_RADIUS_M
    assert osm.radius_m_for_drive(1) == osm.radius_m_for_drive(5)


def test_drive_estimate():
    # 55 km/h bei Faktor 1,35: 20 km Luftlinie -> 27 km Strecke -> ~29 min
    assert osm.estimate_drive_min(20) == 29
    assert osm.estimate_drive_min(0) == 1
    assert 110 < osm.haversine_km(50.0, 8.0, 51.0, 8.0) < 112


# --- Parser ---------------------------------------------------------------


def test_parse_sample_keeps_only_valid_named_places():
    names = set(parsed())
    assert names == {
        "Burg Teststein", "Heimatmuseum Test", "Aussichtspunkt Kanzel", "Stadtpark Test",
        "Therme Testbad", "Zoo Seltsam", "Biergarten Linde",
    }  # ohne: Hotelpool, Privater Park, Namenloses, Bäckerei, ohne Koordinaten, kaputte Elemente


def test_duplicate_names_at_same_spot_are_merged():
    assert sum(1 for pl in osm.parse_overpass(SAMPLE, *HOME) if pl.name == "Heimatmuseum Test") == 1


def test_castle_mapping_and_texts():
    c = parsed()["Burg Teststein"]
    assert c.id == "osm_w1001" and c.source == "osm"
    assert c.category == "culture" and c.environment == "mixed"
    assert c.cost_level == "low" and not c.cost_estimated  # fee=yes
    assert c.drive_estimated and c.drive_time_min == osm.estimate_drive_min(
        osm.haversine_km(*HOME, 52.67, 13.45)
    )
    assert c.description == f"Burg · ca. {c.drive_time_min} min · drinnen und draußen"
    assert c.lat == 52.67 and c.lon == 13.45
    assert "openstreetmap.org" in c.resolved_maps_url() and "52.67" in c.resolved_maps_url()
    assert "google.com/maps" in c.resolved_maps_url("google")


def test_opening_hours_from_tag():
    c = parsed()["Burg Teststein"]
    assert c.opening_hours.kind == "schedule"
    assert not c.opening_hours.windows(date(2026, 12, 14))  # Montag zu
    assert c.opening_hours.windows(SAT)


def test_museum_lunch_break_and_free():
    m = parsed()["Heimatmuseum Test"]
    assert m.cost_level == "free" and not m.cost_estimated and m.environment == "indoor"
    assert len(m.opening_hours.windows(date(2026, 12, 9))) == 2


def test_untagged_open_air_is_always_untagged_museum_unknown():
    assert parsed()["Aussichtspunkt Kanzel"].opening_hours.is_always
    assert parsed()["Aussichtspunkt Kanzel"].cost_estimated  # kein fee-Tag -> geschätzt
    assert parsed()["Stadtpark Test"].opening_hours.is_always  # 24/7


def test_unparseable_hours_become_unknown_never_raise():
    assert parsed()["Zoo Seltsam"].opening_hours.is_unknown


def test_sauna_and_biergarten_mapping():
    t = parsed()["Therme Testbad"]
    assert t.category == "wellness" and t.environment == "indoor" and t.cost_level == "medium"
    b = parsed()["Biergarten Linde"]
    assert b.category == "food" and b.environment == "outdoor"


def test_all_parsed_places_roundtrip_through_parse_place():
    for pl in osm.parse_overpass(SAMPLE, *HOME):
        again = p.parse_place(json.loads(json.dumps(pl.to_dict())))
        assert again == pl


@pytest.mark.parametrize("data", [None, [], {}, {"elements": None}, {"elements": "x"}, "text", 5])
def test_parse_overpass_garbage_returns_empty(data):
    assert osm.parse_overpass(data, *HOME) == []


def test_max_places_cap():
    els = [
        {"type": "node", "id": i, "lat": 52.47 + i * 0.0005, "lon": 13.35, "tags": {"name": f"Park {i}", "leisure": "park"}}
        for i in range(osm.MAX_PLACES + 80)
    ]
    assert len(osm.parse_overpass({"elements": els}, *HOME)) == osm.MAX_PLACES


# --- Netzwerk (gefälschte Sitzung) ----------------------------------------


class FakeResp:
    def __init__(self, status=200, payload=None, exc=None):
        self.status, self._payload, self._exc = status, payload, exc

    async def __aenter__(self):
        if self._exc:
            raise self._exc
        return self

    async def __aexit__(self, *a):
        return False

    async def json(self, content_type=None):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


class FakeSession:
    """Antwortet über handler(url, kategorie) -> FakeResp; kategorie aus der Abfrage erkannt."""

    def __init__(self, handler):
        self.handler = handler
        self.calls: list[dict] = []

    def post(self, url, data=None, headers=None, timeout=None):
        self.calls.append({"url": url, "data": data, "headers": headers, "cat": _cat(data["data"])})
        return self.handler(url, self.calls[-1]["cat"])


def _cat(query):
    for cat, q in _PARTS.items():
        if q == query:
            return cat
    raise AssertionError("unbekannte Abfrage")


_PARTS = dict(osm.build_queries(52.52, 13.40, 41000))
CATS = list(_PARTS)


@pytest.fixture(autouse=True)
def _no_pause(monkeypatch):
    monkeypatch.setattr(osm, "PART_PAUSE_S", 0)


def search(session):
    return asyncio.run(osm.async_search(session, 52.52, 13.40, *HOME, 41000))


def el(i, name, **tags):
    return {"type": "node", "id": i, "lat": 52.53 + i * 0.01, "lon": 13.40, "tags": {"name": name, **tags}}


def test_queries_split_by_category_cover_all_types():
    assert set(CATS) >= {"nature", "culture", "water", "adventure"}
    joined = " ".join(_PARTS.values())
    for _key, value in osm._TYPES:
        assert value in joined
    for q in _PARTS.values():
        assert "52.52,13.40" in q and f"out center tags {osm.PART_LIMIT}" in q
    # Kategorie-Abfrage enthält nur ihre Typen
    assert "waterfall" not in _PARTS["culture"] and "waterfall" in _PARTS["nature"]


def test_endpoint_order_fast_first_overpass_de_last():
    assert osm.ENDPOINTS[-1] == "https://overpass-api.de/api/interpreter"


def test_search_success_one_request_per_part_and_privacy():
    s = FakeSession(lambda u, c: FakeResp(payload=SAMPLE))
    places = search(s)
    assert len(places) == 7
    assert [c["cat"] for c in s.calls] == CATS  # nacheinander, je Teil ein Aufruf
    assert {c["url"] for c in s.calls} == {osm.ENDPOINTS[0]}  # erfolgreicher Endpunkt bleibt
    for call in s.calls:
        assert call["headers"]["User-Agent"] == "HA-WeekendTripPlanner"
        assert "52.5243" not in call["data"]["data"] and "13.3989" not in call["data"]["data"]


@pytest.mark.parametrize(
    "bad",
    [
        FakeResp(status=429),
        FakeResp(status=504),
        FakeResp(exc=asyncio.TimeoutError()),
        FakeResp(exc=aiohttp.ClientConnectionError("weg")),
        FakeResp(payload=ValueError("kein JSON")),  # z. B. HTML-Fehlerseite mit HTTP 200
        FakeResp(payload={"foo": 1}),
        FakeResp(payload={"elements": [], "remark": "runtime error: Query timed out"}),
        FakeResp(payload={"elements": [], "remark": "runtime error: Query ran out of memory"}),
    ],
)
def test_search_falls_back_to_next_endpoint(bad):
    def handler(url, cat):
        return bad if url == osm.ENDPOINTS[0] else FakeResp(payload=SAMPLE)

    s = FakeSession(handler)
    assert len(search(s)) == 7
    assert s.calls[0]["url"] == osm.ENDPOINTS[0] and s.calls[1]["url"] == osm.ENDPOINTS[1]
    # der kaputte Endpunkt wird nur einmal probiert, danach bleibt der gute bevorzugt
    assert [c["url"] for c in s.calls].count(osm.ENDPOINTS[0]) == 1
    assert all(c["url"] == osm.ENDPOINTS[1] for c in s.calls[1:])


def test_endpoint_skipped_after_repeated_failures():
    # Endpunkt 1 liefert nur für die erste Kategorie, danach Fehler; Endpunkt 2 immer Fehler
    def handler(url, cat):
        if url == osm.ENDPOINTS[2]:
            return FakeResp(payload=SAMPLE)
        return FakeResp(status=503)

    s = FakeSession(handler)
    assert len(search(s)) == 7
    urls = [c["url"] for c in s.calls]
    assert urls.count(osm.ENDPOINTS[0]) == 1 and urls.count(osm.ENDPOINTS[1]) == 1


def test_search_all_endpoints_fail_raises_osmerror_and_warns_once(caplog):
    s = FakeSession(lambda u, c: FakeResp(status=500))
    with caplog.at_level("WARNING"):
        with pytest.raises(osm.OsmError):
            search(s)
    warns = [r for r in caplog.records if r.levelname == "WARNING"]
    assert len(warns) == 1
    msg = warns[0].getMessage()
    assert "overpass.kumi.systems" in msg and "HTTP 500" in msg
    assert "52.52" not in msg and "13.40" not in msg
    assert len(s.calls) <= len(osm.ENDPOINTS) * osm.MAX_FAILS_PER_ENDPOINT


def test_search_partial_failure_keeps_results_and_warns_once(caplog):
    def handler(url, cat):
        if cat == "water":
            return FakeResp(payload={"elements": [], "remark": "runtime error: Query timed out"})
        return FakeResp(payload={"elements": [el(CATS.index(cat) + 1, f"Park {cat}", leisure="park")]})

    s = FakeSession(handler)
    with caplog.at_level("WARNING"):
        places = search(s)
    assert len(places) == len(CATS) - 1 and all("water" not in p.name for p in places)
    warns = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert len(warns) == 1 and "water" in warns[0] and "Server überlastet" in warns[0]


def test_search_merges_parts_without_duplicates():
    same = el(1, "Doppelpark", leisure="park")
    s = FakeSession(lambda u, c: FakeResp(payload={"elements": [same, el(10 + CATS.index(c), f"Nur {c}", leisure="park")]}))
    places = search(s)
    names = [p.name for p in places]
    assert names.count("Doppelpark") == 1
    assert len(places) == 1 + len(CATS)


def test_search_time_budget_stops_trying(monkeypatch):
    monkeypatch.setattr(osm, "SEARCH_BUDGET_S", -1)
    s = FakeSession(lambda u, c: FakeResp(payload=SAMPLE))
    with pytest.raises(osm.OsmError):
        search(s)
    assert s.calls == []


def test_search_empty_result_is_valid():
    assert search(FakeSession(lambda u, c: FakeResp(payload={"elements": []}))) == []


def test_search_only_requested_categories():
    s = FakeSession(lambda u, c: FakeResp(payload={"elements": [el(1, "Wasserfall X", natural="waterfall")]}))
    places, missing = asyncio.run(
        osm.async_search_parts(s, 52.52, 13.40, *HOME, 41000, categories=["nature", "food"])
    )
    assert [c["cat"] for c in s.calls] == ["nature", "food"] and missing == []
    assert len(places) == 1


def test_on_part_gets_intermediate_results_and_pending():
    seen = []

    def handler(url, cat):
        return FakeResp(payload={"elements": [el(CATS.index(cat) + 1, f"Park {cat}", leisure="park")]})

    async def run():
        return await osm.async_search_parts(
            FakeSession(handler), 52.52, 13.40, *HOME, 41000, on_part=lambda pl, pend: seen.append((len(pl), list(pend)))
        )

    places, missing = asyncio.run(run())
    assert [n for n, _ in seen] == list(range(1, len(CATS) + 1))
    assert seen[0][1] == CATS[1:] and seen[-1][1] == []


def test_search_parts_reports_missing_categories():
    def handler(url, cat):
        if cat in ("adventure", "food"):
            return FakeResp(status=504)
        return FakeResp(payload={"elements": [el(CATS.index(cat) + 1, f"Park {cat}", leisure="park")]})

    _places, missing = asyncio.run(osm.async_search_parts(FakeSession(handler), 52.52, 13.40, *HOME, 41000))
    assert sorted(missing) == ["adventure", "food"]


def test_on_part_true_stops_remaining_categories():
    def handler(url, cat):
        return FakeResp(payload={"elements": [el(CATS.index(cat) + 1, f"Park {cat}", leisure="park")]})

    s = FakeSession(handler)
    stop_after = CATS[1]
    places, missing = asyncio.run(
        osm.async_search_parts(
            s, 52.52, 13.40, *HOME, 41000, on_part=lambda pl, pend: len(pl) >= 2
        )
    )
    assert [c["cat"] for c in s.calls] == CATS[:2]  # danach keine Anfrage mehr
    assert missing == CATS[2:] and len(places) == 2
