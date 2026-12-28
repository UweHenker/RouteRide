# RouteRide – Architektur
Version 0.2 | Architekturentwurf

## 1. Systemkontext
Windows-PC hostet FastAPI, SQLite und BLE-Kommunikation. React/TypeScript läuft im Browser (PC oder Tablet). Kein Bluetooth-Zugriff im Browser erforderlich. REST für Kommandos, WebSocket für Live-Zustand. Im Produktivbetrieb Frontend und API unter derselben Origin.

## 2. Repository
```text
RouteRide/
  README.md
  AGENTS.md
  docs/{LASTENHEFT,ARCHITECTURE,BACKLOG}.md
  docs/adr/
  backend/
    pyproject.toml
    routeride/{api,domain,application,adapters,persistence}/
    tests/
  frontend/
    src/{components,features,api}/
    tests/
  fixtures/
```

## 3. Komponenten
- Route Engine: GPX parsen (sicherer XML-Parser), Tracksegmente erhalten, geodätische Distanz berechnen, Höhenprofil glätten (initial 50 m Fenster), Streckenposition interpolieren. Keine künstliche Verbindung getrennter Segmente ohne Zustimmung.
- Physics Engine: deterministische, isolierte Berechnung; Gesamtmasse, Steigung, Luftdichte, CdA, Crr, Wind und Wirkungsgrad als Parameter.
- Training Engine: alleiniger Besitzer des Trainingszustands und der Trainerkommandos; monotone Uhr, kontrollierter Takt (initial 1 Hz), Ereignisprotokoll.
- Trainer Adapter: asynchrone Abstraktion mit discover, connect, capabilities, telemetry stream, set_simulation, stop, disconnect. MockTrainer deterministisch, FTMSTrainer über Bleak, später FE-C.
- Persistence: SQLite mit Migrationen, Transaktionen und Repository-Interfaces; keine BLE-Aufrufe in DB-Transaktionen.
- Frontend: Karte (Leaflet), Höhenprofil, Live-Daten, Trainerkonfiguration, Sessionsteuerung. Keine eigenständige Fahrphysik im UI.

## 4. FTMS-Vertrag
Service 0x1826; Feature 0x2ACC; Indoor Bike Data 0x2AD2; Control Point 0x2AD9; Status 0x2ADA. Vor Steuerung Service und Feature-Bits prüfen, Indications abonnieren und Request Control (0x00) bestätigen lassen. Start (0x07), sofern unterstützt/erforderlich. Simulation (0x11): little-endian Wind int16 (0.001 m/s), Grade int16 (0.01 %), Crr uint8 (0.0001), Windwiderstandskoeffizient uint8 (0.01 kg/m). Beispiel 5 %, Wind 0, Crr .004, Windkoeffizient .30: `11 00 00 F4 01 28 1E`. Nur einen ausstehenden Control-Point-Befehl zulassen; Antwort 0x80 mit Originalopcode und Resultcode prüfen. Timeout oder Ablehnung führt in sicheren Zustand. Telemetrie anhand Flags dekodieren; optionale Felder nullable. Keine Herstellererweiterung voraussetzen. FTMS enthält keinen standardisierten virtuellen Gangbefehl. Die Strategie für Cog-Betrieb wird getrennt validiert. Protokoll und konkrete Gerätefähigkeiten vor Hardwarefreigabe anhand Spezifikation prüfen.

## 5. Zustandsmaschine und Sicherheit
DISCONNECTED → CONNECTING → READY → RUNNING ↔ PAUSED → FINISHED. Fehler aus jedem aktiven Zustand → FAULT. Nur explizite Nutzeraktion erlaubt Neustart. Bei Pause/Fehler keine weiteren Steigungskommandos, nach Möglichkeit bestätigten Stop/Pause senden und Steuerung freigeben. Bei verlorenem Funklink ist ein Stop nicht garantiert: Warnung zum Anhalten anzeigen; tatsächliches Trainerverhalten separat testen. Initial Telemetrie-Timeout 5 s, Befehls-Timeout 3 s, Steigung begrenzen auf konfigurierbare Geräte-/Nutzergrenzen; initial ±10 % und Änderung max. 2 Prozentpunkte/s (zu validieren). Keine abrupten Lastwechsel. Ein Controller-Lock verhindert konkurrierende Steuerbefehle.

## 6. Fahrphysik
Mit v in m/s, Steigungswinkel theta = atan(grade/100):

`F = m*g*sin(theta) + Crr*m*g*cos(theta) + 0.5*rho*CdA*(v+w)*abs(v+w)`

`m_eff * dv/dt = F_drive - F`, bei Fahrt `F_drive = eta*P/v`. Für v nahe 0 regularisieren und Antriebskraft begrenzen. Numerisch in kleinen Subschritten integrieren, Geschwindigkeit nicht negativ werden lassen, Distanz aus v integrieren. Bergab kann die virtuelle Geschwindigkeit ohne Pedalieren steigen. Keine reale Schwungradgeschwindigkeit als Streckenfortschritt verwenden. Bei fehlenden Leistungswerten nicht weiter integrieren. Modellannahmen dokumentieren; Trainer-interne Simulation kann abweichen. Steigungsfaktor verändert zunächst nur physische Trainerlast, nicht die virtuelle Topografie.

## 7. API-Entwurf
| Methode | Pfad | Zweck |
|---|---|---|
| GET | /api/v1/health | Status |
| POST | /api/v1/routes | GPX importieren |
| GET | /api/v1/routes | Bibliothek |
| GET | /api/v1/routes/{id} | Profil und Geometrie |
| DELETE | /api/v1/routes/{id} | Route löschen |
| GET | /api/v1/trainers | Discovery/Adapterliste |
| POST | /api/v1/trainer/connect | Trainer verbinden |
| POST | /api/v1/trainer/disconnect | Trennen |
| POST | /api/v1/sessions | Session anlegen |
| POST | /api/v1/sessions/{id}/actions | Start/Pause/Resume/Stop |
| POST | /api/v1/sessions/{id}/gear | Gang +/- oder absolut setzen (Controller-Lock) |
| GET | /api/v1/sessions/{id} | Zustand |
| WS | /api/v1/live | Versionierte Telemetrie und Zustandsereignisse |

Fehler mit stabilem Fehlercode und Beschreibung; ungültige Zustandsübergänge HTTP 409. SI-Einheiten intern, UTC-Zeitstempel plus monotone Zeit für Integration. Pydantic-Schemas als Vertrag, TypeScript-Typen daraus ableiten.

## 8. Datenmodell
Route(id, name, source_hash, distance_m, ascent_m, created_at); RoutePoint(route_id, segment, seq, lat, lon, elevation_m, distance_m, original_time); Session(id, route_id, trainer_type, settings_snapshot, state, started_at, ended_at); Sample(session_id, elapsed_ms, distance_m, power_w, cadence_rpm, virtual_speed_mps, grade_pct, virtual_gear, target_load). Messwerte nullable. Löschregeln explizit; Trainingshistorie nicht unbeabsichtigt löschen.

## 9. Betrieb und Tests
Standardmäßig localhost; Tablet-Modus explizit mit Authentisierung, restriktiver Firewall, Origin-Prüfung und abgesicherter LAN-Verbindung. Keine öffentliche Portweiterleitung. Keine Geheimnisse in Git. pytest für Domäne/Adapter, Vitest für UI, Playwright für E2E mit MockTrainer. Fake-BLE-Transport für Binärtelegramme, Timeouts, fehlerhafte Antworten. Windows-Hardwaretest mit konkretem Trainer und Firmware separat protokollieren. Karten-Caching nur im Rahmen der Anbieterbedingungen.

## 10. Technische Referenzen
- https://www.bluetooth.com/specifications/specs/fitness-machine-service-1-0-1/
- https://bleak.readthedocs.io/
- https://fastapi.tiangolo.com/
- https://leafletjs.com/
- https://developer.garmin.com/fit/overview/
- https://opencode.ai/docs/

## 11. Virtuelle Gangschaltung (Cog/Click)

