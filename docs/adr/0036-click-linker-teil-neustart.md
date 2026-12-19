# ADR 0036: Linken Click-Teil vor der Tastensperre neu starten

Status: **angenommen** (Labortests am 18. Dezember 2026, vom Nutzer freigegeben). Neuverbinden ohne Scan ergänzt durch [ADR 0043](0043-click-funklast-senken.md).
Ersetzt für Teil `0B` die Neuverbindung aus ADR 0035 als Hauptweg.

## Befund

- Labortest nur mit `0B` („−“): Tasten kamen 50 s lang, danach keine mehr, obwohl die
  Verbindung stand und die Batterie weiter gemeldet wurde. Ein erneutes `RideOn` nach 60 s und
  120 s wurde beantwortet, brachte aber keine Tasten zurück.
- Öffentliche Protokollnotizen beschreiben genau das: Der linke Teil sperrt seine Tasten etwa
  45–65 s nach dem Verbinden, wenn ihn die Zwift-App nicht innerhalb der letzten etwa 24 Stunden
  freigeschaltet hat. Die Freischaltung kann nur der Zwift-Server signieren. Der rechte Teil
  (`0A`, „+“) ist nie gesperrt. Als Umgehung nennen die Notizen den Ein-Byte-Befehl `0x18`
  (Neustart) auf Kanal `0003`, den die App BikeControl einmal pro Minute nutzt.
  Quellen: github.com/Alexey-Stp/my_ride_control (docs/research/zwift-click-protocol.md, Issue 3),
  github.com/OpenBikeControl/bikecontrol (Issue 68).
- Labortest mit Neustart nach 55 s: `0B` trennte sich sofort, warb nach 0,2–3,5 s wieder und
  meldete nach erneutem `RideOn` wieder Tasten. 15 von 15 „−“-Drücken kamen an, über vier
  Verbindungen. Lücke je Neustart etwa 6 s.
- Hardwaretest mit dem RouteRide-Code (ohne Trainer): 13 Gangwechsel in 2 min 20 s über zwei
  Neustarts, Lücken von 4,8 s und 10,4 s (die längere, weil gerade die Suche nach `0A` lief).

## Entscheidung

- RouteRide startet `0B` 40 s nach jedem Verbinden mit `0x18` neu, sucht ihn gezielt (Scan endet
  beim ersten passenden Werbepaket, höchstens 20 s) und meldet ihn mit `RideOn` an.
- Während des Neustarts zählt `0B` in der Anzeige weiter als verbunden, damit nicht jede Minute
  der Hinweis „Nur ein Teil verbunden“ aufblitzt.
- Kommt `0B` nicht zurück, greift die Suche aus ADR 0034; war er der einzige Teil, gilt der Click
  als „Verbindung verloren“.
- `0A` wird nie neu gestartet. Trennen und Beenden stoppen die Neustarts.
- Protokoll: `click_part_refreshed` (mit Lücke in ms), `click_refresh_not_found`,
  `click_refresh_failed`, `click_part_unanswered`.

## Folgen

- Pro Minute etwa 5–10 s ohne „−“ vom Click; „+“ kommt in der Zeit über `0A`. Bildschirmtasten und
  Automatik bleiben immer verfügbar.
- Mehr Bluetooth-Verkehr (ein Neuverbinden pro 40 s). Ob das den Adapter mit KICKR belastet,
  zeigt erst eine Fahrt.
- Tests: `tests/test_click.py` (Neustart, Anzeige während des Neustarts, Rückfall auf die Suche,
  einziger Teil verloren, Adapter schreibt nur ein Byte, gezielte Suche).
