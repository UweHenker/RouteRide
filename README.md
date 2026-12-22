# RouteRide

Lokale Indoor-Cycling-Anwendung für Windows 11. Eigene Garmin-GPX-Strecken sollen mit einem Wahoo KICKR CORE 2 nachfahrbar werden – ohne Trainingsabonnement.

## Stand
RR-01: FastAPI-Backend und React/TypeScript-Oberfläche mit Verbindungsprüfung. RR-02: asynchroner Trainervertrag und deterministischer MockTrainer mit CLI-Beispiel. Die Oberfläche bietet jetzt eine bedienbare Mock-Demo (entfernt, ADR 0024) mit Messwerten, Steigung, Stop und simuliertem Verbindungsabbruch. GPX-Training wird im eigenen Trainingsbereich bereitgestellt. Das CLI-Beispiel bleibt in [MOCK_TRAINER.md](docs/MOCK_TRAINER.md) beschrieben. Start und Tests greifen auf keine Hardware zu. Hardwarekompatibilität ist nicht validiert. RR-07 ergänzt den [FTMS-Spike mit Fake-Transport](docs/FTMS_SPIKE.md); Beispiel: `python -m routeride.ftms_demo` im Backend.

RR-03 ergänzt einen [sichtbaren GPX-Import](docs/GPX_IMPORT.md): Datei auswählen, Tracks/Segmente/Punkte prüfen und fehlende Höhen sehen. RR-04 ergänzt das [Streckenprofil](docs/ROUTE_PROFILE.md) mit Distanz, Höhengewinn, geglätteter Höhenkurve und auswählbaren Profilpunkten samt Steigung. RR-10 ergänzt die [lokale Streckenbibliothek mit Mac-Startanleitung](docs/ROUTE_LIBRARY.md): ausdrücklich speichern, nach Neustart auswählen und ohne erneuten Upload trainieren; bestätigtes Löschen mit Schutz aktiver Trainingsstrecken. Original-GPX und Vergleichszeitstempel bleiben erhalten.

RR-05 ergänzt die [deterministische Fahrphysik](docs/PHYSICS.md). Leistung, Steigung, Masse und Wind verändern virtuelle Geschwindigkeit und Distanz. CLI: `python -m routeride.physics_demo`. Das Rechenbeispiel bleibt unabhängig vom GPX-Training.

RR-06 ergänzt [GPX-Training mit MockTrainer](docs/TRAINING.md): Segment wählen, vorbereiten, starten, pausieren, fortsetzen und bis zum Ziel fahren. Nur Mock-Hardware und jeweils ein Segment; Die aktive Session bleibt im Speicher; gestartete Fahrten werden zusätzlich in der [Trainingshistorie](docs/TRAINING_HISTORY.md) gespeichert. CLI: `python -m routeride.training_demo`.

RR-09 ergänzt das [Live-Dashboard](docs/LIVE_DASHBOARD.md): laufende Position im Höhenprofil, Leistung/Kadenz, getrennte virtuelle und Trainer-Geschwindigkeit, Steigung, Höhe und Messwertalter. Zustände kommen über einen lesenden Live-Stream; bei Unterbrechung sind Daten sichtbar veraltet. Die Mock-Session und ihr Profil lassen sich nach Browserneuladen wieder anzeigen.

RR-LIVE-MAP ergänzt [gemeinsame Trainingskarte und Höhenprofil](docs/LIVE_ROUTE_COMPARISON.md): Kreis zeigt das aktuelle Training, Raute die Originalfahrt anhand ihrer GPX-Zeitstempel bei gleicher aktiver Trainingszeit. Bei fehlenden/ungeeigneten Zeiten gibt es einen Hinweis statt eines erfundenen Vergleichspunkts. Die manuelle Importvorschau klappt während des Trainings ein.

