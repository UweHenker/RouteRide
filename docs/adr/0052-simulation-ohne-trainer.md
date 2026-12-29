# ADR 0052 – Simulation ohne Trainer im Zeitraffer

Status: angenommen am 21. Dezember 2026 (#216; Nutzerentscheidungen vom selben Tag).

## Kontext

Der Nutzer möchte eine geladene GPX-/FIT-Strecke ohne Trainer abfahren lassen, zum Beispiel um sie vor einer echten Fahrt anzusehen. Bisher ging das nur über „Mock- und Testtrainer manuell wählen“ in den Einstellungen und in Echtzeit, mit Aufzeichnung in der Historie.

Nutzerentscheidungen:
1. Ein virtueller Fahrer fährt die Strecke mit dem MockTrainer ab (150 W, 80 U/min). Kein Bluetooth, keine Last.
2. Zeitraffer wählbar: 1×, 2×, 5×, 10×, auch während der Fahrt.
3. Simulationen werden nicht gespeichert.

## Entscheidung

1. **Bedienung.** In der Steuerleiste steht die Checkbox „Simulation ohne Trainer“, daneben die Auswahl „Zeitraffer“ (Vorgabe 5×). Ist sie markiert, heißt der Startknopf „Simulation starten“: RouteRide legt mit der geladenen Strecke eine Simulation an und startet sie, sobald der erste Wert des virtuellen Fahrers da ist. Bei markierter Checkbox sucht RouteRide keinen Trainer und bereitet keinen vor. Während eine echte Fahrt vorbereitet ist oder läuft, ist die Checkbox gesperrt; die echte Fahrt wird nie automatisch beendet.
2. **Zeitraffer im Backend.** `ScaledClock` (`application/clock.py`) läuft `speed`-mal schneller als die Rechneruhr. MockTrainer und TrainingEngine einer Simulation teilen sich eine Instanz, deshalb bleiben Trainingszeit, Fahrphysik, Automatik und Zeitgrenzen in virtuellen Sekunden stimmig. Ein Wechsel der Geschwindigkeit hält die virtuelle Zeit stetig und wirkt auch auf eine laufende Wartezeit. Messwertalter und Taktlücke einer Simulation dürfen 50 virtuelle Sekunden betragen (5 s × 10), damit ein kurzer Hänger der Ereignisschleife bei 10× nicht als Fehler zählt.
3. **API.** `POST /api/v1/sessions?simulation=true&simulation_speed=…` und `POST /api/v1/sessions/from-route` mit `simulation`/`simulation_speed` legen eine Simulation an; zusammen mit `trainer_id` wird sie abgelehnt (422). `PUT /api/v1/sessions/{id}/simulation-speed` ändert den Faktor einer aktiven Simulation, sonst 409. Der Sessionzustand meldet `simulation_speed` (sonst `null`).
4. **Keine Spuren.** Eine Simulation erhält keinen Recorder (`recording_status: disabled`): kein Historieneintrag, keine Zusammenfassung, nichts für „Letzte Fahrt fortsetzen“, kein Speichern. Eine Datei wird für eine Simulation nicht in der Bibliothek abgelegt.
5. **Kennzeichnung.** Trainerpille „Simulation ohne Trainer · 5×“, Hinweis in der Steuerleiste, Herkunft der Werte „simuliert“ statt „gemessen“. Die erwartete Ankunft rechnet die Restzeit mit dem Zeitraffer auf die Rechneruhr um.

## Folgen

- Der reale Trainerpfad (`ble_gear`), Grenzen, Physik und Automatikregeln bleiben unverändert; die TrainingEngine bleibt einziger Schreiber. Eine Simulation lässt sich nur mit MockTrainer und eigener `ScaledClock` bauen (geprüft im Konstruktor).
- Die bisherigen Wege (MockTrainer über die Einstellungen, Testschnittstellen) bleiben.
- Prüfung mit pytest, Vitest und Playwright; keine Hardwareversuche.

## Nachtrag 21. Dezember 2026 – Automatik und Trittfrequenz in der Simulation

Nach der ersten Testfahrt meldete der Nutzer, dass die Simulation die ganze Zeit im 10. Gang fuhr. Ursache: Die Simulation lief im Lastmodus „simulation“, in dem die Automatik nicht arbeitet, und der virtuelle Fahrer trat unabhängig von Gang und Tempo konstant 80 U/min.

Jetzt fährt eine Simulation im Lastmodus `mock_gear` mit der **Automatik** wie eine echte Fahrt; der MockTrainer quittiert die Gangslast nur im Speicher. Der virtuelle Fahrer (`rider_inputs` in `domain/simulation.py`) tritt weiter 150 W, seine **Trittfrequenz folgt aus Tempo und Gang**: Tempo / (Übersetzung × Radumfang, Radius 0,35 m). Am Berg sinkt sie im schweren Gang, im Gefälle steigt sie. Über 120 U/min hört der virtuelle Fahrer auf zu treten und rollt (0 W, 0 U/min). Damit schaltet die Automatik nach ihren bestehenden Regeln; die Regeln selbst, Grenzen und der reale Trainerpfad bleiben unverändert.

Ortsschilder erscheinen in der Simulation wie bei einer echten Fahrt, auch bei 10× (Playwright mit hinterlegten Ortsdaten). Voraussetzung sind Ortsdaten von OpenStreetMap; fehlen sie, nennt der Hinweis unter dem Höhenprofil den Grund.

## Nachtrag 22. Dezember 2026 – „Letzte Fahrt fortsetzen“ nach einer Simulation (#227)

Nach einer Simulation setzte „Letzte Fahrt fortsetzen“ weit zurück an, weil die Funktion nur die Trainingshistorie liest und Simulationen dort nicht stehen. Nutzerentscheidung: Die Funktion gilt auch nach einer Simulation; gemerkt werden nur Strecke und Endposition.

- Wird eine Simulation vor dem Start abgebrochen, bleibt der bisherige Fortsetzungspunkt erhalten (#246).
- Endet eine gestartete Simulation (Beenden, Ziel, Fehler), schreibt `LastSimulationStore` (`application/last_simulation.py`) Strecke, Abschnitt, Startversatz, gefahrene Distanz, Status und Zeitpunkt in `last_simulation.json` im Datenordner. Keine Messwerte, keine Koordinaten, kein Historieneintrag, keine Bilanz.
- `GET /api/v1/history/resume` vergleicht die jüngste Historienfahrt mit der letzten Simulation und nimmt die neuere. Es gelten die Regeln aus ADR 0048: am Ziel nichts fortzusetzen, Startversatz einer fortgesetzten Fahrt wird addiert.
- Eine Simulation aus einer Datei legt die Strecke wie eine echte Fahrt in der Bibliothek ab (vorher: keine Ablage), damit sie fortgesetzt werden kann.
