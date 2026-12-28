# Virtuelle Schaltung mit Trainerlast (#23)

Rechts unten unter **Trainereinstellungen → Trainereinstellung** den Modus **Virtuelle Schaltung mit Trainerlast** wählen. RouteRide sucht automatisch nach dem KICKR. Anschließend eine Strecke über **Strecke importieren** wählen und auf dem Hauptscreen **Training vorbereiten** anklicken. Nach erfolgreicher Fähigkeitenprüfung ggf. kurz treten, bis frische Watt- und Kadenzwerte erscheinen, dann starten. Gemeldete 0 W/0 U/min sind gültig; der Start fordert zunächst 0 W an.

Dieser ausdrücklich gewählte Modus koppelt die 24 virtuellen Gänge an FTMS-Leistungsbefehle. Mehr Übersetzung erhöht bei gleicher Fahrsituation die berechnete Last. Die Last folgt Steigung, Luft- und Rollwiderstand. Die virtuelle Fahrphysik integriert Beschleunigung und Ausrollen. Bergab sinkt die Last, bei nicht positiver Straßenkraft wird 0 W angefordert. Der Trainer kann mechanischen Restwiderstand haben und treibt das Rad nicht aktiv an.

Gangwahl bleibt rechts im Windows-Dashboard und in der iPhone-Fernsteuerung. Beide bedienen denselben Sessionzustand mit Controllerrechten. Dieselbe Steuerung läuft auch [über WLAN](KICKR_WLAN.md) (#256). Gang und Übersetzung werden sofort angezeigt; der nächste gültige Messwert übernimmt den Gang für den Lastbefehl. Die bestätigte Sollleistung sowie der zuletzt verwendete Gang stehen im Dashboard, weitere Modellwerte in den Einstellungen.

Seit [ADR 0021](adr/0021-echte-streckenfahrt.md) ist dies der einzige Modus für echte Streckenfahrten. Grenzen: 300 W, geschätzte 45 Nm, Drehmomentrampe 5 Nm/s und Leistungsrampe höchstens 20 W/s nach oben (0 → 200 W in etwa 10 s). Die Streckensteigung geht mit −10 bis +10 % in die Last ein; eine Kappung wird angezeigt. Nach der Start-Quittung wird der Sollwert einmal erneut gesendet. Gerätegrenzen/Raster können weiter begrenzen. Große Gänge können deshalb denselben begrenzten Sollwert erreichen. Die Anzeige zeigt Sollwerte, keine gemessene Kraft. Die frühere **Experimentelle Streckenlast** (SIM, ±3 %) ist entfernt, die übliche Bluetooth-Messfahrt bleibt lesend.

## Prüfung am KICKR

Diese Schritte wurden noch nicht physisch ausgeführt. Für die Abnahme #23 bitte Version, KICKR-Modell/Firmware, gemeldete Power-Range und Zeitpunkt dokumentieren:

1. Mit kleiner Übersetzung starten. Vorbereitung darf keine Last auslösen, Start fordert zunächst 0 W an.
2. Auf flacher oder leicht ansteigender Route bei gleichmäßiger Kadenz vorsichtig hoch-/herunterschalten. Bestätigten Watt-Sollwert, Befehls-Gang und tatsächliches Gefühl vergleichen. Begrenzung kann Unterschiede deckeln.
3. Bergab Entlastung prüfen. Kein aktiver Vortrieb wird erwartet.
4. Pause drücken und Entlastung/Stopbestätigung prüfen. Fortsetzen beginnt erneut bei 0 W; von selbst darf die Fahrt nicht fortsetzen.
5. Mit niedriger Last aufhören zu treten. RouteRide muss bei gültigen Nullwerten weiter ausrollen und 0 W anfordern. Fehlende Werte sind davon getrennt und pausieren weiterhin. Bei Funkverlust muss der Fehler sichtbar werden, es dürfen keine neuen Lastbefehle folgen. Ohne Stopbestätigung tatsächliche Entlastung direkt am Trainer prüfen und die Fahrt dort beenden.
6. Windows- und iPhone-Gangwahl bei exklusiven Steuerrechten prüfen. Firmware, Werte und tatsächliche Ergebnisse in #23/#9 festhalten.

Wenn die Vorbereitung scheitert, zeigt RouteRide den fehlgeschlagenen Bluetooth- oder FTMS-Schritt an. **Einstellungen → Trainerdiagnose und Bericht** öffnet die Details und den JSON-Download. Der Bericht enthält den tatsächlich gelesenen Leistungsbereich auch dann, wenn dessen Untergrenze oder Raster den Start sperrt. Für einen neuen Versuch **Trainer erneut auswählen** anklicken, im Hauptfenster die Betriebsart prüfen und **Trainer erneut suchen** verwenden und **Training vorbereiten** anklicken. Die Strecke bleibt ausgewählt. **Bluetooth-Geräte suchen** ermöglicht eine separate Messfahrt ohne Laststeuerung. Bei Fehler oder unklarem Stop direkt am Trainer beenden. Nach einem Verbindungsverlust die Fahrt ausdrücklich neu vorbereiten.

[Strategie und Grenzen](adr/0015-ftms-gear-load.md) · [Issue #23](https://github.com/UweHenker/RouteRide/issues/23)

## Korrektur anhand der Trainingsfahrt vom 11. Dezember 2026

Die CSV zeigte bei 2,36 % Steigung und 65 U/min nur 10–16 W Sollleistung. Der vorher verwendete Trägheitsterm aus der virtuellen Beschleunigung reduzierte dabei die Straßenkraft um etwa 28–30 N. Im realen Lastmodus wird dieser Term nicht erneut in die Trainerlast eingespeist. Steigung, virtuelle Geschwindigkeit, Übersetzung und Kadenz bestimmen jetzt die Straßenlast, begrenzt durch die bestehenden Rampen und Grenzwerte. Die 100-W-/10-Nm-Grenze kann bei hohen Gängen Unterschiede begrenzen und bleibt im Test sichtbar.

Das Diagnoseprotokoll enthält gesendete FTMS-Opcodes, Sollleistung in Watt und Bestätigungscodes. Ein Sollwert gilt erst nach einer erfolgreichen Antwort als bestätigt. Zur Geräteprüfung bei gleicher Kadenz auf einem ansteigenden Abschnitt einige Sekunden pro Gang fahren, erst niedrig beginnen. Danach Pause, Fortsetzen und Ausrollen prüfen und CSV sowie Diagnosebericht herunterladen.

Unter Windows verwendet der Bluetooth-Verbindungsaufbau die vollständige GATT-Dienstauflösung. Im Test am KICKR CORE 809F scheiterte die gefilterte WinRT-Verbindung nach 22 Sekunden. Die vollständige Dienstauflösung war nach 17,3 Sekunden verbunden und lieferte FTMS-Fähigkeiten, den Leistungsbereich und Messwerte. RouteRide gibt der Windows-Verbindung bis zu 25 Sekunden. GATT-Abfragen, Abonnements und Steuerbefehle nutzen ihre eigenen Zeitlimits. Die Vorbereitung läuft ohne Lastbefehle. Der JSON-Bericht enthält den Verbindungsweg, den fehlgeschlagenen Schritt und, falls verfügbar, den numerischen Betriebssystemcode.

## Refactoring #116

Lastplanung und quittierter Ausgang sind getrennt. Das Dashboard zeigt Modellbedarf, bestätigten Sollwert, tatsächliche Messleistung und aktive Testgrenzen. Unter 20 U/min ist der reale Sollwert null, ohne die laufende Fahrt zu pausieren. Der zuletzt erreichte Rampenwert wird 10 s gehalten: Wer in dieser Zeit wieder antritt, startet bei diesem Wert, höchstens bei 45 Nm × Trittfrequenz; danach wieder mit 20 W/s. Nach längerem Ausrollen beginnt der Aufbau bei 0 W. Negative gemeldete Leistung zählt als 0 W und wird in der Diagnose vermerkt. Nur fehlende/veraltete Daten oder explizite Aktionen führen zum Anhalten. [ADR 0016](adr/0016-route-load-controller.md).
