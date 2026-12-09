# Weekend Trip Planner

Autor: Alexander Blut · Repository: <https://github.com/alexanderblut/weekend-trip-planner> · Fehler und Wünsche bitte als Issue dort melden.

Home-Assistant-Integration, die dir **einen** Ausflugsvorschlag für einen frei gewählten Tag und eine Uhrzeit macht (plus zwei Alternativen). Sie kombiniert

- eine vorhandene `weather.*`-Entität (Vorhersage, etwa 7 Tage),
- **Öffnungszeiten**: Ziele, die zur Startzeit geschlossen sind oder vor Ende des Aufenthalts schließen, werden nicht vorgeschlagen,
- eine **kostenlose Online-Suche über OpenStreetMap** rund um deinen HA-Standort (kein Schlüssel, kein Konto),
- eigene Orte und Favoriten,
- deine Vorlieben, Fahrzeit-Grenze, Stimmung und eine Historie (keine Wiederholungen, besucht/übersprungen fließen ein).

Es gibt keine vorgefertigte Ortsliste: Vorschläge kommen aus der Online-Suche, deinen Favoriten und deinen eigenen Orten. Alles ohne kostenpflichtige Dienste.

Die genaue Schnittstelle (Entitäten, Attribute, Dienste) steht in [API.md](API.md).

## Installation

**Manuell:** Ordner `custom_components/weekend_trip_planner` nach `<config>/custom_components/` kopieren, Home Assistant neu starten.

**HACS:** Dieses Repository als benutzerdefiniertes Repository (Kategorie „Integration“) hinzufügen, installieren, neu starten.

Danach: Einstellungen, Geräte und Dienste, Integration hinzufügen, „Weekend Trip Planner“.

Beim ersten Start wird eine **leere** Datei `<config>/weekend_trip_planner_places.json` (`[]`) angelegt. Sie enthält nur deine eigenen Orte. Die Datei `data/default_places.json` im Ordner der Integration ist nur ein Beispiel für das Format und wird nicht geladen. Beim Laden werden unveränderte Beispielorte aus Version 0.1.0 einmalig entfernt (Sicherung: `weekend_trip_planner_places.json.bak-0.1.0`), angepasste und eigene Orte bleiben.

Update von Version 0.1.x: Die alten Entitäten für Samstag und Sonntag (Sensoren und Buttons) werden beim Start entfernt, die neuen heißen anders (siehe unten). Die automatische Aktualisierung am Donnerstag gibt es nicht mehr.

## Bedienung

1. **Tag wählen:** `date.weekend_trip_day` (Standard: nächster Samstag; erlaubt sind heute bis heute + 6 Tage, weil die Vorhersage so weit reicht).
2. **Uhrzeit wählen:** `time.weekend_trip_time` (Standard 10:00).
3. Stimmung wählen (`select.weekend_trip_mood`), bei Bedarf **neu würfeln** (`button.weekend_trip_reroll`) oder **als besucht markieren** (`button.weekend_trip_mark_done`).

Jede Änderung rechnet sofort neu. Das Ergebnis steht im Sensor `sensor.weekend_trip_suggestion` (Hauptvorschlag, zwei Alternativen, „knapp verpasst“, Wetter, Kurzvorhersage der nächsten 7 Tage).

**Favoriten:** per Dienst `weekend_trip_planner.toggle_favorite` (`place_id`) merken. Der volle Datensatz wird gespeichert, ein Favorit ist also auch ohne neue Suche und offline abrufbar. `sensor.weekend_trip_favorites` zeigt Anzahl und Liste inklusive „zur gewählten Zeit offen“. Mit `suggest_favorite` zeigst du genau dieses Ziel als Hauptvorschlag. Mit `hide_place` wird ein Ziel nie mehr vorgeschlagen (`unhide_place` macht es rückgängig).

## Einstellungen

Beim Einrichten: Wetter-Entität, maximale Fahrzeit (Standard 60 min), bevorzugte Kategorien, Standard-Stimmung, Online-Suche an/aus (Standard an).
In den Optionen zusätzlich: Pause gegen Wiederholungen (Wochen), Karten-Dienst für Links (OpenStreetMap oder Google Maps), ob nach „erledigt“ gleich ein neuer Vorschlag gezogen wird.

