# ADR 0010 – Bluetooth-Telemetrie ohne physische Laststeuerung (#57)

## Anlass und Entscheidung
Der Nutzer besitzt den Trainer noch nicht und beauftragt die Implementierung vor Hardwarelieferung. Der erste Schritt umfasst Suche, Auswahl, Verbindung und Telemetrie als Quelle der GPX-Fahrt. Reale Widerstandssteuerung, Cog und Click folgen separat.

Der bisherige FTMS-Spike sendet beim Verbinden Steuerbefehle und bleibt von diesem Pfad getrennt. Ein eigener `TelemetryTrainer` liest ausschließlich Fitness Machine Feature und abonniert Indoor Bike Data. `BleakReadTransport` implementiert die optionale OS-Grenze für Bleak 3.1.0; seine Schreibmethode verweigert sämtliche Control-Point-Befehle. Notification-Anmeldung wird vom Betriebssystem durchgeführt, ohne Request Control, Start/Stop oder Lastvorgabe an das Fitnessgerät.

## Ablauf und Besitz
MockTrainer bleibt Standard. Ohne `routeride.serve --bluetooth` ist OS-Suche gesperrt. Erst POST `/api/v1/trainers/scan` mit `mode=ble` importiert Bleak und sucht bis zu fünf Sekunden nach FTMS. Rückgabe: maximal 64 Anzeigenamen und opake UUID-Auswahltoken, keine Geräteadressen. Token sind auf den Prozess und die letzte Suche beschränkt, laufen nach 120 Sekunden ab und werden einmalig verwendet. Eine neue Suche ersetzt alte Token. Eine aktive Session verhindert Suche und Quellenwechsel. Der bestehende SessionManager-Lock serialisiert Suche, Vorbereitung und Anwendungsende; LAN-Controller-/CSRF-Regeln gelten für POST.

Die Vorbereitung per GPX-Upload oder Bibliotheksroute übernimmt optional `trainer_id`. Die TrainingEngine erhält genau einen Adapter und ein festes Quellkennzeichen `mock`, `ble` oder `ble_test`. Nur der Adapter besitzt die GATT-Verbindung; nur die bestehende Engine besitzt Fortschritt und Messwertverbraucher. Gemessene Leistung treibt die vorhandene Fahrphysik, geografische Steigung bleibt unverändert. Im Telemetriemodus überspringt die Engine sämtliche Start-/Last-/Stopbefehle. `applied_grade_pct` und `stop_confirmed` bleiben null: Pause und Stop beenden ausschließlich virtuelle Bewegung, keine physische Bestätigung wird behauptet. Mocklast bleibt auf den bisherigen MockTrainer beschränkt.

## Fehler und Ressourcen
Suche, GATT-Verbindung, Lesen/Abonnieren und Trennen sind begrenzt. Verbindung verwendet ein zuvor entdecktes BLEDevice, keine implizite Suche per Adresse. Callback-Generationen verwerfen alte Notifications; OS-Callbacks werden in den asyncio-Loop überführt. Der Puffer enthält nur den jüngsten Messwert oder einen Fehler. Protokollfehler/Disconnect dürfen nicht durch spätere gute alte Frames verdeckt werden. Der Engine-Watchdog behandelt Telemetrieverlust, fehlende Leistung pausiert; keine automatische Wiederverbindung/Wiederaufnahme. Fehlerausgaben enthalten keine rohen Geräteadressen. Abbruch und Shutdown räumen Tasks und Verbindung auf.

## Testbarkeit und Abhängigkeiten
`ble_test` verwendet einen ausdrücklich simulierten FakeGattTransport mit periodischen synthetischen FTMS-Paketen. Er durchläuft denselben Decoder, Adapter, API-, Engine-, Live- und Historienpfad. Injizierte Fake-Bleak-Klassen prüfen zusätzlich die OS-Grenze ohne Scan. Bleak (MIT) ist optional in `pyproject.toml` gepinnt; `requirements-bluetooth.lock` enthält seine transitiven Plattformabhängigkeiten. Bestehender Standard-Lockfile und Python-3.12-/Node-22-Baseline bleiben erhalten. Die Windows-CI installiert/importiert optional Bleak, ruft aber keine Hardware auf.

## Grenzen und Abnahme
Keine tatsächliche Windows-/macOS-/KICKR-/Firmware-Kompatibilität ist nachgewiesen. Bisherige Decodergrenzen (z. B. keine Zusammenführung verteilter More-Data-Pakete und explizite Ablehnung ungeklärter Resistance-Level-Layouts) bleiben sichtbar dokumentiert. Erkennen realer Geräte, Berechtigungen, Paketvarianten und Telemetrie müssen nach Lieferung in #9 geprüft werden. Reale Lastwirkung #23 Phase B und Click #20/#21 bleiben offen. Historie/CSV speichern die Quelle im bestehenden Metadatenformat; kein Datenbankschemawechsel.

## Primärquellen
- [BleakClient, stabile Dokumentation](https://bleak.readthedocs.io/en/stable/api/client.html)
- [BleakScanner, stabile Dokumentation](https://bleak.readthedocs.io/en/stable/api/scanner.html)
- [Bleak 3.1.0, Paket und Lizenz](https://pypi.org/project/bleak/3.1.0/)
- [FTMS-Decoder und Protokollquellen](../FTMS_SPIKE.md)
