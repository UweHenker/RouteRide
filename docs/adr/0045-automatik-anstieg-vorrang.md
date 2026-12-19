# ADR 0045 – Früher leichter, Anstiegsregel mit Vorrang, Untergrenze nach Fahrleistung

Status: angenommen am 19. Dezember 2026 (#182). Ändert [ADR 0029](0029-automatik-nach-trittfrequenz.md) (Zurückhaltung über 250 W), [ADR 0033](0033-leistungsuntergrenze-schneller-click-befund.md) (feste Untergrenze 100 W), [ADR 0037](0037-runterschalten-unter-70-und-10-s.md) (leichter erst unter 70 U/min) und [ADR 0040](0040-schaltvorausschau-und-frueher-hochschalten.md)/[ADR 0044](0044-vorausschau-anstieg.md) (Vorrang und Dauer der Anstiegsregel).

## Kontext

Probefahrt am 19. Dezember 2026 abends mit 0.2.6601. Der Nutzer notierte: 6:15 zu schwer, 8:53 zu schwer, 10:40–11:55 zu schwer, 12:16–12:35 viel zu schwer, 13:30 hochschalten wäre angenehm, 14:10 war top. Das Log zeigt:

- 55 % der Fahrzeit unter 80 U/min, 37 % bei 70–79 U/min. 10:40–11:55: 75 s lang 69–76 U/min bei 160–187 W ohne Schaltung.
- Über 250 W wartete das Zurückschalten 3 s und ging nur einen Gang.
- Ein angekündigter Anstieg wirkte nicht: Über 80 U/min löst die Anstiegsregel nicht aus, auf dem Anstieg zeigt die Vorausschau 0, und unter der normalen Schwelle ging die normale Regel vor.
- 13:30: Gang 1, 85 U/min, 100–110 W; hochgeschaltet wird nur über 92 U/min oder unter 100 W. Die mittlere Leistung der Fahrt lag bei 125 W.

Der Nutzer hat dazu entschieden: 1 „sehr gut, passt“, 2 „ok“, 3 „Anstiegsregel sollte generell Vorrang haben“ (nicht nur für diese Strecke), 4 „ok“. Den Weg über das Lastmodell hat er zurückgestellt (#183).

## Entscheidung

1. **Anhaltend unter 78 U/min:** Liegt die Trittfrequenz 8 s lang unter 78 U/min bei mindestens 100 W, schaltet die Automatik einen Gang leichter. Unter 70 U/min (bzw. 75/78 U/min ab 180/250 W) bleibt die schnelle Reaktion. Unter 100 W gilt weiter ADR 0031: ein leichterer Gang würde die Leistung nur weiter senken.
2. **Über 250 W keine Bremse beim Zurückschalten:** Wartezeit-Faktor 1,5 und „nur ein Gang“ gelten nur noch beim Hochschalten.
3. **Die Anstiegsregel hat Vorrang** vor allen anderen Regeln außer dem Hochschalten über 92 U/min: Mit Anstieg voraus schaltet die Automatik unter 80 U/min ohne Wartezeit leichter, ab 4 Prozentpunkten zwei Gänge. Tritt der Fahrer zugleich unter 55 U/min schwer (ADR 0044), sind es drei. Ein angekündigter Anstieg bleibt gemerkt (`ClimbMemory`), bis die Position das Ende der Vorausschau der letzten Ankündigung plus 50 m überschritten hat. Dort hat der Anstieg spätestens begonnen. Eine Kuppe voraus wirkt erst, wenn kein Anstieg mehr gemerkt ist.
4. **Leistungsuntergrenze nach Fahrleistung:** 80 % der zeitgewichteten mittleren Leistung der letzten 2 Minuten, nur beim Treten (ab 20 U/min). Pausen und Lücken zählen höchstens 2 s. Die Untergrenze liegt bei mindestens 100 W, bei höchstens 250 W, und ohne 30 s Daten bei 100 W. Die Schwellen der Kennlinie (60/100 W) skalieren mit. Die Fahrt zeigt den aktuellen Wert als `gear.target_power_w`.
5. **Kein Pendeln:** Nach einer Schaltung der Untergrenze (schwerer ab 80 U/min) wartet die 78-U/min-Regel 30 s und umgekehrt.

Grenzen (300 W / 45 Nm, ±10 %), die TrainingEngine als einziger Schreiber und „keine automatische Wiederaufnahme“ bleiben unverändert.

## Folgen

- Die Automatik schaltet häufiger leichter, auf der Ebene aber höchstens alle 8 s einen Gang.
- Vor und auf einem Anstieg schaltet sie früher und ohne Wartezeit, auch über 250 W.
- Nach einer kräftigen Phase schaltet sie bei nachlassender Last früher schwerer.
- Tests: 70–77 U/min nach 8 s, 78 U/min hält, kurze Unterschreitung hält; 250 W ohne Bremse; Vorrang der Anstiegsregel (1/2/3 Gänge), Hochschalten über 92 U/min bleibt; `ClimbMemory` (Halten, steilere Ankündigung, Ende, Kuppe, Fehlwerte); Untergrenze nach Fahrt (Fall 13:30, Deckel 250 W, Ausrollen, Lücken, Reset); Pendelsperre beidseitig; Engine-Test auf dem Anstieg.
- Probefahrt durch den Nutzer, keine Hardwareversuche durch den Agenten. Reicht das nicht, ist #183 der nächste Schritt.
