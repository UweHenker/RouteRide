# ADR 0021: Echte Streckenfahrt mit virtueller Schaltung, Testfunktionen entfallen

Status: **angenommen** (Nutzerfreigabe am 17. Dezember 2026). Entscheidungen des Nutzers vom 17. Dezember 2026. Löst ADR 0014, 0017, 0018, 0019 und 0020 ab und ändert ADR 0015 und 0016. RR-RIDE-1 entfernt die Testfunktionen; RR-RIDE-2 setzt den Fahrmodus um und entfernt die SIM-Streckenlast. Bit 5 bleibt bis zum Gerätemitschnitt mit „Trainer prüfen“ ein Fehler.

## Kontext

RouteRide enthält inzwischen fünf getrennte Test- und Abnahmefunktionen (20-W-Ersttest #79, geführter Test #119/#122, fester Leistungsvergleich #130, Leistungsstufentest #133, eigenständiger Leistungstest #139) sowie zwei eigenständige Windows-Programme. Ein echtes Training auf einer Strecke ist dagegen durch vorsichtige Grenzen stark eingeschränkt.

Der Laborbefund vom 17. Dezember 2026 ([KICKR_FTMS_PYTHON_LAB.md](../KICKR_FTMS_PYTHON_LAB.md), realer Hardwaretest am KICKR CORE 809F, Firmware 3.6.22) zeigt:
- Alle FTMS-Befehle werden quittiert.
- ERG hält 100 W und 140 W nach etwa 2 s auf ±1 W, auch bei wechselnder Kadenz.
- Ein Sollwertsprung von +40 W wird ohne Rampe glatt umgesetzt.

Das [Review vom selben Tag](../reviews/2026-12-17-ftms-abgleich.md) bestätigt die korrekte Kodierung in RouteRide. Es nennt die Lastrampe von 1 Nm/s mit Rücksetzen beim Ausrollen und die strenge Messwert-Auswertung als Hindernisse für echtes Fahren.

## Entscheidungen des Nutzers

1. **Fahrmodus:** Echte Streckenfahrten laufen im Modus „Virtuelle Schaltung mit Trainerlast“ (FTMS-Sollleistung, ERG). Grund: Der KICKR wird mit Zwift Cog gefahren, also ohne echtes Schalten. Reine Steigungssimulation wäre an Anstiegen nicht fahrbar.
2. **Steigung:** Die Streckensteigung geht mit **−10 % bis +10 %** in die Lastberechnung ein.
3. **Testfunktionen:** Alle Test- und Abnahmefunktionen entfallen. Es bleibt eine **lesende Funktion „Trainer prüfen“**.

## Entscheidung (technisch)

### Fahrmodus

- **Rampe:** Die Drehmomentrampe für FTMS steigt von 1 auf 5 Nm/s, das ist die bestehende Validierungsgrenze von `LoadLimits`. Damit begrenzt die vorhandene Leistungsrampe von 20 W/s den Lastaufbau: 0 → 200 W in etwa 10 s statt 24–32 s. Last sinkt weiterhin sofort.
- **Ausrollen:** Unter 20 U/min bleibt der Sollwert 0 W. Der zuletzt bestätigte Rampenwert wird aber bis zu 10 s gehalten. Beim Wiederantreten innerhalb dieser Zeit startet die Last bei `min(gehaltener Wert, 45 Nm × ω)`. Danach gilt wieder die Rampe von 20 W/s. Nach mehr als 10 s beginnt der Aufbau bei 0. Die Drehmomentgrenze von 45 Nm schützt vor einem schweren Antritt bei niedriger Kadenz.
- **Steigung:** Im Gangmodus wird die Steigung auf −10 bis +10 % begrenzt (heute ungekappt). Ist eine Steigung gekappt, wird das angezeigt.
- **Grenzen unverändert:** 300 W Sollleistung, 45 Nm, Leistungsbereich und Raster des Geräts.
- **Befehlsfolge:** Wie bisher Request Control, Sollwert, Start. Zusätzlich wird nach der Quittung von Start der aktuelle Sollwert einmal erneut gesendet, entsprechend der Referenzreihenfolge aus dem Laborbefund.
- **Messwerte robuster:**
  - Ein gesetztes Bit 5 (Widerstandsstufe) wird übersprungen, sobald die Feldbreite am KICKR mitgeschnitten ist.
  - Negative Leistung wird als 0 W gewertet und im Protokoll als Warnung vermerkt.
  - Reservierte Flags und überzählige Bytes bleiben Fehler.
- **Experimentelle Streckenlast (SIM, ±3 %) entfällt** als eigener Modus. Es gibt nur noch einen Fahrmodus. MockTrainer bleibt Standard für Entwicklung und automatisierte Tests.

### Entfallende Funktionen

| Funktion | Backend | Frontend | Installer/CI/Sonstiges |
|---|---|---|---|
| 20-W-Ersttest (#79) | `adapters/commissioning_trainer.py`, `BleakTestTransport`, Modus `ble_test` | `TrainerFirstRide.tsx`, `api/commissioning.ts` | `tests/e2e/commissioning.spec.ts` |
| Geführter Test (#119/#122) | `api/test_guide.py`, `application/test_guide.py` | `GuidedTrainerTest.tsx`, `api/testGuide.ts`, `features/testWaypoints.ts` | 1,5-km-Test-GPX |
| Fester Vergleich / Leistungsstufen (#130/#133) | `domain/fixed_power_test.py`, Testpfade in `application/training.py` und `api/sessions.py` | `FixedPowerTestPanel.tsx` | `scripts/make_power_test_gpx.py`, Test-GPX in `fixtures/` |
| Eigenständiger Leistungstest (#139) | `kickr_power_test.py`, `domain/stage_power_check.py`, `BleakStagePowerTransport` | – | `KICKR-Leistungstest.cmd`, MSI-Eintrag, eigenes ZIP |
| Eigenständiger Bluetooth-Test | `wahoo_probe.py` | – | `Wahoo-Bluetooth-Test.cmd`, MSI-Eintrag |
| SIM-Streckenlast | `BleakSimulationTransport`, Modus `ble_simulation` | Auswahl in den Trainereinstellungen | – |

Abweichung bei der Umsetzung (RR-RIDE-1): Der Modus `ble_test` bleibt im Backend als **rein lesender, vollständig simulierter** Bluetooth-Trainer (`TelemetryTrainer` mit `DemoGattTransport`) erhalten. Viele automatische Backend- und E2E-Tests brauchen eine Bluetooth-Quelle ohne Hardware. Er sendet keine Steuerbefehle, hat keinen Testkanal mehr und ist aus der normalen Trainerauswahl entfernt; er erscheint nur in der manuellen Entwicklerauswahl. Gespeicherte Historie mit `ble_test` oder `ble_simulation` bleibt lesbar.

Zugehörige Tests entfallen mit. Die Dokumente FIRST_TRAINER_RIDE, GUIDED_TRAINER_TEST, FIXED_POWER_TEST, TESTPLAN_LEISTUNGSTEST, KICKR_POWER_TEST, ROUTE_LOAD_TEST und FTMS_ROUTE_LOAD werden als „abgelöst durch ADR 0021“ markiert oder entfernt. Das Laborwerkzeug `scripts/kickr_lab/` bleibt außerhalb der App erhalten.

### Trainer prüfen (bleibt, nur lesend)

Menüeintrag **Werkzeuge → Trainer prüfen**:
1. Ausdrücklich nach FTMS-Trainern suchen und einen auswählen.
2. Lesend verbinden (`TelemetryTrainer` mit `BleakReadTransport`) und Folgendes anzeigen: Name, FTMS-Fähigkeiten, Leistungsbereich und 15 s Live-Werte (Leistung, Kadenz, Tempo, Messwertalter, Rohflags).
3. Trennen.

Dabei werden **keine Steuerbefehle** gesendet. Umsetzung (RR-RIDE-1): eigener Suchmodus `ble_check` mit `BleakCheckTransport` (liest zusätzlich den Leistungsbereich, verweigert Schreibzugriffe), Endpunkt `POST /api/v1/trainers/check`; eine Prüf-Auswahl kann keine Fahrt vorbereiten. Das Ergebnis lässt sich als Teil des bestehenden Diagnoseberichts (#65) herunterladen. Der Lesemodus `ble` und die Trainerdiagnose bleiben erhalten. `ble` läuft künftig direkt über den vorhandenen lesenden `TelemetryTrainer` mit `BleakReadTransport`, statt über `CommissioningTrainer`/`BleakTestTransport`, die beide entfallen.

## Folgen

- Weniger Code, Modi und Installerteile. Die Oberfläche hat einen klaren Weg: Strecke wählen, Trainer verbinden, fahren.
- Spürbar schnellerer Lastaufbau, kein Neuaufbau nach kurzem Ausrollen, Anstiege bis 10 % wirksam.
- Die alten Testbelege (JSON/CSV/ZIP) werden nicht mehr erzeugt. Für Fehlersuche bleiben Diagnosebericht, Ablaufprotokoll, Historie/CSV und das Laborwerkzeug.
- `LASTENHEFT.md`, `ARCHITECTURE.md`, `BACKLOG.md`, `README.md` und `AGENTS.md` werden in den Umsetzungs-PRs nachgezogen.

## Prüfung

- **Software:** pytest/Ruff, Typecheck/ESLint/Vitest, Playwright mit Mock. Fake-Transport-Tests für Rampe, Ausrollen mit Halten und Verfallen, Steigungsgrenze, erneuten Sollwert nach Start und die neuen Fälle der Messwert-Auswertung (Binärtestvektoren). Prüfung, dass „Trainer prüfen“ nie schreibt.
- **Hardware (durch den Nutzer, nicht durch den Agenten):**
  1. Lesender Flag-Mitschnitt in Leerlauf und ERG.
  2. Kurze Strecke mit Anstieg bis 10 % fahren, mit Gangwechseln, Ausrollen und Wiederantreten.
  - Das Ergebnis wird mit Modell und Firmware dokumentiert.

## Umsetzung

Zwei getrennte Feature-PRs gegen `main`, kein Merge ohne Freigabe:
1. **Testfunktionen entfernen und „Trainer prüfen“** (Backend, Frontend, Installer, CI, Doku).
2. **Fahrmodus für echte Strecken** (Rampe, Ausrollen, Steigungsgrenze, Befehlsfolge, Messwert-Auswertung, SIM-Modus entfernen).

Danach folgen ein neues MSI und die Gerätefahrt.
