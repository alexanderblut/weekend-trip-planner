"""Tests für die reine Planungslogik."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from wtp import planner as p

NOW = datetime(2026, 12, 9, 12, 0)  # Mittwoch
SAT, SUN = date(2026, 12, 12), date(2026, 12, 13)


def place(pid: str, category: str = "nature", env: str = "outdoor", suit=None, drive: int = 30, **kw):
    return p.parse_place(
        {
            "id": pid,
            "name": kw.pop("name", pid),
            "category": category,
            "environment": env,
            "weather_suitability": suit or ["sunny", "partly_cloudy"],
            "drive_time_min": drive,
            **kw,
        }
    )


def wx(condition="sunny", temp=18, prob=10, wind=None):
    return p.classify_weather(condition, temp, prob, wind)


PREFS = p.Preferences()


# --- Wetter ---------------------------------------------------------------


def test_classify_sunny_mild():
    w = wx("sunny", 20, 5)
    assert w.primary == "sunny" and w.tags == {"sunny"}


def test_classify_summary_german():
    assert wx("partlycloudy", 17, 10).summary == "17 °C, leicht bewölkt, 10 % Regen"


def test_classify_rain_by_condition_and_probability():
    assert wx("rainy", 12, None).is_rainy
    assert wx("cloudy", 12, 70).is_rainy
    assert not wx("cloudy", 12, 20).is_rainy


def test_classify_cold_hot_windy():
    assert "cold" in wx("cloudy", 3, 0).tags
    assert "hot" in wx("sunny", 31, 0).tags
    assert "windy" in wx("windy", 15, 0).tags
    assert "windy" in wx("sunny", 15, 0, wind=55).tags


@pytest.mark.parametrize("cond", [None, "unavailable", "unknown"])
def test_classify_unavailable_is_robust(cond):
    w = p.classify_weather(cond, None, None)
    assert not w.known and w.summary == "Keine Wetterdaten"


def test_weather_for_date_daily_and_missing():
    fc = [
        {"datetime": "2026-12-12T00:00:00+01:00", "condition": "rainy", "temperature": 9},
        {"datetime": "2026-12-13T00:00:00+01:00", "condition": "sunny", "temperature": 14},
    ]
    assert p.weather_for_date(fc, SAT).primary == "rainy"
    assert p.weather_for_date(fc, SUN).primary == "sunny"
    assert p.weather_for_date(fc, date(2026, 12, 20)) is None
    assert p.weather_for_date(None, SAT) is None
    assert p.weather_for_date([], SAT) is None


def test_weather_for_date_hourly_aggregates():
    fc = [
        {"datetime": f"2026-12-12T{h:02d}:00:00", "condition": "sunny", "temperature": 10 + h / 4,
         "precipitation_probability": 5}
        for h in range(6, 21)
    ]
    w = p.weather_for_date(fc, SAT, hourly=True)
    assert w.primary == "sunny" and w.temperature == 14.5


def test_next_saturday():
    assert p.next_saturday(date(2026, 12, 9)) == SAT
    assert p.next_saturday(SAT) == SAT
    assert p.next_saturday(SUN) == date(2026, 12, 19)


def test_allowed_range_today_to_plus_6():
    today = date(2026, 12, 9)
    assert p.in_allowed_range(today, today)
    assert p.in_allowed_range(today + timedelta(days=6), today)
    assert not p.in_allowed_range(today + timedelta(days=7), today)
    assert not p.in_allowed_range(today - timedelta(days=1), today)


def test_weather_for_arbitrary_day_daily_and_hourly():
    mon = date(2026, 12, 14)
    daily = [{"datetime": f"2026-12-{d}T00:00:00", "condition": c, "temperature": t}
             for d, c, t in (("14", "pouring", 6), ("15", "sunny", 21), ("16", "cloudy", 12))]
    assert p.weather_for_date(daily, mon).is_rainy
    assert p.weather_for_date(daily, date(2026, 12, 15)).primary == "sunny"
    assert p.weather_for_date(daily, date(2026, 12, 17)) is None
    hourly = [{"datetime": f"2026-12-16T{h:02d}:00:00", "condition": "rainy", "temperature": 8} for h in range(8, 20)]
    assert p.weather_for_date(hourly, date(2026, 12, 16), hourly=True).is_rainy


def test_temperature_at_picks_nearest_hour():
    fc = [{"datetime": f"2026-12-12T{h:02d}:00:00", "temperature": h} for h in range(6, 21)]
    assert p.temperature_at(fc, datetime(2026, 12, 12, 14, 20)) == 14
    assert p.temperature_at(fc, datetime(2026, 12, 12, 14, 40)) == 15
    assert p.temperature_at(fc, datetime(2026, 12, 14, 14, 0)) is None  # zu weit weg
    assert p.temperature_at(None, NOW) is None


def test_weather_info_shapes():
    info = p.weather_info(wx("sunny", 18, 10), temp=14.4)
    assert info == {"condition": "sunny", "condition_ha": "sunny", "summary": "14 °C, sonnig, 10 % Regen",
                    "temp": 14, "precip_probability": 10}
    none = p.weather_info(None)
    assert none["condition"] is None and none["summary"] == "Keine Wetterdaten" and none["temp"] is None


# --- Scoring --------------------------------------------------------------


def test_rain_ranks_indoor_above_outdoor():
    outdoor = place("wald", "nature", "outdoor", ["sunny"])
    indoor = place("museum", "culture", "indoor", ["rainy", "cloudy"])
    res = p.score_places([outdoor, indoor], wx("rainy", 10, 90), PREFS, [], NOW)
    assert [s.place.id for s in res] == ["museum"]  # Outdoor fällt unter die Mindestpunktzahl


def test_sun_ranks_outdoor_above_indoor():
    outdoor = place("wald", "nature", "outdoor", ["sunny"])
    indoor = place("museum", "culture", "indoor", ["rainy", "cloudy"])
    res = p.score_places([outdoor, indoor], wx("sunny", 20, 0), PREFS, [], NOW)
    assert res[0].place.id == "wald"
    assert res[0].score > res[1].score + 15


def test_max_drive_time_filter():
    near, far = place("nah", drive=30), place("weit", drive=90)
    res = p.score_places([near, far], wx(), p.Preferences(max_drive_time_min=60), [], NOW)
    assert [s.place.id for s in res] == ["nah"]


def test_category_preference_boosts():
    a, b = place("a", "nature"), place("b", "culture")
    res = p.score_places([a, b], wx(), p.Preferences(categories=("culture",)), [], NOW)
    assert res[0].place.id == "b"


def test_mood_relaxed_indoor_vs_active():
    out = place("out", "nature", "outdoor", ["cloudy"])
    ind = place("ind", "wellness", "indoor", ["cloudy"])
    w = wx("cloudy", 15, 10)
    relaxed = p.score_places([out, ind], w, p.Preferences(mood="relaxed_indoor"), [], NOW)
    active = p.score_places([out, ind], w, p.Preferences(mood="active_outdoor"), [], NOW)
    assert relaxed[0].place.id == "ind" and active[0].place.id == "out"


def test_mood_quick_nearby_prefers_close():
    close, far = place("close", drive=15, duration_hours=2), place("far", drive=55, duration_hours=6)
    res = p.score_places([far, close], wx(), p.Preferences(mood="quick_nearby"), [], NOW)
    assert res[0].place.id == "close"


def test_score_range_0_100():
    for s in p.score_places([place("x")], wx(), PREFS, [], NOW):
        assert 0 <= s.score <= 100


# --- Anti-Wiederholung ----------------------------------------------------


def hist(pid, kind, days_ago, cat="nature"):
    return p.HistoryEntry(pid, cat, kind, NOW - timedelta(days=days_ago))


def test_recent_visit_penalized_and_decays():
    a, b = place("a", "nature"), place("b", "culture")
    prefs = p.Preferences(cooldown_weeks=4)
    fresh = p.score_places([a, b], wx(), prefs, [hist("a", "visited", 3)], NOW)
    assert fresh[0].place.id == "b"
    sc = {k: next(s.score for s in p.score_places([a], wx(), prefs, [hist("a", kind, d)], NOW))
          for k, kind, d in [("young", "visited", 3), ("old", "visited", 25), ("gone", "visited", 40)]}
    assert sc["young"] < sc["old"] < sc["gone"]


def test_cooldown_expires():
    a = place("a")
    base = p.score_places([a], wx(), PREFS, [], NOW)[0].score
    after = p.score_places([a], wx(), PREFS, [hist("a", "suggested", 60)], NOW)[0].score
    assert after == pytest.approx(base)


def test_skipped_worse_than_suggested():
    a = place("a")
    s1 = p.score_places([a], wx(), PREFS, [hist("a", "skipped", 5)], NOW)[0].score
    s2 = p.score_places([a], wx(), PREFS, [hist("a", "suggested", 5)], NOW)[0].score
    assert s1 < s2


def test_cooldown_zero_disables_malus():
    a = place("a")
    prefs = p.Preferences(cooldown_weeks=0)
    s = p.score_places([a], wx(), prefs, [hist("a", "visited", 1)], NOW)[0].score
    assert s >= p.score_places([a], wx(), PREFS, [hist("a", "visited", 1)], NOW)[0].score


# --- Planung für Tag + Uhrzeit --------------------------------------------

import json  # noqa: E402

from wtp.opening import OpeningHours  # noqa: E402

TARGET = datetime(2026, 12, 12, 14, 0)  # Samstag 14:00


def hours_place(pid, hours, duration=2.5, drive=20, **kw):
    return place(pid, "culture", "indoor", ["rainy", "cloudy"], drive, duration_hours=duration,
                 opening_hours=hours, **kw)


CATALOG = [
    place("wald", "nature", "outdoor", ["sunny", "partly_cloudy"], 30),
    place("see", "water", "outdoor", ["sunny", "hot"], 25),
    place("burg", "culture", "mixed", ["sunny", "cloudy"], 35),
    place("museum", "culture", "indoor", ["rainy", "cloudy"], 20),
    place("therme", "wellness", "indoor", ["rainy", "cold"], 40),
]


def trip(places=CATALOG, weather=None, target=TARGET, prefs=PREFS, history=(), **kw):
    return p.plan_trip(places, weather if weather is not None else wx(), prefs, list(history), target, NOW, **kw)


def test_one_main_and_two_alternatives():
    plan = trip()
    assert plan.hint == "ok" and plan.main is not None
    assert len(plan.alternatives) == 2
    ids = {plan.main.place.id, *(a.place.id for a in plan.alternatives)}
    assert len(ids) == 3


def test_weather_for_chosen_day_decides():
    rain = trip(weather=wx("rainy", 8, 90))
    assert rain.main.place.environment == "indoor"
    sun = trip(weather=wx("sunny", 21, 0))
    assert sun.main.place.environment != "indoor"


def test_no_data_when_nothing_in_range():
    plan = trip(prefs=p.Preferences(max_drive_time_min=5))
    assert plan.main is None and plan.hint == "no_data" and plan.near_miss == []


def test_missing_weather_still_plans():
    plan = p.plan_trip(CATALOG, None, PREFS, [], TARGET, NOW)
    assert plan.main is not None


def test_match_word_and_no_number_in_attributes():
    assert p.match_word(90) == "sehr gut" and p.match_word(60) == "gut" and p.match_word(30) == "geht so"
    attrs = trip().main.attributes()
    assert attrs["match"] in ("sehr gut", "gut", "geht so")
    assert "score" not in attrs


def test_attribute_keys_complete():
    attrs = trip().main.attributes()
    assert set(attrs) >= {
        "place_id", "name", "description", "category", "environment", "drive_time_min", "duration_hours",
        "cost_level", "tags", "maps_url", "source", "opening_status", "opening_text", "fits_text",
        "match", "reasons", "reason", "is_favorite",
    }
    assert attrs["source"] == "eigen" and attrs["opening_status"] == "always"
    assert attrs["opening_text"] == "Immer zugänglich"


def test_reasons_are_short_chips():
    m = trip().main
    assert 1 <= len(m.reasons) <= 5
    assert "Immer zugänglich" in m.reasons and "Noch nie dort" in m.reasons
    assert all(len(r) < 30 for r in m.reasons)


def test_reasons_wetter_und_stimmung_und_offen_bis():
    mu = hours_place("mu", "Mo-Su 10:00-17:00")
    plan = trip([mu], weather=wx("rainy", 8, 90), prefs=p.Preferences(mood="relaxed_indoor"))
    chips = plan.main.reasons
    assert "Wetter passt" in chips and "Offen bis 17:00" in chips and "Zu deiner Stimmung" in chips


def test_reason_sentence_uses_day_label():
    sat = trip(weather=wx("sunny", 18, 10)).main.reason
    assert "am Samstag" in sat and "18 °C" in sat and sat.endswith(".")
    today = p.plan_trip(CATALOG, wx("rainy", 9, 80), PREFS, [], datetime(2026, 12, 9, 15, 0), NOW).main.reason
    assert "Regnerisch" in today and " heute " in today
    tomorrow = p.plan_trip(CATALOG, wx(), PREFS, [], datetime(2026, 12, 10, 15, 0), NOW).main.reason
    assert " morgen " in tomorrow


def test_reason_mentions_history_weeks():
    h = [hist("old", "visited", 21, "nature")]
    reason = trip([place("wald", "nature")], history=h).main.reason
    assert "3 Wochen" in reason


def test_history_steers_away():
    base = trip()
    pid = base.main.place.id
    again = trip(history=[hist(pid, "visited", 2, base.main.place.category)])
    assert again.main.place.id != pid


# --- Öffnungszeiten-Filter -------------------------------------------------


def test_closed_places_never_suggested():
    closed = hours_place("zu", "Tu-Su 10:00-12:00")  # um 14 Uhr zu
    ok = hours_place("auf", "Mo-Su 09:00-18:00")
    plan = trip([closed, ok], weather=wx("rainy", 8, 90))
    assert plan.main.place.id == "auf"
    assert all(a.place.id != "zu" for a in plan.alternatives)


def test_start_plus_duration_after_closing_excluded():
    pl = hours_place("knapp", "Mo-Su 10:00-16:00", duration=2.5)  # 14:00 + 2,5 h = 16:30
    plan = trip([pl], weather=wx("rainy", 8, 90))
    assert plan.main is None and plan.hint == "nothing_open"
    assert plan.near_miss[0]["place_id"] == "knapp"
    assert plan.near_miss[0]["text"] == "Schließt um 16:00 – deine Zeit wäre 14:00 bis 16:30"


def test_shorter_duration_fits_same_place():
    assert trip([hours_place("kurz", "Mo-Su 10:00-16:00", duration=2)], weather=wx("rainy", 8, 90)).main


def test_multi_window_lunch_break():
    pl = hours_place("pause", "Mo-Su 09:00-12:00,15:00-18:00", duration=2)
    assert trip([pl], weather=wx("rainy", 8, 90)).main is None  # 14-16 Uhr fällt in die Pause
    assert trip([pl], weather=wx("rainy", 8, 90), target=datetime(2026, 12, 12, 16, 30)).main is None  # Ende nach Schluss
    assert trip([pl], weather=wx("rainy", 8, 90), target=datetime(2026, 12, 12, 15, 0)).main


def test_monday_closed_day():
    pl = hours_place("mo_zu", "Tu-Su 10:00-18:00")
    mon = datetime(2026, 12, 14, 11, 0)
    plan = p.plan_trip([pl], wx("rainy", 8, 90), PREFS, [], mon, NOW)
    assert plan.main is None and plan.hint == "nothing_open" and plan.near_miss == []


def test_unknown_hours_allowed_with_note_and_small_malus():
    known = hours_place("bekannt", "Mo-Su 09:00-18:00")
    unknown = hours_place("unbekannt", "unbekannt")
    w = wx("rainy", 8, 90)
    sc = {s.place.id: s.score for s in p.score_places([known, unknown], w, PREFS, [], NOW,
          adjust={"unbekannt": -p.UNKNOWN_HOURS_MALUS})}
    assert sc["bekannt"] - sc["unbekannt"] == pytest.approx(p.UNKNOWN_HOURS_MALUS)
    plan = trip([unknown], weather=w)
    assert plan.main.check.status == "unknown"
    a = plan.main.attributes()
    assert a["opening_status"] == "unknown" and a["opening_text"] == "Öffnungszeiten unbekannt"
    assert "Öffnungszeiten unbekannt" in a["reasons"]


def test_open_text_in_attributes():
    pl = hours_place("auf", "Mo-Su 10:00-17:00", duration=2.5)
    a = trip([pl], weather=wx("rainy", 8, 90)).main.attributes()
    assert a["opening_status"] == "open"
    assert a["opening_text"] == "Geöffnet 10:00–17:00 – passt zu deinen 2,5 Stunden: 14:00 bis 16:30"
    assert a["fits_text"] == "14:00 bis 16:30 (2,5 Stunden)"


def test_near_miss_limited_to_two():
    pls = [hours_place(f"n{i}", "Mo-Su 10:00-15:00") for i in range(4)]
    plan = trip(pls, weather=wx("rainy", 8, 90))
    assert plan.main is None and len(plan.near_miss) == 2


# --- Reroll, Ausblenden, Favoriten, Erzwingen -----------------------------


def test_excluded_and_hidden_are_skipped():
    first = trip().main.place.id
    assert trip(excluded=[first]).main.place.id != first
    assert trip(hidden=[first]).main.place.id != first
    assert first not in {a.place.id for a in trip(hidden=[first]).alternatives}


def test_keep_current_pick_if_still_valid():
    best = trip().main.place.id
    other = next(x.place.id for x in trip().alternatives)
    assert trip(keep=other).main.place.id == other
    assert trip(keep="gibts_nicht").main.place.id == best


def test_keep_ignored_when_closed_now():
    closed = hours_place("zu", "Mo-Su 06:00-08:00")
    ok = hours_place("auf", "Mo-Su 09:00-18:00")
    assert trip([closed, ok], weather=wx("rainy", 8, 90), keep="zu").main.place.id == "auf"


def test_favorite_bonus_and_flag():
    a, b = place("a", "nature"), place("b", "culture")
    plan = trip([a, b], favorites=["b"])
    assert plan.main.place.id == "b" and plan.main.is_favorite
    attrs = plan.main.attributes()
    assert attrs["source"] == "favorit" and attrs["is_favorite"] and "Dein Favorit" in attrs["reasons"]


def test_forced_place_is_main_even_if_closed_or_far():
    closed = hours_place("zu", "Mo-Su 06:00-08:00", drive=500)
    ok = hours_place("auf", "Mo-Su 09:00-18:00")
    plan = trip([closed, ok], weather=wx("rainy", 8, 90), forced="zu")
    assert plan.main.place.id == "zu"
    assert plan.main.attributes()["opening_status"] == "closed"
    assert [a.place.id for a in plan.alternatives] == ["auf"]


def test_forced_hidden_place_falls_back():
    plan = trip(forced="wald", hidden=["wald"])
    assert plan.main.place.id != "wald"


# --- Orte ------------------------------------------------------------------


def test_parse_place_with_opening_hours_and_coordinates():
    pl = p.parse_place({"name": "Burg", "category": "culture", "opening_hours": "Mo-Fr 09:00-17:00",
                        "lat": 52.4, "lon": 13.4})
    assert pl.opening_hours.kind == "schedule" and pl.lat == 52.4
    again = p.parse_place(json.loads(json.dumps(pl.to_dict())))
    assert again == pl
    never = p.parse_place({"name": "Wald", "category": "nature"})
    assert never.opening_hours.is_always and never.source == "eigen"
    dct = p.parse_place({"name": "X", "category": "city", "opening_hours": {"sat": "10:00-12:00"}})
    assert dct.opening_hours.kind == "schedule"
    unk = p.parse_place({"name": "Y", "category": "city", "opening_hours": "unbekannt"})
    assert unk.opening_hours.is_unknown


def test_parse_place_rejects_bad_opening_hours_and_coords():
    with pytest.raises(p.PlaceError):
        p.parse_place({"name": "X", "category": "city", "opening_hours": "quatsch quatsch"})
    with pytest.raises(p.PlaceError):
        p.parse_place({"name": "X", "category": "city", "lat": 95, "lon": 8})
    with pytest.raises(p.PlaceError):
        p.parse_place({"name": "X", "category": "city", "lat": 50})


def test_maps_url_fallbacks():
    plain = place("c")
    assert plain.resolved_maps_url().startswith("https://www.openstreetmap.org/search?query=")
    assert "google.com/maps" in plain.resolved_maps_url("google")
    assert place("c", maps_url="https://example.org/x").resolved_maps_url() == "https://example.org/x"
    geo = p.parse_place({"name": "G", "category": "city", "lat": 52.5, "lon": 13.25})
    assert "mlat=52.5" in geo.resolved_maps_url() and "query=52.5,13.25" in geo.resolved_maps_url("google")


def test_example_catalog_valid_and_plannable(default_places):
    assert 15 <= len(default_places) <= 25
    assert {x.category for x in default_places} >= set(p.CATEGORIES)
    rain = p.plan_trip(default_places, wx("rainy", 8, 90), PREFS, [], TARGET, NOW)
    assert rain.main and rain.main.place.environment != "outdoor"
    sun = p.plan_trip(default_places, wx("sunny", 21, 0), PREFS, [], TARGET, NOW)
    assert sun.main and sun.main.place.environment != "indoor"


def test_parse_place_errors_and_defaults():
    with pytest.raises(p.PlaceError):
        p.parse_place({"name": "X", "category": "unsinn"})
    with pytest.raises(p.PlaceError):
        p.parse_place({"category": "city"})
    ok = p.parse_place({"name": "Café Müller", "category": "food", "environment": "indoor"})
    assert ok.id == "cafe_mueller" and ok.weather_suitability
    places, errors = p.parse_places([{"name": "A", "category": "city"}, {"name": "A", "category": "city"}, 5])
    assert len(places) == 1 and len(errors) == 2


# --- Vielfalt der Alternativen -------------------------------------------------


def _sp(pid, category, score, drive=20):
    return p.ScoredPlace(place(pid, category, drive=drive), score)


def test_alternatives_prefer_other_categories_when_close_in_score():
    main = _sp("m1", "culture", 90)
    rest = [_sp("m2", "culture", 88), _sp("m3", "culture", 86), _sp("n1", "nature", 80, 40), _sp("w1", "water", 76, 50)]
    alts = p.pick_diverse_alternatives(rest, main)
    assert [a.place.category for a in alts] == ["nature", "water"]  # andere + dritte Kategorie


def test_alternatives_never_pick_bad_places_for_variety():
    main = _sp("m1", "culture", 90)
    rest = [_sp("m2", "culture", 88), _sp("m3", "culture", 86), _sp("n1", "nature", 40)]  # n1: schlecht, weit weg
    alts = p.pick_diverse_alternatives(rest, main)
    assert {a.place.id for a in alts} == {"m2", "m3"}


def test_alternatives_fall_back_to_same_category():
    main = _sp("m1", "culture", 90)
    rest = [_sp("m2", "culture", 85), _sp("m3", "culture", 80)]
    assert [a.place.id for a in p.pick_diverse_alternatives(rest, main)] == ["m2", "m3"]
    assert p.pick_diverse_alternatives([], main) == []


def test_plan_trip_main_stays_best_score_and_alts_diverse():
    cat = [
        place("a1", "culture", "indoor", ["rainy"], 5),
        place("a2", "culture", "indoor", ["rainy"], 6),
        place("a3", "culture", "indoor", ["rainy"], 7),
        place("b1", "wellness", "indoor", ["rainy"], 12),
        place("c1", "adventure", "indoor", ["rainy"], 15),
    ]
    plan = trip(cat, wx("rainy", 8, 90))
    scores = {s.place.id: s.score for s in [plan.main, *plan.alternatives]}
    assert plan.main.score >= max(scores.values())
    assert len({s.place.category for s in [plan.main, *plan.alternatives]}) >= 2
    assert all(a.score >= 55 or plan.main.score - a.score <= 15 for a in plan.alternatives)
