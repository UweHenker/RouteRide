# Virtuelle Schaltung mit Trainerlast (#23)

Im Streckenfenster **Trainer oder Abschnitt manuell wählen** öffnen. Unter **Virtuelle Schaltung mit Trainerlast** auf **Trainer für virtuelle Schaltung suchen** klicken, KICKR CORE 809F auswählen und vorbereiten. Nach der Fähigkeitenprüfung mit mindestens 20 U/min treten, bis frische Watt- und Kadenzwerte angezeigt werden, dann starten. Andere Apps dürfen die Trainersteuerung nicht belegen.

Dieser ausdrücklich gewählte Modus koppelt die 24 virtuellen Gänge an FTMS-Leistungsbefehle. Mehr Übersetzung erhöht bei gleicher Fahrsituation die berechnete Last. Steigung, Luft-/Rollwiderstand und virtuelle Beschleunigung gehen ebenfalls ein. Bergab sinkt die Last, bei nicht positiver Gesamtkraft wird 0 W angefordert. Der Trainer kann mechanischen Restwiderstand haben und treibt das Rad nicht aktiv an.

Gangwahl bleibt rechts im Windows-Dashboard und in der iPhone-Fernsteuerung. Beide bedienen denselben Sessionzustand mit Controllerrechten. Zwift Click ist separat und wird hierfür nicht benötigt. Gang und Übersetzung werden sofort angezeigt; der nächste gültige Messwert übernimmt den Gang für den Lastbefehl. Die bestätigte Sollleistung sowie der zuletzt verwendete Gang stehen im Dashboard, weitere Modellwerte in den Einstellungen.

Die erste Ausbaustufe ist auf 100 W, geschätzte 10 Nm, 1 Nm/s und höchstens 20 W/s nach oben begrenzt. Gerätegrenzen/Raster können weiter begrenzen. Große Gänge können deshalb denselben begrenzten Sollwert erreichen. Die Anzeige zeigt Sollwerte, keine gemessene Kraft. Keine parallelen Steigungs- und Leistungsbefehle. Der separate Modus **Experimentelle Streckenlast** arbeitet weiterhin ohne Gangkopplung, die übliche Bluetooth-Messfahrt bleibt lesend.

## Prüfung am KICKR

Diese Schritte wurden noch nicht physisch ausgeführt. Für die Abnahme #23 bitte Version, KICKR-Modell/Firmware, gemeldete Power-Range und Zeitpunkt dokumentieren:

1. Mit kleiner Übersetzung starten. Vorbereitung darf keine Last auslösen, Start fordert zunächst 0 W an.
2. Auf flacher oder leicht ansteigender Route bei gleichmäßiger Kadenz vorsichtig hoch-/herunterschalten. Bestätigten Watt-Sollwert, Befehls-Gang und tatsächliches Gefühl vergleichen. Begrenzung kann Unterschiede deckeln.
3. Bergab Entlastung prüfen. Kein aktiver Vortrieb wird erwartet.
4. Pause drücken und Entlastung/Stopbestätigung prüfen. Fortsetzen beginnt erneut bei 0 W; von selbst darf die Fahrt nicht fortsetzen.
5. Mit niedriger Last aufhören zu treten. RouteRide muss pausieren. Bei Funkverlust muss der Fehler sichtbar werden, es dürfen keine neuen Lastbefehle folgen. Ohne Stopbestätigung tatsächliche Entlastung direkt am Trainer prüfen und die Fahrt dort beenden.
6. Windows- und iPhone-Gangwahl bei exklusiven Steuerrechten prüfen. Firmware, Werte und tatsächliche Ergebnisse in #23/#9 festhalten.

Wenn die Vorbereitung scheitert, zeigt RouteRide den fehlgeschlagenen Bluetooth- oder FTMS-Schritt an. **Werkzeuge → Trainerdiagnose und Bericht** öffnet die Details und den JSON-Download. Der Bericht enthält den tatsächlich gelesenen Leistungsbereich auch dann, wenn dessen Untergrenze oder Raster den Start sperrt. Für einen neuen Versuch **Trainer erneut auswählen** öffnen, **Trainer für virtuelle Schaltung suchen** anklicken, das Gerät erneut wählen und **Training vorbereiten** anklicken. Die Strecke bleibt ausgewählt. **Bluetooth-Geräte suchen** ermöglicht eine separate Messfahrt ohne Laststeuerung. Bei Fehler oder unklarem Stop direkt am Trainer beenden. Nach einem Verbindungsverlust die Fahrt ausdrücklich neu vorbereiten.

[Strategie und Grenzen](adr/0015-ftms-gear-load.md) · [Issue #23](https://github.com/UweHenker/RouteRide/issues/23)

Der Bluetooth-Verbindungsaufbau fragt gezielt den FTMS-Dienst des gewählten Geräts ab. Die Dienstauflösung, Merkmalsabfragen und Abonnements haben eigene Zeitlimits innerhalb der Vorbereitung. Der JSON-Bericht unterscheidet beim Verbindungsaufbau zwischen Zeitlimit, fehlender Verbindung, verweigertem Zugriff und einem Fehler des Betriebssystems. Er enthält dessen numerischen Code, falls verfügbar. Die Vorbereitung läuft ohne Steuerbefehle. Die Schutzbedingungen für den Start gelten auch beim erneuten Versuch.
