"""Tests für Orte-Datei und Store (benötigt installiertes homeassistant, sonst übersprungen)."""

from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta, timezone
from unittest.mock import MagicMock

import pytest

pytest.importorskip("homeassistant")

from custom_components.weekend_trip_planner import storage  # noqa: E402
from custom_components.weekend_trip_planner.planner import parse_place  # noqa: E402

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def mk_place(pid="a", **kw):
    return parse_place({"id": pid, "name": pid.upper(), "category": "city", "lat": 52.37, "lon": 13.35,
                        "source": "osm", "opening_hours": "Mo-Su 09:00-18:00", **kw})


def new_store():
    return storage.TripStore(MagicMock(), "entry1")


# --- Orte-Datei ------------------------------------------------------------


def test_places_file_starts_empty_without_copying_defaults(tmp_path):
    target = tmp_path / "places.json"
    assert storage.ensure_places_file(target) is True
    assert json.loads(target.read_text("utf-8")) == []
    assert storage.ensure_places_file(target) is False
    assert storage.read_places_file(target) == ([], [])


def test_user_file_is_not_overwritten(tmp_path):
    target = tmp_path / "places.json"
    target.write_text('[{"name": "Mein Ort", "category": "city"}]', "utf-8")
    assert storage.ensure_places_file(target) is False
    places, errors = storage.read_places_file(target)
    assert [p.name for p in places] == ["Mein Ort"] and not errors


def test_read_broken_file_reports_error(tmp_path):
    target = tmp_path / "places.json"
    target.write_text("{kaputt", "utf-8")
    places, errors = storage.read_places_file(target)
    assert places == [] and errors


def test_append_place_with_opening_hours_and_duplicate(tmp_path):
    target = tmp_path / "places.json"
    storage.ensure_places_file(target)
    new = storage.append_place_to_file(
        target,
        {"name": "Neuer Ort", "category": "city", "environment": "indoor", "drive_time_min": 12,
         "opening_hours": "Tu-Su 10:00-18:00"},
    )
    assert new.id == "neuer_ort" and new.opening_hours.kind == "schedule"
    saved = json.loads(target.read_text("utf-8"))
    assert saved[0]["opening_hours"]["tue"] == ["10:00-18:00"] and saved[0]["source"] == "eigen"
    places, errors = storage.read_places_file(target)
    assert not errors and places[0].opening_hours == new.opening_hours
    with pytest.raises(ValueError):
        storage.append_place_to_file(target, {"name": "Neuer Ort", "category": "city"})
    with pytest.raises(ValueError):
        storage.append_place_to_file(target, {"name": "X", "category": "quatsch"})
    with pytest.raises(ValueError):
        storage.append_place_to_file(target, {"name": "Y", "category": "city", "opening_hours": "wirr wirr"})


def test_example_file_exists_but_is_not_loaded():
    from custom_components.weekend_trip_planner.const import EXAMPLE_PLACES_PATH

    assert EXAMPLE_PLACES_PATH.exists()


# --- Favoriten & Ausblenden ---------------------------------------------------


def test_toggle_favorite_stores_full_record():
    st = new_store()
    pl = mk_place("burg")
    assert st.toggle_favorite(pl) is True
    assert parse_place(st.favorites["burg"]) == pl  # voller Datensatz, auch ohne Suche abrufbar
    assert st.toggle_favorite(pl) is False and st.favorites == {}


def test_hide_and_unhide():
    st = new_store()
    st.hide("x", "Ort X")
    assert st.hidden == {"x": "Ort X"}
    assert st.unhide("x") is True and st.unhide("x") is False


def test_reset_keeps_favorites_hidden_and_cache():
    st = new_store()
    st.toggle_favorite(mk_place("f"))
    st.hide("h", "H")
    st.cache_put("52.52,13.40", 41000, [], NOW)
    st.pick, st.forced = "f", True
    st.reset()
    assert st.pick is None and not st.forced
    assert "f" in st.favorites and "h" in st.hidden and st.osm_cache


def test_store_roundtrip_via_dict():
    st = new_store()
    st.target_date, st.target_time, st.mood = date(2026, 12, 12), time(14, 30), "relaxed_indoor"
    st.toggle_favorite(mk_place("f"))
    st.hide("h", "H")
    st.pick, st.pick_key = "f", "2026-12-12T14:30"
    st.cache_put("k", 1000, [mk_place("c").to_dict()], NOW)
    st.add_history(mk_place("f"), "visited", NOW, "2026-12-12")
    raw = json.loads(json.dumps(st._as_dict()))
    st2 = new_store()

    async def load():
        st2._store.async_load = lambda: _aw(raw)
        await st2.async_load()

    import asyncio

    async def _aw(v):
        return v

    asyncio.run(load())
    assert st2.target_date == date(2026, 12, 12) and st2.target_time == time(14, 30)
    assert st2.favorites.keys() == {"f"} and st2.hidden == {"h": "H"} and st2.pick == "f"
    assert len(st2.history) == 1 and st2.cache_lookup("k", 1000, NOW)


