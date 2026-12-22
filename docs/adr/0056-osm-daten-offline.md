# ADR 0056 – Ortsschilder und Wegweiser offline: OSM-Daten für Deutschland und Frankreich im MSI

Status: angenommen am 22. Dezember 2026 (#225; Nutzerentscheidungen vom selben Tag: „Deutschland und Frankreich reichen aus“, Umsetzung wie vorgeschlagen). Ergänzt [ADR 0049](0049-ortsschilder.md), [ADR 0050](0050-ortsdaten-ueber-backend.md), [ADR 0053](0053-ortsschilder-im-protokoll.md) und [ADR 0055](0055-wegweiser.md).

## Kontext

Ortsschilder und Wegweiser kamen bisher ausschließlich von öffentlichen Overpass-Servern. In den Protokollen vom 22. Dezember 2026 scheiterten beide Server beim Start (HTTP 502 bzw. leere Antwort). Die Ortsschilder kamen erst nach manuellem „Erneut laden“, die Wegweiser während der ganzen Fahrt nicht. Der Nutzer fährt Strecken in Deutschland und Frankreich.

## Entscheidung

1. **Daten beim Bauen filtern.** `scripts/osm/build_offline_osm.py` filtert mit `osmium` aus den Geofabrik-Auszügen `germany-latest.osm.pbf` und `france-latest.osm.pbf` nur benannte Orte (`place=city/town/village/hamlet`, Knoten und geschlossene Wege) und Straßen mit Zielangaben (`destination`, `destination:forward`, `destination:backward`, mit `highway`). Von den Tags bleiben nur die, die Ortsschilder und Wegweiser lesen; Koordinaten mit 5 Nachkommastellen (etwa 1 m).
2. **Format.** Eine SQLite-Datei `routeride-osm.sqlite3` (Formatversion 1): je Art (`places`, `signposts`) und 0,1°-Zelle eine zlib-komprimierte JSON-Liste von Elementen in der Form einer Overpass-Antwort; ein Weg über mehrere Zellen steht in jeder. Dazu `coverage` (Zellen mit Orten je Land; Zellen ohne eigenen Ort, die von mindestens 6 der 8 Nachbarzellen umgeben sind, zählen mit) und `meta` (Datenstand, Länder, Lizenz). Ein Block je Zelle komprimiert deutlich besser als je Element.
3. **Bauen in der CI.** Der wiederverwendbare Workflow `osm-data.yml` baut die Datei auf Ubuntu (osmium-tool, MD5-Prüfung der Auszüge), höchstens einmal im Monat (Cache je Monat und Skriptstand), und gibt sie als Artefakt weiter. `windows-msi.yml` und `release.yml` holen sie und übergeben sie an `build.ps1 -OsmData`. Das MSI legt sie unter `osm\` ab, mit `OpenStreetMap-Lizenz.txt`. `build.ps1` öffnet sie mit dem eingebetteten Python zur Kontrolle.
4. **Lesen im Backend.** `start.py` übergibt die installierte Datei mit `--osm-data`. `OfflineOsm` (`application/offline_osm.py`) beantwortet eine Abfrage, wenn alle Zellen der Strecke abgedeckt sind, aus der Datei: dieselbe Antwortform wie Overpass, das Land aus der Abdeckung der Startzelle, dazu `routeride_source` mit Datenstand und Lizenz. Es geht keine Anfrage ins Internet. Strecken, die eine nicht abgedeckte Zelle berühren, fragen wie bisher die Server; ein Lesefehler wird protokolliert (`offline_failed`) und führt ebenfalls zum Online-Abruf. Das Protokoll nennt `place_lookup` mit `outcome: "offline"` und beim Start `offline_osm` mit Datenstand oder Grund, keine Koordinaten.
5. **Automatische Wiederholung.** Scheitert ein Online-Abruf, lädt die Oberfläche selbst erneut: nach 30 s, 1 min, 2 min, danach alle 5 min, solange die Fahrtansicht offen ist. Der Hinweis nennt die Wartezeit; „Erneut laden“ bleibt.
6. **Kennzeichnung und Lizenz.** Bei Offline-Daten lautet der Hinweis unter dem Höhenprofil: „Daten von OpenStreetMap (© OpenStreetMap-Mitwirkende, ODbL), mit RouteRide installiert, Datenstand …“. Der abgeleitete Datenbestand wird unter der ODbL 1.0 weitergegeben; das erzeugende Skript liegt im Quellcode.

## Alternativen

- **Ganze Länderauszüge mitliefern (etwa 9 GB):** viel zu groß.
- **Offline-Kartenkacheln:** eigenes, späteres Thema (eigene Vektorkarte, 2–3 GB für Deutschland, neuer Kartendarsteller). Die Karte bleibt vorerst online.
- **Ein Element je Zeile, einzeln komprimiert:** im Test etwa doppelt so groß.

## Folgen

- Das MSI wird größer, nach Schätzung mit synthetischen Daten um etwa 40–80 MB; der tatsächliche Wert steht im Protokoll des Workflows „OSM-Daten“.
- Die Daten sind so alt wie das MSI; jedes neue MSI aus einem neuen Monat bringt sie auf den aktuellen Stand.
- Strecken in Deutschland und Frankreich senden keine Kartenbereiche mehr an Overpass. Die Kartenkacheln kommen weiter von OpenStreetMap.
- Ohne Datei (Entwicklung, Tests) verhält sich RouteRide wie bisher.
- Kein Eingriff in Training, Last, Physik oder Recorder; kein Schemawechsel der Nutzerdaten.

## Nachtrag 22. Dezember 2026 – Zwischenspeicher auf main (#234)

GitHub Actions teilt einen Cache nur innerhalb desselben Branches oder Tags und vom Standardbranch aus. Bisher lief „OSM-Daten“ nur in PRs und Releases, sodass jeder neue PR-Branch die Geofabrik-Auszüge erneut lud; bei einem Geofabrik-Ausfall gab es kein Test-MSI. Der Workflow läuft deshalb zusätzlich auf `main`: bei Pushes, die Build-Skript, Datenformat oder Workflow ändern, und am 1. jedes Monats um 02:17 UTC. Der Cache-Schlüssel (Formatversion, Monat, Hash von Skript und Format) bleibt unverändert.
