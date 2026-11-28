# ADR 0011 – FIT in bestehenden Import- und Historienpfaden

Status: umgesetzt im Rahmen des beauftragten RR-16 (#17), 28.11.2026.

## Entscheidung

`parse_route` erkennt GPX/FIT anhand der Bytes und liefert weiterhin `ImportedRoute`.
`fitdecode==0.11.0` liest FIT inkrementell mit strikter CRC-/Fehlerprüfung und begrenzten
Frames/Records, einschließlich komprimierter Zeitstempel. Nur native GPS-/Höhen-/Zeitfelder
und daraus abgeleitete Standardkomponenten werden übernommen; Entwicklerfelder ersetzen
keine GPS-Werte. Activity und Course sind zulässig. GPS-Lücken/Timerstopps/Sessiongrenzen
bleiben getrennte Abschnitte.

Die Bibliothek speichert Originalbytes samt SHA-256. Die historisch `gpx` genannte
BLOB-Spalte wird als Quellblob verwendet; Größenlimit/Hashprüfung und alte GPX-Daten
bleiben erhalten. Kein Schemasprung oder Umkodieren nach GPX. Bibliotheksdetail und
Trainingsvorbereitung verwenden denselben Formatadapter; Physik/Engine bleiben gleich.

Neue History-Samples ergänzen optionale virtuelle Breite/Länge im bestehenden JSON.
`GET /api/v1/history/{id}/fit` liest nur einen terminalen Archivstand und dessen volle
Sequenz in Seiten zu 500 Samples. Kodierung und SQLite-Reads laufen außerhalb des
Eventloops, ohne Engine-/Trainerlock oder lang gehaltene Datenbanktransaktion.
Bestehende Auth-/Originregeln gelten.

`garmin-fit-sdk==21.222.0` kodiert standardisierte Indoor-Activity-Nachrichten mit CRC.
Zeitachse: UTC-Start plus aktive monotone Trainingszeit und gespeicherte UTC-Pausendauern.
Keine erfundenen Positions-/Sensorwerte oder Abtastraten. Ganzsekunden-Zeitstempel können
mehrfach vorkommen. Fehlende alte Koordinaten werden ausgelassen. Sequenzfehler,
rückläufige Uhr und nicht darstellbare Werte ergeben einen kontrollierten Fehler mit
CSV-Verweis. Der Encoder wird unabhängig mit fitdecode geprüft.

## Konsequenzen

Zwei exakt fixierte reine Python-Pakete, [Lizenzhinweise](../THIRD_PARTY.md). Kein Netzwerk
bei Import/Export und kein Hardwarezugriff. [Bedienung und Grenzen](../FIT.md).
Synthetische Course-/Activity-/Big-Endian-/Compressed-Referenzen, Parserfehler/Limits,
Export-CRC/Nachrichten/Einheiten/Timer/Fehlwerte, API/Auth/Altbestand und Browser-Rundlauf.
Import in externe Sportplattformen und konkrete Garmin-Geräte sind damit nicht zertifiziert.
