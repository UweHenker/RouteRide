# ADR 0035: Stumm gewordenen Click-Teil neu verbinden, Gefälle mit halbem Hangabtrieb

Status: **angenommen** (vierte Testfahrt am 18. Dezember 2026: „Bergab immer noch zu leicht.
Beide ZWIFT Geräte offensichtlich an. Schaltung nur hoch. Runterschalten nicht möglich.“).
Ergänzt ADR 0030 und ADR 0034.

## Befund aus der Logdatei (21:26–21:32 Uhr)

- Beide Click-Teile waren verbunden. Teil `0B` war kurz getrennt und wurde nach ADR 0034
  nachverbunden. Bis 21:28:26 meldeten beide Teile jeden „+“-Druck.
- Danach schickte `0B` **keine einzige Meldung mehr**, ohne dass Windows die Verbindung als
  getrennt meldete. `0A` meldete weiter jeden „+“-Druck (34 Gangwechsel). „−“ meldet nur `0B`
  (Labortest), deshalb kam kein einziges „−“ an.
- Bergab: Bei 85 U/min gab es mit vollem Hangabtrieb ab −2 % in jedem Gang unter 26 keine Last,
  ab −4 % nur noch in Gang 30.

## Entscheidung

1. **Stummer Teil:** Beide Teile melden jeden „+“-Druck. Meldet ein Teil zwei „+“-Drücke des
   anderen Teils nicht, gilt er als stumm (`click_part_stalled`). RouteRide trennt ihn und sucht
   ihn wie in ADR 0034 erneut. „−“ zählt nicht, weil es nur `0B` meldet.
2. **Gefälle:** Nur die Hälfte des Hangabtriebs entlastet (`descent_gravity_factor` = 0,5, wie
   50 % Trainer-Schwierigkeit). Anstiege bleiben unverändert.

   | Gefälle | Gang 20 | Gang 22 | Gang 26 | Gang 30 |
   |---|---|---|---|---|
   | −2 % vorher → jetzt | 0 → 39 W | 0 → 63 W | 51 → 127 W | 448 → 565 W |
   | −4 % vorher → jetzt | 0 → 0 W | 0 → 0 W | 0 → 51 W | 214 → 448 W |

   (85 U/min; Trainergrenze 300 W.)

## Folgen

- Tests: `test_click.py` (stummer Teil wird getrennt und nachverbunden; „−“ nur von `0B` trennt
  nichts), `test_load_strategy.py` (Gefälle).
