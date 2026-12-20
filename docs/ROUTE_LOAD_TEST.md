# RouteRide: Test der überarbeiteten Trainersteuerung (#116)

> **Abgelöst durch [ADR 0021](adr/0021-echte-streckenfahrt.md) (RR-RIDE-1, Dezember 2026).** Die hier beschriebene Funktion ist aus RouteRide entfernt. Das Dokument bleibt nur als Verlauf erhalten.

## Was geändert wurde

Die virtuelle Schaltung berechnet die Straßenlast aus Steigung, Gesamtgewicht, Roll-/Luftwiderstand, virtueller Geschwindigkeit, Übersetzung und Kadenz. Eine eigene reine Lastplanung trennt diesen Bedarf von den Rampen und den quittierten Bluetooth-Befehlen. Es wird kein virtueller Beschleunigungswiderstand erneut auf die reale Bremse zurückgeführt.

Gemeldete **0 U/min** bedeuten Ausrollen. Die Einheit bleibt laufend; unter 20 U/min wird im gangabhängigen Modus **0 W** angefordert. Erneutes Treten ab 20 U/min baut die Last ausgehend von null begrenzt auf. Bei gemeldeten 0 U/min wird auch ein eventuell nachlaufender Wattwert nicht mehr als Antriebsleistung verwendet. Bergauf wird die virtuelle Fahrt langsamer, bergab kann sie weiter beschleunigen. Die Rolle hat mechanischen Restwiderstand und treibt das Fahrrad nicht aktiv an.

**Fehlender** Kadenzwert ist weiterhin ein Sensorproblem. Fehlende Leistung, veraltete Daten oder Befehlsfehler halten die Steuerung an. Frische Daten allein setzen eine manuelle oder fehlerbedingte Pause nicht fort. Start und manuelles Fortsetzen dürfen nun mit frischen 0 W/0 U/min erfolgen. Für den ersten Messwert ggf. kurz treten.

## Die beiden Lastarten

| Auswahl rechts unten | Reale Steuerung | Gangwahl | Grenze dieser Testversion |
| --- | --- | --- | --- |
| Virtuelle Schaltung mit Trainerlast | Berechneter Watt-Sollwert (ERG) | Beeinflusst die berechnete Last | 300 W, geschätzt 45 Nm, Aufbau 1 Nm/s und maximal 20 W/s |
| Experimentelle Streckenlast | Steigung und Rollwiderstand (SIM) | Keine reale Gangkopplung | ±3 %, Aufbau 0,5 Prozentpunkte/s |
| Nur Trainerwerte lesen | Keine Widerstandssteuerung | Keine reale Lastwirkung | Nur Messfahrt |

**Wichtig für die Erwartung:** Diese Testversion bildet hohe Streckenlasten noch nicht unbeschränkt nach. Bei 7,6 % und großem Gang kann bereits die 10-Nm-Grenze greifen. Verschiedene Anstiege fühlen sich dann ähnlich an. Die neue Anzeige meldet das ausdrücklich. Die Grenzen werden mit diesem Refactoring nicht erhöht. Die Schätzung „Originalleistung“ ist kein Lastbefehl an den Trainer.

## Vorbereitung

- [ ] Neue Version starten und Versionsnummer unten kontrollieren.
- [ ] KICKR einschalten, andere steuernde Trainingsapps schließen.
- [ ] Unter **Einstellungen** Fahrer-/Fahrradgewicht prüfen, Steigungsfaktor für diesen Vergleich auf **1** setzen und speichern.
- [ ] Rechts unter der Gangwahl **Trainereinstellungen → Virtuelle Schaltung mit Trainerlast** wählen. Die Suche läuft automatisch. „Nur Trainerwerte lesen“ ist für diesen Test ungeeignet.
- [ ] Über **Strecke importieren** die Datei `fixtures/gpx/routeride-control-test.gpx` aus dem Quellcodeordner auswählen. Falls nötig **Zurück zum Training** und **Training vorbereiten** wählen.
- [ ] Gang **4** einstellen. Kurz treten, bis Watt- und Kadenzwerte erscheinen. Bei Stillstand sind gemeldete 0 U/min gültig, „Unbekannt“ ist ein fehlender Wert.

Die Testdatei ist künstlich: etwa 400 m, fünf Abschnitte von je 80 m: Ebene → +2 % → Ebene → −2 % → Ebene. Die Anzeige glättet Übergänge über 50 m. Deshalb die Abschnitte nach angezeigter Steigung beurteilen, nicht exakt an einer 80-m-Marke. Ohne Zeitstempel gibt es keinen Originalfahrtvergleich. Das betrifft nur diese Testdatei.

## Testablauf

