# ADR 0033: Leistungsuntergrenze springt zu 100 W, Befund Zwift Click

Status: **angenommen** (Nutzermeldung am 18. Dezember 2026: „Viel zu geringe Last bei fast eben.
Außerdem hohe Trittfrequenz. Offensichtlich nur eine Schaltung aktiv, hochschalten nicht möglich.“).
Ergänzt ADR 0031 und ADR 0032.

## Befund aus der Logdatei (Fahrt 21:49–21:54 Uhr)

- **Ebene nach dem Anstieg:** In Gang 1 bei 85 U/min trat der Fahrer nur 30–45 W bei etwa
  8 km/h. Die Leistungsuntergrenze schaltete je einen Gang nach 5 s, und jeder Wechsel startete die
  Wartezeit neu. In 30 s ging es nur bis Gang 4. Für 100 W in der Ebene braucht es etwa Gang 14.
- **Zwift Click:** Wieder war nur Teil `0B` verbunden. Er beantwortete die Anmeldung (`RideOn`),
  schickte danach aber nur Meldungen vom Typ `2A` und `FF` (Geräteinfo) und **keine einzige
  Tastenmeldung** (Typ `23`). Laut Labortest (`docs/ZWIFT_CLICK_LAB.md`) kommen nach der Anmeldung
  etwa zehn Tastenmeldungen pro Sekunde. RouteRide hat also nichts verworfen: Der Click hat keine
  Tasten gesendet.

## Entscheidung

1. Die Leistungsuntergrenze springt zu dem Gang, dessen Übersetzung die Leistung auf 100 W bringen
   würde. Die Rechnung nimmt an, dass die Leistung im Verhältnis der Übersetzung wächst. In der Ebene
   wächst sie schneller, deshalb wird nicht übersteuert. Pro Schritt sind es höchstens vier
   Übersetzungen (`power_floor_max_step`), nach jeweils 3 s (`power_floor_dwell_s`).
   In der Simulation der aufgezeichneten Ebene (+1 %, 85 U/min) liegen nach etwa 10 s rund 100 W an
   (Gang 14, ≈ 19 km/h), statt erst nach Minuten.
2. **Click:** Geklärt und umgesetzt in [ADR 0034](0034-click-zweiten-teil-nachverbinden.md): Ein einzelner Teil sendet meist keine Tasten.
   Ursprüngliche Vermutung: Wahrscheinliche Erklärung: Der zweite Teil (`0A`) schlief beim
   automatischen Verbinden und wurde nie gefunden. Ob Teil `0B` ohne angemeldeten Partner keine
   Tasten sendet, klärt ein kurzer Hardwaretest mit dem Laborwerkzeug. Erst danach wird RouteRide
   geändert.

## Folgen

- Tests in `tests/test_auto_shift.py`: Sprung aus Gang 1, Begrenzung auf das 100-W-Verhältnis.

> Teilweise geändert durch [ADR 0045](0045-automatik-anstieg-vorrang.md) (#182).
