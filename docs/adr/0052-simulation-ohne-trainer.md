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