Kategorien: `nature`, `culture`, `wellness`, `city`, `food`, `water`, `adventure`.
Stimmungen: `auto`, `active_outdoor`, `relaxed_indoor`, `quick_nearby`.

## Online-Suche (OpenStreetMap) und Datenschutz

Die Integration fragt die öffentliche **Overpass-API** von OpenStreetMap ab (zuerst `overpass.kumi.systems`, dann `overpass.private.coffee`, zuletzt `overpass-api.de`; in mehreren kleinen Teilabfragen nach Kategorie, ein Teilausfall führt nicht zu „Keine Verbindung“). Kein Schlüssel, kein Konto, keine Kosten.

- Gesucht wird im Umkreis deines Standorts (standardmäßig der HA-Standort, siehe „Eigener Standort“); der Radius ergibt sich aus der maximalen Fahrzeit (Fahrzeit × 55 km/h ÷ 1,35, höchstens 60 km).
- Gefunden werden Sehenswürdigkeiten, Museen, Burgen und Ruinen, Zoos, Freizeitparks, Aussichtspunkte, Parks, Naturschutzgebiete, Bäder, Saunen und Thermen, Minigolf, Gipfel, Wasserfälle, Höhlen sowie (sparsam) Biergärten. Die Typen werden auf unsere Kategorien und auf drinnen/draußen/gemischt abgebildet.
- **Datenschutz:** Dein Standort wird für die Anfrage auf 2 Nachkommastellen (etwa 1 km) gerundet. Im User-Agent steht nur der generische Name `HA-WeekendTripPlanner`. Der Standort wird nicht protokolliert; im Zwischenspeicher steht nur der gerundete Standort.
- **Sparsam:** höchstens eine Suche gleichzeitig, nur wenn der Zwischenspeicher fehlt oder älter als 7 Tage ist (pro gerundetem Standort und Radius). Nach einem Fehlschlag wird frühestens nach 30 Minuten automatisch erneut gesucht. `refresh` mit `search_again: true` erzwingt eine neue Suche (höchstens alle 5 Minuten). Es gibt keine Dauerabfragen; Zeitüberschreitung je Teilabfrage 25 Sekunden (beim langsamen letzten Server 80 Sekunden).
- **Fahrzeit und Kosten sind Schätzungen:** Fahrzeit = Luftlinie × 1,35 bei 55 km/h (Landstraße), im Sensor mit `drive_estimated: true` markiert. Kosten kommen aus dem OSM-Tag `fee` oder werden nach Typ geschätzt (`cost_estimated: true`). Die Dauer wird nach Typ geschätzt.
- **Öffnungszeiten** kommen aus dem OSM-Tag `opening_hours`. Ein eigener Parser versteht gängige Muster (`Mo-Fr 09:00-17:00; Sa,Su 10:00-18:00; PH off`, mehrere Zeitfenster pro Tag, `24/7`, über Mitternacht). Alles Unlesbare (Jahreszeiten, Sonnenstand, Sonderregeln) wird zu „unbekannt“. Feiertage (`PH`) werden nicht ausgewertet. Viele Orte haben in OSM keine Öffnungszeiten: Orte unter freiem Himmel (Aussichtspunkt, Park, Ruine …) gelten dann als „immer zugänglich“, Museen, Bäder usw. als „unbekannt“ (werden mit Hinweis und leichtem Punktabzug trotzdem vorgeschlagen).
- **Keine Verbindung** (Status `offline`): es werden nur Favoriten, eigene Orte und der Zwischenspeicher verwendet (auch ein abgelaufener).
- Ausschalten: in den Optionen „Online-Suche“ abwählen, dann zählen nur Favoriten und eigene Orte.

Die Daten stammen von OpenStreetMap-Mitwirkenden (ODbL, © OpenStreetMap contributors).

## Design: Mitternacht oder Home-Assistant-Standard

