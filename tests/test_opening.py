"""Öffnungszeiten: Parser und Prüfung."""

from __future__ import annotations

from datetime import date

import pytest

from wtp import opening as o

SAT = date(2026, 12, 12)  # Samstag
SUN = date(2026, 12, 13)
MON = date(2026, 12, 14)
WED = date(2026, 12, 9)


def h(text):
    return o.parse_osm_hours(text)


def mins(hhmm):
    return o.parse_time(hhmm)


def wins(oh, d):
    return [(o.fmt_time(a), o.fmt_time(b)) for a, b in oh.windows(d)]


# --- Parser ---------------------------------------------------------------


def test_simple_week_and_weekend():
    oh = h("Mo-Fr 09:00-17:00; Sa,Su 10:00-18:00; PH off")
    assert oh.kind == "schedule"
    assert wins(oh, WED) == [("09:00", "17:00")]
    assert wins(oh, SAT) == [("10:00", "18:00")]
    assert wins(oh, SUN) == [("10:00", "18:00")]


def test_24_7_is_always():
    assert h("24/7").is_always
    assert h(" 24/7 ").is_always


def test_multiple_windows_lunch_break():
    oh = h("Tu-Fr 09:00-12:00,14:00-17:00")
    assert wins(oh, WED) == [("09:00", "12:00"), ("14:00", "17:00")]
    assert wins(oh, MON) == []


def test_later_rule_overrides_earlier():
    oh = h("Mo-Su 09:00-18:00; We off")
    assert wins(oh, WED) == []
    assert wins(oh, SAT) == [("09:00", "18:00")]
    oh = h("Mo-Fr 09:00-17:00; Sa 10:00-14:00")
    assert wins(oh, SAT) == [("10:00", "14:00")] and wins(oh, SUN) == []


def test_day_range_wraps_week_end():
    oh = h("Fr-Mo 10:00-12:00")
    assert wins(oh, MON) == [("10:00", "12:00")]
    assert wins(oh, SAT) == [("10:00", "12:00")]
    assert wins(oh, WED) == []


def test_rule_without_days_means_every_day():
    assert wins(h("08:00-20:00"), SUN) == [("08:00", "20:00")]


def test_holiday_only_rules_are_ignored():
    oh = h("Mo-Fr 09:00-17:00; PH 10:00-12:00; SH off")
    assert wins(oh, WED) == [("09:00", "17:00")]


def test_holidays_dropped_from_day_list():
    assert wins(h("Sa,Su,PH 10:00-16:00"), SAT) == [("10:00", "16:00")]


def test_overnight_window_spills_into_next_day():
    oh = h("Fr,Sa 20:00-02:00")
    assert ("20:00", "02:00") in wins(oh, SAT)  # Samstagabend läuft bis Sonntag 02:00
    assert wins(oh, SUN) == [("00:00", "02:00")]  # Rest von Samstagabend


def test_midnight_24_00_and_merge_across_midnight():
    oh = h("Sa 18:00-24:00; Su 00:00-03:00")
    assert wins(oh, SAT) == [("18:00", "03:00")]
    chk = o.check_opening(oh, SAT, mins("22:00"), 4)  # bis 02:00 am Sonntag
    assert chk.ok


def test_case_comments_and_spaces():
    oh = h('mo-fr 9:00-17:00 ; "nach Vereinbarung"')
    assert wins(oh, WED) == [("09:00", "17:00")]


def test_single_digit_hours_and_dots():
    assert wins(h("Mo-Fr 9-17"), WED) == [("09:00", "17:00")]


@pytest.mark.parametrize(
    "text",
    [
        None,
        42,
        "",
        "   ",
        "kaputt",
        "Mo-Fr",
        "Mo-Fr 09:00-",
        "Mo-Fr 25:00-26:00",
        "Mo-Fr 09:61-10:00",
        "Mo-Fr 09:00-17:00+",
        "Apr-Oct: Mo-Su 09:00-17:00",
        "Mo-Su sunrise-sunset",
        "by appointment",
        "PH off",
        "Mo-Fr 09:00-17:00, Sa 10:00-12:00",
        "Xx 09:00-17:00",
        "Mo-Fr 10:00-10:00",
        "week 1-53 Mo 09:00-17:00",
        "Mo[1] 09:00-12:00",
        "\x00\x01",
        "((((",
    ],
)
def test_broken_input_never_raises_and_is_unknown(text):
    assert h(text).is_unknown


def test_strict_raises_on_broken():
    with pytest.raises(o.OpeningHoursError):
        o.OpeningHours.from_value("irgendwas komisches", strict=True)
    with pytest.raises(o.OpeningHoursError):
        o.OpeningHours.from_value({"xyz": "09:00-10:00"}, strict=True)
    with pytest.raises(o.OpeningHoursError):
        o.OpeningHours.from_value(12, strict=True)


