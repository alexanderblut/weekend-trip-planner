# Weekend Trip Planner – Schnittstelle (Version 0.5.0)

Diese Datei beschreibt alles, was eine Oberfläche (z. B. ein Seitenleisten-Panel) braucht: Entitäten, Attribute, Dienste, Zustände. Alle Texte sind Deutsch mit normaler Groß-/Kleinschreibung und können direkt angezeigt werden (`reasons`, `reason`, `opening_text`, `fits_text`, `weather.summary`, `description`). Schlüsselwörter (`category`, `environment`, `cost_level`, `status`, `opening_status`, `match`, `source`, Wetter-`condition`) sind feste englische bzw. kurze Codes und werden von der Oberfläche übersetzt.

## Entitäten

| Entity-ID | Art | Zustand | Bedienung |
|---|---|---|---|
| `sensor.weekend_trip_suggestion` | Sensor | Zielname oder `Kein passendes Ziel` | nur lesen, Details in Attributen |
| `sensor.weekend_trip_favorites` | Sensor | Anzahl der Favoriten (Zahl) | nur lesen, Liste im Attribut `places` |
| `date.weekend_trip_day` | Datum | `YYYY-MM-DD` | `date.set_value` mit `date`; erlaubt: heute bis heute + 6 Tage, sonst Fehler `ServiceValidationError` (Text ist deutsch). Standard (nichts gewählt oder gewähltes Datum vergangen): nächster Samstag (ist heute Samstag, dann heute) |
| `time.weekend_trip_time` | Uhrzeit | `HH:MM:SS` | `time.set_value` mit `time`. Standard 10:00:00 |
| `select.weekend_trip_mood` | Auswahl | Option-Code | `select.select_option`; Optionen: `auto`, `active_outdoor`, `relaxed_indoor`, `quick_nearby` (deutsch: Automatisch, Aktiv draußen, Entspannt drinnen, Kurz und in der Nähe) |
| `button.weekend_trip_reroll` | Button | – | `button.press`: neues Ziel, das aktuelle wird nicht mehr gezeigt (zählt als „übersprungen“) |
| `button.weekend_trip_mark_done` | Button | – | `button.press`: aktuelles Ziel als besucht merken (Fehler, wenn es keinen Vorschlag gibt) |

Neuberechnung (sofort, innerhalb der Dienstaufrufe): Änderung von Tag, Uhrzeit, Stimmung, Reroll, `refresh`, Orte ändern, Favorit/Ausblenden. Zusätzlich alle 3 Stunden (Wetter). Die Online-Suche läuft im Hintergrund und nur, wenn der Zwischenspeicher (7 Tage) fehlt oder `refresh` mit `search_again` aufgerufen wird; solange sie läuft, ist `status` = `searching`.

Beim Wechsel von Tag oder Uhrzeit wird die Auswahl verworfen und neu gezogen. Bei den 3-Stunden-Updates bleibt das gewählte Ziel stehen, solange es noch passt.

## Hauptsensor `sensor.weekend_trip_suggestion`

### Attribute

| Attribut | Typ | Bedeutung |
|---|---|---|
| `status` | Text | `ok` · `searching` · `nothing_open` · `offline` · `no_data` (siehe Tabelle unten) |
| `target_date` | Text | gewählter Tag `YYYY-MM-DD` |
| `target_time` | Text | gewählte Startzeit `HH:MM` |
| `place` | Objekt oder `null` | Hauptvorschlag (Felder unten); `null`, wenn es keinen gibt |
| `alternatives` | Liste | bis zu 2 weitere Vorschläge im selben Format wie `place` |
| `near_miss` | Liste | „knapp verpasst“ (höchstens 2): Orte, die sonst gepasst hätten, aber zurzeit nicht offen sind (Felder unten) |
| `weather` | Objekt | Wetter am Zieltag, Temperatur zur Zielzeit (Felder unten) |
| `forecast_days` | Liste | 7 Einträge: heute bis heute + 6 Tage, für die Tag-Auswahl |
| `mood` | Text | aktuelle Stimmung (Code) |
| `offline` | Wahrheitswert | letzte Online-Suche fehlgeschlagen (und Online-Suche an) |
| `online_search` | Wahrheitswert | Online-Suche eingeschaltet |
| `location` | Objekt | Standort für Suche und Fahrzeit: `mode` (`home` oder `custom`), `name` (Text, z. B. „Home-Assistant-Standort“ oder der gewählte Ort), `rounded_lat`, `rounded_lon` (auf 2 Nachkommastellen gerundet, nie die genauen Werte) |
| `places_count` | Zahl | Anzahl bekannter Orte (Zwischenspeicher, Favoriten, eigene) |
| `last_search` | Text oder `null` | Zeitpunkt der letzten erfolgreichen Online-Suche (ISO) |
| `place_errors` | Liste von Text | Fehler beim Lesen der Orte-Datei (normalerweise leer) |

