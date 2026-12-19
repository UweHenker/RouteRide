# ADR 0034: Zweiten Zwift-Click-Teil im Hintergrund nachverbinden

Status: **angenommen** (Hardwaretest am 18. Dezember 2026, vom Nutzer im Chat freigegeben).
Ergänzt ADR 0022 und klärt den offenen Click-Befund aus ADR 0033. Suchtakt gedrosselt durch [ADR 0043](0043-click-funklast-senken.md).

## Befund

Bei drei Fahrten verband RouteRide beim Start nur Teil `0B`. Der zweite Teil (`0A`) schlief und
wurde in der 8-s-Suche nicht gefunden. Kein einziger Tastendruck kam an.

Hardwaretest ohne Trainer, mit dem Laborwerkzeug und mit dem RouteRide-Code (`ClickService`):

| Verbunden | Ergebnis |
|---|---|
| beide Teile (RouteRide-Code) | 426 Tastenmeldungen, 23 Tastendrücke, alle als Gangwechsel erkannt |
| nur `0B` (RouteRide-Code, mit und ohne KICKR) | Anmeldung beantwortet, aber keine Tastenmeldung |
| nur `0B` (Laborwerkzeug) | einmal zwei Tastendrücke, einmal keine |

Ein einzelner Teil sendet also meist keine Tasten. Die Auswertung in RouteRide ist korrekt; der
KICKR stört nicht.

## Entscheidung

- Ist nach dem Verbinden nur ein Teil verbunden, sucht RouteRide im Hintergrund weiter: alle 5 s
  ein 8-s-Scan, höchstens 100 Versuche (etwa 20 Minuten). Ein gefundener Teil wird verbunden und
  einmal mit `RideOn` angemeldet, wie beim Start. Danach endet die Suche.
- Verliert RouteRide einen von zwei Teilen, startet dieselbe Suche erneut. Gehen beide verloren,
  bleibt es bei „Verbindung verloren“ ohne automatisches Neuverbinden (ADR 0022).
- Trennen oder Beenden stoppt die Suche sofort.
- Die Oberfläche zeigt bei einem Teil den Hinweis „Nur ein Teil verbunden … Drücke kurz eine Taste
  an jedem Teil“.
- Protokoll: `click_seek_started`, `click_part_added`, `click_part_unanswered`,
  `click_seek_failed`, `click_seek_gave_up`. Keine Adressen.
- Der Bluetooth-Adapter vergibt pro Scan neue, eindeutige Schlüssel und behält die Geräte
  verbundener Teile.

## Folgen

- Tests: `tests/test_click.py` (Nachverbinden, keine Suche bei zwei Teilen, Stopp beim Trennen,
  Aufgeben, erneute Suche nach Verlust, Schlüssel im Adapter), `ClickControl.test.tsx` (Hinweis).
