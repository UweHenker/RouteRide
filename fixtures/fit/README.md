# Synthetische FIT-Referenzdateien

Keine aufgezeichneten Personen-/Gerätedaten; Koordinaten sind fiktive Testpunkte.

| Datei | Inhalt |
|---|---|
| synthetic-course.fit | Course, drei GPS-Punkte, Höhe/UTC-Zeit; circa 101 m für Browserfahrt |
| synthetic-activity.fit | Activity mit Timerpause, fehlender Höhe/GPS-Lücke; drei Abschnitte |
| synthetic-compressed.fit | Eigene Big-Endian-Definitionen, Standardhöhe, komprimierte Zeitstempel 0/10/20 s |

`generate.py` erzeugt die Dateien deterministisch. Course/Activity verwenden den fixierten
Garmin-SDK-Encoder, Compressed eigene binäre Testdefinitionen und SDK-CRC. fitdecode prüft
den Import und Export unabhängig. Im Repositorywurzelverzeichnis nach Backendinstallation:

```sh
# Mac
.venv/bin/python fixtures/fit/generate.py
```

```powershell
# Windows
.venv\Scripts\python.exe fixtures/fit/generate.py
```

Der Generator öffnet nur diese lokalen Fixture-Dateien, ohne Bluetooth-/Netzwerkzugriff.