### `status`

| Wert | Bedeutung | Anzeige-Vorschlag |
|---|---|---|
| `ok` | Vorschlag vorhanden | normal anzeigen |
| `searching` | Online-Suche läuft; `place` kann schon aus Favoriten/eigenen Orten/Zwischenspeicher gefüllt sein oder `null` | „Suche läuft …“ (Hinweis, kein Fehler) |
| `nothing_open` | Es gibt keinen Vorschlag, weil zu dieser Zeit nichts offen ist; `near_miss` kann gefüllt sein | „Nichts offen“ mit `near_miss`-Liste und Tipp, Tag oder Uhrzeit zu ändern |
| `offline` | Online-Suche nicht möglich; es zählen nur Favoriten, eigene Orte und der Zwischenspeicher (`place` kann trotzdem gefüllt sein) | Hinweis „Ohne Verbindung – nur gespeicherte Orte“; bei `place == null` leerer Zustand |
| `no_data` | Keine Orte gefunden/vorhanden (Online-Suche aus und keine eigenen Orte, oder nichts im Umkreis) | „Noch keine Orte“ mit Hinweis auf Einstellungen/Ort hinzufügen |

Vorrang: `searching` vor `nothing_open` vor `offline` vor `ok`/`no_data`.

### Vorschlag (`place` und Einträge in `alternatives`)

| Feld | Typ | Bedeutung |
|---|---|---|
| `place_id` | Text | eindeutige ID, für alle Dienste |
| `name` | Text | Name |
| `description` | Text | z. B. „Burg · ca. 25 min · draußen“ oder eigener Text |
| `category` | Text | `nature` Natur · `culture` Kultur · `wellness` Wellness · `city` Stadt · `food` Essen · `water` Wasser · `adventure` Abenteuer |
| `environment` | Text | `outdoor` draußen · `indoor` drinnen · `mixed` gemischt |
| `drive_time_min` | Zahl | Fahrzeit in Minuten |
| `drive_estimated` | Wahrheitswert | `true` = Schätzung aus Luftlinie × 1,35 bei 55 km/h (Anzeige z. B. „ca.“) |
| `duration_hours` | Zahl | geschätzte Dauer in Stunden (z. B. 2.5) |
| `cost_level` | Text | `free` kostenlos · `low` günstig · `medium` mittel · `high` teuer |
| `cost_estimated` | Wahrheitswert | `true` = Kosten nur geschätzt (Anzeige z. B. „ca.“/„?“) |
| `tags` | Liste von Text | Schlagwörter |
| `maps_url` | Text | Karten-Link (eigene URL, sonst aus Koordinaten oder Name) |
| `source` | Text | `osm` aus der Online-Suche · `eigen` eigener Ort · `favorit` Favorit (hat Vorrang, wenn `is_favorite`) |
| `opening_status` | Text | `open` zur gewählten Zeit offen · `always` immer zugänglich · `unknown` Öffnungszeiten unbekannt · `closed` nur bei per `suggest_favorite` erzwungenem Ziel, das zurzeit geschlossen ist |
| `opening_text` | Text | z. B. „Geöffnet 10:00–17:00 – passt zu deinen 2,5 Stunden: 14:00 bis 16:30“, „Immer zugänglich“, „Öffnungszeiten unbekannt“, „Schließt um 15:00 – deine Zeit wäre 14:00 bis 16:30“ |
| `fits_text` | Text | z. B. „14:00 bis 16:30 (2,5 Stunden)“ |
| `match` | Text | `sehr gut` · `gut` · `geht so` (keine Zahl) |
| `reasons` | Liste von Text | kurze Chips (höchstens 5), z. B. „Wetter passt“, „Offen bis 17:00“, „Zu deiner Stimmung“, „Noch nie dort“, „Dein Favorit“, „Nur 20 Min. Fahrt“, „Öffnungszeiten unbekannt“, „Immer zugänglich“ |
| `reason` | Text | ein erklärender Satz |
| `is_favorite` | Wahrheitswert | ist Favorit |
| `visited` | Wahrheitswert | nur in `place`: wurde mit `mark_done` als besucht markiert |

