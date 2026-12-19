# ADR 0044 – Vorausschau auf gleichmäßige Anstiege, tiefes Zurückschalten, Gang beim Ausrollen

Status: angenommen am 19. Dezember 2026 („Bitte arbeite diese Aufgaben ab“, #180). Ändert [ADR 0040](0040-schaltvorausschau-und-frueher-hochschalten.md) (Vorausschau 40 m, Mittelwert) und ergänzt [ADR 0031](0031-erste-fahrt-automatik-und-logdatei.md)/[ADR 0037](0037-runterschalten-unter-70-und-10-s.md).

## Kontext

Probefahrt am 19. Dezember 2026 (0.2.6401), Schlussanstieg von −6 % auf +8 %, etwa 1 Prozentpunkt je 20 m steiler:

- Ab 45 km/h kam ein Gang alle 2–3 s zurück (30 → 23). Die Geschwindigkeit fiel in 25 s auf 16 km/h, die Trittfrequenz auf 26 U/min.
- Unter 20 U/min (Ausrollen) schaltet die Automatik nicht. Der Fahrer fuhr in Gang 23 bei 8 % wieder an, später in Gang 16 bei 6 %.
- `grade_change_ahead_pct` war bei 96 von 98 Schaltungen 0,0. Die Vorausschau verglich das **Mittel** der nächsten 40 m mit der Steigung an der aktuellen Stelle. Bei einem gleichmäßigen Anstieg liegt das Mittel nur etwa 1 Prozentpunkt darüber, die Schwelle von 2 wird so nie erreicht. 40 m sind bei 45 km/h außerdem nur 3 s.

## Entscheidung

1. **Steigung am Ende der Vorausschau** statt des Mittels (`domain/grade_ahead.py`). Schwelle 2 Prozentpunkte und Mindestrampe 50 m bleiben. Eine Stufe meldet damit ihre volle Höhe; vor einem 6-%-Anstieg aus der Ebene schaltet die Automatik zwei Gänge statt einem.
2. **Vorausschau nach Tempo:** 8 s Fahrt, mindestens 40 m, höchstens 150 m (`lookahead_for_speed`). Bei 45 km/h sind das 100 m, bei 18 km/h und langsamer 40 m wie bisher.
3. **Tiefes Zurückschalten:** unter 55 U/min bei mindestens 100 W (der Fahrer tritt schwer) nach 1 s bis zu 3 Gänge auf einmal, auch über 250 W. Unter 100 W, also beim Anfahren und lockeren Treten, bleibt es bei einem Gang (ADR 0031). Der Mindestabstand von 1,5 s bleibt.
4. **Gang beim Ausrollen am Berg:** unter 20 U/min bei mindestens 3 % Steigung wählt die Automatik den Gang, in dem die aktuelle Geschwindigkeit 85 U/min ergäbe. Sie schaltet nur leichter, im Stand bis Gang 1. Das ist eine reine Gangwahl: Die Fahrt läuft weiter wie bisher, kein Start, keine Wiederaufnahme aus einer Pause, keine Last. Ein leichterer Gang dreht zunächst frei, bis die Geschwindigkeit fällt (Lastmodell ADR 0021).
5. **Protokoll:** `ride_tick` enthält `grade_change_ahead_pct` in jedem Takt (`null` ohne Automatik).

Nicht geändert: Der Sprung der Leistungsuntergrenze bergab (hier 26 → 30) bleibt. Mit Anstieg voraus ist er schon gesperrt; mit 8 s Vorausschau beginnt das Zurückschalten früher. Grenzen (300 W / 45 Nm, ±10 % Steigung), die TrainingEngine als einziger Schreiber und „keine automatische Wiederaufnahme“ bleiben unverändert.

## Folgen

- Mit der Steigung aus dem Log nachgerechnet, erkennt die Vorausschau auf derselben Strecke 6 statt 1 Anstieg, den Schlussanstieg ab km 4,50 (≈ 38 km/h) statt gar nicht.
- Vor Stufen schaltet die Automatik früher und kräftiger als mit ADR 0040. Kurze Rampen unter 50 m bleiben unbeachtet, auch bei 150 m Vorausschau.
- Tests: gleichmäßiger Anstieg, Tempo-Distanz, kurze Rampe bei langer Vorausschau, tiefes Zurückschalten (auch über 250 W, nicht bei niedriger Leistung), Gangwahl beim Ausrollen (Berg, Ebene, Fehlwerte, nie schwerer), Engine-Test am Berg, Log-Feld.
- Probefahrt durch den Nutzer: im Log `grade_change_ahead_pct` je Takt vor Anstiegen und `auto_shift` mit `step` −2/−3 prüfen. Keine Hardwareversuche durch den Agenten.

> Teilweise geändert durch [ADR 0045](0045-automatik-anstieg-vorrang.md) (#182).