# --- Zwischenspeicher ---------------------------------------------------------


def test_cache_fresh_stale_and_radius():
    st = new_store()
    data = [mk_place("c").to_dict()]
    st.cache_put("52.52,13.40", 41000, data, NOW)
    assert st.cache_lookup("52.52,13.40", 41000, NOW + timedelta(days=6)) == data
    assert st.cache_lookup("52.52,13.40", 21000, NOW) == data  # größerer Radius deckt kleineren ab
    assert st.cache_lookup("52.52,13.40", 60000, NOW) is None  # zu klein
    assert st.cache_lookup("52.53,13.40", 41000, NOW) is None  # anderer (gerundeter) Standort
    old = NOW + timedelta(days=8)
    assert st.cache_lookup("52.52,13.40", 41000, old) is None  # abgelaufen
    assert st.cache_lookup("52.52,13.40", 41000, old, allow_stale=True) == data  # Offline-Fallback


def test_cache_limited_entries_and_clear():
    st = new_store()
    for i in range(6):
        st.cache_put(f"k{i}", 1000, [], NOW + timedelta(minutes=i))
    assert len(st.osm_cache) == 3 and "k5|1000" in st.osm_cache and "k0|1000" not in st.osm_cache
    st.clear_cache("k5")
    assert "k5|1000" not in st.osm_cache
    st.clear_cache()
    assert not st.osm_cache


def test_cache_stores_no_location_in_values():
    st = new_store()
    st.cache_put("52.52,13.40", 41000, [mk_place("c").to_dict()], NOW)
    dumped = json.dumps(st._as_dict())
    assert "52.5243" not in dumped  # nur der gerundete Schlüssel steht im Store


# --- Migration: Beispielorte entfernen ---------------------------------------


def _examples():
    return json.loads(storage.DEFAULT_PLACES_PATH.read_text("utf-8"))


def test_migration_removes_unchanged_examples_and_writes_backup(tmp_path):
    target = tmp_path / "places.json"
    target.write_text(json.dumps(_examples()), "utf-8")
    assert storage.remove_example_places(target) == 19
    assert json.loads(target.read_text("utf-8")) == []
    assert (tmp_path / "places.json.bak-0.1.0").exists()


def test_migration_keeps_own_and_modified_examples(tmp_path):
    ex = _examples()
    changed = dict(ex[0], name="Mein Name")
    own = {"id": "mein_ort", "name": "Mein Ort", "category": "city"}
    target = tmp_path / "places.json"
    target.write_text(json.dumps([changed, own, ex[1]]), "utf-8")
    assert storage.remove_example_places(target) == 1
    assert json.loads(target.read_text("utf-8")) == [changed, own]
    # zweiter Lauf ändert nichts
    before = target.read_text("utf-8")
    assert storage.remove_example_places(target) == 0
    assert target.read_text("utf-8") == before


def test_migration_no_backup_when_nothing_to_remove(tmp_path):
    target = tmp_path / "places.json"
    target.write_text('[{"id": "x", "name": "X", "category": "city"}]', "utf-8")
    assert storage.remove_example_places(target) == 0
    assert not (tmp_path / "places.json.bak-0.1.0").exists()


def test_migration_missing_or_broken_file(tmp_path):
    assert storage.remove_example_places(tmp_path / "fehlt.json") == 0
    bad = tmp_path / "bad.json"
    bad.write_text("{kaputt", "utf-8")
    assert storage.remove_example_places(bad) == 0


def test_partial_cache_stays_usable_and_keeps_missing():
    st = new_store()
    data = [mk_place("c").to_dict()]
    st.cache_put("k", 1000, data, NOW, ["adventure", "food"])
    assert st.cache_entry("k", 1000, NOW)["missing"] == ["adventure", "food"]
    assert st.cache_lookup("k", 1000, NOW + timedelta(hours=5)) == data  # kein Ablauf nach Stunden
    assert st.cache_lookup("k", 1000, NOW + timedelta(days=6)) == data
    assert st.cache_lookup("k", 1000, NOW + timedelta(days=8)) is None
    st.cache_put("k", 1000, data, NOW)  # vollständig: kein missing
    assert "missing" not in st.cache_entry("k", 1000, NOW)


def test_duplicate_place_message_is_friendly(tmp_path):
    import pytest
    from custom_components.weekend_trip_planner.storage import append_place_to_file

    path = tmp_path / "orte.json"
    raw = {"name": "Wildpark", "category": "nature"}
    append_place_to_file(path, raw)
    with pytest.raises(ValueError, match="Diesen Ort gibt es schon"):
        append_place_to_file(path, raw)


def test_conf_mood_roundtrip_in_store_dict():
    from unittest.mock import MagicMock
    from custom_components.weekend_trip_planner.storage import TripStore

    s = TripStore(MagicMock(), "e")
    s.conf_mood = "quick_nearby"
    assert s._as_dict()["conf_mood"] == "quick_nearby"
