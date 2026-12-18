# Erste Trainerfahrt vorbereiten (#79)

> **Abgelöst durch [ADR 0021](adr/0021-echte-streckenfahrt.md) (RR-RIDE-1, Dezember 2026).** Die hier beschriebene Funktion ist aus RouteRide entfernt. Das Dokument bleibt nur als Verlauf erhalten.

## Doppelklick-Start
RouteRide.command (Mac) bzw. RouteRide.cmd (Windows) fragt im Terminalfenster:
1 oder Enter = Mock/Bluetooth-Testtrainer ohne OS-Bluetooth; 2 = Bluetooth erlauben.
Die Auswahl gilt nur für diesen Start. Es wird nichts automatisch installiert, gesucht oder verbunden.
Für 2 einmalig die optionale Bluetooth-Erweiterung im Repository-Hauptverzeichnis installieren:

Mac:
```sh
./.venv/bin/python -m pip install -r backend/requirements-bluetooth.lock
```

Windows / PowerShell:
```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-bluetooth.lock
```

Fehlt Bleak, endet der Starter mit einer verständlichen Meldung.
Nichtinteraktiver Start bleibt möglich: python scripts/start.py --no-browser
oder zusätzlich --bluetooth. Vorhandene Port-/Instanz-/Build-/Exitregeln bleiben.

## Geführter Ablauf
1. Eine GPX-/FIT-Strecke öffnen. Rechts unten unter Trainereinstellung den Bluetooth-Testtrainer wählen,
   oder nach Bluetooth-Start ausdrücklich echte Bluetooth-Geräte suchen.
2. Training vorbereiten, noch NICHT die virtuelle Fahrt starten. Bei einer schon vorbereiteten
   Mockfahrt erst Stop wählen. Bei echter Hardware gleichmäßig mit 30–120 U/min treten.
3. **Werkzeuge → Trainer-Ersttest** öffnen. Das Fenster zeigt Quelle, aktuelle Leistung, Kadenz und Datenalter,
   gemeldeten Leistungsbereich und die Verfügbarkeit des Bestätigungskanals.
4. Zustimmung ankreuzen: auf dem Rad sitzen und den einmaligen begrenzten Test freigeben.
   Erst Leistungstest starten sendet Steuerbefehle. Ohne Häkchen, Steuerberechtigung,
   frische Leistung/Kadenz, geeignetes FTMS-Profil oder gültige Grenzen bleibt Start gesperrt.
5. Es wird genau eine Leistungsstufe von 5 bis höchstens 20 W vorgegeben,
   die zum gemeldeten Minimum/Maximum/Raster passt. Bei 5 W Minimum und 10 W Raster z.B. 15 W.
   Keine Steigungsrampe, Gangschaltung oder automatische Leistungssteigerung.
6. Sofort beenden ist möglich. Andernfalls stoppt der Server nach 10 Sekunden ab Freigabe,
   unabhängig von Browser/Live-Stream, zuzüglich begrenzter Befehl-/Stopzeiten.
   Fehlende/veraltete Leistung, fehlende Kadenz bzw. außerhalb 30–120 U/min oder gemessene
   Leistung über 200 W beenden ebenfalls. Der gemessene Wert ist vom vorgegebenen Sollwert getrennt.
7. Stopbestätigung und Trennung abwarten. Bei unbestätigtem Stop/Funkabbruch aufhören zu treten
   und das Gerät prüfen: eine protokollarische ACK ist kein Nachweis der mechanischen Stopwirkung.
   Für eine weitere Fahrt erneut suchen/vorbereiten; kein automatisches Wiederverbinden.

Der Ersttest bewegt die virtuelle Strecke nicht und erzeugt keine Trainingshistorie.
Pro vorbereiteter Session ist nur ein Test möglich. Daten-/Sessions-/Controllerwechsel,
Backup/Restore und regulärer Trainingsstart können nicht parallel dazu stattfinden.
Browserneuladen startet niemals erneut. Ergebnisse bleiben bis zum Ersetzen der Session im RAM,
nicht nach Serverneustart. Das Fenster zeigt simulierte Ergebnisse ausdrücklich an.

## Grenzen vor Lieferung
Dies bereitet den realen Control-Point-Pfad vor, gibt aber KEINE reale Strecken-/Cog-Laststrategie frei.
Die bestehende FTMS-Simulationsimplementierung und das Mock-Lastmodell bleiben für deren Softwaretests
erhalten. Der normale Bluetooth-Streckenmodus liest weiterhin Messwerte.
Erster echter Versuch, Firmware/Fähigkeiten, konkrete Leistung/Stopwirkung und Funkabbruch sind
in #9 zu dokumentieren; dynamische Cog-Last und Click folgen separat in #23 Phase B/#20/#21.
Die Testwerte ersetzen keine bestätigten Grenzen des tatsächlichen Geräts.

## Technischer Vertrag
GET /api/v1/trainers/test/{session_id} liest nur Cache/Sessionzustand.
POST gleicher Pfad: action start oder stop, confirmed muss JSON true sein (kein 1/String).
Stop verlangt zusätzlich die aktuelle test_id. Andere Session/Test-ID wird abgewiesen.
Server-/Browser-Timeouts sind begrenzt; ein fehlgeschlagener Start wird nie automatisch wiederholt.
Defaulttransport bleibt entwaffnet. Der zusätzliche Testtransport erlaubt ausschließlich
00 Request Control, 05 Set Target Power (5–20 W), 07 Start und 08/01 Stop.
Jeweils genau eine passende 80/opcode/01-Indication; falsche/negative/fehlende ACK beendet den Versuch.
Connect/GET lesen Feature und Supported Power Range und abonnieren Indications ohne Control-Point-Write.
TrainingEngine besitzt Leser, Befehlsserialisierung, Watchdog und Cleanup.
Bestehende Auth/CSRF/Controller-/DataGate-/Sessionauswahlregeln gelten; keine neue API-Exposition,
keine Migration, keine gespeicherten Geräteadressen und keine neue Abhängigkeit.

## Prüfungen
Backend: gültige/ungeeignete Leistungsgrenzen/Raster, explizite Einmalfreigabe, passive Vorbereitung,
Befehlsfolge, Ablehnung/Timeout/falsche ACK, Stopfehler, Kadenz-/Leistungsverlust,
serverseitiges Zeitlimit und Shutdown, Session/Test-ID, Backup-/Trainings-/Scan-Sperre, LAN-Rechte.
Frontend: Bestätigung, Quellenkennzeichnung, Leser, Fehler/kein Retry, Abbruch, alte Antworten.
Browser: echter API-/Fake-Adapter-Ablauf mit Stop, Reload und schmalen Dialogen.
Reale Hardware und manuelle Finder-/Explorerbedienung bleiben getrennte Nutzerprüfungen.

## Primärquellen
- [Bluetooth SIG FTMS 1.0.1](https://www.bluetooth.com/specifications/specs/fitness-machine-service-1-0-1/)
- [FTMS Test Suite p6](https://files.bluetooth.com/wp-content/uploads/dlm_uploads/2024/10/FTMS.TS_.p6.pdf), Target Power/Range/Request Control/Stop
- [GATT Specification Supplement](https://btprodspecificationrefs.blob.core.windows.net/gatt-specification-supplement/GATT_Specification_Supplement.pdf), Supported Power Range