Die Seite „Ausflüge“ hat den dunklen Mitternacht-Stil (Standard). Wer lieber das normale Home-Assistant-Design möchte, schaltet ihn aus: **Seite, Zahnrad, Abschnitt „Design“** oder **Optionen der Integration, „Mitternacht-Design“** oder Dienst `weekend_trip_planner.set_design` (`midnight: false`). Dann nutzt die Seite die Farben deines Home-Assistant-Themes (hell oder dunkel). Die Einstellung gilt für alle Nutzer und Geräte.

## Eigener Standort (auch mit OpenStreetMap-Ortssuche)

Standardmäßig gilt der Standort von Home Assistant. Du kannst stattdessen einen **eigenen Standort** festlegen, zum Beispiel für ein Wochenende woanders:

- **Optionen der Integration:** Standort „Eigener Standort“ wählen, Breiten- und Längengrad eintragen **oder** einen Ort bzw. eine Adresse ins Suchfeld schreiben. Dann erscheinen bis zu 5 Treffer zur Auswahl.
- **Seite „Ausflüge“, Einstellungen, Abschnitt „Standort“:** Umschalter „Home-Assistant-Standort“ / „Eigener Standort“, Suchfeld „Ort oder Adresse“ mit Knopf „Suchen“, Treffer antippen übernimmt ihn.
- **Dienste:** `weekend_trip_planner.search_location` (Antwort mit bis zu 5 Treffern) und `weekend_trip_planner.set_location` (`latitude`, `longitude`, optional `name`; oder `use_home: true` für den HA-Standort).

Datenschutz und Regeln: Die Ortssuche nutzt den kostenlosen Dienst Nominatim von OpenStreetMap, **nur auf ausdrückliche Aktion** (keine Autovervollständigung), höchstens eine Anfrage pro Sekunde, mit dem generischen User-Agent `HA-WeekendTripPlanner`. Der eingegebene Ort wird dafür an OpenStreetMap gesendet; Suchtext und Treffer werden nicht protokolliert. Gespeichert wird nur ein auf 2 Nachkommastellen (etwa 1 km) gerundeter Standort. Der Zwischenspeicher gilt je gerundetem Standort; beim Wechsel wird für den neuen Standort neu gesucht (bis 3 Vorschläge da sind), beim Zurückwechseln wird der alte Zwischenspeicher wieder genutzt. Der eigene Standort gilt für die Online-Suche und die Fahrzeit-Schätzung; das Wetter kommt weiter aus der gewählten Wetter-Entität.

## Entitäten

| Entität | Beschreibung |
|---|---|
| `sensor.weekend_trip_suggestion` | Zustand: Zielname oder „Kein passendes Ziel“; Attribute `status`, `target_date`, `target_time`, `place`, `alternatives`, `near_miss`, `weather`, `forecast_days` |
| `sensor.weekend_trip_favorites` | Zustand: Anzahl; Attribute `places`, `hidden` |
| `date.weekend_trip_day` | Tag des Ausflugs |
| `time.weekend_trip_time` | Startzeit |
| `select.weekend_trip_mood` | Stimmung, Änderung rechnet sofort neu |
| `button.weekend_trip_reroll` | Neu würfeln, das aktuelle Ziel wird ausgeschlossen (zählt als „übersprungen“) |
| `button.weekend_trip_mark_done` | Als besucht speichern |

`status`: `ok`, `searching` (Online-Suche läuft), `nothing_open` (nichts offen, mit Liste „knapp verpasst“), `offline`, `no_data`. Statt einer Punktzahl zeigt der Vorschlag `match`: „sehr gut“, „gut“ oder „geht so“.

## Dienste

