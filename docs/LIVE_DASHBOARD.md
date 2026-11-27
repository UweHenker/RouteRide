# RR-09 – Live-Dashboard

[Issue #10](https://github.com/UweHenker/RouteRide/issues/10): Die aktive Mock-Session zeigt jetzt ihr eigenes Höhenprofil mit laufender Position, Leistung, Kadenz, virtuelle und Trainer-Geschwindigkeit, Höhe, Strecken-/bestätigte Mock-Steigung, gefahrene und verbleibende Distanz, Trainingszeit und Messwertalter.

## Windows: vor dem Merge ausprobieren

Python 3.12, Node 22 ab 22.22.2 und bestehendes Repository/venv gemäß README. Alte Server mit Strg+C beenden. PowerShell 1 (bei abweichendem Projektordner den Pfad anpassen):

```powershell
cd C:\Users\indamed\src\RouteRide
git fetch origin
git switch feat/rr-09-live-dashboard
git pull --ff-only
cd backend
..\.venv\Scripts\python.exe -m pip install -r requirements.lock
..\.venv\Scripts\python.exe -m uvicorn routeride.main:app --host 127.0.0.1 --port 8000
```

PowerShell 2:

```powershell
cd C:\Users\indamed\src\RouteRide\frontend
npm ci
npm run dev
```

## Mac: vor dem Merge ausprobieren

Im vorhandenen Repository:

```sh
cd ~/src/RouteRide
git fetch origin
git switch feat/rr-09-live-dashboard
git pull --ff-only
cd backend
../.venv/bin/python -m pip install -r requirements.lock
../.venv/bin/python -m uvicorn routeride.main:app --host 127.0.0.1 --port 8000
```

Zweites Terminal:

```sh
cd ~/src/RouteRide/frontend
export PATH="$(brew --prefix node@22)/bin:$PATH"
npm ci
npm run dev
```

Nach freigegebenem Merge kann auf `main` gewechselt und mit `git pull --ff-only` aktualisiert werden. Die zusätzliche Python-Abhängigkeit `websockets==17.4` ist für den Live-Datenstrom erforderlich; deshalb Backend-Abhängigkeiten ebenfalls installieren.

## Bedienung und sichtbare Grenzen

1. [RouteRide öffnen](http://127.0.0.1:5173). `fixtures/gpx/synthetic-training.gpx` einlesen (künstliche 100-m-Teststrecke, keine persönliche Route).
2. Einen vollständig auswertbaren GPX-Abschnitt wählen und „Mock-Training vorbereiten“. Auf frische Messwerte warten, dann „Training starten“.
3. Im Trainingsbereich zeigt Gold die aktuelle Position im Höhenprofil. Dieser Marker läuft automatisch mit. Der Regler an der oberen Importkarte/-kurve bleibt eine unabhängige manuelle Vorschau; Karte und blauer Originalfahrtvergleich sind inzwischen in RR-LIVE-MAP (#37) ergänzt; siehe [LIVE_ROUTE_COMPARISON.md](LIVE_ROUTE_COMPARISON.md).
4. „Pause“ hält Distanz und Trainingszeit an; „Fortsetzen“ erfordert eine ausdrückliche Aktion und frische Leistung. „Training beenden“ beendet die Session. `synthetic-training-short.gpx` erreicht das Ziel schneller.
5. Nach Browser-Neuladen erscheinen aktive Session und ihr Profil wieder, ohne erneuten Upload. Das Serverneustarten verwirft beide weiterhin. Ein neu importiertes File ersetzt keine laufende Session.

Mock-Leistung 150 W und Beispielmasse 85 kg bleiben unverändert. Die Trainer-Geschwindigkeit ist ein unabhängiger simulierter Sensorwert; nur die virtuelle Geschwindigkeit bestimmt den Streckenfortschritt. Bei Pause können Mock-Sensormesswerte weiter eintreffen. Null Watt bleibt 0 W, fehlende/veraltete Werte heißen „Unbekannt“. Messwertalter läuft zwischen Servermeldungen lokal weiter. Kein echter Trainer und keine Hardwarekompatibilität validiert.

Bei unterbrochenem oder 5 s lang stummem Datenstrom werden Zustand/Zahlen als veraltet markiert, Fortschrittsbalken und aktueller Profilmarker ausgeblendet. Start/Fortsetzen bleiben gesperrt; Pause/Beenden dürfen weiter versucht werden. Das Training kann im Backend weiterlaufen. Der Browser verbindet nach 2 s erneut; das aktualisiert nur die Anzeige und sendet keine Trainingsaktion. Ein Backendfehler kann REST-Aktionen ebenfalls verhindern; ihre Fehlermeldung wird angezeigt.

## Datenvertrag und Ablauf

- `WS /api/v1/live`: sofortiger vollständiger Zustand, danach etwa jede Sekunde. `version=1`, `type="session"`, aufsteigende `sequence` pro Verbindung, `session=null` oder derselbe validierte Sessionvertrag wie REST. Kein Event-Replay; Zustandsereignisse bleiben im vorhandenen begrenzten Fenster.
- Sessionergänzungen: `elevation_m` (geglättete Höhe), `trainer_speed_mps` (nullable Sensorwert), `sample_timeout_s`. SI-Einheiten im Vertrag; Umrechnung im Browser.
- `GET /api/v1/sessions/{id}/profile`: genau das vorbereitete Segment, lokale Distanz ab 0, ursprüngliche Track-/Segmentindizes; maximal 2.000 Vorschaupunkte mit sichtbarem Reduktionshinweis. Live-Distanz/-Höhe stammen aus dem vollständigen Profil, unabhängig von dieser Zeichnungsreduktion. Kein künstliches Verbinden von Segmenten.
- Stream liest nur Snapshots; eigene Clients starten weder zusätzliche Telemetrieleser noch Trainingsschritte. Steuerkommandos bleiben REST mit serialisiertem Engine-Lock. Vor einem eigenen Kommando wird die alte Verbindung geschlossen, danach eine neue geöffnet; späte alte Daten werden verworfen. Ein einmaliger REST-Startwert darf kein neueres Live-Frame überschreiben.
- Nicht unterstützte Frames, falsche Reihenfolge und zu große Nutzlasten führen im Client zu Veraltet/Reconnect. Langsame Server-Sends und Schließen sind auf je 3 s begrenzt; keine unbegrenzte ausgehende Queue. Disconnect räumt die wartende Receive-Task auf.
- Der Stream akzeptiert ausschließlich lokale HTTP(S)-Browser-Origins (localhost, 127.0.0.1, ::1) und keine Client-Kommandos. Fehlender/fremder Origin oder Clientnachricht: Schließen mit 1008. Das ersetzt keine Authentisierung und gibt keinen LAN-Modus frei (RR-12). Server und Vite bleiben an Loopback gebunden.

## Prüfung

Backendtests prüfen leeren/versionierten Stream, erlaubte/fremde Origins, mehrere rein lesende Clients, Pause/Reconnect ohne Fortschritt, begrenztes Sessionprofil und langsame Clients/Cleanup. Frontendtests prüfen Vertrag/Version/Reihenfolge, Watchdog/Reconnect/alte Sockets, späte REST-Antworten, Kommandorennen, Null/Unbekannt/Datenalter und Profilnachladen. Playwright prüft echte WebSocket-Kommunikation über Vite/API, Profilbewegung, Pause, Reload, schmale Ansichten und einen absichtlich stummen Stream. OSM-Aufrufe bleiben in Kartentests abgefangen. E2E läuft seriell, weil der Mock-Server bewusst genau eine Session hält.

Prüfbefehle im README: pytest, Ruff; Typecheck, ESLint, Vitest, Produktionsbuild, npm audit und Playwright. Sämtliche Hardwaretests bleiben ausgeschlossen. Die Windows-CI ist der vollständige plattformbezogene Nachweis; ein nativer Mac-Lauf wird dadurch nicht behauptet.

## Quellen

- [Architektur §19](ARCHITECTURE.md), [RR-06 Trainingsmodell](TRAINING.md)
- [FastAPI WebSockets](https://fastapi.tiangolo.com/advanced/websockets/)
- [Uvicorn Protokolleinstellungen](https://uvicorn.dev/settings/)
- [websockets 17.4 / BSD-3-Clause](https://pypi.org/project/websockets/17.4/)
- [Vite WebSocket-Proxy](https://vite.dev/config/server-options.html#server-proxy)
- [Playwright WebSocketRoute](https://playwright.dev/docs/api/class-websocketroute)
