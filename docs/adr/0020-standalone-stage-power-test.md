# ADR 0020: Eigenständiger KICKR-Leistungstest mit vier 15-s-Stufen

Status: **abgelöst durch [ADR 0021](0021-echte-streckenfahrt.md)** (RR-RIDE-1, Dezember 2026). Die Funktion ist entfernt; der folgende Text ist historisch.

Status: vorgeschlagen mit Issue #139. Der Nutzerauftrag „#139 umsetzen“ autorisiert die Software.
Ergänzt ADR 0018 und ADR 0019.

## Kontext

Der integrierte Leistungsstufentest (#130/#133) setzt eine RouteRide-Sitzung mit GPX-Datei und
virtueller Schaltung voraus und dauert etwa zehn Minuten. Für die Prüfung der reinen
FTMS-Leistungssteuerung am KICKR CORE 2 soll ein kurzes, eigenständiges Programm ohne diese
Voraussetzungen genügen. Ein eigenständiger, passiver Bluetooth-Test (`wahoo_probe`) existiert bereits.

## Entscheidung

- Neues Konsolenprogramm `routeride.kickr_power_test` mit Starter `KICKR-Leistungstest.cmd`,
  Startmenüeintrag und eigenem ZIP. Es importiert den RouteRide-Server nicht und läuft als eigener
  Prozess. RouteRide muss geschlossen sein; ein belegter Trainer wird nicht übernommen.
- Programm: 100 → 150 → 200 → 150 W, jede Stufe 15 s ab FTMS-Bestätigung des Stufensollwerts.
  Übergänge mit 5 W/s, jeder Schritt bestätigt; sie zählen zusätzlich. Watchdog 300 s.
- Grenzen aus ADR 0019 unverändert übernommen (200 W/30 Nm Sollvorgabe, Kadenz- und
  Messleistungsgrenzen, 3 s Toleranz). Messwerte älter als 3 s oder fehlende Leistung/Kadenz brechen ab.
- Domänenlogik (Programm, Sicherheitsprüfung, Auswertung) in `domain/stage_power_check.py`,
  unabhängig von Bluetooth und Konsole. Steuerung über die vorhandene `FTMSTrainer`-Klasse im
  Leistungsmodus mit verzögerter Steuerübernahme: Beim Verbinden werden nur Fähigkeiten und
  Leistungsbereich gelesen.
- Eigener Transport `BleakStagePowerTransport`: erlaubt ausschließlich Request Control, Start,
  Stop und Set Target Power 0–200 W.
- Last erst nach der Eingabe `START` und frischer Kadenz von 70–110 U/min. Stop über Eingabetaste
  oder Strg+C bricht auch eine laufende Bestätigung ab; danach FTMS-Stop und Trennen mit sichtbarer
  Bestätigung. Kein automatischer Neustart.
- Diagnose als JSON, CSV und ZIP in jedem Fall; Programmversion aus `BUILD_VERSION` des MSI-Builds.
- Konsole statt grafischer Oberfläche: Die eingebettete Python-Laufzeit enthält kein Tkinter.
  Keine neuen Abhängigkeiten.

## Folgen

Die TrainingEngine bleibt in RouteRide alleiniger Schreiber. Dieses Programm ist ein zweiter,
getrennter Schreibpfad außerhalb von RouteRide mit eigenem, enger begrenztem Transport.
RouteRide-Streckenlast, 20-W-Ersttest, integrierter Leistungsstufentest und SIM bleiben unverändert.
Simulierter Trainer und Fake-GATT prüfen Reihenfolge, Dauer, Fehlerfälle und Stop. Die reale
Wirkung am KICKR ist nicht nachgewiesen und muss anhand der Messwerte geprüft werden.
