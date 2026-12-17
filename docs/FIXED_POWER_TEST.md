# 100-W-Vergleichstest und 300-W-Obergrenze

Version zum Nutzerauftrag #130. Der erfolgreiche Wahoo-Vergleich (100 W bei 72 U/min und 150 W bei 77 U/min) ist die Referenz für diesen Test in RouteRide. Die tatsächliche Gerätewirkung dieser RouteRide-Version ist noch zu prüfen.

## Installieren und vorbereiten

1. RouteRide schließen. Das neue ZIP entpacken und die enthaltene MSI installieren.
2. Die Wahoo-App und andere Trainerprogramme vollständig beenden. RouteRide mit Bluetooth starten.
3. Im Hauptscreen eine GPX laden (die beiliegende 1,5-km-Teststrecke genügt).
4. Rechts unten **Virtuelle Schaltung mit Trainerlast** wählen, Suche abwarten und **Training vorbereiten** anklicken. Den grünen Startpfeil für die GPX-Fahrt **noch nicht** drücken. Eine bereits laufende Fahrt erst mit Stop beenden und neu vorbereiten.
5. **Werkzeuge → Trainer-Ersttest** öffnen. Bei vorbereiteter virtueller Schaltung erscheint dort **100-W-Vergleich mit der Wahoo-App**.
6. Gleichmäßig mit etwa **70–80 U/min** treten. Leistung und Kadenz müssen bekannt und frisch sein. Die Testfreigabe erfordert 70–110 U/min, höchstens 200 W gemessene Leistung und einen auswertbaren Trainer-Leistungsbereich mit den benötigten 5-W-Stufen.
7. Das Häkchen für **bis 100 W und 15 Nm** setzen und **100-W-Vergleichstest starten** drücken. Erst diese Aktion sendet Lastbefehle. Die Aufzeichnung beginnt automatisch; bei fehlendem Speicher wird der Start abgewiesen.

## Während des Tests

Die großen Anweisungen wechseln automatisch nach den tatsächlich bestätigten Laststufen. Angeforderte Leistung, bestätigter aktiver Sollwert und gemessene Leistung stehen getrennt auf dem Bildschirm. Nicht schalten; möglichst gleichmäßig treten.

| Abschnitt | Deine Aufgabe |
|---|---|
| Anlauf 0 → 50 W | Gleichmäßig weiter treten. Die Vorgabe steigt um höchstens 5 W pro bestätigter Stufe, mit mindestens einer Sekunde Abstand. |
| 50 W, etwa 10 Sekunden | Gefühl und gemessene Leistung merken. |
| Rampe 50 → 100 W | Gleiche Kadenz beibehalten, Lastaufbau abwarten. |
| 100 W, etwa 30 Sekunden | Mit dem Wahoo-Test vergleichen: liegt die Messleistung nach Einregelung ungefähr bei 100 W und passt die Anstrengung? |
| Rampe 100 → 50 W | Entlastung beobachten. |
| 50 W, etwa 10 Sekunden | Anschließend folgen automatisch Stop und Trennen. |

Der Server beendet den Test spätestens nach 90 Sekunden, auch wenn der Browser geschlossen wurde. Langsame Bestätigungen verlängern einzelne Stufen; die Gesamtdauer bleibt begrenzt. **100-W-Test sofort beenden** funktioniert auch während der Last aufgebaut wird. Unter 65 bzw. über 110 U/min, bei fehlenden oder veralteten Messwerten, über 200 W Messleistung, unbestätigten Befehlen oder Verbindungsverlust wird abgebrochen. Bei unerwarteter Belastung aufhören zu treten. Es gibt keine automatische Wiederaufnahme.

Der Test bewegt die virtuelle GPX-Position nicht. Er prüft dieselbe FTMS-Leistungsübertragung wie die Streckenlast, mit fester Testvorgabe statt Steigungs-/Gangberechnung. Nach dem Test für die nächste Fahrt neu suchen und vorbereiten. Eine Befehlsbestätigung ist kein Beweis der mechanischen Gerätewirkung.

## Dateien für die Auswertung

Die Dateien entstehen automatisch im Windows-Downloadordner unter `RouteRide-Tests/<Zeitpunkt_Kennung>/`. Die ZIP liegt daneben. Den tatsächlichen Pfad zeigt die Testführung im Hauptscreen; nach dem Test das Werkzeugfenster schließen und dort nachsehen.

- `leistungstest.json`: Testart, ID, Status, Phase, Laufzeit, letzte Soll-/Bestätigungswerte, gemessene Leistung/Kadenz und Stopbestätigung.
- `messwerte.csv`: Verlauf einschließlich `test_target_power_w`, `test_confirmed_power_w`, `test_phase`, `test_elapsed_s` sowie Messleistung und Kadenz. Dies sind regelmäßig gelesene Statuswerte; bei Speicherverzögerungen können Zwischenstufen fehlen.
- `ereignisse.jsonl`: vollständige persistierte Befehlsfolge einschließlich der bestätigten Leistungsstufen.
- `diagnose.json`, `testablauf.json` und die ID-bezogenen Zustands-/Streckenexporte ergänzen den Bericht.

Dieser stationäre Test erzeugt keine reguläre Trainingshistorie; eine fehlende `training.csv` ist hier erwartbar. Die ZIP wird erst als abgeschlossen angezeigt, wenn die Dateien geschrieben sind. Bei einem Fehler erscheint der Speicherfehler ausdrücklich. Bitte die ZIP und die Beobachtung senden: Fühlten sich 50 und 100 W wie in Wahoo an? Welche Messleistung wurde angezeigt?

## 300 W für die normale Streckenfahrt

Auf ausdrücklichen Nutzerwunsch ist die Obergrenze des **normalen Modus Virtuelle Schaltung mit Trainerlast jetzt 300 W** statt 100 W. Das geschätzte Kurbelmoment ist dabei auf 45 Nm begrenzt, damit 300 W bei etwa 70–80 U/min nicht an der alten 10-Nm-Grenze scheitern. Die Last steigt weiterhin höchstens um 1 Nm/s und 20 W/s; niedrigere gemeldete Gerätegrenzen und das Leistungsraster gelten zusätzlich. Es wird nicht automatisch auf 300 W geregelt: Strecke, Gang und Kadenz bestimmen weiterhin den benötigten Sollwert. Unter 20 U/min wird entlastet, fehlende Werte führen weiter zur Pause/Beendigung ohne automatische Wiederaufnahme. Der getrennte Simulationsmodus bleibt bei ±3 %.

Der feste Vergleichstest bleibt ausdrücklich bei **100 W / 15 Nm**. Eine 300-W-Intervallprüfung ist nicht Teil dieses Tests.
