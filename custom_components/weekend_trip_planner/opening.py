"""Öffnungszeiten: Datenmodell, robuster Parser für OSM-opening_hours und Prüfung.

Reine Logik, kein Home-Assistant-Import. Die Parser werfen bei OSM-Daten nie
eine Exception: Nicht Verständliches ergibt „unbekannt“.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

WEEKDAY_DE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
DAY_KEYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

_OSM_DAYS = {"mo": 0, "tu": 1, "we": 2, "th": 3, "fr": 4, "sa": 5, "su": 6}
_DAY_ALIASES: dict[str, int] = {}
for _i, _names in enumerate(
    (
        ("mon", "mo", "montag", "monday"),
        ("tue", "tu", "di", "dienstag", "tuesday"),
        ("wed", "we", "mi", "mittwoch", "wednesday"),
        ("thu", "th", "do", "donnerstag", "thursday"),
        ("fri", "fr", "freitag", "friday"),
        ("sat", "sa", "samstag", "saturday"),
        ("sun", "su", "so", "sonntag", "sunday"),
    )
):
    for _n in _names:
        _DAY_ALIASES[_n] = _i

Window = tuple[int, int]  # Minuten ab 00:00, Ende bis 1440


class OpeningHoursError(ValueError):
    """Öffnungszeiten nicht verständlich (nur für strenge Eingaben)."""


def fmt_time(minutes: int) -> str:
    if minutes == 1440:
        return "24:00"
    minutes %= 1440
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def fmt_hours(hours: float) -> str:
    """Dauer deutsch: 2,5 Stunden / 1 Stunde / 45 Minuten."""
    if hours < 1:
        return f"{round(hours * 60)} Minuten"
    if abs(hours - 1) < 1e-9:
        return "1 Stunde"
    text = f"{hours:.2f}".rstrip("0").rstrip(".").replace(".", ",")
    return f"{text} Stunden"


def _merge(windows: list[Window]) -> tuple[Window, ...]:
    out: list[list[int]] = []
    for s, e in sorted(w for w in windows if w[1] > w[0]):
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return tuple((s, e) for s, e in out)


_TIME_RE = re.compile(r"^(\d{1,2})(?:[:.](\d{2}))?$")


def parse_time(text: str) -> int:
    """'9', '9:30', '09:30', '24:00' -> Minuten."""
    m = _TIME_RE.match(text.strip())
    if not m:
        raise OpeningHoursError(f"Uhrzeit nicht lesbar: {text!r}")
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if mi > 59 or h > 24 or (h == 24 and mi != 0):
        raise OpeningHoursError(f"Uhrzeit außerhalb des Bereichs: {text!r}")
    return h * 60 + mi


def _parse_range(text: str) -> Window:
    parts = re.split(r"\s*[-–]\s*", text.strip())
    if len(parts) != 2:
        raise OpeningHoursError(f"Zeitfenster nicht lesbar: {text!r}")
    return parse_time(parts[0]), parse_time(parts[1])


@dataclass(frozen=True)
class OpeningHours:
    """Wochenplan. kind: always (immer zugänglich) | unknown | schedule."""

    kind: str = "always"
    days: tuple[tuple[Window, ...], ...] = ((),) * 7  # Montag..Sonntag

    @property
    def is_always(self) -> bool:
        return self.kind == "always"

    @property
    def is_unknown(self) -> bool:
        return self.kind == "unknown"

    def windows(self, d: date) -> tuple[Window, ...]:
        """Zeitfenster eines Datums, über Mitternacht verbundene Fenster eingeschlossen."""
        if self.kind != "schedule":
            return ()
        wd = d.weekday()
        wins = list(self.days[wd])
        nxt = self.days[(wd + 1) % 7]
        if wins and wins[-1][1] == 1440 and nxt and nxt[0][0] == 0:
            wins[-1] = (wins[-1][0], 1440 + nxt[0][1])
        return tuple(wins)

    def to_json(self) -> None | str | dict[str, list[str]]:
        """Speicherformat: None = immer, "unknown", oder {"mon": ["09:00-17:00"], ...}."""
        if self.kind == "always":
            return None
        if self.kind == "unknown":
            return "unknown"
        return {
            key: [f"{fmt_time(s)}-{fmt_time(e)}" for s, e in self.days[i]]
            for i, key in enumerate(DAY_KEYS)
        }

    @classmethod
    def from_value(cls, value: Any, strict: bool = False) -> OpeningHours:
        """Aus None / Text (OSM-Syntax, 'unknown') / Dict bauen.

        strict=True wirft OpeningHoursError bei Unverständlichem (eigene Eingaben),
        sonst wird daraus „unbekannt“.
        """
        try:
            return _from_value(value)
        except Exception as err:  # noqa: BLE001 - Parser darf nie abstürzen
            if strict:
                if isinstance(err, OpeningHoursError):
                    raise
                raise OpeningHoursError(f"Öffnungszeiten nicht lesbar: {err}") from err
            return UNKNOWN


ALWAYS = OpeningHours("always")
UNKNOWN = OpeningHours("unknown")


def _from_value(value: Any) -> OpeningHours:
    if value is None:
        return ALWAYS
    if isinstance(value, OpeningHours):
        return value
    if isinstance(value, str):
        text = value.strip()
        low = text.lower()
        if low in ("", "24/7", "always", "immer", "immer zugänglich"):
            return ALWAYS
        if low in ("unknown", "unbekannt"):
            return UNKNOWN
        return parse_osm_hours_strict(text)
    if isinstance(value, Mapping):
        return _from_dict(value)
    raise OpeningHoursError(f"Öffnungszeiten: Typ {type(value).__name__} nicht unterstützt")


def _from_dict(raw: Mapping[str, Any]) -> OpeningHours:
    days: list[list[Window]] = [[] for _ in range(7)]
    seen = False
    for key, val in raw.items():
        idx = _DAY_ALIASES.get(str(key).strip().lower())
        if idx is None:
            raise OpeningHoursError(f"Unbekannter Wochentag: {key!r}")
        seen = True
        if val is None or val is False:
            continue
        if isinstance(val, str):
            low = val.strip().lower()
            if low in ("", "closed", "geschlossen", "off", "zu"):
                continue
            items = [x for x in val.split(",") if x.strip()]
        elif isinstance(val, (list, tuple)):
            items = list(val)
        else:
            raise OpeningHoursError(f"Zeiten für {key}: Text oder Liste erwartet")
        for item in items:
            s, e = _parse_range(str(item))
            if e == s:
                raise OpeningHoursError(f"Leeres Zeitfenster {item!r}")
            if e < s:  # über Mitternacht
                days[idx].append((s, 1440))
                days[(idx + 1) % 7].append((0, e))
            else:
                days[idx].append((s, e))
    if not seen:
        raise OpeningHoursError("Keine Wochentage angegeben")
    return OpeningHours("schedule", tuple(_merge(d) for d in days))


# --- OSM-Syntax --------------------------------------------------------------

_RULE_RE = re.compile(r"^\s*(?P<days>[a-z][a-z,\- ]*?)?\s*(?P<rest>(?:\d.*|off|closed)?)\s*$")


def _day_set(spec: str) -> set[int] | None:
    """Wochentage aus 'mo-fr,sa'. PH/SH werden ignoriert. None = nur Feiertage."""
    result: set[int] = set()
    only_holidays = True
    for token in (t.strip() for t in spec.split(",")):
        if not token:
            continue
        if token in ("ph", "sh"):
            continue
        only_holidays = False
        if "-" in token:
            a, _, b = token.partition("-")
            a, b = a.strip(), b.strip()
            if a not in _OSM_DAYS or b not in _OSM_DAYS:
                raise OpeningHoursError(f"Tagesbereich nicht unterstützt: {token!r}")
            i, j = _OSM_DAYS[a], _OSM_DAYS[b]
            while True:
                result.add(i)
                if i == j:
                    break
                i = (i + 1) % 7
        elif token in _OSM_DAYS:
            result.add(_OSM_DAYS[token])
        else:
            raise OpeningHoursError(f"Wochentag nicht unterstützt: {token!r}")
    return None if only_holidays and spec.strip() else result


def parse_osm_hours_strict(text: str) -> OpeningHours:
    """OSM opening_hours (gängige Muster). Wirft OpeningHoursError bei allem anderen."""
    s = re.sub(r'"[^"]*"', " ", text).strip().lower()
    if not s:
        raise OpeningHoursError("leer")
    if s == "24/7":
        return ALWAYS
    days: list[list[Window]] = [[] for _ in range(7)]
    carry: list[list[Window]] = [[] for _ in range(7)]
    for rule in re.split(r";|\n", s):
        rule = rule.strip()
        if not rule:
            continue
        if rule == "24/7":
            for i in range(7):
                days[i], carry[i] = [(0, 1440)], []
            continue
        m = _RULE_RE.match(rule)
        if not m:
            raise OpeningHoursError(f"Regel nicht lesbar: {rule!r}")
        day_spec = (m.group("days") or "").strip()
        rest = (m.group("rest") or "").strip()
        selected = set(range(7)) if not day_spec else _day_set(day_spec)
        if selected is None:  # reine Feiertagsregel, ignorieren
            continue
        if not rest:
            raise OpeningHoursError(f"Regel ohne Uhrzeit: {rule!r}")
        new: list[Window] = []
        overnight: list[Window] = []
        if rest not in ("off", "closed"):
            for item in rest.split(","):
                st, en = _parse_range(item)
                if st == en:
                    raise OpeningHoursError(f"Leeres Zeitfenster {item!r}")
                if en < st:
                    new.append((st, 1440))
                    overnight.append((0, en))
                else:
                    new.append((st, en))
        for d in selected:
            days[d] = list(new)
            carry[(d + 1) % 7] = list(overnight)
    merged = tuple(_merge(days[i] + carry[i]) for i in range(7))
    if not any(merged):
        raise OpeningHoursError("Keine Öffnungszeiten erkannt")
    return OpeningHours("schedule", merged)


def parse_osm_hours(text: Any) -> OpeningHours:
    """Wie parse_osm_hours_strict, aber nie eine Exception (sonst „unbekannt“)."""
    try:
        if not isinstance(text, str):
            return UNKNOWN
        return parse_osm_hours_strict(text)
    except Exception:  # noqa: BLE001
        return UNKNOWN


# --- Prüfung -----------------------------------------------------------------


@dataclass(frozen=True)
class OpenCheck:
    """Ergebnis der Prüfung gegen Tag, Startzeit und Dauer."""

    status: str  # open | always | unknown | closed
    ok: bool
    text: str
    fits_text: str
    near_miss: bool = False
    closes: str | None = None  # "17:00" (nur bei open)


def check_opening(oh: OpeningHours, day: date, start_min: int, duration_hours: float) -> OpenCheck:
    """Passt Start + Dauer in ein Öffnungsfenster?"""
    dur_min = max(1, round(duration_hours * 60))
    end_min = start_min + dur_min
    span = f"{fmt_time(start_min)} bis {fmt_time(end_min)}"
    fits = f"{span} ({fmt_hours(duration_hours)})"
    if oh.is_always:
        return OpenCheck("always", True, "Immer zugänglich", fits)
    if oh.is_unknown:
        return OpenCheck("unknown", True, "Öffnungszeiten unbekannt", fits)
    wins = oh.windows(day)
    for o, c in wins:
        if o <= start_min and end_min <= c:
            text = (
                f"Geöffnet {fmt_time(o)}–{fmt_time(c)} – passt zu deinen "
                f"{fmt_hours(duration_hours)}: {span}"
            )
            return OpenCheck("open", True, text, fits, closes=fmt_time(c))
    name = WEEKDAY_DE[day.weekday()]
    if not wins:
        return OpenCheck("closed", False, f"Geschlossen am {name}", fits)
    # knapp verpasst: ein Fenster überschneidet sich mit der geplanten Zeit
    for o, c in wins:
        if o < end_min and c > start_min:
            if o > start_min:
                text = f"Öffnet erst um {fmt_time(o)} – deine Zeit wäre {span}"
            else:
                text = f"Schließt um {fmt_time(c)} – deine Zeit wäre {span}"
            return OpenCheck("closed", False, text, fits, near_miss=True)
    if all(c <= start_min for _, c in wins):
        text = f"Schon geschlossen (zuletzt bis {fmt_time(wins[-1][1])})"
    else:
        text = f"Öffnet erst um {fmt_time(next(o for o, _ in wins if o >= end_min))}"
    return OpenCheck("closed", False, text, fits)
