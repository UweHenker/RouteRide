# RouteRide Leistungsstufentest

> **Abgelöst durch [ADR 0021](adr/0021-echte-streckenfahrt.md) (RR-RIDE-1, Dezember 2026).** Die hier beschriebene Funktion ist aus RouteRide entfernt. Das Dokument bleibt nur als Verlauf erhalten.

Der stationäre Test prüft die FTMS-Leistungssteuerung am Wahoo KICKR CORE 2.
RouteRide gibt die Leistung vor. Du hältst möglichst gleichmäßig 70–80 U/min.

## Vorbereitung und Start

1. RouteRide schließen, das ZIP entpacken und die neue MSI installieren.
2. Wahoo-App und andere Trainerprogramme vollständig schließen. RouteRide mit Bluetooth starten.
3. `fixtures/gpx/routeride-leistungstest-100-150-200-150.gpx` importieren. Die flache Strecke dient zur Vorbereitung der Sitzung; Zeitstempel und Wegpunkte bilden den Programmablauf nach. Schritt-für-Schritt-Anleitung mit Prüfpunkten: [TESTPLAN_LEISTUNGSTEST.md](TESTPLAN_LEISTUNGSTEST.md).
4. Rechts unten **Virtuelle Schaltung mit Trainerlast** wählen, KICKR auswählen und **Training vorbereiten** anklicken. Den grünen Startpfeil für die GPX-Fahrt unberührt lassen.
5. **Werkzeuge → Trainer-Ersttest** öffnen. Gleichmäßig treten, das Freigabehäkchen setzen und **Leistungsstufentest starten** wählen. RouteRide startet die Aufzeichnung automatisch.

## Ablauf

| Stufe | Sollwert | Haltedauer nach Bestätigung |
| --- | ---: | ---: |
| 1 | 100 W | 3 min |
| 2 | 150 W | 3 min |
| 3 | 200 W | 1 min (kurz) |
| 4 | 150 W | 2 min |

RouteRide beginnt bei 0 W und fährt jede Zielstufe in bestätigten 5-W-Schritten mit mindestens einer Sekunde Abstand an. Gleichmäßig weiter treten und den Gang beibehalten. Angeforderte, bestätigte und gemessene Leistung stehen getrennt im Fenster, dazu „Stufe n von 4“ mit verbleibender Haltezeit und eine Auswertung je Stufe (Mittel, Min–Max, Abweichung, Toleranz ±5 %, mindestens ±5 W, ab 10 s nach Erreichen der Stufe). Die virtuelle Strecke steht während des Tests still. Gesamtdauer nominal 9:47 min.

**Leistungsstufentest sofort beenden** sendet Stop und trennt den Trainer. Dasselbe geschieht automatisch nach der letzten Stufe. Bei unerwarteter Last aufhören zu treten und Stop drücken. Vor dem Start verlangt RouteRide frische Messwerte, 70–110 U/min und einen passenden Leistungsbereich. Der Test begrenzt die Sollleistung auf 200 W und das geschätzte Kurbelmoment auf 30 Nm. Der Server beendet ihn spätestens nach 12 Minuten, sofort bei fehlenden oder veralteten Messwerten, unter 55 oder über 120 U/min, über 260 W Messleistung oder bei Kommunikationsfehlern, und nach 3 Sekunden unter 65 oder über 110 U/min bzw. über 230 W. Während einer solchen Warnung wird die Last nicht weiter erhöht. Er startet anschließend erst nach erneuter ausdrücklicher Freigabe und neuer Vorbereitung.

## Auswertung

Nach Testende das Werkzeugfenster schließen. Im Hauptscreen steht unter der Testführung der Pfad zur ZIP-Datei in `Downloads/RouteRide-Tests`. Sende diese ZIP und beschreibe, wie Lastaufbau, 200-W-Stufe und Rückkehr auf 150 W spürbar waren.

- `leistungstest.json` enthält Test-ID, die geplanten Stufen, Ergebnis, Stopbestätigung und `fixed_stage_results` (Auswertung je Stufe).
- `messwerte.csv` enthält Phasen, angeforderte und bestätigte Sollwerte, gemessene Leistung und Kadenz.
- `ereignisse.jsonl` enthält FTMS-Befehle und Antworten mit den Rohbytes (`payload_hex`, z. B. `05 96 00` = 150 W; `response_hex`, z. B. `80 05 01` = bestätigt).
- `testablauf.json` enthält die Programmversion und die Aufzeichnungsdaten.

Vergleiche bei jeder Haltephase die eingeregelte Messleistung mit dem Sollwert. Die FTMS-Bestätigung dokumentiert die Annahme der Vorgabe. Die Messwerte und dein Fahreindruck dokumentieren die tatsächliche Lastwirkung.