> Der Zwift Click ist mit [ADR 0057](adr/0057-zwift-click-entfernt.md) entfernt; alle Angaben zum Click hier und in den Abschnitten 41 bis 62 sind historisch.
- `Gearbox`: reine Domänenkomponente; 24 initiale, konfigurierbare monotone Übersetzungsstufen, begrenzter Gangindex, definierter Startgang; keine BLE-Abhängigkeit. Übersetzung als Kurbel-zu-virtuellem-Rad-Verhältnis; mechanische Übersetzung separat erfassen.
- `ShiftInput`: UI und optional `ClickAdapter` liefern normalisierte Shift-Events. BLE-Discovery, Generation, Firmware, Dienste und Ereignisformat zunächst untersuchen. Entprellung, Duplikate, Long-Press und Disconnect testen; unbekannte Geräte nicht als kompatibel melden.
- `LoadStrategy`: mechanische Kassette verwendet FTMS-Simulation; Cog benötigt gangabhängige Lastabbildung. Zunächst experimentell prüfen, ob eine standardisierte Widerstands- oder Leistungsregelung hinreichend stabil und realistisch ist. Proprietäre Erweiterungen nur nach dokumentierter Prüfung und ADR; keine angenommene Unterstützung.
- Zielmodell: virtuelle Radgeschwindigkeit aus Fahrphysik; Soll-Kurbelmoment aus virtueller Fahrwiderstandskraft, virtuellem Radhalbmesser und Übersetzung, unter Berücksichtigung der mechanischen Übersetzung, Wirkungsgrad und Trägheit. Negative Sollmomente nicht als aktive Motorleistung anfordern. Bei geringer Kadenz Leistungsregelung nicht unbeschränkt hochfahren; Anfahr- und Ausrollverhalten gesondert validieren. Keine Gleichsetzung von virtuellem Gang und tatsächlicher Steigung. Nur eine Laststrategie gleichzeitig; keine konkurrierenden ERG/SIM-Kommandos.
- `TrainingEngine` bleibt alleiniger Schreiber. Begrenzung von Leistung, Moment (soweit mess-/steuerbar), Änderungsrate und Steigung; unbekannte Grenzwerte blockieren reale Cog-Steuerung. Bei Pause/Fault keine Shift-bedingten Lastbefehle, bei Reconnect explizite Freigabe. Click-Ausfall separat vom Trainer-Ausfall behandeln.
- Live-Ereignisse enthalten Gang, Eingabequelle, Click-Status, Laststrategie und Datenalter. Session speichert Gangkonfiguration und Strategie im Settings-Snapshot. UI zeigt +/- und Gangnummer auch ohne Click.
- Tests: Ganggrenzen, Duplikate, fehlende Kadenz, Lastsprung, Click-Ausfall, Trainer-Ausfall, gleichzeitige Eingaben, unverändertes Streckenprofil, Fake-BLE und reale Hardware getrennt. Hardwareversuch stufenweise mit niedriger Last und jederzeit möglichem Anhalten; tatsächliches Stop-Verhalten dokumentieren.
- Referenzen zur weiteren Prüfung (keine bestätigte Kompatibilität): https://support.wahoofitness.com/ ; https://github.com/cagnulein/qdomyos-zwift ; https://github.com/maxdd/swiftcontrol . Lizenz und konkrete Click-Version prüfen, bevor fremder Code übernommen wird.

## 12. Vorgezogene Mock-Demo (#27)
Für die ausdrücklich freigegebene frühe Browserdemo: separater pro-App DemoSession-Manager mit Lifespan-Cleanup und einem Echtzeit-Messwertleser. Keine reale Adapterauswahl; GET liest nur Zustand. `/api/v1/demo` und `/api/v1/demo/actions` dienen ausschließlich der Demo; REST-Polling ist kein Ersatz für die geplante Trainings-/WebSocket-API. Details: [ADR 0001](adr/0001-local-mock-demo.md), Bedienung (entfernt, ADR 0024). RR-06, RR-09 und RR-12 bleiben offen.

## 13. FTMS-Spike RR-07
FTMSTrainer implementiert den Trainer-Port über injizierten GattTransport; enthalten ist ausschließlich FakeGattTransport. Keine Verdrahtung in API/Browserdemo, kein Bleak/OS-Zugriff. Codec, Discovery-/Capability-Gates und bestätigte Control-Point-Prozeduren werden isoliert getestet; Details und ausdrücklich begrenzter Parserumfang in [FTMS_SPIKE.md](FTMS_SPIKE.md). Konkrete Geräte-/Statusformatvalidierung und reale Stop-Wirkung bleiben RR-08. Die Softwaregrenzen ±10 % sind keine behaupteten Gerätegrenzen.

## 14. GPX-Import RR-03
Reiner, begrenzter defusedxml-Parser liefert unveränderliche Tracks/Segmente/Punkte; Segmentgrenzen bleiben erhalten. POST /api/v1/routes nimmt eine begrenzte Rohdatei entgegen und gibt eine Importzusammenfassung mit stored=false zurück. Dateiverarbeitung läuft im Threadpool. Die Browser-Dateiauswahl ergänzt den sichtbaren Prototyp; Persistenz/Bibliothek bleibt RR-10. RR-04 ergänzt das berechnete Profil. Grenzen und Bedienung: [GPX_IMPORT.md](GPX_IMPORT.md).


## 15. Streckenprofil RR-04
Reine Route Engine berechnet segmentinterne horizontale Großkreisdistanzen, Originalhöhen-Anstieg, distanzgewichtetes 50-m-Höhenmittel und geglättete Steigungen. Explizit segmentweise lineare Interpolation; keine Extrapolation, keine Ergänzung unbekannter Höhen oder Segmentverbindungen. POST /api/v1/routes liefert Kennzahlen über alle Punkte sowie eine begrenzte SVG-Vorschau für den Browser. Kein persistenter Zustand oder Trainerkommando. Rechenmodell, Randverhalten, Einheiten und Vorschaugrenzen: [ROUTE_PROFILE.md](ROUTE_PROFILE.md).


## 16. Fahrphysik RR-05
Reine, deterministische Physics Engine gemäß §6: Kraftmodell mit Gesamt-/äquivalenter Rotationsmasse, Luftdichte, CdA, Crr, signiertem Wind und Wirkungsgrad. Regularisierter/kraftbegrenzter Antrieb; Integration in maximal 20-ms-Subschritten mit expliziter Stoppdistanz und ohne Rückwärtsfahrt. Fehlende Leistung oder Steigung blockiert Fortschritt. Rechenmodell und Grenzen: [PHYSICS.md](PHYSICS.md).

`POST /api/v1/physics/preview` berechnet ein zustandsloses, auf 10 s begrenztes Beispiel im Threadpool. React zeigt Eingaben/Ergebnisse und wandelt nur Einheiten um. Keine Verbindung zu DemoSession, Trainer oder GPX-Fortschritt; keine zweite Sessionsteuerung. RR-06 bleibt für Trainingszustände/Zeit-/Streckensteuerung verantwortlich. Ein CLI-Beispiel prüft dieselbe Domäne ohne Server. Keine neuen Abhängigkeiten oder Baselineänderungen.


## 17. Trainingszustandsmaschine RR-06
Reine Zustandsübergänge und segmentweiser Fortschritt verbinden RR-04 und RR-05. Eine app-eigene SessionManager/TrainingEngine besitzt jeweils einen MockTrainer, Telemetrieleser und serialisierten Controller. Monotone Zeit, explizite Pause/Resume, bestätigte Kommandos und Stop, begrenzte Ereignisse, Fehler-/Shutdown-Cleanup; keine automatische Wiederaufnahme. Fahrphysik-Weg wird auf horizontale GPX-Distanz projiziert; getrennte Segmente bleiben getrennt.

Die Session-API bereitet ein ausdrücklich gewähltes GPX-Segment aus einem begrenzten Rohupload vor und bietet Zustand/Aktionen. Eine aktive, ausschließlich im Speicher gehaltene Session; Zustand über GET lesbar, Fortschritt unabhängig vom Browser-Polling. UI ergänzt Vorbereitung und Grundsteuerung; RR-09/11/12 bleiben für vollständiges Live-Dashboard, Karte und LAN-Authentisierung offen. Keine reale Adapterverdrahtung, keine Persistenz oder neue Abhängigkeit. Details: [TRAINING.md](TRAINING.md).

## 18. GPX-Streckenkarte RR-MAP (#34)
Der vorgezogene Kartenbaustein ergänzt RR-04 nach RR-06 und vor RR-09. Leaflet 1.9.4 (BSD-2-Clause) mit lokal gebündeltem CSS setzt die bereits geplante Kartentechnik um; TypeScript-Typen sind nur Entwicklungsabhängigkeit. Versionen sind exakt im npm-Lockfile fixiert. Keine CDN-Skripte.

Das bestehende Profilmodell trägt originale `latitude_deg`/`longitude_deg`; `POST /api/v1/routes` ergänzt diese im bereits auf insgesamt 2.000 Punkte und 100 Segmente begrenzten Vorschauvertrag. Interpolation liefert lineare Koordinaten mit kürzestem Längengradübergang, keine geodätische Vermessung. Kennzahlen und Trainingsprofil bleiben vollständig; Reduktion kann feine Kurven vereinfachen und wird angezeigt.

`RouteMap` und Höhenprofil verwenden dieselbe ausgewählte Vorschaupunktnummer. Jede GPX-Segmentlinie bleibt getrennt; fehlende Höhe unterbricht nur das Höhenprofil. Längengrade werden über der Datumsgrenze fortlaufend dargestellt. Außerhalb der Mercator-Breitengrenze wird eine geografische Offline-Projektion verwendet; ungeeignete Online-Kacheln bleiben deaktiviert.

Standard ist eine lokale Streckenlinie mit Start-/Zielmarkern, Zoom, Schwenken und Gesamtansicht. Seit Nutzerauftrag #59 werden geeignete OSM-Rasterkacheln automatisch mit sichtbarer Attribution geladen. Der Hinweis erklärt die Übermittlung von IP-Adresse/Kartenausschnitt; die GPX-Datei wird nicht hochgeladen. Ein neuer Import startet ebenfalls mit automatischen Kacheln. Kachelfehler lassen Geometrie und Profil verfügbar. Browser-Cache gemäß Servervorgaben; keine Vorratsdownloads oder Offline-Kachelarchive. Tests ersetzen sämtliche Kachelanfragen durch lokale Antworten/Fehler.

