# ADR 0029: Automatik schaltet nach Trittfrequenz (Ziel 85 U/min)

Status: **angenommen** (Nutzerauftrag am 18. Dezember 2026: „Optimierung der automatischen
Schaltung am Rollentrainer“). Ändert die Schaltstrategie aus ADR 0023; die Bedienlogik
Automatik/Manuell aus ADR 0023 bleibt unverändert.

## Ausgangslage (bisheriges Verhalten)

- Jede Fahrt startet in der Automatik, ab Gang 10 (ADR 0027).
- Die Automatik zielte auf etwa **100 W Modellleistung** (±10 W) und hielt die Trittfrequenz nur
  in den Grenzen **60–90 U/min**. Sie schaltete nach 2 s Abweichung, höchstens alle 1,5 s.
- Ein manueller Schaltbefehl (Bildschirm oder Zwift Click) hat sofort Vorrang. Die Automatik pausiert
  dann bis zu **15 s**; jeder weitere manuelle Schaltbefehl startet die 15 s neu. Früher übernimmt
  sie nach 2 s über der oberen Trittfrequenzgrenze.
- Bei der Rückkehr sprang die Automatik ohne Verzögerung in den Gang mit ~100 W, oft über mehrere
  Gänge. Das war bei gerade gewähltem manuellen Gang ein unnötiger Sprung.
- Ungültige Sensorwerte (NaN, unendlich) lösten eine Ausnahme aus. Die Trainingssteuerung meldete
  dann einen Befehlsfehler.

## Entscheidung

Die Strategie in `routeride/domain/auto_shift.py` ändert sich. Es entsteht keine zweite Automatik.
Alle Werte stehen in `AutoShiftConfig`:

| Parameter | Wert |
| --- | --- |
| Solltrittfrequenz | 85 U/min |
| Komfortbereich | 80–90 U/min |
| Herunterschalten | länger als 2 s unter 78 U/min |
| Hochschalten | länger als 2 s über 92 U/min |
| Mindestabstand zwischen automatischen Schaltungen | 1,5 s |
| Manueller Vorrang | höchstens 15 s |

1. **Hysterese:** Zwischen 78 und 92 U/min wird nicht geschaltet. Im Komfortbereich 80–90 U/min
   schaltet die Automatik nie.
2. **Zielgang:** Beim Schalten wählt sie den Gang, dessen vorhergesagte Trittfrequenz der
   Solltrittfrequenz am nächsten liegt. Vorhergesagt wird bei gleicher Geschwindigkeit; die
   Trittfrequenz ändert sich dabei mit dem Kehrwert der Übersetzung. Das sind meist ein oder zwei
   Gänge, gleiche Übersetzungen werden übersprungen (ADR 0027).
3. **Leistung** (Modellleistung des aktuellen Gangs) ändert nur die Verzögerung:

   | Leistung | Verhalten | Verzögerung |
   | --- | --- | --- |
   | unter 100 W | zurückhaltend | 3 s |
   | 100–180 W | normal | 2 s |
   | 180–250 W | stärker reagieren | 1,5 s |
   | über 250 W | Wechsel vermeiden, nur ein Gang | 3 s |

4. **Vorausschauend:** Fällt die Trittfrequenz um mindestens 3 U/min/s, während die Leistung um
   mindestens 8 W/s steigt (z. B. am Anstieg), schaltet die Automatik schon bei 78–80 U/min
   leichter. Steigt umgekehrt die Trittfrequenz bei fallender Leistung, schaltet sie schon bei
   90–92 U/min schwerer. Die Verzögerung beträgt dann 1 s und folgt ebenfalls der Leistungsstufe.
   Im Komfortbereich gibt es nie eine vorausschauende Schaltung. Ohne Trend endet die Anforderung,
   sobald die Trittfrequenz in die Hysterese zurückkehrt. Der Vorteil: Am Anstieg sinkt die
   Trittfrequenz nicht erst unter 78 U/min. Die Unit-Tests zeigen, dass derselbe Verlauf ohne
   Leistungstrend nicht schaltet.
5. **Rückkehr nach manuellem Vorrang:** Die Prioritätslogik der Engine bleibt gleich (15 s,
   Neustart bei jedem manuellen Schalten, früher nach 2 s über 92 U/min). Während des Vorrangs
   schaltet die Automatik nie, misst aber weiter (`observe`). Bei der Rückkehr entscheidet sie sofort
   (`take_over`) mit derselben Hysterese und Verzögerung. Lag die Trittfrequenz schon 2 s außerhalb
   der Schwellen, schaltet sie sofort. Im Komfortbereich bleibt der manuelle Gang. Die Automatik
   wartet nach Ablauf der 15 s also nicht noch einmal.
6. **Sicherer Zustand:** Fehlende, nicht endliche oder unmögliche Werte (Trittfrequenz unter 0
   oder über 200 U/min, Leistung unter 0 oder über 2500 W) halten den Gang und setzen die Zeitgeber
   zurück. Es gibt keine Ausnahme mehr.
7. Ausrollen unter 20 U/min hält den Gang. Bei Stillstand (unter 0,5 m/s) kehrt die Automatik in
   den Startgang zurück. Beides bleibt wie bisher.

## Folgen

- Bei gleichmäßigen 80–90 U/min schaltet die Automatik nicht mehr, um 100 W zu erreichen.
  Die Leistung entsteht aus der gefahrenen Geschwindigkeit. Wer mehr Last will, schaltet selbst.
- Der Sitzungsstand liefert in `cadence_band` die Schaltschwellen (78, 92), weiterhin mit
  `target_power_w` 100. Die Anzeige lautet: „Automatik hält ca. 85 U/min und schaltet unter 78 oder
  über 92 U/min.“
- Tests: `tests/test_auto_shift.py` deckt die Regel ab, `tests/test_auto_shift_ride.py` die Engine
  mit Vorrang, Rückkehr und Fehlwerten.

> Teilweise geändert durch [ADR 0045](0045-automatik-anstieg-vorrang.md) (#182).
