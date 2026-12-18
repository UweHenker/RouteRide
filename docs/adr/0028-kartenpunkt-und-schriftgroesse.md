# ADR 0028: Trainingspunkt im unteren Drittel, größere Hinweise

Status: **angenommen** (Nutzerauftrag am 18. Dezember 2026: „Der aktuelle Punkt auf dem Track soll
nicht in der Mitte sein, sondern im unteren Drittel.“ und „Die Hinweise rechts sollen deutlich größer
sein.“). Ändert die Kartenführung aus #53.

## Entscheidung

1. Die Live-Karte folgt dem Trainingspunkt weiter, hält ihn aber **waagerecht mittig auf 70 % der
   Kartenhöhe** (unteres Drittel), damit mehr vom kommenden Streckenverlauf zu sehen ist
   (`LIVE_POINT_OFFSET = 0.2`). Nach Zoomen, Größenänderung und neuen Messwerten steht der Punkt
   wieder an dieser Stelle; die gewählte Zoomstufe bleibt.
2. Die Hinweise in der rechten Spalte (Quelle/Aufzeichnung, Automatik-Hinweis, Trainerstatus und
   Zwift Click, Lastinfo rechts unten) stehen in **18 px** und dunklerem Grau statt 11–13 px.

## Folgen

- `RouteMap` berechnet den Kartenmittelpunkt über `liveCenter`; Unit- und E2E-Tests prüfen die
  Position im unteren Drittel statt der Mitte.
