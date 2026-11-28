# FIT einlesen und Training als FIT herunterladen

RR-16, [Issue #17](https://github.com/UweHenker/RouteRide/issues/17).

## Import und Training

**Strecke importieren und einlesen** öffnen, eine `.fit`- oder `.gpx`-Datei wählen und
**Datei einlesen** anklicken. FIT-Aktivitäten und FIT-Strecken (Course) mit GPS verwenden
dieselbe Vorschau, Bibliothek und Trainingsvorbereitung wie GPX. Bei FIT-Kursen erscheint
deren Name; Aktivitäten ohne Kursnamen heißen **FIT-Aktivität**. Erst **In Bibliothek
speichern** erhält die Originalbytes dauerhaft; danach ist Auswahl ohne erneuten Upload möglich.

Grenzen: 20 MiB, 200.000 Record-Nachrichten, 400.000 Frames. Signatur, Dateigröße,
Header-/Dateiprüfsumme und Struktur werden geprüft. Little-/Big-Endian, komprimierte
Zeitstempel und 12-/14-Byte-Header sind geprüft. Verkettete FIT-Dateien, Workouts,
beschädigte Dateien und Indoor-Dateien ohne GPS-Segment werden verständlich abgelehnt.
Keine externen Konvertierungsdienste oder automatische Dekompression.

GPS-Lücken, Timer-Stopps und Sessiongrenzen trennen Abschnitte. Wie bei GPX wird ein
Abschnitt ausdrücklich zum Training gewählt; eine FIT-Pause kann mehrere Abschnitte
ergeben. Fehlende Höhen bleiben unbekannt und verhindern dessen Trainingsvorbereitung.
Fehlende Zeiten verhindern nur den Originalvergleich. UTC-Zeiten bleiben erhalten.
Trainingsleistung kommt vom ausgewählten Trainer, nicht aus historischen FIT-Leistungswerten.

## Export der Trainingshistorie

Nach Ziel/Stop/Fehler **Einstellungen → Trainingshistorie und CSV** öffnen, Fahrt über
**Details zu …** wählen und **FIT herunterladen** anklicken. Dateiname:
`routeride-<Session-ID>.fit`. Fehler erscheinen im Dialog; CSV bleibt daneben verfügbar.
Aktive Fahrten werden erst nach Abschluss exportiert. Authentisierte LAN-Leser dürfen
wie beim CSV-Export herunterladen, ohne die Trainersteuerung zu übernehmen.

Der FIT-Activity-Export enthält:

- Rad-/Indoor-Aktivität mit File-ID-, Geräte-, Lap-, Session- und Activity-Nachrichten;
- vorhandene Leistung, Kadenz mit Bruchteilen, virtuelle Geschwindigkeit, Distanz und Höhe;
- Timer-Start-/Stopereignisse für Pause/Fortsetzen, aktive Zeit und Gesamtzeit;
- virtuelle Streckenkoordinaten bei neu aufgezeichneten Fahrten: Positionen der
  nachgefahrenen Route, keine tatsächliche GPS-Ortung des Indoor-Fahrrads;
- Quellenkennzeichnung `RouteRide mock`, `RouteRide ble_test` oder `RouteRide ble` im Sportprofil.

Unbekannt bleibt unbekannt; echte Nullwerte bleiben 0. Die Zeitachse beginnt bei der
UTC-Startzeit und folgt aktiver Enginezeit plus aufgezeichneten UTC-Pausendauern.
FIT-Zeitstempel haben ganze Sekunden; zusätzliche Zustands-/Telemetriezeilen können
denselben Zeitstempel besitzen. Dauerfelder behalten Millisekundenauflösung. Keine
Ausdünnung oder Ergänzung auf eine angenommene Abtastrate.

Ältere Historien ohne gespeicherte Positionen werden **ohne GPS** exportiert. Keine
nachträglich aus einer geänderten/gelöschten Strecke abgeleiteten Punkte. Neue Exporte
funktionieren auch nach Löschen der Quellstrecke. SQLite-Schema 4 bleibt erhalten;
Koordinaten ergänzen das bestehende Sample-JSON. CSV ergänzt `latitude_deg` und
`longitude_deg`; bei alten Aufzeichnungen bleiben diese Felder leer.

Gang/Getriebe, Sollmoment, Settings, Gründe und Trainer-Radgeschwindigkeit bleiben im
vollständigen CSV. Nicht darstellbare Werte (z. B. Kadenz über 254 U/min oder Höhe unter
−500 m), unvollständige Sequenzen oder rückläufige Aufzeichnungszeit ergeben einen
sichtbaren Fehler mit CSV-Verweis. Werte werden nicht stillschweigend begrenzt.
Ein Export ohne GPS lässt sich deshalb nicht als Trainingsstrecke importieren.

## Prüfungen

Alle [Referenzdateien](../fixtures/fit/README.md) sind künstlich. Der offizielle
Garmin-SDK-Encoder wird unabhängig mit fitdecode geprüft: CRC, Nachrichten, Einheiten,
Pausen, Null-/Fehlwerte und Koordinaten. API-Tests prüfen Bibliothek, Training, Neustart,
gelöschte Quelle, Altbestände, Auth und Fehler. Der Browserlauf prüft FIT-Import →
Bibliothek → Fahrt bis Ziel → FIT-Download → erneutes Einlesen des Exports.

Im Verzeichnis `backend`: `python -m pytest -q tests/test_fit.py tests/test_fit_api.py`.
Im Verzeichnis `frontend`: `npm test` und `npm run test:e2e -- fit.spec.ts` nach
[Installation](../README.md). Windows-CI führt die gesamte Suite aus; der HTML-Bericht
enthält die synthetische heruntergeladene FIT-Datei.

[Mac-/Windows-Start](START.md), [ADR 0011](adr/0011-fit-import-export.md),
[Abhängigkeiten und Lizenzen](THIRD_PARTY.md).