Der Marker ist eine Profilpunktauswahl. RR-11 (#12) bleibt für Live-Trainingsposition und Integration mit RR-09 offen. Keine Hardwarezugriffe, Persistenz oder Änderung der Trainingssteuerung. Details: [MAP.md](MAP.md).

## 19. Live-Dashboard RR-09 (#10)
Implementiert den bereits in §1/7 geplanten lesenden WebSocket `/api/v1/live`. Vollständige, versionierte Zustandsframes (`version=1`, `type=session`, verbindungslokale aufsteigende `sequence`, `session=SessionResponse|null`) kommen sofort und danach im 1-s-Takt. Ein Snapshot stammt ausschließlich aus dem app-eigenen SessionManager; kein zweiter Trainerleser und kein Physiktakt je Client. Neue Session und Serverneustart sind durch die Session-ID bzw. null erkennbar. Das Ereignisfenster bleibt auf 200 begrenzt; keine Replay-Garantie.

Senden und Schließen haben je 3 s Zeitlimit; langsame Clients erhalten keine wachsende Sendewarteschlange. Disconnect beendet die Receive-Task. Clientnachrichten sind nicht erlaubt (1008); sämtliche Kommandos bleiben REST mit Engine-Lock. Nur lokale HTTP(S)-Origins localhost/127.0.0.1/::1 sind erlaubt. Das ist keine Client-Authentisierung und keine LAN-Freigabe; RR-12 bleibt offen. Vite leitet HTTP und WebSocket unter derselben Origin weiter. `websockets==17.4` (BSD-3-Clause) ergänzt gezielt die Uvicorn-Protokollunterstützung; keine Änderung anderer Pins oder der Python-/Node-Baseline.

Snapshots ergänzen geglättete aktuelle `elevation_m`, nullable `trainer_speed_mps` und `sample_timeout_s`. Virtuelle Geschwindigkeit bleibt ausschließlich Fahrphysik, Sensor-Geschwindigkeit separat. `GET /api/v1/sessions/{id}/profile` gibt eine auf maximal 2.000 Punkte begrenzte Vorschau des unveränderlichen, tatsächlich vorbereiteten Segments zurück. Distanz ist dort segmentlokal (Offset 0); Track-/Segmentindizes bleiben erhalten. Keine erneute Datei nötig, keine Persistenz.

React validiert Zustände/Frameversion/Reihenfolge und verwirft unpassende oder zu große Frames. Watchdog 5 s, Wiederverbindung nach 2 s; alte Sockets, Requests und Timer werden abgeräumt. Bootstrap liest einmal REST, ein neueres Streamframe hat Vorrang. Für eigene Aktionen wird der Stream vorübergehend geschlossen und erst nach REST-Abschluss neu geöffnet; verspätete Antworten alter Generationen können die Aktion nicht überschreiben. Wiederverbindung startet niemals ein Training.

Messwertalter wird ab letztem Snapshot lokal weitergezählt. Unbekannt ist nicht 0; veraltete Sensorwerte werden als unbekannt angezeigt. Bei fehlendem Live-Zustand verschwinden aktuelle Zahlen/Positionsmarker, Start/Fortsetzen sind gesperrt, Pause/Stop bleiben möglich. Ein Browserausfall stoppt den Engine-Prozess nicht automatisch. Das wiederverwendete `ElevationProfile` zeichnet Import- und Sessionprofil; der Live-Marker verwendet die vollständige serverseitige Distanz/Höhe, keine nächstgelegene Vorschauprobe. Die Importkarte behält ihre manuelle Auswahl und automatische Kacheln; Live-Kartenposition bleibt RR-11.

Prüfung, Vertrag und Windows-/Mac-Start: [LIVE_DASHBOARD.md](LIVE_DASHBOARD.md).

## 20. Live-Streckenvergleich RR-LIVE-MAP (#37), RR-11 / RR-15
Ersetzt die Trennung in §18/19 durch eine gemeinsame Karte und Höhenkurve der tatsächlich vorbereiteten Session. `TrainingWorkspace` besitzt genau einen Live-Hook und übergibt dessen Zustand an Import-/Trainingsbereich. Die Importvorschau bleibt ausdrücklich manuell und klappt bei vorbereiteter/laufender/pausierter Session standardmäßig ein; eine andere Importdatei ersetzt kein aktives Sessionprofil. `TrainingProfile` lädt sein begrenztes Segmentprofil weiterhin per Session-ID und zeichnet Karte/Profil gemeinsam. Aktuelle Vergleichsfarben gemäß §28: Grün/Rot = Training im Vor-/Rückstand, Gelb = historische Originalfahrt. Marker werden aktualisiert, ohne Karte, Zoom oder Kachel-Freigabe pro Live-Frame neu aufzubauen.

Reine Domäne `original_ride.py`: vollständige Zeit-/Distanzreferenz aus dem ausgewählten originalen GPX-Segment, relative Zeit ab erstem Punkt. Jeder Punkt benötigt eine gültige Zeitzone und streng spätere Zeit; fehlende Zeiten liefern `missing_time`, nicht steigende Zeiten `invalid_time`. Keine Geschwindigkeitsannahme für fehlende Daten. Koordinaten-Duplikate werden distanzseitig wie RR-04 behandelt, ihre Zeitpunkte bleiben für aufgezeichnete Stopps erhalten. Distanz bei aktiver Trainingszeit wird zwischen Original-Zeitpunkten linear interpoliert (O(log n)), danach werden GPS-Position und geglättete Höhe aus dem vollständigen Sessionprofil interpoliert. Nach Original-Ende bleibt die Originalmarkierung am Segmentende. Keine Verbindung zu anderen Segmenten oder zur aktuellen Wanduhr.

TrainingEngine erhält die unveränderliche Referenz ausschließlich vor `prepare`; Manager-/Adapterfabrik und reale Steuergrenzen bleiben erhalten. Alle Vergleichspositionen werden aus `TrainingState.elapsed_s` berechnet. Damit frieren beide Marker bei Pause/Ende ein; Resume holt keine Pausenzeit nach. API/WS-Snapshot ergänzen `latitude_deg`, `longitude_deg` und `original` mit Status, Distanz, Höhe, Koordinaten, Originaldauer und Zielkennzeichen. Unverfügbare Referenzen haben ausschließlich null-Positionsfelder. Der Browser validiert diese Felder und verbirgt beide Marker bei veraltetem Stream.

Bestehende Offline-Geometrie, begrenzte Vorschau (2.000 Punkte), Segment-/Datumsgrenzendarstellung, automatische OSM-Kacheln und Attribution bleiben bestehen. Keine neue Abhängigkeit, Hardware-/GPS-Ortung, Persistenz oder zweite Trainingsuhr. Der GPX-Zeitvergleich aus RR-15 wird auf Nutzerwunsch vor der MVP-Abnahme vorgezogen. Entscheidung und Randfälle: [ADR 0002](adr/0002-live-original-comparison.md), [Bedienung](LIVE_ROUTE_COMPARISON.md).

## 21. Streckenbibliothek RR-10 (#11)
Die bereits geplante SQLite-Persistenz wird über `domain/library.py` (Repository-Port/Records), `persistence/route_library.py` (SQLite) und `application/library.py` (App-Lock/I/O-Worker) umgesetzt. Vollständiges geprüftes Original-GPX ist die autoritative Punkt-/Zeitquelle; Metadaten werden für begrenzte Listen zwischengespeichert. Für RR-10 ersetzt das Original-BLOB die vorläufige RoutePoint-Normalisierung aus §8, damit Stopps/Zeitdaten verlustfrei erhalten bleiben. Profil/Originalfahrt werden bei Auswahl/Vorbereitung aus derselben Quelle aufgebaut. Keine Verwendung der reduzierten Browservorschau als Trainingsdaten.

Neue Endpunkte: POST `/api/v1/routes/saved`, GET `/api/v1/routes`, GET/DELETE `/api/v1/routes/{id}` und POST `/api/v1/sessions/from-route`. Bestehendes POST `/api/v1/routes` bleibt zustandslos. Eine optionale `route_id` im Session-/Live-Snapshot benennt die Bibliotheksquelle; `stored=false` bezeichnet weiterhin die nicht persistierte Trainingseinheit. UI-Speichern und bestätigtes Löschen sind explizite Aktionen. Die aktive Session bleibt von einer anderen Bibliotheks-/Dateiauswahl unabhängig.

Speicherung außerhalb des Checkout im Benutzerverzeichnis, alternativ `ROUTERIDE_DATA_DIR`; UUID, UTC-Erstellungszeit, SHA-256-Duplikaterkennung, 20-MiB-Dateigrenze, Metadatenliste mit 1–100 Einträgen/Seite. Originaldaten bleiben lokal. Schema 1 enthält Quelle/Metadaten, Schema 2 ergänzt Bytezahl und Listenindex. Transaktionale Migration mit `PRAGMA user_version`, Rollback bei Fehler und Ablehnung neuerer Schemata; keine automatische Löschung/Neuanlage vorhandener Datenbanken. Keine neue Paketabhängigkeit.

App-Lock schützt gespeicherte Vorbereitung gegen gleichzeitiges Löschen; SQLite-Verbindung und Transaktion sind vor jedem Traineraufruf geschlossen. Referenzierte aktive Strecken (connecting/ready/running/paused) liefern beim Löschen 409. Ein Backendprozess mit einer aktiven Session bleibt die Betriebsgrenze. Shutdown verwirft nur Trainingszustand, gespeicherte Strecken überleben den Neustart. Keine Trainingshistorie oder automatische Wiederaufnahme. Details: [ADR 0003](adr/0003-route-library.md), [API, Migration und Startanleitung](ROUTE_LIBRARY.md).

## 22. Authentisierter Tablet-/LAN-Modus RR-12 (#13) – entfallen

Abgelöst durch Abschnitt 60 und [ADR 0041](adr/0041-nur-lokale-bedienung.md). Der folgende Text beschreibt den früheren Stand.

Der bereits geplante lokale Ein-Controller-Betrieb wird über einen pro-App AccessManager und einen ASGI-Guard für HTTP/WebSocket umgesetzt. Standard ist weiterhin Loopback ohne Login; externe Peers/Hosts und fremde Browser-Origins bleiben gesperrt. Ein expliziter `routeride.serve --lan`-Start verlangt konkrete private IP, HTTPS-Zertifikat/-Schlüssel und Zugangscode; gebaute Oberfläche und API laufen unter derselben exakt erlaubten Origin. Keine Proxy-Header- oder CORS-Freigabe, kein automatisches Firewall-/Router-Setup. Ein Prozess bleibt die Betriebsgrenze.

Im LAN beginnen zufällige Browser-Sitzungen lesend (Secure/HttpOnly/SameSite-Strict-Cookie, Token-Prüfsummen und achtstündige TTL im RAM, Widerruf bei Logout/Neustart). Origin und separate CSRF-Nonce schützen jeden Schreibaufruf; Anmeldung ist begrenzt. Nur eine ausdrücklich erworbene 60-s-Steuerlease erlaubt Schreiben; Erneuerung alle 15 s, nach Ablauf ausdrückliche Neuübernahme. Ein gemeinsamer Lock hält die Berechtigung bis zum Abschluss eines Befehls und serialisiert die Übergabe; Engine-Lock bleibt erhalten. Weitere Browser können Routen-/Sessiondaten lesen und Live-Karte/-profil beobachten. Authentisierung wird auch während offener WebSockets geprüft. Browserstatus und Steuerlease beeinflussen die Backend-Trainingsuhr nicht und lösen keine automatische Wiederaufnahme aus. Entscheidung, API, Grenzen und Start: [ADR 0004](adr/0004-lan-controller.md), [ADR 0041](adr/0041-nur-lokale-bedienung.md).

## 23. Virtuelles Getriebe VS-03 (#22)
`domain/gearbox.py` implementiert die bereits geplante reine, unveränderliche 24-Stufen-Konfiguration und Gangzustände. Positive endliche Übersetzungen müssen strikt steigen, Startgang und absolute Auswahl liegen in 1–24; relative +/- bleiben an Grenzen stehen. Die TrainingEngine besitzt den Zustand je Session und serialisiert Auswahl/Konfiguration mit ihrem bestehenden Lock, ohne Trainerkommandos zu senden. Konfiguration nur vor Start, Auswahl nur ready/running; Pause/Fault/Resume erzeugen keine impliziten Gangwechsel. Die Benutzer-/API-Integration folgt VS-05, gangabhängige Last bleibt VS-04 und Hardwarevalidierung RR-08. [Konfiguration und Tests](GEARBOX.md).

## 24. UI-Gangwahl VS-05 (#24)
Die TrainingEngine veröffentlicht einen Gear-Snapshot mit Konfiguration, Nummer, Übersetzung, Revision und Eingabequelle. POST `/api/v1/sessions/{id}/gear` akzeptiert genau relative +/- oder eine absolute Nummer; PUT `/api/v1/sessions/{id}/gearbox` konfiguriert 24 Stufen/Startgang vor Start. Beide nutzen Engine-Lock und im LAN zusätzlich den die gesamte Anfrage umfassenden Controller-Lock. Ready/running erlaubt Auswahl, Pause/Fault/Ende nicht; Resume/Reconnect erhält den Gang. Die React-UI verwendet denselben Busy-/Live-Generationsschutz wie die Trainingsaktionen und bleibt für Leser oder veraltete Daten gesperrt. Keine optimistische lokale Gangberechnung.

Die aktive Strategie bleibt ausdrücklich simulation; `load_effective=false` und `click_status=not_integrated` verhindern eine behauptete Hardware-/Lastwirkung. Schaltkommandos verändern weder Topografie noch Fahrphysik noch Trainerlast. VS-04/RR-08 bleiben eigene Freigaben. [ADR 0005](adr/0005-gear-ui-without-load.md), [API/UI-Prüfung](GEAR_UI.md), [gemeinsame Startanleitung](START.md).

## 25. Persönliche Trainingseinstellungen RR-CONFIG (#45)
Reine Settings-Domäne für Fahrer-/Fahrradmasse, Crr und Steigungsfaktor; physikalische Standardwerte bleiben kompatibel. Schema 3 ergänzt eine Settings-Singleton-Tabelle mit Revisionsprüfung, eigener Repository-Schnittstelle und gemeinsamer kurzer SQLite-Verbindungs-/Transaktionsbasis. GET/PUT `/api/v1/settings` liest/speichert zukünftige Einstellungen; konkurrierende Änderungen erhalten 409 statt stiller Überschreibung. Sessionvorbereitung lädt genau einen unveränderlichen Snapshot vor Trainer-I/O, REST/Live zeigen ihn einschließlich Revision und Gesamtmasse. Spätere Speicherung verändert keine laufende Einheit. Faktor wirkt nur auf die begrenzte Mock-Simulationssteigung, Masse/Crr auf die Physik; Topografie bleibt unverändert. Bestehende LAN-Controller-Regeln gelten. [ADR 0006](adr/0006-training-settings.md), [Bedienung/API/Upgrade/Start](TRAINING_SETTINGS.md).


## 26. Gangabhängige Mocklast VS-04 Phase A (#23)
Reines Kraft-/Trägheitsmodell mit Settings, virtuellem Bewegungszustand und Gearbox erzeugt Kurbelmoment/Sollleistung. Ausschließlich der tatsächliche MockTrainer hat den zusätzlichen In-Memory-Ausgang. Moduswahl nur ready, Standard simulation; TrainingEngine bleibt serialisierter einziger Schreiber. 25 Nm/300 W/5 Nm/s, Kadenzschutz, bestätigte Ausgänge und Stop-/Fehlerregeln werden sichtbar gemacht. SIM und Mockausgang sind gegenseitig exklusiv. Keine reale Port-/FTMS-Erweiterung, keine automatische Wiederaufnahme, unveränderte virtuelle Fahrt. Hardwarephase bleibt offen; Details/Modellannahmen in [ADR 0007](adr/0007-mock-gear-load.md), Bedienung/API in [MOCK_LOAD.md](MOCK_LOAD.md).


## 27. Trainingshistorie RR-14 (#15)
Ergänzt das geplante Datenmodell §8: lokale Sessionsnapshots und Messwerte ab erfolgreichem Start. Engine bleibt einziger Trainer-Schreiber und liefert unveränderliche Aufzeichnungsnachrichten; ein begrenzter app-eigener Worker speichert separat in SQLite-Schema 4. Atomic Update von Zusammenfassung und Datensatz, UTC/Sequenz/aktive Zeit getrennt, Settings/Getriebe und Streckenname unabhängig von Bibliothekslöschung. Queue-/Speicherfehler sichtbar, keine Blockade der Trainersteuerung. Recovery markiert active als unterbrochen, startet niemals Training. Lesende paginierte API, begrenzte Diagrammvorschau mit Lücken und vollständiger paginierter CSV-Stream. LAN-Authentisierung gilt auch für Export. [ADR 0008](adr/0008-training-history.md), [Bedienung/API/Upgrade](TRAINING_HISTORY.md).


## 28. Monochrome Anwendung RR-UI (#49)
Native modale Import-/Einstellungsfenster entlasten die Full-HD-Hauptansicht. Gemeinsamer Trainingscontroller erhält Live-/Controller-/Stale-/Busy-Regeln; Karte/Profil bleiben beim Dialogwechsel gemountet. Acht Werte, Kreis/Raute statt Gold/Blau, neutrale OSM-Kacheln und direkte Gangwahl. Explizites Speichern referenziert eine bestehende Aufzeichnungssequenz, ohne zusätzliche Fahrt oder Samples; lesende Persistenzbestätigung lässt Pause/Stop verfügbar. Sessionidentität, bestätigter Stop und History-Flush gehen einem injizierten managed-server-Shutdown voraus. Schema 4 und Hardwarepfade unverändert. [ADR 0009](adr/0009-monochrome-shell.md), [Bedienung und Full-HD-Ziel](USER_INTERFACE.md).


### Layout und Vergleichsfarben – Nutzerpräzisierung #51
Buttons/Fenster erhalten dezente Radien. Auf großen Ansichten verteilt ein flexibles Höhenlayout den verfügbaren Platz auf gleich große Karte/Profil; die acht Werte stehen unten vor der Symbolleiste. Mindesthöhen und normaler Dokumentfluss erlauben Scrollen bei weniger Platz oder zusätzlichen Hinweisen. Die kompakte Gangwahl steht bei Full HD links in der unteren Steuerzone. Das SVG passt seine Zeichenhöhe per bereinigtem ResizeObserver an die verfügbare Fläche an; Text und Marker werden nicht verzerrt.

`comparisonAppearance` leitet ausschließlich aus demselben aktuellen Session-Snapshot und der vorhandenen Distanzdifferenz den Darstellungszustand ab: Vorsprung grün, Rückstand rot, Gleichstand/unverfügbar neutral. Originalfahrt gelb, weiterhin Raute; Training Kreis. Legenden/Tooltips benennen den Zustand zusätzlich. Stale verbirgt Positionen wie bisher. Leaflet-Marker werden per setStyle aktualisiert; Map/Zoom/Kachel-Freigabe bleiben erhalten. Keine neue Fahrphysik, API, Abhängigkeit, Datenmigration oder Hardwarefreigabe. Diese Nutzerpräzisierung ersetzt die zunächst rein monochrome Gestaltung in ADR 0009.


### Mitwandernde Live-Karte – #53
`RouteMap` hält die zuletzt frische, in den entfalteten Längengradbereich projizierte Trainingsposition in einer komponentenlokalen Referenz. Positionsupdates und Resize zentrieren per `panTo(..., {animate:false})`, ohne Zoomänderung oder Map-Neubau. Die Originalposition steuert niemals den Mittelpunkt. Pause bleibt positionsstabil; Stale leert die Referenz und verbirgt die Marker bis zu frischen Snapshots. Die einmalige Streckenanpassung liefert nur den anfänglichen Zoom.

Live-Interaktionen: Drag/Boxzoom aus, Tastatur-Panweite 0, Doppelklick-/Touchzoom um die Mitte. Seit Nutzerpräzisierung #17 entfällt der Live-Zentrierbutton; Importvorschau behält freie Ansicht/Gesamtstrecke. Initialer Zoom startet seit #59 nach Browserneuladen bei 500 m in der Maßstabsleiste. Antimeridian/Polprojektion bleiben erhalten, geeignete OSM-Kacheln laden automatisch; keine Backend-/Daten-/Hardwareänderung.


### Trend im Abstandsfeld – #55
`useComparisonTrend` hält komponentenlokal genau den letzten gültigen laufenden Vergleichsstand (Session-ID, aktive Zeit, vorzeichenbehaftete Distanzdifferenz) und dessen Trend. Nur steigende aktive Zeit derselben Session erzeugt einen Vergleich: Differenz steigt = Verbesserung (Grün ↑), sinkt = Verschlechterung (Rot ↓), numerisch unverändert (Toleranz 1e-6 m) = neutral (Grau →). Wiederholte Frames und lokale Timer-Renderings erhalten den Trend. Pause, Ende, Fehler, Stale, fehlende Originaldaten, neue Session oder zurückgesetzte aktive Zeit verwerfen die Vergleichsbasis; der erste frische laufende Stand bildet nur eine neue Basis. Der Hook gleicht seinen eigenen lokalen State bedingt vor dem Commit an den aktuellen Snapshot an, ohne Ref-Mutation oder nachlaufenden Effekt. Tooltip/zugänglicher Name ergänzen Form/Farbe im bestehenden achten Metrikfeld. Keine neue API, Fahrphysik, Persistenz, Abhängigkeit oder Trainersteuerung.


## 29. Lesende Bluetooth-Telemetrie RR-BLE (#57)
`TrainerDiscovery` verwaltet explizite, zeitlich begrenzte und einmalig verwendbare Auswahl-IDs statt persistierter Geräteadressen. Suche und Sessionvorbereitung werden über den SessionManager serialisiert; die bestehende LAN-/Controller-/CSRF-Regel gilt. Default bleibt MockTrainer. Nur nach Start mit `--bluetooth` und POST-Suchaktion wird Bleak importiert und OS-Bluetooth angesprochen. Ein eigener TelemetryTrainer verwendet den bestehenden FTMS-Decoder, Feature-Read und Indoor-Bike-Data-Notifications, ohne Control-Point-Zugriff. Die Engine besitzt weiterhin genau einen Verbraucher und die Fahrphysik; ihr fester Telemetriemodus überspringt physische Steuerbefehle und behauptet weder angewandte Steigung noch bestätigten physischen Stop. Quelle wird über API/Live/Historie/CSV gekennzeichnet. Ein Fake-GATT-Testtrainer nutzt dieselbe Adapter-/Enginekette. Optionale Bleak-Abhängigkeiten sind separat plattformübergreifend fixiert, Schema 4 bleibt erhalten. [ADR 0010](adr/0010-readonly-bluetooth-telemetry.md), [Bedienung](BLUETOOTH_TELEMETRY.md). Geräte-/Firmware-/Lastvalidierung bleibt offen.


### Automatische Straßenkarte / 500-m-Start / kräftige Pfeile – #59
Der ausdrückliche Nutzerauftrag ersetzt die frühere Klickfreigabe. RouteMap hängt geeignete OSM-Tiles automatisch an die bestehende Karte, nach der initialen Positionsausrichtung. Jede neue Karte startet auf der höchsten ganzzahligen Zoomstufe, bei der 100 Bildpunkte am Startmittelpunkt mindestens 500 m entsprechen; Leaflets metrische Maßstabsleiste zeigt damit 500 m. Die Entfernung wird über die gewählte CRS gemessen, kein fester Zoomlevel für alle Breiten. Die erste frische Liveposition bestimmt ihren eigenen Startmaßstab, solange noch kein manueller Zoom erfolgt ist. Folgesnapshots/Resize ändern nur den Mittelpunkt; Start/Pause/Fortsetzen ändern den Zoom nicht. Freie Vorschau bietet weiterhin Gesamtstrecke. Polbereiche bleiben geografisch offline. Tile-Fehler erhalten Geometrie/Profil, Attribution/Referrer/Browsercache bleiben korrekt; kein Vorladen. Verbesserung/Verschlechterung im Abstandsfeld verwenden ausgefüllte SVG-Pfeile bei gleicher Semantik/Zugänglichkeit. Alle Browserkontexte ersetzen OSM-Anfragen durch lokale Testantworten oder Fehler. Kein Backend-/Daten-/Hardware-/Abhängigkeitswechsel. [ADR 0009](adr/0009-monochrome-shell.md), [Kartenbedienung](MAP.md).


## 30. Software-Abnahme RR-13 (#14)
Keine Produktarchitekturänderung. Ein synthetisches Referenz-GPX verbindet bestehende Import-, Bibliotheks-, Engine-, Live-, Gangwahl- und Historienverträge in einem Browserlauf mit echter API und Persistenz. Backendintegration ersetzt nur Trainer/Uhr, beendet den App-Lebenszyklus vollständig und prüft denselben Datenbestand in einer neuen App. Fehlerfälle weisen Nichtwiederaufnahme und Archivierung nach. Playwright erzeugt einen HTML-Bericht mit synthetischer CSV/JSON als CI-Artefakt; OSM bleibt in Tests lokal ersetzt. [Matrix, reproduzierbare Befehle und getrennte offene Hardware-Abnahme](MVP_ACCEPTANCE.md). Keine Baseline-, Schema-, Laufzeitabhängigkeits- oder Hardwareänderung.


## 31. FIT-Import/Export RR-16 (#17)
Formatadapter erweitert den bestehenden ImportedRoute-/REST-/Bibliothekspfad ohne Umkodierung oder Schemawechsel. FIT wird begrenzt gestreamt und mit CRC geprüft; Quellbytes bleiben im vorhandenen Blob. Neue History-Sample-JSONs ergänzen optionale virtuelle Koordinaten; Altbestände bleiben lesbar. Terminaler Archivstand wird außerhalb des Eventloops als Indoor-FIT-Activity kodiert und unabhängig geprüft; Auth/Controllerregeln bleiben erhalten. [ADR 0011](adr/0011-fit-import-export.md), [Bedienung](FIT.md). Nutzerpräzisierungen: kein Live-Zentrierbutton, monotone kubische Zeicheninterpolation ohne Messpunktkreise im ElevationProfile. Lücken/Segmente und Training-/Originalmarker bleiben erhalten, numerische Höhen und Fahrphysik bleiben unverändert.


## 32. Regelbare Mock-Telemetrie #63
Validierte MockInputs ersetzen nach expliziter Session-Mutation nur künftige Mock-Samples. Engine-Lock/Zustands-/Quellprüfung, Controllerregeln und bestehender Feed-Generationsschutz bleiben. Keine direkte Physik-/Telemetrie-/Frischemutation, keine Auto-Wiederaufnahme. REST/Live ergänzen optionale Vorgaben mit Revision, die React im eigenen Mock-Fenster bedient. Haupt-Distanzformatierung (3×1, Abstand×2 Nachkommastellen) verändert keine Rohdaten/Exporte. [ADR 0012](adr/0012-manual-mock-inputs.md), [Bedienung](MOCK_INPUTS.md). Keine Schema-/Baseline-/Abhängigkeitsänderung oder Hardwaresteuerung.

## 33. Trainerdiagnose (#65)
Die Engine liefert einen explizit ausgewählten technischen Diagnosesnapshot ohne Route/GPS/IDs. TelemetryTrainer cached beim bestehenden Feature-Read die gemeldeten Bits. GET und Bericht lesen ausschließlich diesen Cache und denselben Enginezustand, ohne Adapter-I/O oder zweiten Consumer. App-Modus und gemeldete Features bleiben getrennt; unbekannt/veraltet und Hardwarevalidierung werden nicht überschrieben. [Bedienung](TRAINER_DIAGNOSTICS.md).

## 34. Doppelklick-Start (#66)
Dünne Mac-/Windows-Wrapper verwenden die Projekt-venv. Ein Standardbibliothek-Launcher prüft Port und Source-Fingerprint, baut bei geändertem Stand und startet ausschließlich den bestehenden Managed-Server lokal. Eine zufällige Instanz-ID bestätigt die eigene HTTP-Bereitschaft vor Browseröffnung. Nur der eigene Kindprozess wird bei Abbruch beendet; Datenordner unverändert, keine Hardware-/LAN-Aktivierung. [Bedienung](DESKTOP_START.md).

## 35. Sicherung und Wiederherstellung (#67)
SQLite-Backup-API exportiert konsistent; kanonisches Schema und Inhalte vor Restore geprüft. Datenimport in eine Transaktion der bestehenden Datei mit automatischer Recoverydatei, erhöhter Settingsrevision und verworfenem terminalem Sessionzustand. HTTP-Gate verhindert parallele Mutationen/gemischte Datenantworten; aktive Fahrten sperren Backup/Restore. [ADR 0013](adr/0013-data-backup.md), [Bedienung](DATA_BACKUP.md).

## 36. Zusätzliche Metriken (#68)
Optionaler Puls im bestehenden TelemetryValues-/Engine-/REST-/Live-/History-/CSV-/FIT-Pfad, ohne Schemawechsel und ohne zusätzliche Hardwareverbindung. Der FTMS-Decoder liest das vorhandene HR-Feld; alte Samples bleiben ohne HR gültig. Die reine Originalleistungsfunktion berechnet ein begrenztes zeitlich geglättetes Arbeitsmodell aus OriginalRide und Sessionparametern, ohne Simulation/Quelle zu verändern. UI trennt Messwerte und ≈-Schätzung und ordnet die vier neuen Werte rechts an. [Annahmen/Grenzen](EXTRA_METRICS.md).

## 37. Abgeleitete Trainingsbilanz (#73)
Reine Streaming-Auswertung in domain/training_analysis.py verwendet volle Historienseiten statt Diagrammvorschau. HistoryService führt die begrenzten Repositoryseiten im I/O-Worker aus, terminaler last_sequence-Snapshot bleibt fest. Lesende Analysis-API ergänzt bestehende Historie; keine Recorder-/Schema-/Physikänderung. UI zeigt die Bilanz im eigenen Menüfenster nach Ende und in den Historiendetails, HR-Verlauf auf bestehender Vorschau mit Unterbrechungen. Zeitgewichte, rechte Intervallwerte, Nullwerte/fehlende Daten und Abdeckung sind definiert in [TRAINING_ANALYSIS.md](TRAINING_ANALYSIS.md).

## 38. Geführter Trainer-Ersttest (#79) – entfernt mit ADR 0021
CommissioningTrainer erweitert den passiven Telemetriepfad um gelesene Power-Range-/Control-Point-Fähigkeiten und einen eng begrenzten, explizit bewaffneten Testkanal. TrainingEngine bleibt alleiniger Besitzer/Schreiber mit Session-/Test-ID, serialisierten Aktionen und serverseitigem Watchdog. Kein normaler Trainingsstart während Test; Abschluss stoppt/trennt und verlangt neue Vorbereitung. Eigenes React-Dialogfenster pollt lesend und bestätigt einmalige Testaktion. Desktopwrapper aktivieren Bluetooth erst nach Auswahl. Keine Migration, zusätzlichen Sensoren oder dynamische reale Cog-Laststrategie. [ADR 0014](adr/0014-first-trainer-ride.md), [Bedienung](FIRST_TRAINER_RIDE.md).


## 39. Gangabhängige FTMS-Leistungssteuerung (#23)
Explizite Quelle ble_gear nutzt das reine Lastmodell mit festem FTMS_GEAR_LOAD_LIMITS-Snapshot, Capability-/Power-Range-Prüfung und ausschließlich bestätigten 0x05-Sollwerten. TrainingEngine bleibt einziger Schreiber; SIM und ERG sind je Verbindung ausgeschlossen. Desktop- und Telefon-Gangwahl teilen den bestehenden geschützten API-/Live-Pfad. Keine neue Abhängigkeit oder Datenbankschemaänderung. [ADR 0015](adr/0015-ftms-gear-load.md), [Bedienung und offene Geräteabnahme](FTMS_GEAR_LOAD.md).

## Streckenlast-Refactoring #116

`domain/ride_load.py` kapselt reine Planung und Rampen der gangabhängigen Last. Die Engine schreibt und bestätigt weiterhin allein, Ausrollen ist getrennt von fehlender Kadenz. Details und Grenzen: [ADR 0016](adr/0016-route-load-controller.md).

## Geführter Test und lokale Belege (#119) – entfernt mit ADR 0021

App-eigener lesender TestGuideRecorder, automatische Dateien unter Downloads, gemeinsame Startfreigabe und explizite Assistentenaktionen. Details: [ADR 0017](adr/0017-guided-test-evidence.md). Kein zweiter BLE-Verbraucher oder Lastschreiber.

### Korrektur #122

Recorder bindet explizit neu vorbereitete Engines über I/O-freie Checkpoints und bewahrt ersetzte Versuche bis zur nächsten Sicherung. Fehlversuche bleiben für den Retry offen; Session-ID je CSV-Zeile und separate Zustands-/Segmentdateien verhindern Vermischung. Geprüfte Segmentgleichheit zur kanonischen Testvorlage und Session-ID verknüpfen die lesende UI-Positionsführung. Gelesene Wegpunktmeldungen sind eigene Belege, keine Testergebnis- oder Traineraktionen. Ergänzung zu ADR 0017; kein Schema-/Adapter-/Lastpfadwechsel.

## Fester Leistungsvergleich #130 – entfernt mit ADR 0021

Bestehende TrainingEngine/FTMSTrainer mit separatem endlichen Testplan, Wallclock-Watchdog und TestGuideRecorder. Stationär auf einer vorbereiteten ble_gear-Session, keine parallele Fahrt oder Getriebesteuerung. Ergänzende normale 300-W-/45-Nm-Grenzen sind von den Testgrenzen getrennt. [ADR 0018](adr/0018-fixed-power-comparison.md), [Bedienung](FIXED_POWER_TEST.md).

## 40. Echte Streckenfahrt (ADR 0021)
Die Testkanäle in TrainingEngine, CommissioningTrainer, TestGuideRecorder, die Testprogramme und ihre Bleak-Transporte sind entfernt. Bluetooth-Quellen ohne Laststeuerung (`ble`, simuliert `ble_test`) laufen über den lesenden `TelemetryTrainer`. Last wird nur noch im normalen Fahrbetrieb über `FTMSTrainer` gesendet. **Trainer prüfen** nutzt einen getrennten lesenden Ablauf ohne Control-Point-Schreibzugriff. [ADR 0021](adr/0021-echte-streckenfahrt.md).

## 41. Zwift Click (ADR 0022) – entfernt mit ADR 0057

`domain/click_protocol.py` dekodiert Tastenmeldungen (`0x23`, aktiv-niedrige Bits, „+“ = 12, „−“ = 8) und bildet mit `ShiftDetector` aus beiden Click-Teilen einen gemeinsamen Zustand; nur steigende Flanken schalten, der erste Zustand nach dem Verbinden ist Ausgangslage. `adapters/bleak_click.py` sucht Geräte mit Zwift-Kennung `0x094A` und Dienst `FC82` und sendet je Teil einmal `RideOn`. `application/click.py` (`ClickService`) verbindet nur auf ausdrückliche Anfrage (`POST /api/v1/click/connect`), meldet `click_status` und ruft für jeden Schritt `TrainingEngine.change_gear(direction, source="click")` auf, denselben Weg wie die Bildschirmtasten. Verbindungsverlust führt zu `lost`, ohne automatisches Wiederverbinden. Tests: `tests/test_click.py` mit Fake-Transport aus dem Mitschnitt; Laborwerkzeug `scripts/click_lab`.

## 42. Automatikgetriebe (ADR 0023)

`domain/auto_shift.py` (`AutoShift`, Ziel 100 W bei 60–90 U/min nach Modellleistung) entscheidet je Messtakt einer laufenden Fahrt über −1/0/+1 Gang (Haltezeit 2 s, Mindestabstand 1,5 s, kein Schalten unter 20 U/min, Rückkehr zum Startgang beim Anhalten). `TrainingEngine` ruft die Automatik in `_receive` vor `plan_gear_load` auf, nur mit `mock_gear`/`ftms_gear`; Gangwechsel tragen `input_source="auto"` und das Ereignis `auto_shift`. Fahrten mit gangabhängiger Last starten in der Automatik; jeder `change_gear`-Aufruf (UI, Click) schaltet direkt und setzt `_manual_since_s`, nach `MANUAL_HOLD_S` = 15 s ohne manuelles Schalten übernimmt die Automatik im nächsten Messtakt wieder und springt mit `AutoShift.match` direkt auf den Gang, dessen Trittfrequenz bei gleicher Geschwindigkeit der Bandmitte am nächsten liegt (`auto_resume_s` im Snapshot).

## 43. Werkzeuge entfernt (ADR 0024)

`/api/v1/demo` (DemoSession), `/api/v1/physics/preview`, `/api/v1/trainers/check` mit `trainer_check.py`, Suchmodus `ble_check` und `BleakCheckTransport` sind entfernt, ebenso die Oberflächen Trainer prüfen, Mock-Trainer, Fahrphysik ausprobieren und Testwerkzeuge. Abschnitte oben zu Demo, Physikvorschau und Trainer prüfen sind historisch. Der MockTrainer, `PUT /sessions/{id}/mock-inputs` und der Testtrainer `ble_test` bleiben als Testschnittstellen für automatische Tests.

## 44. Einstellungen und Startablauf (ADR 0025)

Das Einstellungsfenster zeigt nur Fahrer-/Fahrradgewicht, Datensicherung und Diagnose; Crr und Steigungsfaktor werden unverändert gespeichert. `load-mode` und `gearbox` bleiben reine Testschnittstellen. `useTrainingController` wählt den längsten fahrbaren Abschnitt; `ClickControl autoConnect` verbindet den Click einmal beim Start; der Importdialog öffnet im Schnellstart ohne vorhandene Fahrt automatisch.

## 45. Trainerstatus (ADR 0026)

`TrainingPanel` zeigt im Hauptscreen nur den Trainerstatus und `ClickControl compact`; die Modusauswahl und der vollständige `ClickControl` liegen im Einstellungsfenster. `prepareFailed` blendet den Vorbereiten-Knopf im Schnellstart erst nach endgültig fehlgeschlagener automatischer Vorbereitung ein.

## 46. 30-Gang-Schaltung (ADR 0027)

`GearboxConfig` erlaubt 24 (Bestand) oder 30 Übersetzungen, nicht fallend; Standard sind die 30 Kombinationen des Nutzerrads mit Startgang 10. `AutoShift` springt über gleiche Übersetzungen. API `max_gear` ist 24 oder 30.

## 47. Kartenpunkt im unteren Drittel (ADR 0028)

`RouteMap.liveCenter` verschiebt den Kartenmittelpunkt um 20 % der Kartenhöhe nach oben, sodass der Live-Punkt auf 70 % der Höhe liegt; `zoomend` stellt die Lage nach dem Zoomen wieder her.

## 48. Automatik nach Trittfrequenz (ADR 0029)

`AutoShift` (Domäne) regelt auf 85 U/min mit Schaltschwellen 78/92 U/min, 2 s Verzögerung und leistungsabhängiger Bereitschaft; alle Werte in `AutoShiftConfig`. Die Engine ruft im Automatikbetrieb `update`, während des manuellen Vorrangs nur `observe` und bei der Rückkehr `take_over`. Ungültige Sensorwerte halten den Gang.

## 49. Trittlast bei der Geschwindigkeit des Gangs (ADR 0030)

`calculate_load` nimmt den Fahrwiderstand bei Trittfrequenz × Übersetzung × Radumfang statt bei der virtuellen Geschwindigkeit. Bergab gibt ein schwerer Gang damit echte Last, ein leichter läuft frei.

## 50. Logdatei und Automatik-Korrektur (ADR 0031)

`DiagnosticTrace` schreibt mit `LogFile` jedes Ereignis zusätzlich in `logs/routeride-*.jsonl` im Datenordner; `ride_log` schreibt die sekündlichen Fahrt-Ticks nur in die Datei. `serve.py` aktiviert die Datei, Tests nicht. `AutoShift` schaltet einen Gang je Schritt, unter 100 W erst unter 70 U/min leichter und ab 85 U/min unter 100 W nach 5 s schwerer.

## 51. Schnelleres Hochschalten, Click-Signale im Log (ADR 0032)

`AutoShift` wartet unter 100 W vor dem Hochschalten nur 1 s und schaltet über 100 U/min nach 1 s bis zu zwei Gänge. `ClickService` schreibt jedes empfangene Signal mit Typ, Länge und gedrückten Tasten in die Logdatei.

## 52. Leistungsuntergrenze mit Sprung (ADR 0033)

`AutoShift._power_floor_gear` wählt den Gang mit Übersetzung ≈ aktuelle × 100 W / Leistung, höchstens vier Übersetzungen pro Schritt, alle 3 s.

## 53. Zwift Click: zweiten Teil nachverbinden (ADR 0034)

`ClickService._seek` sucht bei einem verbundenen Teil nach dem fehlenden Teil (seit ADR 0043 Pausen 10–60 s, 22 Versuche, gezielter Scan) und meldet ihn mit `RideOn` an. Trennen und Beenden stoppen die Suche.

## 54. Stummer Click-Teil, Gefälle (ADR 0035)

`ClickService._watch_stall` trennt einen Teil, der zwei „+“-Drücke des anderen nicht meldet; die Suche aus ADR 0034 verbindet ihn neu. `LoadLimits.descent_gravity_factor` (0,5) halbiert den Hangabtrieb bergab.

## 55. Click: Neustart des linken Teils (ADR 0036)

`ClickService._refresh` startet Teil `0B` alle 40 s mit `RESET` (`0x18`) neu, findet ihn mit `BleakClickTransport.find` und meldet ihn mit `RideOn` an. Ohne Rückkehr greift `_seek`.

## 56. Automatik: 70 U/min und 10 s (ADR 0037)

`AutoShiftConfig.downshift_below_rpm` = 70, `manual_hold_s` = 10, `anticipate_downshift` = False.

## 57. Schaltkennlinie und Start beim Lostreten (ADR 0038)

`AutoShift._downshift_below` und `_power_floor_from` lesen die Schaltpunkte aus `high_power_downshift_map` und `power_floor_shift_map`. `TrainingEngine._pedal_start` startet eine bereite `ble_gear`-Fahrt nach 2 s Treten ab 40 U/min (`auto_start`, nur aus READY).

## 58. Vorausschau auf das GPX-Profil, früher hochschalten (ADR 0040)

`domain/grade_ahead.grade_change_ahead` liefert die Steigungsänderung am Ende der Vorausschau gegenüber der aktuellen Stelle (seit ADR 0044; Vorausschau `lookahead_for_speed`: 8 s Fahrt, 40–150 m; Schwelle 2 Prozentpunkte, Rampen ab 50 m). `TrainingEngine` gibt sie an `AutoShift.update`/`observe`/`take_over`. Mit Anstieg voraus schaltet `AutoShift` unter 80 U/min ohne Wartezeit leichter (ab 4 Prozentpunkten zwei Gänge). Vorausschauend schwerer schaltet es ab 88 U/min nach 0,5 s bei Trend 2 U/min/s und −5 W/s über 2 s; eine Kuppe voraus ersetzt dabei den Leistungstrend.

## 59. Livekarte in Fahrtrichtung (ADR 0039)

`RouteMap` legt in der Livekarte `mapPane` in `.route-map-rotor` und dreht diese Hülle per CSS um den Trainingspunkt. Die Richtung kommt aus `features/mapBearing.routeBearing` (40 m voraus) und ist auf 9°/s begrenzt (`turnToward`). Die Kachelebene erweitert `_getTiledPixelBounds` auf den Kreis um den Trainingspunkt.

## 60. Nur lokale Bedienung (ADR 0041, #172, #173)

`api/local_guard.LocalOnlyGuard` ersetzt AccessManager und AccessGuard. Der Guard lässt nur Loopback-Adressen mit lokalem `Host` zu, weist fremde Browserherkünfte und Live-Anfragen mit Query ab und setzt `nosniff`, `no-referrer` und `no-store`. `routeride.serve` bindet fest an `127.0.0.1`; `--lan`, `--host`, Zertifikat und Zugangscode entfallen, ebenso `/api/v1/access/*`, `remote.html` und `PhoneRemote`. Im Frontend entfallen `AccessGate`, `accessContext` und die CSRF-Nonce; jeder lokale Bedienschritt ist erlaubt. Die TrainingEngine bleibt einziger Schreiber, der Engine-Lock serialisiert weiter alle Traineraktionen.

`App` prüft `/api/v1/health` beim Start und alle 5 s (`features/backendWatch`). Beim Start oder nach „Erneut verbinden“ reicht ein Fehlschlag, während der Nutzung erst zwei verpasste Prüfungen. Dann erscheint `WindowDialog` „RouteRide-Backend nicht erreichbar“ mit Anleitung, „Erneut verbinden“ und „Schließen“. Die Arbeitsfläche bleibt dabei eingehängt. Nach „Anwendung beenden“ meldet `TrainingPanel` das Ereignis `routeride-application-exited`; danach wird kein Ausfall gemeldet.

`GearControls` zeigt nur noch den Gang; die Tasten „−“/„+“ und `trainingGear` im Frontend entfallen. Der Automatik-Countdown steht in derselben Zeile außerhalb der Live-Region. `POST /api/v1/sessions/{id}/gear` bleibt für den Zwift Click und für Tests.

## 61. Live-Durchschnitte und Zusammenfassung (ADR 0042, #175, #176)

`domain/ride_average.py` integriert in der TrainingEngine die gemessene Leistung zeitgewichtet über laufende Ticks; der Sessionzustand liefert `average_speed_mps` und `average_power_w`. Der lesende Analysepfad ergänzt `distance_m`, `average_speed_mps` und `ascent_m` (positive Höhendifferenzen der Samples). `GET /api/v1/history/{id}/summary.pdf` erzeugt eine PDF-Seite mit `domain/ride_summary.py` (Zeilen, deutsche Zahlen) und `domain/summary_pdf.py` (Standardschriften, keine Abhängigkeit). Kein Schemawechsel, kein Eingriff in Steuerung oder Recorder.

## 62. Funklast des Zwift Click (ADR 0043, #178)

Nach dem Reset des linken Click-Teils verbindet `ClickService._rejoin()` ihn direkt über das bekannte Gerät (`BleakClickTransport.again()`), die gezielte Suche bleibt Rückfall. Die Hintergrundsuche nach einem fehlenden Teil pausiert 10–60 s (`seek_pauses()`) und sucht gezielt nach dem fehlenden Teil. Jeder Scan steht als `click_scan` in der Logdatei. Seit ADR 0047 laufen die Neustarts nur, wenn `ClickService.set_minus_refresh(True)` sie einschaltet (Standard aus, `PUT /api/v1/click/minus-refresh`).

## 63. Vorausschau auf Anstiege, tiefes Zurückschalten, Gang beim Ausrollen (ADR 0044, #180)

`grade_change_ahead` vergleicht die Steigung am Ende der Vorausschau mit der aktuellen; `TrainingEngine` bemisst die Vorausschau mit `lookahead_for_speed` und schreibt den Wert in jeden `ride_tick`. `AutoShift` schaltet unter 55 U/min bei mindestens 100 W bis zu drei Gänge leichter (`deep_downshift_below_rpm`, `deep_max_step`) und wählt beim Ausrollen ab 3 % Steigung `coast_gear` (Gang für 85 U/min bei der aktuellen Geschwindigkeit, nur leichter). Die Engine übergibt dafür Steigung und Radradius.

## 64. Anstiegsregel mit Vorrang, 78-U/min-Regel, Untergrenze nach Fahrleistung (ADR 0045, #182)

`grade_ahead.ClimbMemory` hält eine Anstiegsankündigung, bis die Position das Ende der Vorausschau plus 50 m überschritten hat. `TrainingEngine` gibt den gehaltenen Wert an `AutoShift`. In `AutoShift._demand` folgt die Anstiegsregel direkt auf das Hochschalten über 92 U/min. Danach kommen die normale Schwelle und die 78-U/min-Regel (`sustained_downshift_below_rpm`, `sustained_dwell_s`). `AutoShift.power_floor_w` ist die zeitgewichtete Untergrenze aus den letzten 120 s; `reset()` behält sie. `hunt_lockout_s` sperrt Untergrenze und 78-U/min-Regel gegenseitig. Die Zurückhaltung über 250 W gilt nur beim Hochschalten.


## 65. Letzte Fahrt fortsetzen (ADR 0048)

`domain/route_resume` schneidet das Segment (`trim_segment`) und die Originalfahrt (`trim_original`) an der Fortsetzungsposition ab; die Reststrecke beginnt bei 0 m. `resume_point` berechnet aus der letzten Historienzeile die Position auf der ganzen Strecke (`start_offset_m + distance_m`). `GET /api/v1/history/resume` liefert sie, `POST /api/v1/sessions/from-route` nimmt `start_offset_m` an. `SessionManager.create` übergibt den Wert an `TrainingEngine.configure_start_offset`; er steht im Sessionzustand und in den Historienmetadaten.

## 66. Ortsschilder (ADR 0049, #194)

`frontend/src/features/placeSigns.ts` baut die Overpass-Abfrage aus einem 0,1°-Raster entlang der Strecke (`placeQuery`), prüft die Antwort (`parsePlaces`) und bestimmt die Ortseinfahrten (`placeEntries`, Fläche oder Umkreis je Ortsgröße, 300 m Wiedereinfahrtsabstand). `api/places.ts` sendet die Abfrage ohne Referrer und Cookies und hält die Antwort für die Programmlaufzeit. `usePlaceSigns.ts` lädt einmal je Trainingsprofil und zeigt nach `crossedEntry` zwischen zwei frischen Positionen das Schild für `SIGN_VISIBLE_MS` (10 s). `RouteMap` zeichnet `PlaceSign` außerhalb des drehenden Kartenbereichs links neben dem Trainingspunkt. Backend, Engine und Sessionzustand bleiben unverändert.

## 67. Ortsdaten über das Backend (ADR 0050)

`application/places.PlaceLookup` baut aus `PlaceArea` (geprüfte 0,1°-Rechtecke, Startzellenmitte) die Overpass-Abfrage, fragt nacheinander die Server aus `DEFAULT_ENDPOINTS` (oder `ROUTERIDE_OVERPASS_URLS`) mit eigener Kennung und hält Antworten unter `<Datenordner>/places/`. `GET /api/v1/places` liefert die Elemente oder 503 `place_service_unavailable` mit dem Ergebnis je Server. Das Frontend sendet nur `placeArea(profile)`; Prüfung und Auswertung der Antwort bleiben in `placeSigns.ts`.

## 68. Ortsschilder im Protokoll (ADR 0053, #219)

`usePlaceSigns.ts` meldet über `reportPlaceSignEvent` (`api/places.ts`) an `POST /api/v1/places/events`: geladene Ortsdaten mit Einfahrten in Streckenmetern, gescheiterten Abruf, angezeigtes Schild und verpasste Einfahrt mit Grund (`jump`, `stale`, `data_late`; `passedEntries` in `placeSigns.ts`). `api/places.PlaceSignEvent` prüft feste Ereignisse, Pflichtfelder und Grenzen; `DiagnosticTrace` schreibt sie als `place_sign_*` in die Logdatei. Keine Ortsnamen, keine Koordinaten; Session, Engine und Trainer bleiben unberührt.

## 69. Node.js 24 LTS als Baseline (ADR 0054, #221)

Node.js baut nur die Oberfläche; das MSI liefert `frontend/dist` und ein eingebettetes Python, kein Node.js. Freigegeben sind Node 24 ab 24.24.0 (Baseline, `.node-version`) und Node 26 ab 26.8.1 (#81), gleich in npm-Engines, `scripts/start.py` und `installer/windows/build.ps1`. Workflows bauen mit `setup-node@v7` und `24.x` (`check-latest`), alle Actions laufen auf der Node-24-Laufzeit. `scripts/check_desktop_start.py` fährt nach dem Start eine kurze MockTrainer-Strecke, auch für das installierte MSI.

## 70. Wegweiser (ADR 0055, #223)

`PlaceArea.signpost_query()` fragt Straßen mit `destination`, `destination:forward` oder `destination:backward` in denselben 0,1°-Rechtecken ab; `PlaceLookup.lookup(area, "signposts")` nutzt Ausweichserver und Zwischenspeicher der Ortsdaten, `GET /api/v1/signposts` liefert die Elemente. `features/signposts.ts` prüft die Antwort (`parseSignposts`) und findet die Kreuzungen, an denen die Strecke der beschilderten Straße folgt (`signpostEntries`, Pfeil aus der Richtungsänderung, 2 km ohne Wiederholung). `usePlaceSigns.ts` lädt und zeigt Ortsschilder und Wegweiser mit denselben Hooks; `SignpostSign` steht 100 m vor der Kreuzung für 10 s über dem Ortsschild. Protokoll als `signpost_*` über `POST /api/v1/places/events` mit `kind=signpost`.

## 71. Ortsschilder und Wegweiser offline (ADR 0056, #225)

`scripts/osm/build_offline_osm.py` filtert mit `osmium` Orte und Straßen mit Zielangaben aus den Geofabrik-Auszügen für Deutschland und Frankreich und schreibt `routeride-osm.sqlite3` (je Art und 0,1°-Zelle ein zlib-Block mit Overpass-Elementen, dazu `coverage` und `meta`). Gemeinsame, reine Logik in `domain/offline_osm.py` (Zellen, Umformung, Lochfüllung). Der Workflow `osm-data.yml` baut die Datei monatlich, `build.ps1 -OsmData` legt sie ins MSI (`osm\`), `start.py` übergibt sie mit `--osm-data`. `PlaceLookup.lookup()` fragt zuerst `OfflineOsm` (`application/offline_osm.py`), wenn alle Zellen abgedeckt sind, sonst die Overpass-Server. `useRouteEntries` lädt nach einem Fehlschlag selbst erneut (30 s, 1, 2, dann 5 min).

## 72. WLAN-Transport (ADR 0061, #256)

`adapters/dircon_transport.py` (`DirconTransport`) erfüllt `GattTransport` wie `BleakGearTransport`; `FTMSTrainer`, Lastmodell und Engine kennen den Unterschied nicht. `require_bounded_control` in `ftms_transport.py` begrenzt die Steuerbefehle für beide. `adapters/dircon_codec.py` enthält nur das Nachrichtenformat, `adapters/mdns.py` die einmalige DNS-SD-Suche. Trainerquelle `wifi_gear`; `GEAR_CONTROL_TYPES` fasst die Quellen mit gangabhängiger Last zusammen. `POST /api/v1/trainers/scan` nimmt dafür `address` an. Die Oberfläche speichert Verbindungsart und Adresse im Browser (`features/trainerConnection.ts`).

## 73. Wachhalten, Kurvenzoom, Fahrttaste (ADR 0058–0060, #258–#261)

`application/keep_awake.py` folgt den Zustandswechseln der Engine und ruft einen `PowerGuard` (`adapters/power_guard.py`: Windows, macOS); nur `serve.py` übergibt den echten, Tests und Entwicklungsstart nutzen keinen. `domain/tight_curves.py` liefert enge Kurven im Sessionprofil, `features/curveZoom.ts` leitet daraus die Zoomstufe ab. `features/primaryControl.ts` bestimmt Beschriftung und Aktion der Fahrttaste aus dem Sessionzustand.
