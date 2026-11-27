# Live-Karte, Höhenprofil und blaue Originalfahrt

[Issue #37](https://github.com/UweHenker/RouteRide/issues/37) verbindet die Trainingskarte mit dem Live-Höhenprofil und ergänzt den Originalfahrtvergleich aus RR-15. Im Trainingsbereich stehen beide Ansichten gemeinsam direkt bei der Steuerung.

## Was die Punkte bedeuten

- **Gold:** Dein aktuelles Mock-Training. Position, Distanz und geglättete Höhe stammen aus der vollständigen serverseitigen Berechnung.
- **Blau:** die aufgezeichnete Originalfahrt in der GPX-Datei, verglichen bei derselben aktiven Trainingszeit. Die Originalfahrt beginnt am ersten Zeitstempel des gewählten Segments bei 0 s.
- Grün/Rot bleiben Start/Ziel. Überlagern sich Gold und Blau, ist Gold der größere Ring und Blau der ausgefüllte Mittelpunkt.

Beispiel: Nach 30 s aktiver Trainingszeit zeigt Blau, wo die Originalfahrt 30 s nach dem ersten Zeitstempel dieses Segments war. Es ist keine aktuelle GPS-Ortung und kein Vergleich zur heutigen Uhrzeit. Die aufgezeichnete Fahrt ist eine Referenz aus GPX-Punkten, keine exakte Rekonstruktion jeder Bewegung zwischen zwei Messpunkten.

## Ausprobieren unter Windows

Vorhandenes Repository/venv, Python 3.12 und Node 22 gemäß README. Laufende Server vorher mit Strg+C beenden. Vor dem Merge in PowerShell 1:

```powershell
cd C:\Users\indamed\src\RouteRide
git fetch origin
git switch feat/live-route-comparison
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

## Ausprobieren auf dem Mac

Erstes Terminal:

```sh
cd ~/src/RouteRide
git fetch origin
git switch feat/live-route-comparison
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

Beide Server müssen den gleichen neuen Stand verwenden; danach die Browserseite neu laden. Nach freigegebenem Merge kann auf `main` gewechselt und aktualisiert werden.

## Bedienung und Randfälle

1. [RouteRide öffnen](http://127.0.0.1:5173). `fixtures/gpx/synthetic-original-ride.gpx` importieren. Die künstliche ca. 100-m-Strecke enthält 10 s Originalzeit und einen zweisekündigen Originalstopp, keine persönliche Fahrtroute.
2. Im GPX-Trainingsbereich vorbereiten, auf frische Werte warten und starten. Die manuelle Importvorschau oben klappt ein. Karte und Höhenprofil im Trainingsbereich aktualisieren Gold und Blau gemeinsam.
3. Zoomen oder verschieben, optional „OpenStreetMap laden“. Marker-Updates setzen weder Zoom noch Freigabe zurück. Ohne Kartenkacheln bleiben Route und Profil sichtbar. Kachelanfragen erfolgen weiterhin nur nach bewusstem Klick mit sichtbarer Attribution.
4. „Pause“ hält beide Punkte an, auch wenn Zeit in der Realität vergeht. „Fortsetzen“ setzt die aktive Trainingszeit fort. Originalstopps aus GPX-Zeitstempeln bleiben Bestandteil der Referenzfahrt. Nach Original-Ziel bleibt Blau am Ende; nach Trainingsende bleibt der letzte Vergleich stehen.
5. Browserneuladen stellt dieselbe Session und beide Punkte wieder her. Ein anderer GPX-Import ändert keine aktive Session. Er kann in der ausdrücklich manuellen Importvorschau separat betrachtet werden.

Jeder Punkt des gewählten Segments benötigt einen Zeitstempel mit Zeitzone und eine streng spätere Zeit als der Vorgänger. Fehlen Zeiten oder sind sie gleich/rückläufig, erscheint ein verständlicher Hinweis; kein blauer Punkt wird erfunden. Training funktioniert weiter, soweit das Höhenprofil trainierbar ist. Beispiel ohne Zeitdaten: `synthetic-training.gpx`. Syntaktisch ungültige Zeitstempel werden weiterhin bereits vom GPX-Parser abgewiesen. Große Zeitabstände werden linear interpoliert; die Genauigkeit hängt von der Aufnahme ab.

Bei veralteten Live-Daten werden beide aktuellen Marker verborgen. Wiederverbindung löst keine Trainingsaktion aus. Ein Browserausfall beendet die Backendfahrt nicht automatisch; Pause/Stop bleiben versuchbar. Weiterhin ein ausdrücklich gewähltes Segment pro Session, keine Segmentbrücken oder Persistenz. Serverneustart verwirft die Session. Keine Hardwarezugriffe oder bestätigte reale Trainerkompatibilität.

## Architektur und Prüfung

Snapshots ergänzen `latitude_deg`, `longitude_deg` und `original` (Status, Distanz, Höhe, Koordinaten, Dauer, Ziel erreicht). Relative Zeit-/Distanzreferenz bleibt im Server, absolute Aufnahmezeitpunkte werden nicht im Live-Stream übertragen. TrainingEngine bleibt einziger Besitzer von Steuerung und Zeit. Referenz wird vor `prepare` festgelegt; die vollständige Route statt der reduzierten Vorschau bestimmt beide Punkte.

Backendtests prüfen analytische Interpolation, Originalstopps, Zeitfehler/Zeitzonen, Datumsgrenze/Duplikate, Segmentwahl, Pause/Resume/Ende und API/WS-Identität. UI-Tests prüfen Positionsverträge, beide SVG-/Leaflet-Marker, Stale-Zustand, Kartenidentität/Opt-in und die manuelle Vorschau. Browsertests prüfen tatsächliche Bewegung, Pause/Reload, anderen Import und fehlende Zeitdaten/Kachelfehler. In automatisierten Tests werden alle Kachelanfragen abgefangen. Standardprüfungen stehen im README; vollständiger Windows-CI-Nachweis im PR.

## Quellen

- [Architektur §20](ARCHITECTURE.md), [ADR 0002](adr/0002-live-original-comparison.md)
- [Backlog](BACKLOG.md), [Live-Dashboard](LIVE_DASHBOARD.md), [Kartenbedingungen/Bedienung](MAP.md)
- [RR-11](https://github.com/UweHenker/RouteRide/issues/12), [RR-15](https://github.com/UweHenker/RouteRide/issues/16)
