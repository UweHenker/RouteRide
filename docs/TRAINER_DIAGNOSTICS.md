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

Der frühere eigenständige Wahoo-Bluetooth-Test und der KICKR-Leistungstest sind mit [ADR 0021](adr/0021-echte-streckenfahrt.md) entfallen. Die lesende Prüfung ist jetzt **Werkzeuge → Trainer prüfen** in RouteRide.