| Dienst | Wirkung |
|---|---|
| `weekend_trip_planner.refresh` | Neu berechnen mit frischer Vorhersage (`search_again: true` startet auch die Online-Suche neu) |
| `weekend_trip_planner.toggle_favorite` | Favorit setzen/entfernen (`place_id`) |
| `weekend_trip_planner.suggest_favorite` | Dieses Ziel als Hauptvorschlag zeigen (`place_id`) |
| `weekend_trip_planner.hide_place` / `unhide_place` | Ziel nicht mehr vorschlagen / wieder einblenden (`place_id`) |
| `weekend_trip_planner.add_place` | Eigenen Ort in die Orte-Datei schreiben (inklusive `opening_hours`, `lat`, `lon`) |
| `weekend_trip_planner.search_location` | Ort oder Adresse suchen (`query`), Antwort mit bis zu 5 Treffern (`results`: `name`, `latitude`, `longitude`, gerundet) |
| `weekend_trip_planner.set_design` | Design umschalten: `midnight: true` (Mitternacht-Stil) oder `false` (normales Home-Assistant-Design) |
| `weekend_trip_planner.set_location` | Eigenen Standort setzen (`latitude`, `longitude`, optional `name`) oder mit `use_home: true` zurück zum HA-Standort |
| `weekend_trip_planner.reload_places` | Orte-Datei neu einlesen |
| `weekend_trip_planner.reset_history` | Verlauf und aktuelle Auswahl löschen (Favoriten, Ausgeblendete, Zwischenspeicher bleiben) |

## Format der Orte-Datei

`weekend_trip_planner_places.json` startet leer (`[]`) und enthält nur eigene Orte. Sie ist eine Liste von Objekten (Beispiele auch in `data/default_places.json`, wird nicht geladen):

```json
[
  {
    "id": "brandenburger_tor",
    "name": "Brandenburger Tor und Unter den Linden",
    "description": "Berühmtes Wahrzeichen mit Spaziergang über die Prachtstraße.",
    "category": "culture",
    "environment": "mixed",
    "weather_suitability": ["sunny", "partly_cloudy", "cloudy", "cold"],
    "drive_time_min": 25,
    "duration_hours": 3.5,
    "cost_level": "medium",
    "tags": ["wahrzeichen", "stadtbummel"],
    "maps_url": "",
    "opening_hours": "Tu-Su 10:00-17:00; Mo off",
    "lat": 52.52,
    "lon": 13.38
  }
]
```

| Feld | Werte |
|---|---|
| `id` | eindeutig; fehlt sie, wird sie aus dem Namen erzeugt |
| `name` | Pflicht |
| `category` | `nature` `culture` `wellness` `city` `food` `water` `adventure` |
| `environment` | `outdoor` `indoor` `mixed` |
| `weather_suitability` | Liste aus `sunny` `partly_cloudy` `cloudy` `rainy` `cold` `hot` `windy`; leer = Vorgabe nach Umgebung |
| `drive_time_min` | Minuten von zu Hause |
| `duration_hours` | Dauer des Ausflugs |
| `cost_level` | `free` `low` `medium` `high` |
| `tags` | beliebige Schlagwörter |
| `maps_url` | optional; leer = Link aus Koordinaten (falls `lat`/`lon` da), sonst Suchlink aus dem Namen |
| `opening_hours` | optional; fehlt oder leer = immer zugänglich. Text in OSM-Schreibweise (`"Mo-Fr 09:00-17:00; Sa,Su 10:00-18:00"`, `"Mo-Su 09:00-12:00,14:00-18:00"`, `"24/7"`), `"unbekannt"`, oder Objekt je Wochentag (siehe unten) |
| `lat`, `lon` | optional, nur für den Kartenlink |
| `source` | wird von der Integration gesetzt (`eigen`), kann fehlen |

Öffnungszeiten als Objekt (Schlüssel `mon` bis `sun`, Wert Text oder Liste; `closed` oder leer = geschlossen; nicht genannte Tage = geschlossen):

```json
"opening_hours": {"mon": "closed", "tue": "09:00-12:00,14:00-17:00", "sat": ["10:00-16:00"], "sun": "10:00-16:00"}
```

Fehlerhafte Einträge (auch nicht lesbare Öffnungszeiten) werden übersprungen und im Log gemeldet; über den Dienst `add_place` werden sie mit einer Fehlermeldung abgelehnt.

## So wird bewertet

