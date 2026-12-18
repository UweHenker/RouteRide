# Testplan: Leistungsstufentest 100 → 150 → 200 → 150 W

> **Abgelöst durch [ADR 0021](adr/0021-echte-streckenfahrt.md) (RR-RIDE-1, Dezember 2026).** Die hier beschriebene Funktion ist aus RouteRide entfernt. Das Dokument bleibt nur als Verlauf erhalten.

**Ziel:** Prüfen, dass RouteRide die Watt-Sollwerte korrekt an den Wahoo KICKR CORE 2 überträgt (FTMS „Set Target Power“, ERG) und dass der Trainer die Last tatsächlich einregelt.
**Gerät:** Wahoo KICKR CORE 2 über Bluetooth (FTMS), Windows 11 mit installierter RouteRide-MSI.
**Dauer:** etwa 10 Minuten Fahrt, mit Vorbereitung und Auswertung etwa 25 Minuten.
**Status:** Softwaretests mit Fake-Trainer bestanden. Am echten KICKR noch nicht durchgeführt; dieser Plan ist die Hardwareabnahme.

## 1. Programmablauf

| Stufe | Sollwert | Haltedauer | Rampe davor | Erwartete Messleistung (ab 10 s Haltezeit) |
| --- | ---: | ---: | --- | ---: |
| Start | 0 W | 1 s | – | – |
| 1 | 100 W | 3 min | 0 → 100 W, 5 W/s (19 s) | 95–105 W |
| 2 | 150 W | 3 min | 100 → 150 W, 5 W/s (9 s) | 142,5–157,5 W |
| 3 | 200 W (kurz) | 1 min | 150 → 200 W, 5 W/s (9 s) | 190–210 W |
| 4 | 150 W | 2 min | 200 → 150 W, 5 W/s (9 s) | 142,5–157,5 W |
| Ende | Stop (0x08 0x01), Trennen | – | – | – |

Nominal 587 s (9:47 min); durch Bestätigungslaufzeiten real etwa 10 Minuten. Der Server bricht spätestens nach 12 Minuten ab.

**Toleranz:** ±5 % vom Sollwert, mindestens ±5 W. Der KICKR CORE 2 ist mit ±2 % Messgenauigkeit angegeben; der Rest deckt die ERG-Regelung und ungleichmäßiges Treten ab. Ausgewertet werden alle Messwerte ab 10 s nach dem bestätigten Erreichen der Stufe.

## 2. Was an den Trainer gesendet wird

Alle Befehle gehen an den FTMS Control Point (UUID `2AD9`). Jede Zahl ist ein vorzeichenbehafteter 16-Bit-Wert, Little-Endian, Auflösung 1 W. Der Trainer antwortet jeweils mit `80 <Opcode> 01` (Erfolg). Ohne diese Antwort innerhalb von 3 s bricht der Test ab.

| Zweck | Gesendete Bytes | Erwartete Antwort |
| --- | --- | --- |
| Steuerung anfordern | `00` | `80 00 01` |
| 0 W vor dem Start | `05 00 00` | `80 05 01` |
| Start | `07` | `80 07 01` |
| 100 W | `05 64 00` | `80 05 01` |
| 150 W | `05 96 00` | `80 05 01` |
| 200 W | `05 c8 00` | `80 05 01` |
| Stop | `08 01` | `80 08 01` |

Zwischenstufen folgen demselben Muster, zum Beispiel 105 W = `05 69 00`. Vor dem Start liest RouteRide den unterstützten Leistungsbereich (UUID `2AD8`). Der Test ist nur verfügbar, wenn das Minimum 0 W ist, das Maximum mindestens 200 W beträgt und alle 5-W-Werte genau darstellbar sind.

## 3. Vorbereitung

