# Trainerquelle wählen – Bluetooth-Telemetrie (#57)

Ohne Desktop-Bluetooth bleibt MockTrainer die Voreinstellung. Bei konfiguriertem Desktop-KICKR ist die gangabhängige Trainerlast voreingestellt. Du kannst den neuen Ablauf ohne Trainer vollständig mit dem gekennzeichneten Bluetooth-Testtrainer ausprobieren.

## Ohne Hardware ausprobieren
1. [Aktuellen Feature-Stand starten](START.md). Bleak ist hierfür nicht nötig.
2. Menü **Strecke importieren** öffnen. GPX-Datei einlesen oder gespeicherte Route wählen.
3. Rechts unten auf dem Hauptscreen unter **Trainereinstellung** den **Bluetooth-Testtrainer (simuliert)** wählen. Die Suche läuft automatisch.
4. **Training vorbereiten** klicken. Erst jetzt wird der simulierte Adapter verbunden. Im Hauptfenster bleibt die Quelle sichtbar gekennzeichnet. Nach frischen Daten ausdrücklich starten.
5. Der Testtrainer liefert synthetisch 150 W, 80 U/min, 120 bpm und 18 km/h Trainer-Geschwindigkeit. Leistung treibt die virtuelle GPX-Fahrt; virtuelle und Trainer-Geschwindigkeit können sich unterscheiden. Unter **Einstellungen → Technische Trainingsanzeigen** stehen die Werte.
6. Pause/Fortsetzen und Stop testen. Die virtuelle Fahrt hält bei Pause an, Messwerte werden weiter empfangen. **Werkzeuge → Testwerkzeuge ohne Hardware → Trainingsverbindung unterbrechen** prüft den Fehlerpfad des Testtrainers. Danach neue Fahrt ausdrücklich vorbereiten; keine automatische Wiederaufnahme.
7. Historie und CSV zeigen `ble_test` als Quelle. Nach einem Neustart gilt wieder die Voreinstellung des Desktopstarts. Die Auswahl bleibt beim Schließen des Importdialogs bestehen.

## Später: echten Trainer verwenden
Nur wenn du tatsächlich Geräte suchen möchtest, im Backendverzeichnis zusätzlich installieren:

Mac:
```sh
../.venv/bin/python -m pip install -r requirements-bluetooth.lock
../.venv/bin/python -m routeride.serve --bluetooth
```

Windows / PowerShell:
```powershell
..\.venv\Scripts\python.exe -m pip install -r requirements-bluetooth.lock
..\.venv\Scripts\python.exe -m routeride.serve --bluetooth
```

Dann im Importdialog **Bluetooth-Geräte suchen**, entdecktes Gerät wählen und **Training vorbereiten**. Der Backendcomputer benötigt Bluetooth und die entsprechende Betriebssystemberechtigung; ein Tablet nutzt die Bluetooth-Verbindung des Backendcomputers. Nur FTMS-Anzeigen werden berücksichtigt. Eine leere Liste bedeutet, dass kein entsprechendes Gerät empfangen wurde. Ohne Startoption oder optionale Installation erscheint ein Hinweis. Nach zwei Minuten, erneuter Suche oder bereits verwendeter Auswahl erneut suchen. Während einer aktiven Fahrt ist Suche gesperrt; zuerst die Fahrt beenden.

## Was dieser Modus macht
Leistung, Kadenz und Trainer-Geschwindigkeit werden gelesen, soweit in den unterstützten FTMS-Paketen enthalten. Fehlende Werte erscheinen unbekannt; ohne frische Leistung ist kein Start möglich. Verbindungs-/Protokollfehler und ausbleibende Daten beenden die Verbindung kontrolliert. Fehlende Leistung pausiert die virtuelle Fahrt. Wiederverbindung/Wiederaufnahme erfolgen nie automatisch.

Es werden **keine physischen Start-, Stop-, Steigungs- oder Widerstandsbefehle gesendet**. Start/Pause/Stop betreffen nur die virtuelle Fahrt. Gänge verändern keinen Widerstand. Anzeige und Historie kennzeichnen `ble` (Bluetooth-Messwerte), `ble_test` (synthetische FTMS-Pakete) und `mock` getrennt. Keine bestätigte reale KICKR-/Cog-/Click-Kompatibilität; diese Abnahme erfolgt nach Trainerlieferung in #9 und #23 Phase B.

## Technik und Prüfung
[ADR 0010](adr/0010-readonly-bluetooth-telemetry.md). Lokale und CI-Tests verwenden ausschließlich Fake-Scanner/-Clients/-GATT und MockTrainer. Bleak importieren/installieren führt keinen Scan aus. Bestehende Datenbank bleibt Schema 4; keine gespeicherten Geräteadressen oder automatische Verbindung nach Neustart.

Optionalen Lockfile neu erzeugen (im Repositoryhauptverzeichnis, Python 3.12, uv 0.13.10):
```sh
uv pip compile --python-version 3.12 --universal --no-cache --output-file backend/requirements-bluetooth.lock backend/requirements-bluetooth.in
```

#68 ergänzt optionale Herzfrequenz aus vorhandenen FTMS-Paketen. Keine separate Verbindung zu Pulsuhr/Brustgurt; fehlende HR bleibt unbekannt. [Dritte Spalte und Leistungsschätzung](EXTRA_METRICS.md).

## Geführter Ersttest (#79)
Der Doppelklickstart kann Bluetooth explizit aktivieren. Der normale Streckenmodus bleibt lesend. Zusätzlich erlaubt **Werkzeuge → Trainer-Ersttest** eine einmalig bestätigte, begrenzte Leistungsprüfung (5–20 W, maximal 10 s plus Befehls-/Stopzeiten) mit Stopbestätigung/Trennung. Passive Vorbereitung und GET senden keine Control-Point-Befehle. Gemeldete Grenzen, Kadenz und Datenfrische müssen geeignet sein. Keine Strecken-/Cog-/Click-Freigabe oder reale Abnahme. [Bedienung und genaue Grenzen](FIRST_TRAINER_RIDE.md).