1. [ ] **Start** anklicken. Es darf zunächst nur 0 W angefordert werden. Die Vorbereitung allein darf keine Last auslösen.
2. [ ] Auf der **Ebene** bei etwa 60–80 U/min gleichmäßig treten. Einige Sekunden auf den Lastaufbau warten. Modellbedarf und bestätigter Sollwert zeigt die Hauptansicht seit #198 nicht mehr; den bestätigten Sollwert enthält die aufgezeichnete Fahrt (CSV in der Trainingshistorie). Ein quittierter Sollwert ist keine Messung der tatsächlich erzeugten Pedalkraft.
3. [ ] Bei **+2 %** weiter mit ungefähr gleicher Kadenz treten. Bei vergleichbarer Geschwindigkeit/Gangwahl muss der Modellbedarf höher sein als auf der Ebene. Unterhalb der Grenzen soll auch der bestätigte Sollwert steigen. Gefühl und Anzeigen notieren. Bei einer Grenzmeldung ist die Stärke des Effekts gedeckelt.
4. [ ] Ein bis zwei Gänge **hoch**, anschließend **herunter** schalten, jeweils den Lastaufbau abwarten. Der Modellbedarf reagiert auf die Übersetzung. Die Geschwindigkeit folgt der gemessenen Leistung und Straßenphysik; ein Gangwechsel setzt die Geschwindigkeit nicht direkt.
5. [ ] Auf der erneuten **Ebene** die Entlastung beobachten. Auf der **Abfahrt** sinkt der Bremsbedarf, bei negativer gesamter Straßenkraft auf 0 W. Luftwiderstand kann bei hoher virtueller Geschwindigkeit auch bergab wieder eine positive Last ergeben.
6. [ ] Bei niedriger Last **aufhören zu treten**: Kadenz 0, Sollwert 0, Hinweis „Ausrollen“, Zustand weiter „Training läuft“. Die Geschwindigkeit darf auf der Ebene abfallen und bergab steigen. Keine Kadenz-Fehlerpause bei gültigem Nullwert. Langsames Treten unter 20 U/min entlastet ebenfalls.
7. [ ] Wieder treten. Der Sollwert steigt begrenzt ausgehend von null, kein sprunghafter hoher Widerstand.
8. [ ] **Pause** drücken. Fahrt/Laststeuerung stoppen. Frische Messwerte dürfen sie nicht von selbst fortsetzen. **Fortsetzen** beginnt erneut bei 0 W. Fortsetzen darf auch bei frischen 0 U/min erreichbar sein.
9. [ ] **Stop** drücken. Die Fahrt muss beendet werden. Erst danach die Betriebsart wechseln.

## Optional: native Streckenlast

- [ ] Erst die vorige Fahrt beenden, dann rechts unten **Experimentelle Streckenlast** wählen und neu vorbereiten.
- [ ] Dieselbe Teststrecke starten. „Bestätigte Trainersteigung“ muss dem Vorzeichen der Strecke folgen und sanft wechseln. Gänge verändern hier die reale Last nicht.
- [ ] Bei 0 U/min läuft die virtuelle Fahrt aus, ohne Kadenzpause. Der Trainer bleibt im SIM-Modus, es werden keine Watt-Sollwerte beigemischt.
- [ ] Pause und Stop prüfen. Reale Anstiege über 3 % werden in diesem Test begrenzt und als solche angezeigt.

## Bericht und Abbruch

- [ ] Unter **Einstellungen → Trainerdiagnose und Bericht** nach dem Versuch aktualisieren und JSON herunterladen. Der Bericht enthält Modus, Gang, Streckensteigung und Lastmodell samt Begrenzungen sowie quittierte Sollwerte. Anschließend die Fahrt speichern und bei Bedarf CSV aus der **Trainingshistorie** exportieren.
- [ ] Version, KICKR-Modell/Firmware, gewählten Modus, Gang/Kadenz und beobachtetes Verhalten notieren. Besonders notieren, ob eine Grenzmeldung aktiv war.

Bei unerwartet hoher Last, Schmerzen, Funkfehler oder nicht quittiertem Stop nicht weiter testen, Treten beenden und den Trainer bei Bedarf ausschalten. Das Refactoring wurde mit Fake-FTMS geprüft. Die reale Abnahme am KICKR ist damit noch nicht erbracht.

## Lokale Testversion 0.2.3201 erstellen

Im vorhandenen Quellcodeordner in PowerShell 7, nicht im installierten Programmordner:

```powershell
git fetch origin feat/route-load-control
git switch -c test-route-load-3201 FETCH_HEAD
./installer/windows/build-local.ps1 -Version "0.2.3201"
```

Das Hilfsskript wählt Python 3.12 x64 und schreibt MSI und Begleitdateien immer in `dist-msi` unter dem Quellcodeordner. Es protokolliert nach `build-0.2.3201.log` und zeigt Pfad und SHA256 des MSI. Voraussetzung bleiben die bereits eingerichteten Werkzeuge. Vor dem Installieren RouteRide beenden. Im MSI-Dialog den bestehenden Installationsordner verwenden. Danach Version unten prüfen. Die GPX liegt im Quellcode unter `fixtures/gpx/routeride-control-test.gpx`.