1. Alte RouteRide-Version mit **Beenden → Anwendung beenden** schließen.
2. Neue MSI installieren (ZIP entpacken, MSI öffnen, Zielordner bestätigen). Unten links in RouteRide muss danach die neue Versionsnummer stehen.
3. Wahoo-App, Zwift und alle anderen Programme schließen, die den KICKR verbinden könnten. Auch am Handy Bluetooth-Apps schließen. FTMS erlaubt nur einen Steuernden.
4. Rad im Trainer, Gang so wählen, dass 70–80 U/min bequem sind (mittleres Kettenblatt/Ritzel). Während des Tests **nicht schalten**: im ERG-Modus regelt der Trainer die Leistung unabhängig vom Gang.
5. Wasser bereitlegen. Bei Unwohlsein sofort aufhören zu treten und **Leistungsstufentest sofort beenden** drücken.

## 4. Durchführung Schritt für Schritt

| # | Aktion | Erwartung / Prüfpunkt | OK? |
| --- | --- | --- | --- |
| 1 | RouteRide über das Startmenü öffnen. | Hauptscreen erscheint, unten „Backend erreichbar“ und die neue Version. | ☐ |
| 2 | **Strecke importieren** → `routeride-leistungstest-100-150-200-150.gpx` wählen. | Flache Strecke, etwa 4,29 km, Höhe konstant 100 m. | ☐ |
| 3 | Rechts unten **Virtuelle Schaltung mit Trainerlast** aufklappen, KICKR auswählen, **Training vorbereiten** klicken. Den grünen Startpfeil **nicht** drücken. | Status „Bereit“. Es wird noch kein Lastbefehl gesendet. | ☐ |
| 4 | Locker 70–80 U/min treten. | Leistung und Kadenz erscheinen in der Wertespalte; Messwertalter unter 2 s. | ☐ |
| 5 | **Werkzeuge → Trainer-Ersttest** öffnen. | Bereich „Leistungsstufentest“. Ablaufkacheln 100 W · 3 min, 150 W · 3 min, 200 W · 1 min, 150 W · 2 min. Starttaste noch grau. | ☐ |
| 6 | Weiter gleichmäßig treten, Häkchen „Ich sitze auf dem Rad …“ setzen, **Leistungsstufentest starten** klicken. | Grüne Anweisung „RouteRide übernimmt die Steuerung“. Bestätigter Sollwert 0 W. Testzeit läuft. | ☐ |
| 7 | Rampe auf 100 W (ca. 20 s). | Angeforderte und bestätigte Leistung steigen gemeinsam in 5-W-Schritten pro Sekunde. Widerstand wird spürbar fester. | ☐ |
| 8 | Stufe 1: 100 W, 3 min. | Anzeige „Stufe 1 von 4: 100 W · noch 3:00 min“ zählt herunter. Nach 10–15 s gemessene Leistung 95–105 W. Kacheln: 100 W grün hervorgehoben. | ☐ |
| 9 | Rampe auf 150 W (ca. 10 s). | Last steigt spürbar. | ☐ |
| 10 | Stufe 2: 150 W, 3 min. | Messleistung 143–158 W. Tabelle „Messleistung je Stufe“ zeigt für Stufe 1 „im Rahmen (±5 W)“. | ☐ |
| 11 | Rampe auf 200 W (ca. 10 s). | Deutlicher Lastanstieg. Kadenz halten. | ☐ |
| 12 | Stufe 3: 200 W, 1 min (kurz). | Messleistung 190–210 W. Text „Kurz 200 W halten“. | ☐ |
| 13 | Rampe zurück auf 150 W (ca. 10 s). | Last lässt **spürbar nach**. Das ist der wichtigste Prüfpunkt für die Rückregelung. | ☐ |
| 14 | Stufe 4: 150 W, 2 min. | Messleistung wieder 143–158 W. | ☐ |
| 15 | Automatisches Ende. | „Test beendet“, „Stop bestätigt“. Trainer ist getrennt, Widerstand fällt weg. | ☐ |
| 16 | Tabelle „Messleistung je Stufe“ ablesen. | Alle vier Stufen „im Rahmen“. Werte notieren (Tabelle unten). | ☐ |
| 17 | Fenster schließen. Im Hauptscreen unter der Testführung den ZIP-Pfad in `Downloads\RouteRide-Tests` ablesen. | ZIP vorhanden. | ☐ |

