# RR-10 – Streckenbibliothek

## Auf dem Mac starten

Voraussetzung: Homebrew mit Python 3.12 und Node 22 sowie das vorhandene Repository unter `~/src/RouteRide`. Bereits laufende Backend-/Frontend-Terminals vorher mit **Ctrl+C** beenden.

Terminal 1:

```sh
eval "$(/opt/homebrew/bin/brew shellenv)"
cd ~/src/RouteRide
git fetch origin
git switch feat/rr-10-route-library
git pull --ff-only
# Nur wenn die .venv noch fehlt:
test -x .venv/bin/python || python3.12 -m venv .venv
cd backend
../.venv/bin/python -m pip install -r requirements.lock
../.venv/bin/python -m uvicorn routeride.main:app --host 127.0.0.1 --port 8000
```

Terminal 2:

```sh
eval "$(/opt/homebrew/bin/brew shellenv)"
export PATH="$(brew --prefix node@22)/bin:$PATH"
cd ~/src/RouteRide/frontend
npm ci
npm run dev
```

[RouteRide öffnen](http://127.0.0.1:5173). Beide Terminalfenster offen lassen. Ein abweichender Repository-Pfad muss in beiden `cd`-Befehlen angepasst werden. Nach freigegebenem Merge statt `feat/rr-10-route-library` den Branch `main` verwenden.

## Auf Windows starten

Im vorhandenen Repository, nach Ctrl+C in alten Serverfenstern:

```powershell
git fetch origin
git switch feat/rr-10-route-library
git pull --ff-only
cd backend
..\.venv\Scripts\python.exe -m pip install -r requirements.lock
..\.venv\Scripts\python.exe -m uvicorn routeride.main:app --host 127.0.0.1 --port 8000
```

Zweites PowerShell-Fenster im Repository: `cd frontend`, `npm.cmd ci`, `npm.cmd run dev`. Node 22 und Python 3.12 bleiben verbindlich.

## Ausprobieren

1. `fixtures/gpx/synthetic-original-ride.gpx` oder eine eigene GPX-1.1-Datei einlesen.
2. **In Bibliothek speichern** klicken. Das vorherige Einlesen allein speichert nichts dauerhaft. Identische Dateiinhalte erhalten dieselbe ID und erzeugen keinen zweiten Eintrag.
3. Im Bereich **Streckenbibliothek** die Strecke **Auswählen**. Karte, Profil und Hinweise erscheinen als manuelle Vorschau. Die Liste zeigt jeweils höchstens 25 Einträge und bietet Seitenwechsel.
4. Im Trainingsbereich den Abschnitt wählen, **Mock-Training vorbereiten**, frische Werte abwarten und **Training starten**. Die Originaldatei muss dafür im Browser nicht mehr ausgewählt sein. Gold und Blau folgen unverändert dem Training und der aufgezeichneten Originalfahrt; Blau benötigt geeignete GPX-Zeitstempel.
5. Training beenden, beide Server mit Ctrl+C stoppen und mit den Startbefehlen erneut starten. Die Bibliothek ist weiterhin vorhanden. Es gibt keine automatische Trainingswiederaufnahme; erneut auswählen und vorbereiten.
6. **Löschen** öffnet eine Bestätigung. **Abbrechen** erhält die Strecke, **Endgültig löschen** entfernt sie. Während Vorbereitung/Bereit/Laufen/Pause ist die aktive Bibliotheksstrecke gesperrt. Andere Strecken bleiben löschbar. Eine neue Auswahl ersetzt niemals eine aktive Trainingseinheit.

## Lokale Daten

| System | Standarddatei |
|---|---|
| macOS | `~/Library/Application Support/RouteRide/routes.sqlite3` |
| Windows | `%LOCALAPPDATA%\RouteRide\routes.sqlite3` |
| Linux | `$XDG_DATA_HOME/routeride/routes.sqlite3`, sonst `~/.local/share/routeride/routes.sqlite3` |

Die Datenbank enthält Metadaten und die vollständigen ursprünglichen GPX-Dateien einschließlich Koordinaten und Zeitstempeln. Es gibt keinen Upload an GitHub oder einen Routendienst. Kartenkacheln bleiben separat auf ausdrücklichen Klick beschränkt. Bibliothek und Datenbank sind gerätebezogen, keine Synchronisation zwischen Mac und Windows. Eine einzelne Datei ist auf 20 MiB begrenzt; die Gesamtbibliothek benötigt entsprechend lokalen Speicherplatz.

Mit `ROUTERIDE_DATA_DIR` lässt sich das Verzeichnis vor dem Backendstart umstellen, beispielsweise auf dem Mac:

```sh
export ROUTERIDE_DATA_DIR="$HOME/RouteRide-Daten"
```

Diese Einstellung muss bei späteren Starts wieder gelten, um dieselbe Bibliothek zu verwenden. Sie verschiebt keine vorhandenen Daten automatisch. Für eine Sicherung den Backendserver beenden und `routes.sqlite3` kopieren; zur Wiederherstellung bei beendetem Server die gesicherte Datei in dasselbe Verzeichnis zurückkopieren. Datenbanken werden nicht ins Repository aufgenommen.

Die Trainingseinheit und ihr Fortschritt bleiben kurzlebig. `stored=false` in Sessionantworten bezeichnet die nicht gespeicherte Trainingseinheit; `route_id` verweist bei einer Bibliotheksvorbereitung auf die gespeicherte Strecke. Trainingshistorie/CSV bleiben RR-14. Reale Trainer werden weiterhin nicht angesprochen.

## API und Migrationen

| Methode | Pfad | Ergebnis |
|---|---|---|
| POST | `/api/v1/routes` | bestehende Vorschau, `stored=false`, keine Speicherung |
| POST | `/api/v1/routes/saved` | GPX-Rohdaten prüfen und speichern; 201 neu, 200 identisches Duplikat; `{route, created}` |
| GET | `/api/v1/routes?limit=25&offset=0` | nur Metadaten; `routes`, nullable `next_offset`; Limit 1–100 |
| GET | `/api/v1/routes/{id}` | Metadaten, begrenztes Profil und Warnungen |
| DELETE | `/api/v1/routes/{id}` | 204 nach Löschung; 409 `route_in_use` bei aktiver Verwendung |
| POST | `/api/v1/sessions/from-route` | JSON `route_id`, `track_index`, `segment_index`; Segmentindizes ab 0, Standard jeweils 0; neue Mock-Session, 201 |

IDs sind UUIDs; Dateipfade werden nicht angenommen. Fehlende Strecken: 404 `route_not_found`, unlesbare/beschädigte gespeicherte GPX: 409 `saved_route_corrupt`, Speicherfehler: 503 `library_unavailable`. Ungültige Uploads und ungeeignete Segmente verwenden die vorhandenen begrenzten GPX-/Trainingsfehler. Eingaben werden vor jeder Speicherung geprüft. Detail/Training prüfen Dateigröße und SHA-256 erneut und berechnen Profile aus den Originaldaten.

SQLite wird ohne neue Paketabhängigkeit über die Python-Standardbibliothek genutzt. Eine leere Datenbank durchläuft Schema 1 (Original-GPX/Metadaten) und Schema 2 (gespeicherte Bytezahl und Listenindex). Versionsstand ist `PRAGMA user_version`. Das Upgrade läuft in einer Transaktion; Fehler rollen auch Schemaänderungen zurück. Ein neuerer unbekannter Schemastand verhindert den Backendstart und wird niemals zurückgesetzt oder gelöscht. Kein BLE-Aufruf innerhalb einer Datenbanktransaktion. Ein Backendprozess mit einer aktiven Trainingseinheit bleibt der unterstützte Betrieb; kein Mehrprozess-/LAN-Modus.

## Prüfung

Backend: `python -m pytest -q`, `python -m ruff check .`. Frontend: `npm run typecheck`, `npm run lint`, `npm test`, `npm run build`, `npm audit --audit-level=moderate`. Browser: `npx playwright install chromium`, dann `npm run test:e2e` mit Projekt-venv im PATH und freien Ports 8000/5173. Die Browserkonfiguration legt pro Lauf ein eigenes temporäres Datenverzeichnis an. API-Tests verwenden ebenfalls isolierte temporäre Dateien.

Tests prüfen Neustart mit neuer App, originale Vergleichszeitstempel, Migration/Fehler-Rollback, unbekanntes Schema, parallele Duplikate, Seitenbegrenzung, korrupten Inhalt, Einzel-Löschung, Vorbereitung ohne Upload, Löschschutz und ausbleibende automatische Trainingswiederaufnahme. Browserintegration prüft Import → Speichern → Reload → Auswahl → Training mit Blau → Stop → Löschbestätigung. Ergebnisse stehen in [Issue #11](https://github.com/UweHenker/RouteRide/issues/11) und dem Pull Request.

Quellen: [Architektur](ARCHITECTURE.md), [Entwicklungsplan](BACKLOG.md), [ADR 0003](adr/0003-route-library.md), [Python sqlite3](https://docs.python.org/3.12/library/sqlite3.html), [SQLite user_version](https://www.sqlite.org/pragma.html#pragma_user_version).

Seit dem 20. Dezember 2026 wird eine direkt importierte Datei beim Vorbereiten einer Fahrt automatisch in der Bibliothek gespeichert, damit sich die Fahrt später fortsetzen lässt ([ADR 0048](adr/0048-letzte-fahrt-fortsetzen.md)).
