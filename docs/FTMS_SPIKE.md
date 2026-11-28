# RR-07 – FTMS-Spike ohne Hardware

Der spätere lesende Pfad #57 ist in [Bluetooth-Telemetrie](BLUETOOTH_TELEMETRY.md) beschrieben. Er verwendet einen eigenen Adapter ohne Control-Point-Befehle; dieser RR-07-Spike bleibt die getrennte Fake-Prüfung der Steuerprozeduren.

## Umfang und Nachweis
Asynchroner FTMSTrainer implementiert den RR-02-Trainer-Port über einen injizierten GattTransport. Ausschließlich FakeGattTransport ist enthalten. Kein Bleak, OS-Bluetooth, Scan realer Geräte oder Hardwarezugriff. Die App/Mock-Demoseite verwendet weiterhin nur ihren bisherigen MockTrainer; keine HTTP-Route kann den FTMS-Adapter auswählen.

Discovery wertet vom Transport gelieferte Advertisements auf Service 0x1826 aus. Kurze und vollständige UUIDs werden normalisiert. Connect prüft FTMS-Service und Eigenschaften der Characteristics: Feature (read), Indoor Bike Data (notify), Control Point (write + indicate). Erst nach gültigen Featurebytes und gesetztem SIM-Feature wird ein Steuerbefehl gesendet. Das ist eine getestete Discovery-/GATT-Verarbeitung über Fake-Daten, keine nachgewiesene Windows-/BLE-Discovery am Gerät.

## Prozeduren
Control-Point-Indications werden vor dem Request Control abonniert. Standardhandshake: Request Control (00), bestätigt; Start/Resume (07), bestätigt. start_required=False ist eine explizite Adapterkonfiguration für spätere gerätespezifische Validierung, keine automatisch angenommene Kompatibilität.

Simulation: Opcode 11, Little Endian. Der feste unabhängige Vektor für 5 % lautet:
`11 00 00 F4 01 28 1E`.
Wind wird in 0.001 m/s, Steigung in 0.01 %, Crr in 0.0001 und Windkoeffizient in 0.01 kg/m kodiert. Dezimalrundung HALF_UP, explizite Wire-Grenzprüfung, keine implizite Integer-Überläufe. ±10 % sind zusätzliche Softwaregrenzen, keine aus realer Hardware ermittelten Grenzen.

Stop: 08 01; erst nach passender erfolgreicher Antwort wird die letzte bestätigte Vorgabe gelöscht. Nach Stop startet ein weiterer expliziter Simulationsbefehl bei start_required=True erst über bestätigtes 07. Keine Last wird nach Reconnect automatisch wiederhergestellt.

Ein asyncio-Lock serialisiert Control-Point-Prozeduren. Genau ein ausstehender Befehl; Future wird vor Write angelegt, auch sofortige Fake-Antworten funktionieren. Antwort muss exakt 80 / Originalopcode / Resultcode enthalten. Ablehnung, falsche Opcode-Antwort, ungültiges Telegramm, Timeout oder Cancellation während eines Befehls sperren weitere Lastbefehle bis zum expliziten Reconnect. Write und Indication sind zusammen zeitlich begrenzt (Standard 3 s); auch der Verbindungsaufbau ist begrenzt. Alte Callbacks werden durch Verbindungsgenerationen ignoriert.

## Telemetrie
Indoor Bike Data: Flags, invertiertes More-Data-Bit für Geschwindigkeit, Instantaneous Cadence, Power und optional Heart Rate (#68). SI-Konvertierung: 0.01 km/h → m/s; halbe rpm → rpm. Fehlende Felder werden None; keine alten Werte in neue Pakete hineintragen. Unterstützte optionale Felder werden vollständig auf Länge geprüft und übersprungen; abgeschnittene oder zusätzliche Daten und reservierte Flags führen zum Fehler.

Bewusst eingeschränkter Parserumfang:
- Resistance Level (Flag 5) wird zurückgewiesen: Feldbreiten unterscheiden sich in historischen/deployten Beschreibungen. Keine heuristische Formaterkennung. Das aktuelle GSS-Snapshot führt einen uint8 auf; die spätere Geräte-/Firmwarevalidierung muss das konkrete Format klären.
- Negative signed Power-Werte werden als außerhalb des bestehenden nichtnegativen Domänenvertrags abgewiesen, nicht auf 0 geklemmt.
- Keine Zusammenführung mehrerer More-Data-Pakete; jedes Sample enthält ausschließlich die im jeweiligen Frame vorhandenen Messwerte.

Ein Verbraucher pro Adapter; begrenzter Puffer enthält den jüngsten Frame. Ein Fehler verdrängt alte Samples. Keine erfolgreiche Messung wird bei Timeout erfunden. Telemetriealter >5 s beim Warten auf einen neuen Frame sperrt die Session. Schließen und Cancellation geben die Verbraucherbelegung frei. Callbacks müssen auf demselben asyncio-Loop laufen; ein späterer OS-Transport muss Threadübergänge selbst absichern.

## Fake ausführen
Im Feature-Branch nach Backendinstallation:
```powershell
git fetch origin
git switch feat/rr-07-ftms-spike
cd backend
..\.venv\Scripts\python.exe -m routeride.ftms_demo
```

Erwartet: Sample mit 150 W / 5 m/s / 80 rpm und bestätigte Fake-Kommandos 00, 07, 11 00 00 f4 01 28 1e, 08 01. Der Befehl startet keinen Server und berührt kein Gerät.

Tests:
```powershell
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\python.exe -m ruff check .
```

Fake kann fehlende, abgelehnte und kaputte ACKs, Write-Fehler, Notifications und Disconnect injizieren. Feste Hexvektoren und Script-Gates prüfen Decoder, Serialisierung, unbestätigte Vorgaben, Fehlerzustände und veraltete Verbindungen. Windows-CI führt Fake-CLI und bestehende Mock-/Browserregressionen aus.

## Quellen und Grenzen
Eigenständige Implementierung anhand von Primärquellen, kein fremder Quellcode übernommen:
- [Bluetooth SIG Fitness Machine Service 1.0.1](https://www.bluetooth.com/specifications/specs/fitness-machine-service-1-0-1/).
- [Bluetooth SIG FTMS Test Suite p6, 2024-10-08](https://files.bluetooth.com/wp-content/uploads/dlm_uploads/2024/10/FTMS.TS_.p6.pdf): Control-Point-Prozeduren, insbesondere 4.16.2.18 / Opcode 11, SIM-Target-Feature Bit 13, Start/Stop und Request Control.
- [GATT Specification Supplement, Snapshot 2026-09-09](https://btprodspecificationrefs.blob.core.windows.net/gatt-specification-supplement/GATT_Specification_Supplement.pdf): Indoor Bike Data 3.139.

Kein Nachweis tatsächlicher Firmware-, Cog-/Click-, WinRT-/Bleak- oder Gerätekompatibilität; keine vollständige Bluetooth-Konformitätsprüfung. Reale Adapterimplementierung, Status-/Control-Permission-Loss-Notifications, Gerätegrenzen und reale Stop-Wirkung gehören in RR-08 und benötigen neue ausdrückliche Hardwarefreigabe. Bei Funkverlust ist ein tatsächlicher Stop nicht garantiert. Keine Freigabe für reale Laststeuerung; die TrainingEngine muss später Änderungsraten und Controller-Lock durchsetzen.