### `near_miss` (Einträge)

`place_id`, `name`, `category`, `drive_time_min`, `text` (z. B. „Schließt um 16:00 – deine Zeit wäre 14:00 bis 16:30“ oder „Öffnet erst um 11:00 – deine Zeit wäre 10:00 bis 12:00“), `maps_url`.

### `weather`

`condition` (`sunny` · `partly_cloudy` · `cloudy` · `rainy` · oder `null` ohne Daten), `condition_ha` (rohe Wetterlage der Wetter-Entität, z. B. `partlycloudy`, `pouring`, oder `null`), `summary` (z. B. „14 °C, leicht bewölkt, 10 % Regen“ oder „Keine Wetterdaten“), `temp` (ganze Zahl, Temperatur zur Zielzeit wenn Stundenvorhersage vorhanden, sonst Tageswert, oder `null`), `precip_probability` (Prozent oder `null`).

### `forecast_days` (Einträge)

`date`, `weekday` (Montag … Sonntag), `weekday_short` (Mo, Di, Mi, Do, Fr, Sa, So), `condition` (wie oben), `summary`, `temp`, `precip_probability`.

### Beispiel

```json
{
  "status": "ok",
  "target_date": "2026-12-12",
  "target_time": "14:00",
  "place": {
    "place_id": "osm_w1001",
    "name": "Burg Teststein",
    "description": "Burg · ca. 25 min · drinnen und draußen",
    "category": "culture",
    "environment": "mixed",
    "drive_time_min": 25,
    "drive_estimated": true,
    "duration_hours": 2.5,
    "cost_level": "low",
    "cost_estimated": false,
    "tags": ["burg"],
    "maps_url": "https://www.openstreetmap.org/?mlat=52.67&mlon=13.45#map=16/52.67/13.45",
    "source": "osm",
    "opening_status": "open",
    "opening_text": "Geöffnet 10:00–17:00 – passt zu deinen 2,5 Stunden: 14:00 bis 16:30",
    "fits_text": "14:00 bis 16:30 (2,5 Stunden)",
    "match": "gut",
    "reasons": ["Wetter passt", "Offen bis 17:00", "Noch nie dort"],
    "reason": "Trocken und mild (9 °C) am Samstag – passt flexibel zum Wetter; aus dem Bereich Kultur gab es bisher noch nichts.",
    "is_favorite": false,
    "visited": false
  },
  "alternatives": [ { "place_id": "osm_n1013", "name": "Biergarten Linde", "...": "gleiches Format wie place" } ],
  "near_miss": [
    {
      "place_id": "osm_n1010",
      "name": "Therme Testbad",
      "category": "wellness",
      "drive_time_min": 38,
      "text": "Schließt um 16:00 – deine Zeit wäre 14:00 bis 17:30",
      "maps_url": "https://www.openstreetmap.org/?mlat=52.7&mlon=13.6#map=16/52.7/13.6"
    }
  ],
  "weather": {
    "condition": "partly_cloudy",
    "condition_ha": "partlycloudy",
    "summary": "9 °C, leicht bewölkt, 10 % Regen",
    "temp": 9,
    "precip_probability": 10
  },
  "forecast_days": [
    {
      "date": "2026-12-09",
      "weekday": "Mittwoch",
      "weekday_short": "Mi",
      "condition": "sunny",
      "summary": "10 °C, sonnig, 0 % Regen",
      "temp": 10,
      "precip_probability": 0
    }
  ],
  "mood": "auto",
  "offline": false,
  "online_search": true,
  "places_count": 42,
  "last_search": "2026-12-09T11:02:41+00:00",
  "place_errors": []
}
```