def test_from_value_variants():
    assert o.OpeningHours.from_value(None).is_always
    assert o.OpeningHours.from_value("").is_always
    assert o.OpeningHours.from_value("unbekannt").is_unknown
    assert o.OpeningHours.from_value("unknown").is_unknown
    oh = o.OpeningHours.from_value({"sat": "10:00-12:00,13:00-17:00", "sun": ["10:00-16:00"], "mon": "closed"})
    assert wins(oh, SAT) == [("10:00", "12:00"), ("13:00", "17:00")]
    assert wins(oh, MON) == []
    assert o.OpeningHours.from_value("kaputt").is_unknown  # nicht strikt


def test_json_roundtrip():
    oh = h("Mo-Fr 09:00-12:00,14:00-17:00; Sa 10:00-24:00")
    raw = oh.to_json()
    assert raw["mon"] == ["09:00-12:00", "14:00-17:00"] and raw["sat"] == ["10:00-24:00"]
    assert o.OpeningHours.from_value(raw, strict=True) == oh
    assert o.ALWAYS.to_json() is None and o.UNKNOWN.to_json() == "unknown"


def test_format_helpers():
    assert o.fmt_hours(2.5) == "2,5 Stunden"
    assert o.fmt_hours(3) == "3 Stunden"
    assert o.fmt_hours(1) == "1 Stunde"
    assert o.fmt_hours(0.75) == "45 Minuten"
    assert o.fmt_time(1440) == "24:00" and o.fmt_time(605) == "10:05"


# --- Prüfung --------------------------------------------------------------


def test_check_open_fits_text():
    oh = h("Mo-Su 10:00-17:00")
    c = o.check_opening(oh, SAT, mins("14:00"), 2.5)
    assert c.ok and c.status == "open" and c.closes == "17:00"
    assert c.text == "Geöffnet 10:00–17:00 – passt zu deinen 2,5 Stunden: 14:00 bis 16:30"


def test_check_exactly_until_closing_is_ok():
    assert o.check_opening(h("Mo-Su 10:00-17:00"), SAT, mins("14:30"), 2.5).ok


def test_check_start_plus_duration_after_close_is_near_miss():
    c = o.check_opening(h("Mo-Su 10:00-17:00"), SAT, mins("15:00"), 3)
    assert not c.ok and c.status == "closed" and c.near_miss
    assert c.text.startswith("Schließt um 17:00")


def test_check_closed_at_start_before_opening():
    c = o.check_opening(h("Mo-Su 12:00-17:00"), SAT, mins("10:00"), 1.5)
    assert not c.ok and c.near_miss is False
    assert "Öffnet erst um 12:00" in c.text


def test_check_opens_later_overlapping_is_near_miss():
    c = o.check_opening(h("Mo-Su 11:00-17:00"), SAT, mins("10:00"), 2)
    assert not c.ok and c.near_miss and "Öffnet erst um 11:00" in c.text


def test_check_after_closing_not_near_miss():
    c = o.check_opening(h("Mo-Su 09:00-12:00"), SAT, mins("14:00"), 2)
    assert not c.ok and not c.near_miss and "Schon geschlossen" in c.text


def test_check_closed_day():
    c = o.check_opening(h("Tu-Su 10:00-17:00"), MON, mins("10:00"), 2)
    assert not c.ok and c.text == "Geschlossen am Montag" and not c.near_miss


def test_check_multiple_windows_picks_fitting_one():
    oh = h("Mo-Su 09:00-12:00,14:00-18:00")
    assert o.check_opening(oh, SAT, mins("14:30"), 3).ok
    # Start im Vormittagsfenster, Dauer reicht in die Mittagspause: nicht ok, knapp verpasst
    c = o.check_opening(oh, SAT, mins("10:30"), 2.5)
    assert not c.ok and c.near_miss
    # Fenster 14:00-18:00 passt nicht für 11:00 + 4h, aber Vormittag auch nicht
    assert not o.check_opening(oh, SAT, mins("11:00"), 4).ok


def test_check_always_unknown():
    a = o.check_opening(o.ALWAYS, SAT, mins("10:00"), 2)
    assert a.ok and a.status == "always" and a.text == "Immer zugänglich"
    u = o.check_opening(o.UNKNOWN, SAT, mins("10:00"), 2)
    assert u.ok and u.status == "unknown" and u.text == "Öffnungszeiten unbekannt"
    assert u.fits_text == "10:00 bis 12:00 (2 Stunden)"
