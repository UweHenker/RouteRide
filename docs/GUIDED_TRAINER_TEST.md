# Geführter positionsabhängiger Trainertest

> **Abgelöst durch [ADR 0021](adr/0021-echte-streckenfahrt.md) (RR-RIDE-1, Dezember 2026).** Die hier beschriebene Funktion ist aus RouteRide entfernt. Das Dokument bleibt nur als Verlauf erhalten.

Korrektur #122 nach den Protokollen von Version 0.2.3501. Aktuelle normale Lastgrenzen nach #130: 300 W / 45 Nm; SIM bleibt ±3 %. Der separate stationäre Leistungsstufentest ist in FIXED_POWER_TEST.md beschrieben. Die empfohlene Quelle für diesen Test ist **Virtuelle Schaltung mit Trainerlast**. Die Positionsmeldungen schalten, starten oder pausieren niemals selbst.

## Start

1. RouteRide schließen und die neue MSI installieren. Dann starten.
2. Rechts im Hauptscreen **Testführung beginnen oder fortsetzen** wählen. Die automatische lokale Aufzeichnung beginnt.
3. Eine bestehende Fahrt zuerst mit Stop beenden. **Integrierte Teststrecke laden** wählen. Alternativ `fixtures/gpx/routeride-guided-test-1500m.gpx` importieren. Beide Wege verwenden exakt dieselben GPX-Bytes (1,5 km, ein Segment).
4. Rechts unten **Virtuelle Schaltung mit Trainerlast** auswählen, Suche abwarten, **Fahrt für den Test vorbereiten**. Kurz treten, bis frische Leistung/Kadenz verfügbar sind. Der große Text erklärt den grünen Pfeil.
5. Nach erfolgreicher Vorbereitung die Beobachtung bestätigen, Gang 4 einstellen und Start drücken. Bei Fehler ausdrücklich erneut vorbereiten. Die Aufzeichnung bleibt für weitere Verbindungsversuche offen; dadurch entsteht keine automatische Wiederaufnahme.

## Positionsmeldungen während der Fahrt

Die große grün umrahmte Anzeige folgt der **tatsächlich gefahrenen virtuellen Distanz** derselben, geometrisch geprüften Teststrecke. Die nächste Meldung und Restdistanz stehen dabei. Am Anstieg und Gefälle sind die Wegpunkte etwas hinter dem Übergang angeordnet, damit die geglättete Steigungsanzeige stabil ist.

| Distanz | Aufgabe |
|---|---|
| 0 m | Gang 4, gleichmäßig etwa 60–80 U/min antreten. |
| 100 m | Ebene: Gang und Kadenz halten; Modellbedarf, bestätigte Last und Messleistung vergleichen. |
| 350 m | Anstieg etwa +2 %: zunächst denselben Gang und dieselbe Kadenz halten. |
| 450 m | Zwei Gänge hochschalten, Kadenz halten und Lastaufbau abwarten. |
| 520 m | Zwei Gänge herunterschalten und die Last vergleichen. |
| 950 m | Gefälle etwa −2 %: Lastabnahme beobachten. Der Trainer treibt das Rad nicht an. |
| 1050 m | Bei niedriger Last kurz nicht treten, dann wieder antreten. Frische 0 rpm bedeuten Ausrollen. |
| 1250 m | Pause drücken, einige Sekunden warten, kurz treten für frische Daten. Nur ausdrücklich mit Fortsetzen weiterfahren. |
| 1400 m | Stop drücken und Bericht prüfen. Spätestens bei 1500 m endet die Strecke automatisch. |

**Positionsmeldung gelesen** bestätigt nur das Lesen, kein bestandenes Testergebnis. Ungelesene Meldungen bleiben über weitere Wegpunkte und Browserneuladen hinweg erhalten. Ist ein Abschnitt bereits vorbei, steht dies ausdrücklich dabei; Aufgaben nicht nachträglich im falschen Gelände ausführen. Die manuelle ausführliche Anleitung und die Tasten **Beobachtung passt**, **Problem notieren**, **Aufgabe übersprungen** bleiben getrennt. Ein positives Ergebnis ist vor dem zugehörigen Wegpunkt bzw. nach Ende seines Abschnitts gesperrt.

Bei Pause werden Fahranweisungen durch einen Pausenhinweis ersetzt. Bei veralteten Live-Daten oder Messwerten werden keine neuen Fahranweisungen freigegeben. Eine andere Route erhält keine falschen 1,5-km-Anweisungen; die Anzeige fordert den Wechsel auf die Teststrecke. Bei Verlust der Verbindung keine automatische Wiederaufnahme.

## Dateien auf dem Trainer-PC

Unter dem tatsächlichen Windows-Downloadordner entsteht `RouteRide-Tests/<Zeitpunkt_Kennung>/`. Bei umgeleiteten Downloads verwendet Windows den bekannten Downloadordner. Der genaue Pfad, Speicherzeitpunkt und Fehler erscheinen im Hauptscreen. Keine Daten werden automatisch hochgeladen.

- `testvorlage-1500m.gpx`: eindeutig gekennzeichnete **Vorlage**, nicht die Behauptung, dass diese gefahren wurde.
- `strecke-<Session-ID>.gpx`: abgeleiteter Export der **tatsächlich gewählten Segmentkoordinaten und Originalhöhen**. Keine Original-GPX-Zeitstempel und kein Originaldatei-Ersatz.
- `zustand-<Session-ID>.json`: letzter Zustand jedes Versuchs, auch fehlgeschlagener Vorbereitungen.
- `messwerte.csv`: regelmäßig gelesene Statuswerte mit Session-ID. Die Diagnose und `trainingszustand.json` beziehen sich auf den letzten Versuch, nicht dauerhaft auf den ersten Verbindungsfehler.
- `testablauf.json`: Beobachtungen, gelesene Positionsmeldungen, Route-Zuordnung und Abschlussgrund.
- `ereignisse.jsonl` und `diagnose.json`: Ereignisfolge und Diagnose. Befehlsbestätigung ist kein Beweis der mechanischen Bremswirkung.
- `training-<Session-ID>.csv` und `training.csv`: vollständiger Historienexport einer gestarteten terminalen Fahrt; die Datei ohne ID ist der zuletzt exportierte Stand.

Ein fehlgeschlagener Versuch beendet die Aufzeichnung nicht; nach expliziter erneuter Vorbereitung wird die neue Session aufgenommen. Ein reguläres Fahrtende, **Testdateien jetzt abschließen**, Anwendungsschluss oder spätestens eine Stunde schließt die ZIP-Datei neben dem Ordner ab. Nach einem Fahrtfehler kann die ZIP mit **Testdateien jetzt abschließen** erzeugt werden. Der Abschluss der Dateien stoppt die Rolle nicht; dazu Stop verwenden. Speicherfehler werden sichtbar gemeldet. Die reale Gerätewirkung bleibt am KICKR zu prüfen.

Die Anzeige beendet die Aufzeichnung erst, wenn Historienexport und ZIP fertig geschrieben sind. Während des Abschlusses wird der Speicherstatus weiter aktualisiert.