## Favoriten `sensor.weekend_trip_favorites`

Zustand: Anzahl. Attribute:

| Attribut | Bedeutung |
|---|---|
| `places` | Liste aller Favoriten (siehe unten) |
| `hidden` | Liste ausgeblendeter Orte: `[{"place_id": "...", "name": "..."}]` (für „wieder einblenden“) |
| `target_date`, `target_time` | gewählter Tag und Uhrzeit (wie beim Hauptsensor) |

Eintrag in `places` (alle Ortsfelder plus aktueller Öffnungsstatus):

```json
{
  "id": "osm_n1002",
  "name": "Heimatmuseum Test",
  "description": "Museum · ca. 3 min · drinnen",
  "category": "culture",
  "environment": "indoor",
  "weather_suitability": ["rainy", "cloudy", "cold", "hot"],
  "drive_time_min": 3,
  "duration_hours": 2.0,
  "cost_level": "free",
  "tags": ["museum"],
  "maps_url": "https://www.openstreetmap.org/?mlat=52.53&mlon=13.41#map=16/52.53/13.41",
  "source": "osm",
  "opening_hours": {"mon": [], "tue": ["09:00-12:00", "14:00-17:00"], "wed": ["09:00-12:00", "14:00-17:00"], "thu": ["09:00-12:00", "14:00-17:00"], "fri": ["09:00-12:00", "14:00-17:00"], "sat": ["10:00-18:00"], "sun": ["10:00-18:00"]},
  "lat": 52.53,
  "lon": 13.41,
  "drive_estimated": true,
  "is_favorite": true,
  "opening_status": "open",
  "opening_text": "Geöffnet 10:00–18:00 – passt zu deinen 2 Stunden: 14:00 bis 16:00",
  "open_at_target": true
}
```

Hinweise: Hier heißt die Kennung `id` (nicht `place_id`) – für Dienste diese `id` als `place_id` verwenden. `source` ist hier die ursprüngliche Herkunft (`osm` oder `eigen`). `opening_hours` ist `null` (immer zugänglich), `"unknown"` oder ein Wochenplan mit Schlüsseln `mon` … `sun`, jeweils Liste von `"HH:MM-HH:MM"`. `open_at_target`: `true` offen bzw. immer zugänglich zur gewählten Zeit, `false` geschlossen, `null` unbekannt. Optional vorhanden: `cost_estimated`. `maps_url` ist immer ein fertiger Link.

## Dienste (Domain `weekend_trip_planner`)

Alle Dienste außer `search_location` liefern keine Antwort; Fehler als `HomeAssistantError` bzw. `ServiceValidationError` mit deutschem Text.

