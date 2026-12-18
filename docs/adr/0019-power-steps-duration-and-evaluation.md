# ADR 0019: Leistungsstufentest mit realistischen Haltezeiten und Auswertung je Stufe

Status: **abgelöst durch [ADR 0021](0021-echte-streckenfahrt.md)** (RR-RIDE-1, Dezember 2026). Die Funktion ist entfernt; der folgende Text ist historisch.

Ergänzt ADR 0018. Nutzerauftrag vom 17. Dezember 2026: Testlauf 100 W, 150 W, kurz 200 W, am Ende wieder 150 W, mit Führung durch das Programm und abgesicherter Watt-Übertragung.

## Kontext

Die erste Fassung (PR #133) hielt jede Stufe 20 s und brach bei einem einzelnen Messwert unter 65 U/min oder über 230 W ab. ERG braucht am KICKR einige Sekunden zum Einregeln, 20 s lassen kaum Messzeit. Ein einzelner Tritt-Ausreißer hätte einen Test von mehreren Minuten beendet. Die gesendeten Bytes standen nicht im Protokoll, nur der dekodierte Sollwert.

## Entscheidung

- Haltezeiten 100 W 3 min, 150 W 3 min, 200 W 1 min, 150 W 2 min. Rampen unverändert 5 W/s mit bestätigten Schritten. Nominal 587 s, Watchdog 720 s.
- Harte Grenzen mit sofortigem Abbruch: unter 55 / über 120 U/min, über 260 W Messleistung, fehlende/veraltete Daten. Weiche Grenzen (65–110 U/min, 230 W) brechen nach 3 s ab. Solange sie verletzt sind, sendet RouteRide keinen neuen Sollwert. Sollleistung max. 200 W und 30 Nm Kurbelmoment beim Senden bleiben.
- Automatische Auswertung je Haltestufe ab 10 s nach Bestätigung: Mittel, Min, Max, Abweichung und Toleranz ±5 % (mind. ±5 W). Ergebnis in Status, `leistungstest.json` und Protokoll. Es ist kein automatischer Hardware-Abnahmevermerk.
- `encode_target_power` im Codec kapselt Opcode 0x05, sint16, Little-Endian, 1 W. Protokoll mit `payload_hex`/`response_hex`. Binärtestvektoren in `tests/test_ftms_target_power_wire.py`.
- Virtuelle GPX wird aus dem Programm erzeugt (`scripts/make_power_test_gpx.py`). Ein Test prüft, dass die Datei aktuell ist.

TrainingEngine bleibt einziger Schreiber, kein neuer BLE-Pfad, kein Schemawechsel, keine neuen Abhängigkeiten. Der 20-W-Ersttest, die Streckenlast und SIM bleiben unverändert.