RouteRide ist nur auf dem eigenen PC erreichbar; LAN- und iPhone-Zugriff (RR-12, #85) sind mit [ADR 0041](docs/adr/0041-nur-lokale-bedienung.md) entfallen. VS-03/05 ergänzen [24 konfigurierbare virtuelle Gänge und UI-Gangwahl](docs/GEAR_UI.md). Der optionale [Mock-Lastmodus](docs/MOCK_LOAD.md) ergänzt gangabhängige Sollwerte ohne reale Hardwarefreigabe. [Aktuellen Stand starten](docs/START.md).

RR-CONFIG ergänzt [persönliche Trainingseinstellungen](docs/TRAINING_SETTINGS.md): Fahrer-/Fahrradgewicht, Rollwiderstand und Steigungsfaktor lokal speichern und je Training fest übernehmen. SQLite-Upgrade/Backup und Feature-Start sind dort beschrieben.

RR-14 ergänzt [Trainingshistorie und CSV-Export](docs/TRAINING_HISTORY.md): gestartete Fahrten und Messwerte lokal speichern, nach Neustart ansehen, Leistungs-/Kadenz-/Geschwindigkeitsverläufe und vollständigen CSV-Download öffnen. Pausen/Fehlwerte bleiben nachvollziehbar, Abbrüche werden markiert, keine automatische Wiederaufnahme. Schema-4-Upgrade vorher sichern oder separaten Testdatenordner verwenden.

RR-UI ergänzt die [Oberfläche für 1920 × 1080](docs/USER_INTERFACE.md): Menü, getrenntes Einstellungsfenster, gleich große Karte/Profil, acht große Werte und explizites Speichern/Anwendungsende. Nutzerpräzisierung #51 ergänzt Rundungen, größere flexible Streckenfenster, Werte unten und grüne/rote Trainingspunkte im Vergleich zur gelben Originalfahrt. Die Live-Karte folgt ab #53 dem Trainingspunkt in der Mitte und erhält die Zoomstufe bei Positions-/Größenänderungen. Freies Verschieben bleibt in der manuellen Importvorschau möglich. #59 lädt OpenStreetMap automatisch, startet Karten mit 500 m in der Maßstabsleiste und stellt den Abstandstrend mit kräftigen ausgefüllten Pfeilen dar. #55 ergänzt im Abstandsfeld einen Trendpfeil: Grün ↑ bei Aufholen/Vorsprungsausbau, Rot ↓ bei Zurückfallen/Vorsprungsverlust, Grau → bei unverändertem Abstand. Historie, Gangwahl und Offlinebetrieb bleiben erhalten.

RR-BLE (#57) ergänzt [Trainerquellen und Bluetooth-Telemetrie](docs/BLUETOOTH_TELEMETRY.md): explizite Suche/Auswahl, lesende Messwerte als GPX-Quelle und ein gekennzeichneter Bluetooth-Testtrainer ohne Hardware. MockTrainer bleibt Standard. Echte Suche benötigt die optionale Bleak-Installation und `--bluetooth`; es werden keine physischen Last-/Start-/Stopbefehle gesendet. Historie/CSV unterscheiden die Quellen. Reale Geräte-/Cog-/Click-Abnahme bleibt offen.

RR-13 ergänzt die [reproduzierbare Software-Abnahme](docs/MVP_ACCEPTANCE.md): vollständige synthetische GPX-Fahrt mit Bibliothek, Mock-Gangwahl, Pause/Reload, automatischem Zielabschluss, Historie und CSV. App-Neustart und Fehlerfälle werden separat integriert geprüft; Windows-CI stellt einen HTML-Bericht mit synthetischen Exportdaten bereit. Reale Trainer-/Cog-/Tablet-Abnahme bleibt offen.

RR-16 ergänzt [FIT-Import/Export](docs/FIT.md): FIT-Aktivitäten/-Strecken neben GPX einlesen, lokal speichern und trainieren; abgeschlossene Fahrten als unabhängig geprüfte FIT-Activity herunterladen. Neue Historien speichern virtuelle Koordinaten; ältere bleiben ohne Migration nutzbar. Nutzerpräzisierungen entfernen den Live-Zentrierbutton und Messpunktkreise im Höhenprofil; die weich gezeichnete Linie erhält Höhen und Fahrphysik.

Das [Performance Cockpit](docs/COCKPIT.md) (#202–#208, [ADR 0051](docs/adr/0051-performance-cockpit.md)) ersetzt die Trainingsansicht: helles und dunkles Design, Kartenfokus, Vergleich mit der Originalfahrt, 1-km-Höhenvorschau und Steuerleiste am unteren Rand. Nur Darstellung; Trainerlast und Fahrphysik bleiben unverändert.

RR-MOCK-INPUT (#63) ergänzt [regelbare Mock-Leistung/Kadenz](docs/MOCK_INPUTS.md) im eigenen Menüfenster: Anfahren, Ausrollen und Aufholen ohne Trainer. Änderungen wirken über den regulären Telemetrietakt; Pause/Quellen-/Controllerregeln bleiben. Drei Hauptdistanzen zeigen eine, der Abstand zwei Nachkommastellen; Rechen- und Exportgenauigkeit bleibt erhalten.

## Voraussetzungen und Installation
Windows 11, Git, **Python 3.12** (mit Python Launcher) und **Node.js 24 LTS ab 24.24.0 oder Node.js 26 ab 26.8.1** inklusive npm. Node 24 ist die Baseline (`.node-version`); Node 26 wird zusätzlich unterstützt. Node 22 und andere Hauptversionen sind nicht freigegeben. Node.js wird nur zum Bauen der Oberfläche gebraucht; das installierte MSI-Programm kommt ohne Node.js aus. [Versionsprüfung und Tests](docs/NODE_SUPPORT.md). In PowerShell:

```powershell
git clone https://github.com/UweHenker/RouteRide.git
cd RouteRide
py -3.12 -m venv .venv
```

Das Backend aus seinem Verzeichnis installieren, da der Lockfile das lokale Paket enthält:

```powershell
cd backend
..\.venv\Scripts\python.exe -m pip install -r requirements.lock
cd ../frontend
npm ci
cd ..
```

Aktuellen Entwicklungsstand vor dem Merge ausprobieren sowie Mac-Start: [Aktuelle Startanleitung für Mac und Windows](docs/START.md). main enthält die bereits freigegebenen Änderungen.

## Start
Zwei PowerShell-Fenster im Repository öffnen; keine Aktivierung der venv nötig.

Backend:
```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn routeride.main:app --host 127.0.0.1 --port 8000
```

Frontend:
```powershell
cd frontend
npm run dev
```

http://127.0.0.1:5173 öffnen. Ist das Backend nicht erreichbar, erscheint ein Dialog mit Anleitung zum Neustart. API: http://127.0.0.1:8000/api/v1/health liefert `{"status":"ok"}`; API-Dokumentation: http://127.0.0.1:8000/docs. Health ist ausschließlich Liveness, keine Hardwarebereitschaft. Stop jeweils mit Strg+C. Bei belegten Ports den vorhandenen Prozess beenden; Port 5173 ist bewusst strikt.

Der Entwicklungsstart bindet nur an Loopback; Zugriffe von anderen Rechnern werden abgewiesen ([ADR 0041](docs/adr/0041-nur-lokale-bedienung.md)). Der Vite-Proxy stellt die gemeinsame Origin im Entwicklungsbetrieb her; gemeinsame Auslieferung ist über `routeride.serve` verfügbar. `npm run build` erzeugt `frontend/dist`. Danach startet im Backend `python -m routeride.serve` Oberfläche und API gemeinsam lokal auf Port 8000; für diesen Ein-Server-Start ist der Vite-Server nicht nötig. [Mac-/Windows-Start](docs/START.md).

## Qualitätssicherung
```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\python.exe -m ruff check .
cd ../frontend
npm run typecheck
npm run lint
npm test
npm run build
npx playwright install chromium
# Projekt-venv für die von Playwright gestartete API verwenden:
$env:Path = "$((Resolve-Path ../.venv/Scripts).Path);$env:Path"
npm run test:e2e
```

E2E startet Backend und Frontend selbst; Ports 8000/5173 müssen frei sein. Nur lokale HTTP-Kommunikation, kein BLE. Tests decken Health-Vertrag, Fehlerantworten, UI-Laden, Wiederholen und echte Frontend/API-Verbindung ab. Windows-CI verwendet Python 3.12 und prüft getrennt Node 24.x (neuester Stand) und 26.8.1.

## Abhängigkeiten
FastAPI/Pydantic: typisierter API-Vertrag; Uvicorn: lokaler ASGI-Server; exakt gepinntes websockets 17.4: WebSocket-Protokollunterstützung für den Live-Datenstrom. pytest/httpx und Ruff: Backendtests/Lint. React/TypeScript/Vite: UI und lokaler Proxy. `@fontsource-variable/inter`: Schrift Inter (SIL OFL 1.1) lokal ausgeliefert, damit sie offline verfügbar ist (#229). Vitest/Testing Library/jsdom: Komponententests; ESLint: statische Prüfung; Playwright: Browserintegration. Python-Abhängigkeiten in `backend/requirements.lock`, npm-Abhängigkeiten in `frontend/package-lock.json` fixiert. Updates bewusst auf einem Branch prüfen.

## Dokumentation und Arbeitsprozess
- [Lastenheft](docs/LASTENHEFT.md)
- [Architektur](docs/ARCHITECTURE.md)
- [Backlog](docs/BACKLOG.md)
- [Entwicklungsanweisungen](AGENTS.md)
- [Zentraler Arbeitsplan](https://github.com/UweHenker/RouteRide/issues/1)

Planung und Arbeitsprotokoll stehen in GitHub Issues. Implementierung und Qualitätssicherung übernimmt ChatGPT; OpenCode ist nicht erforderlich. Änderungen über Feature-Branch und Pull Request; Merge erst nach Freigabe.

## Dependency-Updates
Python 3.12 beibehalten; Node 24 als Baseline und Node 26 als zusätzliche unterstützte Linie prüfen. Direkte Versionen in `pyproject.toml`, `requirements.in` bzw. `package.json` bewusst ändern; Lockfiles danach regenerieren:

```powershell
cd backend
..\.venv\Scripts\python.exe -m pip install pip==24.3.1 pip-tools==7.4.1
..\.venv\Scripts\python.exe -m piptools compile --upgrade --resolver=backtracking --output-file=requirements.lock requirements.in
# Absoluten editable-Pfad vor dem Commit portabel machen:
(Get-Content requirements.lock) -replace '^-e file:.*$', '-e .' | Set-Content -Encoding utf8 requirements.lock
cd ../frontend
npm install --package-lock-only
npm audit --audit-level=moderate
```

Danach alle Qualitätsprüfungen ausführen und beide Lockfiles mit dem Dependency-Update committen. TypeScript 6.0 ist mit dem festgelegten Linter kompatibel; ein Wechsel auf TypeScript 7 erfordert eine neue Kompatibilitätsprüfung.

## GPX-Karte neben dem Höhenprofil (RR-MAP)
Nach dem GPX-Import erscheinen Streckenkarte und Höhenprofil gemeinsam. Der Profilregler markiert denselben GPS-Punkt auf der Karte. OpenStreetMap lädt Straßen und Ortsnamen automatisch; Streckenlinie und Profil bleiben auch ohne verfügbare Kacheln sichtbar. Neue Karten starten mit 500 m in der Maßstabsleiste. Karte verschieben, zoomen und mit „Gesamte Strecke“ zurücksetzen. [Anleitung und Datenschutz](docs/MAP.md), [Issue #34](https://github.com/UweHenker/RouteRide/issues/34). Beispiel: `fixtures/gpx/synthetic-map.gpx` (künstliche Koordinaten, keine Fahrtroute).

RR-DIAG (#65) ergänzt die [Trainerdiagnose mit technischem Bericht](docs/TRAINER_DIAGNOSTICS.md) unter **Einstellungen → Trainerdiagnose und Bericht**. Vorhandene Daten werden gelesen, keine neue Hardwareverbindung ausgelöst.

RR-START (#66): Nach einmaliger Einrichtung startet **RouteRide.command** (Mac) bzw. **RouteRide.cmd** (Windows) Oberfläche und API gemeinsam. [Doppelklick-Start](docs/DESKTOP_START.md).

RR-BACKUP (#67): [Datensicherung und Wiederherstellung](docs/DATA_BACKUP.md) in den Einstellungen: gesamte Bibliothek/Settings/Historie sichern, prüfen und ausdrücklich ersetzen; automatischer vorheriger Stand.

RR-METRICS (#68): [Dritte Wertespalte](docs/EXTRA_METRICS.md) mit Kadenz, Leistung, optionaler FTMS-Herzfrequenz und ausdrücklich geschätzter Originalleistung. Puls bleibt bei fehlenden/veralteten Daten unbekannt; keine zusätzliche Sensorsuche.

RR-ANALYSIS (#73) ergänzt die [Trainingsbilanz](docs/TRAINING_ANALYSIS.md) nach Trainingsende und in der Historie: zeitgewichtete Leistung/Kadenz/Puls, Maximalpuls, erfasste mechanische Arbeit und Herzfrequenzverlauf mit sichtbarer Zeitabdeckung. Keine zusätzliche Sensorverbindung.

RR-FIRST-RIDE (#79): Bluetoothauswahl beim Doppelklickstart. Der damalige Trainer-Ersttest ist mit ADR 0021 entfallen.

## iPhone-Fernsteuerung (#85) – entfallen
Mit #172 und [ADR 0041](docs/adr/0041-nur-lokale-bedienung.md) entfernt; RouteRide wird nur noch am PC bedient.

## Windows-MSI (#87)

[Installation mit Ordnerauswahl, Start und Windows-Build](docs/WINDOWS_MSI.md).


Virtuelle Gangwahl mit realen FTMS-Leistungsbefehlen: [Bedienung und aktueller Abnahmestand](docs/FTMS_GEAR_LOAD.md). Expliziter Modus, Capability-Prüfung, zunächst maximal 100 W. Physische KICKR-Validierung bleibt offen.

## Echte Streckenfahrt (ADR 0021)

Echte Strecken werden im Modus **Virtuelle Schaltung mit Trainerlast** gefahren (FTMS-Sollleistung, geeignet für Zwift Cog). Die früheren Test- und Abnahmefunktionen (Trainer-Ersttest, geführter Test, Leistungsstufentest, eigenständiger KICKR-Leistungstest und Wahoo-Bluetooth-Test) sind entfernt. Für Verbindungsprobleme dient **Einstellungen → Trainerdiagnose und Bericht** ([ADR 0024](docs/adr/0024-werkzeuge-entfernt.md)). Hintergrund: [ADR 0021](docs/adr/0021-echte-streckenfahrt.md), [Laborbefund](docs/KICKR_FTMS_PYTHON_LAB.md).

Geschaltet wird über „+“/„−“ auf dem Bildschirm oder mit dem **Zwift Click** (Trainereinstellungen → „Zwift Click verbinden“, ohne Zwift-App). Hintergrund: [ADR 0022](docs/adr/0022-zwift-click-gangwechsel.md), [Click-Befund](docs/ZWIFT_CLICK_LAB.md). Jede Fahrt startet in der **Automatik**: RouteRide wählt den Gang nach Leistung (ca. 100 W) und Trittfrequenz (höchstens 90 U/min). Selbst schalten übersteuert sie; nach 15 s ohne Schalten übernimmt sie wieder und wählt sofort den passenden Gang ([ADR 0023](docs/adr/0023-automatikgetriebe.md)).

Fahrkomfort: Die Automatik hält ca. 100 W bei höchstens 90 U/min ([ADR 0023](docs/adr/0023-automatikgetriebe.md)). Einstellungen enthalten nur noch Gewichte, Datensicherung und Diagnose; beim Start verbindet RouteRide Trainer und Zwift Click und öffnet den Import, eine Abschnittswahl gibt es nicht mehr ([ADR 0025](docs/adr/0025-einstellungen-und-startablauf.md)).

Der Hauptscreen zeigt für Trainer und Zwift Click nur noch eine Statuszeile; die Trainereinstellung steht unter Einstellungen ([ADR 0026](docs/adr/0026-trainerstatus.md)).

Die virtuelle Schaltung entspricht dem eigenen Rad: 30 Gänge (26/36/48 × 11–36), Start in Gang 10 ([ADR 0027](docs/adr/0027-schaltung-30-gaenge.md)).