| Dienst | Felder | Wirkung |
|---|---|---|
| `refresh` | `search_again` (Wahrheitswert, optional, Standard `false`) | Neu berechnen mit frischer Vorhersage, Reroll-Ausschlüsse werden geleert. Mit `search_again: true` startet zusätzlich die Online-Suche neu (höchstens alle 5 Minuten, sonst ignoriert) |
| `toggle_favorite` | `place_id` (Pflicht) | Favorit setzen oder entfernen. Der volle Ortsdatensatz wird gespeichert. Fehler, wenn die ID unbekannt ist und kein Favorit |
| `suggest_favorite` | `place_id` (Pflicht) | Dieses Ziel als Hauptvorschlag für Tag und Uhrzeit zeigen (auch wenn geschlossen: dann `opening_status: "closed"`). Gilt bis Tag/Uhrzeit/Stimmung geändert, Reroll oder `refresh`. Blendet das Ziel wieder ein, falls ausgeblendet |
| `hide_place` | `place_id` (Pflicht) | Ziel nicht mehr vorschlagen (bleibt in der Liste `hidden`) |
| `unhide_place` | `place_id` (Pflicht) | Ausblenden rückgängig machen (Fehler, wenn es nicht ausgeblendet war) |
| `add_place` | `name` (Pflicht), `category` (Pflicht), `id`, `description`, `environment` (Standard `mixed`), `weather_suitability` (Liste, leer = Vorgabe), `drive_time_min` (Standard 30), `duration_hours` (Standard 3), `cost_level` (Standard `low`), `tags` (Liste), `maps_url`, `opening_hours`, `lat`, `lon` | Eigenen Ort in die Orte-Datei schreiben (Quelle `eigen`) und neu berechnen. `opening_hours`: weglassen oder leer = immer zugänglich; Text in OSM-Schreibweise, z. B. `"Mo-Fr 09:00-17:00; Sa,Su 10:00-18:00"` oder `"24/7"`; `"unbekannt"`; oder Objekt `{"mon": "09:00-12:00,13:00-17:00", "sat": ["10:00-16:00"], "sun": "closed"}` (Schlüssel `mon` … `sun`, Wert Text oder Liste, `closed` oder leer = geschlossen). Nicht lesbare Angaben werden mit Fehler abgelehnt |
| `search_location` | `query` (Pflicht) | Antwort (`SupportsResponse.ONLY`): `{"results": [{"name": "…", "latitude": 52.52, "longitude": 13.4}, …]}`, höchstens 5 Treffer, Koordinaten auf 2 Nachkommastellen gerundet. Nutzt Nominatim (OpenStreetMap), höchstens 1 Anfrage pro Sekunde, nichts im Log. Fehler, wenn nichts gefunden wird oder der Dienst nicht erreichbar ist. Aufruf aus dem Frontend: `callWS({type: "call_service", domain: "weekend_trip_planner", service: "search_location", service_data: {query}, return_response: true})` |
| `set_design` | `midnight` (Wahrheitswert, Pflicht) | Schaltet die Seite zwischen Mitternacht-Stil (`true`) und normalem Home-Assistant-Design (`false`) um. Speichert `design_midnight` in den Optionen (Standard `true`); die Integration lädt danach neu. Gilt für alle Nutzer. Der Sensor `weekend_trip_suggestion` hat dafür das Attribut `design_midnight` |
| `set_location` | `latitude`, `longitude` (beide zusammen), `name` (optional), `use_home` (Wahrheitswert, Standard `false`) | Setzt einen eigenen Standort (gerundet gespeichert) oder wechselt mit `use_home: true` zurück zum HA-Standort. Speichert in den Optionen des Eintrags; die Integration lädt danach neu und sucht für den neuen gerundeten Standort (Zwischenspeicher je Standort). Fehler bei ungültigen Koordinaten |
| `reload_places` | – | Orte-Datei neu einlesen |
| `reset_history` | – | Verlauf (besucht, übersprungen, vorgeschlagen) und aktuelle Auswahl löschen. Favoriten, Ausgeblendete und Zwischenspeicher bleiben |

Aufruf-Beispiele (Frontend/WebSocket): `callService("weekend_trip_planner", "toggle_favorite", {place_id: "osm_w1001"})`, `callService("date", "set_value", {date: "2026-12-13"}, {entity_id: "date.weekend_trip_day"})`, `callService("time", "set_value", {time: "14:30:00"}, {entity_id: "time.weekend_trip_time"})`.

## Verhalten, auf das sich die Oberfläche verlassen kann