**Hinweis zur Strecke:** Der Leistungsstufentest ist stationär. Die Position auf Karte und Höhenprofil bleibt während des Tests stehen, weil der Trainer im ERG-Modus feste Watt vorgibt und keine Streckenlast. Die GPX bereitet die Sitzung vor. Ihre Zeitstempel und Wegpunkte bilden den Programmablauf nach (Wegpunkte „Stufe 1: 100 W“ usw. bei 0:20, 3:29, 6:38 und 7:47 min).

## 5. Abbruchregeln (automatisch)

| Bedingung | Reaktion |
| --- | --- |
| Kadenz unter 55 oder über 120 U/min | sofortiger Abbruch |
| Messleistung über 260 W | sofortiger Abbruch |
| Keine oder veraltete Messwerte (über 5 s) | sofortiger Abbruch |
| Kadenz unter 65 oder über 110 U/min oder Messleistung über 230 W | rote Warnung; Abbruch, wenn das länger als 3 s anhält. Während der Warnung wird die Last nicht erhöht. |
| Trainer bestätigt einen Befehl nicht (3 s) oder lehnt ihn ab | Abbruch „Trainer hat einen Sollwert nicht bestätigt“ |
| Gesamtzeit über 12 min | Abbruch „Zeitlimit“ |
| Taste **Leistungsstufentest sofort beenden** | Stop hat Vorrang, auch vor einem wartenden Befehl |

Nach jedem Abbruch: Stop `08 01` und Trennen. Kein automatischer Neustart. Für einen neuen Versuch **Trainer erneut vorbereiten** und neu freigeben.

Optionaler Prüfpunkt Abbruch: In Stufe 1 kurz (unter 3 s) auf 60 U/min fallen lassen. Erwartung: rote Warnung, danach läuft der Test weiter.

## 6. Auswertung

**Ergebnistabelle (vom Bildschirm oder aus `leistungstest.json` → `fixed_stage_results`):**

| Stufe | Soll | Mittel gemessen | Min–Max | Abweichung | im Rahmen? |
| --- | ---: | ---: | ---: | ---: | --- |
| 1 | 100 W | | | | |
| 2 | 150 W | | | | |
| 3 | 200 W | | | | |
| 4 | 150 W | | | | |

**Belege im ZIP:**

- `ereignisse.jsonl`: jede gesendete Bytefolge (`ftms_command`, Feld `payload_hex`, z. B. `"05 96 00"` mit `target_power_w: 150`) und jede Antwort (`ftms_response`, Feld `response_hex`, z. B. `"80 05 01"`). Prüfen: Für jedes `payload_hex` mit `05` folgt eine Antwort `80 05 01`. Am Ende `fixed_power_stage_result` je Stufe und `fixed_power_test_finished`.
- `leistungstest.json`: Test-ID, Programm, Ergebnis, Stopbestätigung, Auswertung je Stufe.
- `messwerte.csv`: Zeitverlauf von angeforderter, bestätigter und gemessener Leistung sowie Kadenz.
- `testablauf.json`: Programmversion.

**Bestanden**, wenn

1. alle vier Stufen „im Rahmen“ sind,
2. jeder Sollwert-Befehl mit `80 05 01` bestätigt wurde,
3. die Rückregelung von 200 auf 150 W spürbar und messbar war,
4. Stop bestätigt und der Trainer getrennt wurde.

**Bitte zurückmelden:** ZIP-Datei, ausgefüllte Ergebnistabelle und eine kurze Beschreibung, wie sich Lastaufbau, 200-W-Stufe und Rückkehr auf 150 W angefühlt haben.

## 7. Bekannte Grenzen

- Der Test prüft die Leistungsvorgabe (ERG). Steigungssimulation (SIM) und virtuelle Gänge auf der Strecke prüft er nicht.
- Eine Bestätigung `80 05 01` heißt nur, dass der Trainer den Befehl angenommen hat. Ob die Last ankommt, zeigen erst die Messwerte und dein Fahreindruck.
- Der KICKR misst die Leistung selbst. Ein unabhängiger Leistungsmesser (Pedale) wäre ein zusätzlicher Vergleich, wird aber nicht benötigt.
