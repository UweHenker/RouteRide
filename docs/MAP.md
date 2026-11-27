# RR-MAP – Streckenkarte und Höhenprofil

[Issue #34](https://github.com/UweHenker/RouteRide/issues/34) wird auf Nutzerwunsch nach RR-06 vorgezogen. RR-LIVE-MAP (#37) ergänzt inzwischen die gemeinsame Live-Karte/-kurve und den blauen Originalfahrtvergleich: [Bedienung](LIVE_ROUTE_COMPARISON.md).

## Auf dem Mac ausprobieren

Voraussetzung: vorhandenes Repository, Python-3.12-Umgebung `.venv`, Node 22 gemäß README. Alte Server mit Strg+C beenden. Erstes Terminal:

```sh
cd ~/src/RouteRide
git fetch origin
git switch feat/rr-map-route-preview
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

[RouteRide öffnen](http://127.0.0.1:5173). `fixtures/gpx/synthetic-map.gpx` auswählen und „GPX einlesen“ drücken. Die künstliche Geometrie zeigt zwei getrennte Segmente und einen Punkt ohne Höhe; sie ist keine reale Fahrtroute. Eigene GPX-Dateien funktionieren ebenfalls. Vor dem Merge steht die Funktion auf dem Feature-Branch; anschließend kann auf `main` gewechselt werden.

## Bedienung

- Karte und Höhenprofil erscheinen gemeinsam, bei schmalem Fenster untereinander.
- Ziehen oder Pfeiltasten verschieben die Karte. Plus/Minus zoomt; „Gesamte Strecke“ passt alle Vorschaupunkte ein. Mausrad-Zoom bleibt aus, damit die Seite normal scrollt.
- Grün markiert Segmentstarts, Rot die Ziele. Bei identischem Start/Ziel überlagern sich die Marker. Gold zeigt den am Profilregler gewählten Punkt; Breite/Länge stehen neben dem Profil.
- GPS-Punkte ohne Höhe bleiben in der Karte. GPX-Segmentgrenzen werden niemals überbrückt.
- „OpenStreetMap laden“ ergänzt Straßen und Orte. „Online-Karte ausblenden“ entfernt die Kacheln. Ein neuer Import erfordert erneut einen Klick.

## Offline und Datenschutz

Die Streckenlinie wird lokal aus dem Import gezeichnet und benötigt keine Kacheln. Es gibt keine GPS-Ortung. Erst die bewusste Aktivierung sendet Kachelanfragen mit IP-Adresse, Kartenausschnitt und üblichen Browserinformationen an OpenStreetMap. Die GPX-Datei wird nicht an den Kartenanbieter übertragen. Vorher gibt es keine externen Kartenanfragen. Bereits gestartete Anfragen können beim Ausschalten noch abgeschlossen werden.

Der öffentliche Kachelserver ist ein externer Dienst ohne zugesicherte Verfügbarkeit. Sichtbare Attribution „© OpenStreetMap contributors“ bleibt eingeschaltet. Es gelten normale Browser-/Server-Cachevorgaben; keine Massendownloads, kein Vorladen ganzer Regionen und keine Offline-Kachelarchive. Fehlende Kacheln erzeugen einen Hinweis; Profil und Streckenlinie bleiben bedienbar. Offline meint die Geometrie nach lokalem Import, keine installierbare Offline-Web-App.

## Grenzen und Architektur

Karte und Profil teilen dieselbe Vorschau mit maximal **2.000 Punkten insgesamt und den ersten 100 Segmenten**. Reduktion wird angezeigt; feine Kurven/Gipfel können fehlen. Kennzahlen und interne Berechnung verwenden alle Punkte. Die Karte zeichnet gerade Linien zwischen Vorschaupunkten und ist keine Navigationskarte. In dieser manuellen Importvorschau bezeichnet der Marker einen ausgewählten Punkt. Die mitlaufenden Gold-/Blau-Marker stehen in der separaten Trainingsansicht (RR-LIVE-MAP).

Datumsgrenzen werden je Segment über den kürzeren Längengradabstand dargestellt. Bei Breiten außerhalb ±85,0511287798° wird geografisch statt Mercator projiziert; OSM-Kacheln sind dort deaktiviert. Koordinaten werden nicht auf die Projektionsgrenze gesetzt.

Leaflet 1.9.4 mit lokal gebündeltem CSS ist die bereits geplante Kartentechnik. Der bestehende API-Vertrag enthält nun originale Breiten-/Längengrade. Kein neuer Serverzustand, keine Persistenz oder Änderung der Mock-Trainingssteuerung.

## Prüfung

Backend: Originalkoordinaten, fehlende Höhen, getrennte Segmente, Datumsgrenzen-Interpolation, Pole und Vorschaugrenzen. Frontend: echte Leaflet-SVG-Linien/Marker, gemeinsame Auswahl, Opt-in/Zurücksetzen, Kachelfehler und Cleanup. Playwright: Import über echte API, Segmentlinien einschließlich fehlender Höhe, Profilmarker, Zoom/Gesamtansicht, responsive Breiten und Fehlerfall. Sämtliche OSM-Anfragen in Browsertests werden abgefangen; kein öffentlicher Kachelabruf aus headless Tests.

Befehle: Backend `python -m pytest -q`, `python -m ruff check .`; Frontend `npm run typecheck`, `npm run lint`, `npm test`, `npm run build`, `npm audit --audit-level=moderate`, `npm run test:e2e`. Keine reale Hardware wurde angesprochen oder getestet.

## Quellen

- [Leaflet 1.9.4 API](https://leafletjs.com/reference-1.9.4.html)
- [Leaflet Lizenz](https://github.com/Leaflet/Leaflet/blob/v1.9.4/LICENSE)
- [OSM Tile Usage Policy](https://operations.osmfoundation.org/policies/tiles/)
- [OSM Copyright und Attribution](https://www.openstreetmap.org/copyright)
- [Architektur §18](ARCHITECTURE.md), [Entwicklungsplan](BACKLOG.md)
