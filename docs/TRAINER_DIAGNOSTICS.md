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

## Unabhängiger Bluetooth-Test

Windows x64: **Wahoo-Bluetooth-Test.cmd** aus dem RouteRide-Ordner öffnen oder das eigenständige Test-ZIP vollständig entpacken und dieselbe Datei starten. RouteRide und andere Trainer-Apps vorher schließen. Den KICKR einschalten und für die Messwertprüfung die Pedale leicht bewegen. Der Test sucht standardmäßig **KICKR CORE 809F**. Für einen abweichenden Namen kann `Wahoo-Bluetooth-Test.cmd --name "Gerätename"` aus der Eingabeaufforderung gestartet werden.

Der Test verbindet sich über Bleak zunächst gezielt mit FTMS. Falls Verbindungsaufbau oder Auslesen des FTMS-Profils scheitern, prüft er danach separat die vollständige Geräte-Dienstauflösung. Er liest Fähigkeiten und Leistungsbereich und wartet auf ein Messwertpaket. Es werden keine Trainersteuerung oder Lastbefehle ausgelöst. Der Bericht liegt unter `%LOCALAPPDATA%\RouteRide\Diagnose`. Der Starter zeigt den Ordner nach dem Test an.

Der [eigenständige KICKR-Leistungstest](KICKR_POWER_TEST.md) baut auf diesem Test auf und steuert nach ausdrücklicher Freigabe vier feste Leistungsstufen an.