Für den gewählten Tag und die Uhrzeit, intern 0 bis 100 Punkte, angezeigt wird nur „sehr gut / gut / geht so“: Wetter-Passung (hohes Gewicht, Regen wertet reine Outdoor-Ziele stark ab), Stimmung, Kategorie-Vorlieben, Abzug für kürzlich vorgeschlagene, übersprungene oder besuchte Ziele (nimmt über die Pause-Wochen ab), leichter Bonus für Kategorien, die du oft besuchst, kleiner Bonus für Favoriten, leichter Abzug bei unbekannten Öffnungszeiten. Ziele, die zur Startzeit geschlossen sind oder vor Start + Dauer schließen, scheiden vorher aus. Ziele unter 25 Punkten werden nicht vorgeschlagen.

Das gewählte Ziel bleibt stabil; Vorhersage wird alle 3 Stunden aufgefrischt. Neu gezogen wird bei Wechsel von Tag, Uhrzeit oder Stimmung, per Dienst `refresh` oder per Reroll-Button.

## Lovelace-Karte (Markdown, einfach)

```yaml
type: vertical-stack
cards:
  - type: markdown
    title: Ausflug
    content: >
      {% set s = 'sensor.weekend_trip_suggestion' %}
      {% set pl = state_attr(s, 'place') %}
      **{{ states(s) }}**{% if pl %} ({{ pl.match }}){% endif %}

      {{ state_attr(s, 'target_date') }} um {{ state_attr(s, 'target_time') }}

      {% if pl %}
      {{ pl.description }}

      {{ pl.opening_text }}

      _{{ pl.reason }}_

      [Auf der Karte]({{ pl.maps_url }})
      {% for alt in state_attr(s, 'alternatives') or [] %}
      - Alternative: {{ alt.name }} ({{ alt.drive_time_min }} min)
      {%- endfor %}
      {% else %}
      Status: {{ state_attr(s, 'status') }}
      {% endif %}
  - type: entities
    entities:
      - date.weekend_trip_day
      - time.weekend_trip_time
      - select.weekend_trip_mood
      - button.weekend_trip_reroll
      - button.weekend_trip_mark_done
```

## Entwicklung und Tests

```bash
python3 -m venv .venv && .venv/bin/pip install pytest homeassistant
.venv/bin/pytest -q
```

`planner.py`, `opening.py` und `osm.py` (Parser, ohne Netz getestet) importieren nichts aus Home Assistant, diese Tests laufen deshalb auch ohne HA. Die Tests für Store und Coordinator brauchen ein installiertes `homeassistant` und werden sonst übersprungen. Die Netzwerk-Tests nutzen eine eingefrorene Beispielantwort (`tests/data/overpass_sample.json`) und eine gefälschte Sitzung, es gibt keinen Zugriff auf das echte Netz.

## Seitenleiste „Ausflüge“

Ab Version 0.3.0 meldet die Integration selbst ein Panel an (Seitenleiste „Ausflüge“, Adresse `/ausfluege`, für alle Benutzer sichtbar). Es ist nichts in `configuration.yaml` nötig. Die Datei liegt unter `frontend/weekend-trip-planner-panel.js` und wird von der Integration ausgeliefert; beim Entladen verschwindet das Panel wieder.

- Am Mac (ab etwa 900 px Breite): links Tag, Uhrzeit und Stimmung, rechts Hauptvorschlag und zwei Alternativen. Am iPhone: Stimmungs-Chips, Karten untereinander, Reiter „Vorschläge | Favoriten“.
- Funktionen: Tag (7 Tage mit Wetter, freie Datumswahl im erlaubten Bereich), Uhrzeit, Stimmung, Favorit, „Nicht mehr vorschlagen“ (mit Rückgängig), Neu würfeln, Erledigt, Karte öffnen, Favoritenliste, Einstellungen (ausgeblendete Orte wieder einblenden), „Ort hinzufügen“, „Verlauf zurücksetzen“.
- Die Oberfläche nutzt nur Entitäten und Dienste aus [API.md](API.md), lädt nichts von außen und sendet nichts an Dritte.
- Testseite ohne Home Assistant: `dev/index.html` (gefälschtes `hass`, Szenen per `#ok`, `#favs`, `#nichts`, `#offline`, `#suche`, `#keine`, `#add`, `#einst`; `&narrow=1` für das Handy-Layout). Screenshots: `dev/shots.py`.
