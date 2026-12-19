# ADR 0030: Trittlast bei der Geschwindigkeit des Gangs (Bergabfahren)

Status: **angenommen** (Nutzermeldung am 18. Dezember 2026: „Bei Gefälle ist die Geschwindigkeit
erst recht bei hohen Gängen zu gering und die notwendige Leistung viel zu gering.“). Ändert die
Lastberechnung aus ADR 0021/0022 für die virtuelle Schaltung.

## Ursache

Die Last am Trainer war `Fahrwiderstand(virtuelle Geschwindigkeit) × Geschwindigkeit des Gangs`.
Im Gefälle ist der Fahrwiderstand bei der Rollgeschwindigkeit fast null, weil Hangabtrieb und
Luftwiderstand sich aufheben. Deshalb gab der Trainer in jedem Gang kaum Last. Ohne Widerstand konnte
der Fahrer keine Leistung erzeugen, und die virtuelle Geschwindigkeit blieb bei der reinen
Ausrollgeschwindigkeit. Ein schwerer Gang machte bergab keinen Unterschied.

Beispiel (85 kg, 85 U/min, Ausrollen bei −3 % ≈ 34 km/h):

| Gang | Geschwindigkeit des Gangs | Last vorher | Last jetzt |
| --- | --- | --- | --- |
| 10 (1,37) | 15 km/h | ≈ 13 W | 0 W (Freilauf) |
| 20 (2,12) | 24 km/h | ≈ 20 W | 0 W (Freilauf) |
| 30 (4,36) | 49 km/h | ≈ 41 W | ≈ 330 W, begrenzt auf 300 W |

## Entscheidung

Der Fahrwiderstand wird bei der **Geschwindigkeit des Gangs** berechnet
(Trittfrequenz × Übersetzung × Radumfang), so wie die Kurbel das Rad auf der Straße antreibt.

- Ein schwerer Gang bergab trifft auf den Luftwiderstand der höheren Geschwindigkeit. Der Fahrer muss
  treten, und die virtuelle Geschwindigkeit steigt über die Ausrollgeschwindigkeit
  (bei −3 % in Gang 30 auf ≈ 48 km/h statt 34 km/h).
- Ein leichter Gang, dessen Geschwindigkeit unter der Rollgeschwindigkeit liegt, läuft frei (0 W),
  wie mit Freilauf auf der Straße.
- In der Ebene und am Anstieg fährt das Rad im eingeschwungenen Zustand mit der Geschwindigkeit des
  Gangs. Dort ändert sich die Last praktisch nicht.

## Grenze

Der größte Gang (48/11) ergibt bei 85 U/min ≈ 49 km/h. Ab etwa −6 % rollt das Rad schneller.
Dann läuft auch Gang 30 frei, wie auf der Straße mit diesem Antrieb. Mehr Last gäbe es dort nur mit
höherer Trittfrequenz oder einem größeren Gang.

## Folgen

- Eine Zeile in `calculate_load`. Sie gilt für Trainer und MockTrainer und für die Leistung,
  mit der die Automatik rechnet.
- Tests in `tests/test_load_strategy.py`.
