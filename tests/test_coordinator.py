"""Coordinator-Logik ohne laufendes Home Assistant (Konstruktor wird umgangen)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("homeassistant")

from custom_components.weekend_trip_planner.coordinator import WeekendTripCoordinator  # noqa: E402
from custom_components.weekend_trip_planner.planner import TripPlan, parse_place  # noqa: E402
from custom_components.weekend_trip_planner.storage import TripStore  # noqa: E402
from custom_components.weekend_trip_planner import osm  # noqa: E402

HOME = (52.5243, 13.3989)


def mk(pid, **kw):
    return parse_place({"id": pid, "name": pid, "category": "city", **kw})


def make(options=None):
    c = WeekendTripCoordinator.__new__(WeekendTripCoordinator)
    c.config_entry = SimpleNamespace(data={"max_drive_time_min": 60}, options=options or {})
    c.hass = SimpleNamespace(config=SimpleNamespace(latitude=HOME[0], longitude=HOME[1]))
    c.store = TripStore(MagicMock(), "e")
    c.places, c.place_errors, c._known = [], [], {}
    c._searching, c._offline = False, False
    c._auto_tried, c._last_plan, c._last_attempt = None, None, None
    return c


def osm_place(pid="osm_w1", lat=52.67, lon=13.45):
    return mk(pid, source="osm", lat=lat, lon=lon, drive_estimated=True, drive_time_min=99,
              description="Burg · ca. 99 min · draußen")


def test_known_places_combine_cache_favorites_and_own_with_own_winning():
    c = make()
    old = datetime.now(timezone.utc) - timedelta(days=30)  # abgelaufen: nur als Rückfall
    c.store.cache_put(osm.cache_key(*HOME), c._radius(), [osm_place("osm_w1").to_dict(), mk("dup").to_dict()], old)
    c.store.toggle_favorite(mk("fav"))
    c.places = [mk("eigen"), mk("dup", name="Eigene Fassung")]
    known = c._build_known()
    assert set(known) == {"osm_w1", "dup", "fav", "eigen"}
    assert known["dup"].name == "Eigene Fassung"


def test_offline_or_search_off_uses_only_favorites_and_own():
    c = make({"online_search": False})
    c.store.cache_put(osm.cache_key(*HOME), c._radius(), [osm_place().to_dict()], datetime.now(timezone.utc))
    c.store.toggle_favorite(mk("fav"))
    c.places = [mk("eigen")]
    assert set(c._build_known()) == {"fav", "eigen"}


def test_rehome_recomputes_estimated_drive_and_text():
    c = make()
    re_ = c._rehome(osm_place())
    assert re_.drive_time_min < 99 and f"ca. {re_.drive_time_min} min" in re_.description
    own = mk("o", drive_time_min=40)
    assert c._rehome(own) is own  # eigene Fahrzeit bleibt


def test_status_priorities():
    c = make()
    ok = TripPlan(object(), [], [], "ok")  # type: ignore[arg-type]
    none = TripPlan(None, [], [], "no_data")
    closed = TripPlan(None, [], [{"x": 1}], "nothing_open")
    assert c._status(ok) == "ok" and c._status(none) == "no_data" and c._status(closed) == "nothing_open"
    c._offline = True
    assert c._status(ok) == "offline" and c._status(none) == "offline"
    assert c._status(closed) == "nothing_open"
    c._searching = True
    assert c._status(ok) == "searching"
    c._searching, c._offline = False, True
    c.config_entry.options = {"online_search": False}
    assert c._status(ok) == "ok"  # Suche aus: nie „offline“


def test_favorites_attrs_open_at_target():
    c = make()
    c.store.toggle_favorite(mk("zu", opening_hours="Mo-Su 06:00-08:00"))
    c.store.toggle_favorite(mk("auf", opening_hours="Mo-Su 09:00-18:00"))
    c.store.toggle_favorite(mk("egal"))
    c.store.toggle_favorite(mk("wer", opening_hours="unbekannt"))
    target = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)
    by_id = {f["id"]: f for f in c._favorites_attrs(target)}
    assert by_id["zu"]["open_at_target"] is False and by_id["auf"]["open_at_target"] is True
    assert by_id["egal"]["open_at_target"] is True and by_id["wer"]["open_at_target"] is None
    assert by_id["auf"]["opening_text"].startswith("Geöffnet 09:00–18:00")
    assert by_id["auf"]["is_favorite"] is True and "maps_url" in by_id["auf"]


def test_partial_search_reloads_only_missing_and_merges(monkeypatch):
    import asyncio

    c = make()
    c._lock = asyncio.Lock()
    recomputes = []

    async def fake_recompute(force):
        recomputes.append(force)

    c._async_recompute = fake_recompute
    monkeypatch.setattr("custom_components.weekend_trip_planner.coordinator.async_get_clientsession", lambda hass: object())
    c.store.schedule_save = lambda: None
    key, radius = osm.cache_key(*HOME), c._radius()
    old = datetime.now(timezone.utc) - timedelta(hours=3)  # Teilergebnis abgelaufen
    c.store.cache_put(key, radius, [osm_place("osm_n1").to_dict()], old, ["adventure", "food"])
    calls = {}

    async def fake_parts(session, lat, lon, hlat, hlon, rad, categories, on_part):
        calls["cats"] = list(categories)
        assert await on_part([osm_place("osm_n2")], ["food"]) is False  # noch nicht genug
        assert {d["id"] for d in c.store.cache_entry(key, radius, datetime.now(timezone.utc))["places"]} == {"osm_n1", "osm_n2"}
        assert c.store.cache_entry(key, radius, datetime.now(timezone.utc))["missing"] == ["food"]
        return [osm_place("osm_n2"), osm_place("osm_n1")], []

    monkeypatch.setattr(osm, "async_search_parts", fake_parts)
    c._searching = True
    asyncio.run(c._async_search(HOME, key, radius))
    assert calls["cats"] == ["adventure", "food"]  # nur die fehlenden
    assert recomputes[0] is False  # Zwischenergebnis sofort berechnet
    entry = c.store.cache_entry(key, radius, datetime.now(timezone.utc))
    assert "missing" not in entry and {d["id"] for d in entry["places"]} == {"osm_n1", "osm_n2"}  # ohne Duplikate
    assert c._searching is False


def _plan(n_alt, main=True):
    return TripPlan(main=object() if main else None, alternatives=[object()] * n_alt, near_miss=[], hint="ok")


def test_search_stops_when_main_and_two_alternatives_exist(monkeypatch):
    import asyncio

    c = make()
    c._lock = asyncio.Lock()
    c.store.schedule_save = lambda: None
    monkeypatch.setattr("custom_components.weekend_trip_planner.coordinator.async_get_clientsession", lambda hass: object())
    key, radius = osm.cache_key(*HOME), c._radius()
    results = []

    async def fake_recompute(force):
        c._last_plan = _plan(2)

    c._async_recompute = fake_recompute

    async def fake_parts(session, lat, lon, hlat, hlon, rad, categories, on_part):
        stop = await on_part([osm_place("osm_n1")], ["adventure", "food"])
        results.append(stop)
        return [osm_place("osm_n1")], ["adventure", "food"]

    monkeypatch.setattr(osm, "async_search_parts", fake_parts)
    asyncio.run(c._async_search(HOME, key, radius, True))
    assert results == [True]
    entry = c.store.cache_entry(key, radius, datetime.now(timezone.utc))
    assert entry["missing"] == ["adventure", "food"]
    # ausdrücklicher Wunsch (stop_when_enough=False) lädt alles nach
    results.clear()
    asyncio.run(c._async_search(HOME, key, radius, False))
    assert results == [False]


def test_not_enough_for_new_selection_continues_once(monkeypatch):
    c = make()
    started = []
    c._start_search = lambda *a, **k: started.append(k)
    key, radius = osm.cache_key(*HOME), c._radius()
    c.store.cache_put(key, radius, [osm_place().to_dict()], datetime.now(timezone.utc), ["food"])
    c.store.pick_key = "2026-12-12T10:00"
    c._maybe_continue_search(_plan(2))  # genug -> nichts
    assert started == []
    c._maybe_continue_search(_plan(1))  # zu wenig -> nachladen, bis genug da sind
    assert started == [{"stop_when_enough": True}]
    c._auto_tried = c.store.pick_key
    c._maybe_continue_search(_plan(0, main=False))  # gleiche Auswahl: nicht erneut
    assert len(started) == 1
    c.store.pick_key = "2026-12-13T10:00"  # neue Auswahl: wieder erlaubt
    c._maybe_continue_search(_plan(0, main=False))
    assert len(started) == 2


def test_no_missing_categories_no_continue():
    c = make()
    c._start_search = lambda *a, **k: pytest.fail("darf nicht suchen")
    c.store.cache_put(osm.cache_key(*HOME), c._radius(), [osm_place().to_dict()], datetime.now(timezone.utc))
    c._maybe_continue_search(_plan(0, main=False))


def test_partial_cache_never_triggers_automatic_search_by_time():
    c = make()
    c._start_search = lambda *a, **k: pytest.fail("kein Auto-Neusuchen")
    old = datetime.now(timezone.utc) - timedelta(days=3)
    c.store.cache_put(osm.cache_key(*HOME), c._radius(), [osm_place().to_dict()], old, ["food"])
    c._maybe_start_search()
    assert c._missing_categories() == ["food"]


def _plan_cats(*alt_cats):
    sug = lambda c: SimpleNamespace(place=SimpleNamespace(category=c))  # noqa: E731
    return TripPlan(main=sug("culture"), alternatives=[sug(c) for c in alt_cats], near_miss=[], hint="ok")


def test_search_loads_up_to_two_more_parts_when_alts_same_category(monkeypatch):
    import asyncio

    c = make()
    c._lock = asyncio.Lock()
    c.store.schedule_save = lambda: None
    monkeypatch.setattr("custom_components.weekend_trip_planner.coordinator.async_get_clientsession", lambda hass: object())
    key, radius = osm.cache_key(*HOME), c._radius()
    seen = []

    async def fake_recompute(force):
        c._last_plan = _plan_cats("culture", "culture")

    c._async_recompute = fake_recompute

    async def fake_parts(session, lat, lon, hlat, hlon, rad, categories, on_part):
        for pending in (["a", "b", "c"], ["b", "c"], ["c"]):
            stop = await on_part([osm_place("osm_n1")], pending)
            seen.append(stop)
            if stop:
                break
        return [osm_place("osm_n1")], ["c"]

    monkeypatch.setattr(osm, "async_search_parts", fake_parts)
    asyncio.run(c._async_search(HOME, key, radius, True))
    assert seen == [False, False, True]  # höchstens 2 Zusatz-Teile, dann Schluss


def test_search_stops_immediately_when_alts_diverse(monkeypatch):
    import asyncio

    c = make()
    c._lock = asyncio.Lock()
    c.store.schedule_save = lambda: None
    monkeypatch.setattr("custom_components.weekend_trip_planner.coordinator.async_get_clientsession", lambda hass: object())
    seen = []

    async def fake_recompute(force):
        c._last_plan = _plan_cats("nature", "culture")

    c._async_recompute = fake_recompute

    async def fake_parts(session, lat, lon, hlat, hlon, rad, categories, on_part):
        seen.append(await on_part([osm_place("osm_n1")], ["b"]))
        return [osm_place("osm_n1")], ["b"]

    monkeypatch.setattr(osm, "async_search_parts", fake_parts)
    asyncio.run(c._async_search(HOME, osm.cache_key(*HOME), c._radius(), True))
    assert seen == [True]


# --- Standort ------------------------------------------------------------------


def test_home_uses_ha_location_by_default_and_custom_when_set():
    c = make()
    assert c._home() == HOME and c.location_info() == {
        "mode": "home", "name": "Home-Assistant-Standort", "rounded_lat": 52.52, "rounded_lon": 13.4}
    c.config_entry.options = {"location_mode": "custom", "latitude": 48.14, "longitude": 11.58, "location_name": "München"}
    assert c._home() == (48.14, 11.58)
    assert c.location_info() == {"mode": "custom", "name": "München", "rounded_lat": 48.14, "rounded_lon": 11.58}
    assert osm.cache_key(*c._home()) == "48.14,11.58"  # eigener Zwischenspeicher-Schlüssel


def test_custom_mode_with_broken_coordinates_falls_back_to_home():
    c = make({"location_mode": "custom", "latitude": "x"})
    assert c._home() == HOME and c.location_info()["mode"] == "home"
    c = make({"location_mode": "custom", "latitude": 95, "longitude": 1})
    assert c._home() == HOME


def test_cache_is_per_rounded_location():
    c = make()
    c.store.cache_put(osm.cache_key(*HOME), c._radius(), [osm_place().to_dict()], datetime.now(timezone.utc))
    assert c._build_known()  # HA-Standort: Treffer
    c.config_entry.options = {"location_mode": "custom", "latitude": 48.14, "longitude": 11.58}
    assert not c._build_known()  # neuer Standort: kein Treffer, es wird neu gesucht
    c.config_entry.options = {}
    assert c._build_known()  # zurück auf HA-Standort: alter Zwischenspeicher wird wieder verwendet


def _services(coordinators):
    import asyncio

    from custom_components.weekend_trip_planner import async_setup

    handlers = {}
    hass = MagicMock()
    hass.services.async_register = lambda domain, name, fn, **kw: handlers.__setitem__(name, fn)
    entries = [SimpleNamespace(runtime_data=c, entry_id="e") for c in coordinators]
    hass.config_entries.async_entries = lambda domain: entries

    def update(entry, options=None):
        entry.options = options
        entry.updated = True

    hass.config_entries.async_update_entry = update
    asyncio.run(async_setup(hass, {}))
    return handlers, hass


def _call(handlers, svc, **data):
    import asyncio

    base = {"set_location": {"name": "", "use_home": False}}.get(svc, {})
    return asyncio.run(handlers[svc](SimpleNamespace(data={**base, **data})))


def test_service_set_location_rounds_and_use_home_restores():
    c = make()
    c.config_entry = SimpleNamespace(data={"max_drive_time_min": 60}, options={"mood": "auto"})
    handlers, _ = _services([c])
    _call(handlers, "set_location", latitude=48.1371, longitude=11.5754, name=" München ")
    o = c.config_entry.options
    assert o["location_mode"] == "custom" and o["latitude"] == 48.14 and o["longitude"] == 11.58
    assert o["location_name"] == "München" and o["mood"] == "auto"
    _call(handlers, "set_location", use_home=True)
    o = c.config_entry.options
    assert o == {"mood": "auto", "location_mode": "home"} and c._home() == HOME


def test_service_set_location_errors():
    from homeassistant.exceptions import ServiceValidationError

    c = make()
    c.config_entry = SimpleNamespace(data={}, options={})
    handlers, _ = _services([c])
    for kw in ({"latitude": 1.0}, {"latitude": 95.0, "longitude": 1.0}, {"latitude": 0.0, "longitude": 0.0}):
        with pytest.raises(ServiceValidationError):
            _call(handlers, "set_location", **kw)
    assert c.config_entry.options == {}


def test_service_search_location_returns_results_and_maps_errors(monkeypatch):
    from homeassistant.exceptions import ServiceValidationError

    import custom_components.weekend_trip_planner as integ

    handlers, _ = _services([make()])

    async def ok(session, q):
        return [{"name": "Berlin", "latitude": 52.52, "longitude": 13.4}]

    monkeypatch.setattr(integ, "async_search_location", ok)
    monkeypatch.setattr(integ, "async_get_clientsession", lambda hass: object())
    assert _call(handlers, "search_location", query="Berlin") == {"results": [{"name": "Berlin", "latitude": 52.52, "longitude": 13.4}]}

    async def bad(session, q):
        raise integ.GeocodeError("keine Verbindung")

    monkeypatch.setattr(integ, "async_search_location", bad)
    with pytest.raises(ServiceValidationError, match="keine Verbindung"):
        _call(handlers, "search_location", query="Berlin")


def test_changed_option_mood_overrides_page_choice():
    from custom_components.weekend_trip_planner.coordinator import WeekendTripCoordinator as C
    from custom_components.weekend_trip_planner.storage import TripStore

    store = TripStore(MagicMock(), "e")
    store.mood, store.conf_mood = "relaxed_indoor", "auto"
    entry = MagicMock()
    entry.data, entry.options = {}, {"mood": "quick_nearby"}
    hass = MagicMock()
    hass.config.path = lambda n: "/tmp/" + n
    c = C(hass, entry, store)
    assert store.mood is None and store.conf_mood == "quick_nearby"
    assert c.mood == "quick_nearby"
    # unverändert: Auswahl aus der Seite bleibt
    store.mood = "relaxed_indoor"
    C(hass, entry, store)
    assert store.mood == "relaxed_indoor"


def test_design_midnight_default_and_off():
    assert make({}).design_midnight is True
    assert make({"design_midnight": False}).design_midnight is False
