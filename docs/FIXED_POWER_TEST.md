# RouteRide Leistungsstufentest

Der stationäre Test prüft die FTMS-Leistungssteuerung am Wahoo KICKR CORE 2.
RouteRide gibt die Leistung vor. Du hältst möglichst gleichmäßig 70–80 U/min.

## Vorbereitung und Start

1. RouteRide schließen, das ZIP entpacken und die neue MSI installieren.
2. Wahoo-App und andere Trainerprogramme vollständig schließen. RouteRide mit Bluetooth starten.
3. `Test.GPX` importieren. Die flache Strecke dient zur Vorbereitung der Sitzung.
4. Rechts unten **Virtuelle Schaltung mit Trainerlast** wählen, KICKR auswählen und **Training vorbereiten** anklicken. Den grünen Startpfeil für die GPX-Fahrt unberührt lassen.
5. **Werkzeuge → Trainer-Ersttest** öffnen. Gleichmäßig treten, das Freigabehäkchen setzen und **Leistungsstufentest starten** wählen. RouteRide startet die Aufzeichnung automatisch.

## Ablauf

| Stufe | Sollwert | Haltedauer nach Bestätigung |
| --- | ---: | ---: |
| 1 | 100 W | 20 s |
| 2 | 150 W | 20 s |
| 3 | 200 W | 20 s |
| 4 | 150 W | 20 s |

RouteRide beginnt bei 0 W und fährt jede Zielstufe in bestätigten 5-W-Schritten mit mindestens einer Sekunde Abstand an. Gleichmäßig weiter treten und den Gang beibehalten. Angeforderte, bestätigte und gemessene Leistung stehen getrennt im Fenster. Die virtuelle Strecke steht während des Tests still.

**Leistungsstufentest sofort beenden** sendet Stop und trennt den Trainer. Dasselbe geschieht automatisch nach der letzten Stufe. Bei unerwarteter Last aufhören zu treten und Stop drücken. Vor dem Start verlangt RouteRide frische Messwerte, 70–110 U/min und einen passenden Leistungsbereich. Der Test begrenzt die Sollleistung auf 200 W und das geschätzte Kurbelmoment auf 30 Nm. Der Server beendet ihn spätestens nach 180 Sekunden, bei fehlenden oder veralteten Messwerten, unter 65 oder über 110 U/min, über 230 W Messleistung oder bei Kommunikationsfehlern. Er startet anschließend erst nach erneuter ausdrücklicher Freigabe und neuer Vorbereitung.

## Auswertung

Nach Testende das Werkzeugfenster schließen. Im Hauptscreen steht unter der Testführung der Pfad zur ZIP-Datei in `Downloads/RouteRide-Tests`. Sende diese ZIP und beschreibe, wie Lastaufbau, 200-W-Stufe und Rückkehr auf 150 W spürbar waren.

- `leistungstest.json` enthält Test-ID, die geplanten Stufen, Ergebnis und Stopbestätigung.
- `messwerte.csv` enthält Phasen, angeforderte und bestätigte Sollwerte, gemessene Leistung und Kadenz.
- `ereignisse.jsonl` enthält FTMS-Befehle und Antworten.
- `testablauf.json` enthält die Programmversion und die Aufzeichnungsdaten.

Vergleiche bei jeder Haltephase die eingeregelte Messleistung mit dem Sollwert. Die FTMS-Bestätigung dokumentiert die Annahme der Vorgabe. Die Messwerte und dein Fahreindruck dokumentieren die tatsächliche Lastwirkung.
