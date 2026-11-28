# Trainerdiagnose (#65)

**Einstellungen → Trainerdiagnose und Bericht** öffnen. Beim Öffnen des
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
Diese Rohbits sind eine Geräteangabe, kein Nachweis einer funktionierenden
Laststeuerung. Die aktuelle Bluetooth-Anbindung liest weiterhin nur Telemetrie.
Firmware und Cog-/Click-Kompatibilität sind noch nicht validiert.

**Diagnosebericht herunterladen** speichert die zuletzt erfolgreich abgerufene
Momentaufnahme als `routeride-diagnose.json`. Nach fehlgeschlagener Aktualisierung
ist der Download gesperrt. Enthalten sind nur technische Zustände und Messwerte;
keine Strecke, GPS-Koordinaten, Routennamen, Geräteadressen, Zugangsdaten oder lokalen
Pfade. Wenn du den Bericht weitergibst, gibst du auch die darin enthaltenen
Leistungs-/Kadenzwerte weiter. Es findet kein automatischer Upload statt.

API: `GET /api/v1/trainers/diagnostics`, optional `?download=true` für einen
Dateidownload. LAN-Anmeldung und bestehende Originregeln gelten; angemeldete Leser
können den rein lesenden Bericht ebenfalls öffnen. Keine Datenmigration.
