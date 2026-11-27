# RR-03 – GPX 1.1 einlesen

## Im Browser ausprobieren
Vor dem Merge dieses PR im bestehenden Repository:

```powershell
git fetch origin
git switch feat/rr-04-route-profile
cd backend
..\.venv\Scripts\python.exe -m pip install -r requirements.lock
..\.venv\Scripts\python.exe -m uvicorn routeride.main:app --host 127.0.0.1 --port 8000
```

Alte Backend-Instanz vorher mit Strg+C beenden. In einem zweiten PowerShell-Fenster im Repository-Hauptordner:
```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

http://127.0.0.1:5173 öffnen. Im neuen Bereich „GPX-Datei einlesen“ eine Datei wählen und „GPX einlesen“ klicken. Zum Testen liegt eine vollständig synthetische Datei unter fixtures/gpx/synthetic-track.gpx bei: 1 Track, 2 getrennte Segmente, 4 Punkte, 1 fehlende Höhe. Eigene GPX-Dateien werden ausschließlich an den gestarteten lokalen Server gesendet; keine externen Routendienste werden aufgerufen.

Ergebnis: Trackname, Zahl der Tracks/Segmente/Punkte und ausdrückliche Warnungen. RR-04 ergänzt [Distanz, Höhengewinn und Streckenprofil](ROUTE_PROFILE.md). Fehlende Höhen bleiben None; keine Höhen werden erfunden. Eine erneute Dateiauswahl entfernt die vorherige Zusammenfassung. Fehler können durch Auswahl einer gültigen Datei erneut geprüft werden.

## Umfang
Der Parser liefert ein unveränderliches Modell aus Tracks, Segmenten und Punkten für spätere Profilverarbeitung. Es gibt keinerlei künstliche Verbindung zwischen Segmenten oder Tracks. Mehrere Tracks, leere Tracks und kurze Segmente bleiben erhalten; sie werden bei Bedarf gemeldet. Mindestens ein Segment muss mindestens zwei Punkte enthalten.

RR-03 prüft und liest die Datei ein. Die HTTP-Antwort enthält eine Importzusammenfassung und das RR-04-Profil mit stored=false. Dieser Vorschau-Endpunkt speichert weder Datei noch Modell dauerhaft. RR-10 ergänzt die separate ausdrückliche Aktion [In Bibliothek speichern](ROUTE_LIBRARY.md); das Training bietet RR-06. RR-04 berechnet Distanz/Höhenprofil/Interpolation. Ein Import verändert die MockTrainer-Demo nicht.

## Eingaben und Grenzen
- GPX-Namespace http://www.topografix.com/GPX/1/1, version=1.1 und vorhandenes creator-Attribut.
- Nur aufgezeichnete trk/trkseg/trkpt-Strukturen werden importiert; reine Waypoints/rte-Dateien sind noch nicht unterstützt. Extensions werden nicht als zusätzliche Trackpunkte interpretiert.
- Koordinaten: endliche Zahlen, Breitengrad inklusive −90/+90, Längengrad −180 inklusive / +180 exklusiv entsprechend GPX 1.1.
- Höhen: optional, endliche Meterwerte; Plausibilitätsbereich −12.000 bis +10.000 m für diese bodengebundene Anwendung. Ungültige vorhandene Höhen ergeben Fehler; fehlende Höhen ergeben Warnungen.
- Zeiten: optional; vorhandene ISO-Zeitstempel müssen eine Zeitzone tragen und werden nach UTC normalisiert. Ungültige oder naive Zeitstempel werden nicht stillschweigend ersetzt.
- Dateigröße höchstens 20 MiB = 20 × 1024 × 1024 Byte. Höchstens 200.000 Trackpunkte, 1.000.000 XML-Elemente und Verschachtelungstiefe 64. Diese zusätzlichen Budgets begrenzen auch kleine, strukturell übermäßige XML-Dateien.
- Keine vollständige XSD-Validierung sämtlicher GPX-Metadaten. Für die Anwendung relevante Felder und Struktur werden geprüft. Titel werden nur in der API-Zusammenfassung auf 200 Zeichen gekürzt; das Parsermodell erhält den Namen vollständig.

## XML und API
defusedxml 0.7.1 ist als zusätzliche Parserabhängigkeit exakt fixiert und benötigt keine weiteren Laufzeitabhängigkeiten. DTD, Entities und externe Referenzen sind explizit verboten, auch bei UTF-16-Dateien. XML wird inkrementell verarbeitet und Punkt-/Segmentbäume werden nach Verarbeitung freigegeben. Es gibt keine XML-Inhalte/Koordinaten in Fehlermeldungen und keine Logging-Aufrufe für Uploads.

POST /api/v1/routes akzeptiert den Rohdateikörper mit application/gpx+xml, application/xml, text/xml oder application/octet-stream. Keine Multipart- oder komprimierten Uploads. Der Browser sendet eine File direkt und liest sie nicht vorher als Text ein. Der Server prüft Content-Length vorab und zählt unabhängig davon jeden empfangenen Chunk. Überlimit-Uploads werden vor weiterer Verarbeitung gestoppt; Parsergröße wird separat geprüft. Parsing und Profilberechnung laufen im Threadpool, damit der asynchrone Demoleser nicht blockiert.

Antwort 200 enthält name, track_count, segment_count, point_count, warnings, profile und stored=false. Fehler enthalten detail.code / detail.message:
- 413 file_too_large
- 415 unsupported_media_type / unsupported_encoding
- 400 invalid_length
- 422 invalid_xml / unsafe_xml / unsupported_gpx / no_tracks / empty_track / invalid_point / invalid_time / resource_limit

Kein neuer persistenter Endpunkt oder LAN-Modus. Die unveränderten Serverstartbefehle binden an Loopback; reale Hardware bleibt gesperrt.

## Tests und Abhängigkeiten
Parser-/API-Tests verwenden ausschließlich synthetische Daten. Geprüft werden Segmenterhalt, Koordinaten/Höhe/Zeit, fehlende Werte, kaputtes XML, DTD/Entity-Angriffe inklusive UTF-16, leere Tracks, exakte Größenkante und Chunk-Limit auch ohne/bei falschem Content-Length. UI-Tests prüfen Auswahl, Upload, Ergebnis, Fehler/Retry, Größenprüfung und Request-Abbruch. Playwright lädt die synthetische Datei über den echten Browser/Vite/API-Weg hoch.

Backend: python -m pytest -q und python -m ruff check .
Frontend: npm run typecheck, npm run lint, npm test, npm run build, npm run test:e2e.
Die Windows-CI prüft zusätzlich sämtliche bestehenden Mock-/FTMS-/Browserregressionen. colorama bleibt auf dem schon vorhandenen 0.4.6-Pin; der Dev-Input enthält es ausdrücklich, damit die Lockfile-Erzeugung unter Linux den Windows-pytest-Pin erhält.

## Primärquellen
- [Topografix GPX 1.1 Schema](https://www.topografix.com/GPX/1/1/)
- [defusedxml Projektdokumentation](https://pypi.org/project/defusedxml/)
