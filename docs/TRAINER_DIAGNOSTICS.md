# Trainerdiagnose (#65)

**Werkzeuge → Trainerdiagnose und Bericht** öffnen. Beim Öffnen des
Einstellungsfensters wird eine Momentaufnahme abgerufen; **Diagnose aktualisieren**
liest erneut. Es gibt keinen automatischen Scan, Verbindungsversuch, zusätzlichen
Messwertleser oder physischen Befehl. Der Bericht kann auch ohne vorbereitete Fahrt
heruntergeladen werden.

Quelle, Zustand, Messwertalter, Leistung, Kadenz und Trainer-Geschwindigkeit beziehen
sich auf den angezeigten Abrufzeitpunkt. Nullwerte sind gültig; unbekannte/veraltete
Werte bleiben unbekannt. Nach einem Fehler zuerst Hinweise prüfen und anschließend
bewusst eine neue Fahrt vorbereiten. Kein automatisches Wiederanfahren.

**App-Modus** beschreibt den tatsächlich freigegebenen Adaptermodus. Bei Bluetooth
werden zusätzlich die bei der Verbindung gelesenen FTMS-Featurebits angezeigt.
Diese Rohbits beschreiben die vom Gerät gemeldeten Fähigkeiten. Die tatsächliche
Laststeuerung und die Cog-/Click-Kompatibilität werden in separaten Gerätetests geprüft.

**Diagnosebericht herunterladen** speichert die zuletzt erfolgreich abgerufene
Momentaufnahme mit Ablaufprotokoll als `routeride-diagnose.json`. Wenn du den
Bericht weitergibst, gibst du auch die darin enthaltenen Leistungs- und Kadenzwerte
weiter. Der Download bleibt lokal.

API: `GET /api/v1/trainers/diagnostics`, optional `?download=true` für einen
Dateidownload. LAN-Anmeldung und bestehende Originregeln gelten; angemeldete Leser
können den rein lesenden Bericht ebenfalls öffnen.

## Ablaufprotokoll

Der JSON-Download unter **Werkzeuge → Trainerdiagnose und Bericht** enthält ein chronologisches Ablaufprotokoll seit RouteRide-Start. Es erfasst Streckenimport, Bedienaktionen im Trainerdialog, Suchmodus, Suche und Ergebnis, GATT-Verbindung und FTMS-Abfragen, Start/Pause/Stop sowie Statuswechsel. Die Datei enthält technische Fehlercodes, jedoch keine Streckennamen, GPS-Daten, Bluetooth-Adressen oder Zugangsdaten. Die letzten 1.024 Ereignisse bleiben im Speicher. Bei einem Fehler den Bericht vor dem Neustart herunterladen.

## Trainer prüfen

**Werkzeuge → Trainer prüfen** ersetzt den früheren eigenständigen Wahoo-Bluetooth-Test und den KICKR-Leistungstest ([ADR 0021](adr/0021-echte-streckenfahrt.md)). Voraussetzung: RouteRide mit Bluetooth gestartet, keine aktive Fahrt, andere Trainer-Apps geschlossen.

1. **Trainer suchen** sucht ausdrücklich nach FTMS-Trainern (Suchmodus `ble_check`).
2. Trainer wählen und **Prüfen (etwa 15 s)** klicken. Dabei leicht treten.
3. RouteRide verbindet lesend, liest Fähigkeiten (Feature) und Leistungsbereich (Supported Power Range), hört etwa 15 Sekunden auf Indoor Bike Data und trennt danach.

Angezeigt werden: Leistungsbereich, steuerbare Ziele und Messgrößen mit den rohen Feature-Bits, Anzahl lesbarer Pakete, alle gesehenen Flags und je Paket Zeit, Flags, Leistung, Kadenz, Tempo und Rohbytes. Pakete, die RouteRide nicht auswerten kann (zum Beispiel mit Bit 5 Widerstandsstufe), werden mit Hinweis gezeigt statt die Prüfung abzubrechen. So lässt sich klären, welche Flags ein Gerät tatsächlich sendet.

Die Prüfung schreibt **nie** auf den Control Point: Der verwendete Transport (`BleakCheckTransport`) verweigert jeden Schreibzugriff, und `tests/test_trainer_check.py` belegt, dass kein Befehl gesendet wird. Eine Auswahl gilt nur für eine Prüfung und kann keine Fahrt vorbereiten. Das letzte Ergebnis steht ohne Gerätename und Adresse im Diagnosebericht (`trainer_check`).