- Es gibt immer genau einen Hauptvorschlag (`place`) oder `null`; nie Zahlenwerte als Passung.
- Geschlossene Ziele werden nie vorgeschlagen (Ausnahme `suggest_favorite`). Ziele mit unbekannten Öffnungszeiten (`opening_status: "unknown"`) sind erlaubt und leicht schlechter bewertet; dafür bitte den Hinweis `opening_text` zeigen.
- `alternatives` enthält höchstens 2 Einträge und nie den Hauptvorschlag.
- Wetterdaten reichen etwa 7 Tage; `forecast_days` hat immer 7 Einträge (einzelne Tage können `condition: null` haben).
- Orte aus der Online-Suche haben IDs wie `osm_w123456`; eigene Orte haben die ID aus der Orte-Datei.
- Orte-Datei und Favoriten werden nie mit Vorgaben befüllt; ohne eigene Orte, Favoriten und Online-Suche gilt `status: "no_data"`.

Migration (0.3.1): Beim Laden entfernt die Integration einmalig unveränderte Beispielorte aus Version 0.1.0 aus `weekend_trip_planner_places.json` und legt vorher `weekend_trip_planner_places.json.bak-0.1.0` an; eigene und angepasste Orte bleiben.

## Ergänzung 0.3.4: Suche stoppt bei drei Vorschlägen
- Die Online-Suche fragt die Kategorien nacheinander ab und hört auf, sobald für die gewählte Auswahl (Tag, Uhrzeit, Stimmung) ein Hauptvorschlag + 2 Alternativen da sind. Übersprungene Kategorien stehen im Zwischenspeicher unter `missing`.
- Neu suchen nur auf Wunsch: Dienst `refresh` mit `search_again: true` lädt die fehlenden Kategorien nach (Knopf „Mehr Vorschläge suchen“ in der Seite, erscheint bei Attribut `more_available`). Ändert sich die Auswahl und es gibt weniger als 3 passende Orte, lädt die Suche automatisch nach, wieder nur bis 3 da sind. Kein Neusuchen durch Zeitablauf; ein Zwischenspeicher gilt 7 Tage.

## Ergänzung 0.4.0: eigener Standort
- Attribut `location` am Hauptsensor (Felder siehe Attribut-Tabelle). Die Seite zeigt daraus den aktuellen Standort in den Einstellungen.
- Dienste `search_location` (mit Antwort) und `set_location`; Optionen und Seite nutzen dieselbe Ortssuche (OpenStreetMap Nominatim, nur auf ausdrückliche Aktion).
- Entfernungsangaben und Fahrzeit-Schätzungen (`drive_time_min`, `description`) beziehen sich auf den gewählten Standort. Einheiten in Texten: `min`, `km`, `°C`.

## Ergänzung 0.4.1: Fehlerkorrekturen und Hinweise
- Neue Attribute am Hauptsensor: `target_past` (true, wenn der gewählte Tag heute ist und die Uhrzeit schon vorbei ist; die Seite zeigt dann einen Hinweis) und `max_drive_time_min` (maximale Fahrzeit aus den Einstellungen; die Seite warnt, wenn ein neuer eigener Ort darüber liegt).
- Das Seitenleisten-Panel bleibt beim Neuladen des Eintrags (z. B. nach Standortwechsel) bestehen und wird erst beim Löschen der Integration entfernt.
- Ändert man die Stimmung in den Einstellungen der Integration, gilt sie wieder (vorher blieb eine früher in der Seite gewählte Stimmung bestehen).
- Meldung beim doppelten Ort verständlicher; Seite: Zeit-Plus springt nach 23:30 nicht mehr zurück, Breiten-/Längengrad nur noch zusammen.

## Ergänzung 0.5.0: Design-Schalter

- Option `design_midnight` (Standard an) in den Integrations-Optionen und Dienst `set_design`; Schalter auch im Zahnrad der Seite. Aus = die Seite nutzt die Farben des aktuellen Home-Assistant-Themes (Hintergrund, Karten, Text, Akzent, Hell/Dunkel) ohne Sterne, Verlauf und Glas-Effekt.
