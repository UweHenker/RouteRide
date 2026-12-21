# ADR 0047 – Neustart des „−“-Teils abschaltbar, Standard aus

Status: **angenommen** am 20. Dezember 2026 (Gegentest ohne Click: 54 min ohne Abbruch; Nutzer: „Wir lassen ihn erst einmal drin.“). Ändert [ADR 0036](0036-click-linker-teil-neustart.md) und Punkt 3 von [ADR 0043](0043-click-funklast-senken.md).

## Befund aus der Logdatei (Fahrt 20. Dezember 2026, 10:29–10:56 Uhr laut Log)

- Beide Click-Teile verbunden, Teil `0B` („−“) wurde wie in ADR 0036/0043 alle etwa 45 s zurückgesetzt und direkt neu verbunden. 29 Neustarts gelangen (`click_part_refreshed`, `direct`, Lücke 4,8–5,8 s).
- Der 30. Neustart begann um etwa 10:53:38. Während des Direktverbindens meldete um 10:53:43,4 der KICKR `TrainerConnectionLost`, 0,1 s später war auch `0A` getrennt (`click_part_lost`, `remaining` 0). Das Direktverbinden von `0B` scheiterte mit `BleakDeviceNotFoundError`, der Neustart danach mit `BleakBluetoothNotAvailableError`: Der Windows-Bluetooth-Adapter war weg.
- Unmittelbar davor war die Verbindung zum KICKR gesund (FTMS-Bestätigungen sekündlich). Der Nutzer ordnet den Abbruch ebenfalls dem „−“-Teil zu.
- Das Neuverbinden belegt pro Minute nur etwa 11 % der Zeit. Dass der Abbruch genau hineinfällt, ist ein starker Hinweis, aber kein Beweis. Ein Gegentest ohne Click steht aus.

## Entscheidung

1. Der Neustart des „−“-Teils ist ein Schalter in der Click-Ansicht („„−“-Teil alle 40 s neu starten“), **Standard aus**. Die Wahl bleibt im Browser gespeichert (`localStorage`) und wird beim Öffnen an das Backend übergeben.
2. Ohne Schalter sendet RouteRide keinen Reset und verbindet `0B` nicht periodisch neu. „−“ funktioniert dann dauerhaft nur, wenn die Zwift-App den Click in den letzten etwa 24 Stunden freigeschaltet hat, sonst nur etwa die erste Minute. Die Automatik schaltet weiter.
3. Einschalten während einer Verbindung startet die Neustarts sofort; Ausschalten unterbricht keinen laufenden Neustart, die Schleife endet bei ihrer nächsten Runde.
4. Die Erkennung eines stummen Teils aus ADR 0035 bleibt unverändert. Sperrt `0B`, wird er nach zwei unbeantworteten „+“-Drücken getrennt und gesucht.
5. API: `PUT /api/v1/click/minus-refresh` mit `{"enabled": true|false}`, kein Bluetooth-Zugriff. `minus_refresh` steht in jeder Click-Antwort. Protokoll: `click_minus_refresh_changed`.

Grenzen, Gang- und Lastlogik, die TrainingEngine als einziger Schreiber und „keine automatische Wiederaufnahme“ bleiben unverändert.

## Folgen

- Weniger Funkverkehr: ohne Schalter kein Reset und kein Neuverbinden alle 45 s.
- Ohne Zwift-Freischaltung ist „−“ am Click nach etwa einer Minute wirkungslos.
- Tests mit Fake-Transport: kein Reset ohne Schalter, Einschalten startet, Ausschalten stoppt ohne Teilverlust, API und Oberfläche mit gespeicherter Wahl. Keine Hardwaretests durch den Agenten.

## Nachtrag 21. Dezember 2026 – keine Wartezeit an der Sperre (#211)

Suche und Neustart halten die Verbindungssperre des Click während Scan, Verbindungsaufbau und RideOn-Wartezeit (bis etwa 13 s bzw. 34 s). Der Schalter für den Neustart wartete bisher auf diese Sperre. Er setzt jetzt nur Flag und Aufgabe, ohne zu warten; die Neustartschleife holt sich die Sperre selbst, bevor sie Bluetooth anspricht. „Zwift Click verbinden“ antwortet bei bestehender Verbindung sofort mit „bereits verbunden“. Nach einem Verlust bricht es Suche und Neustart der alten Verbindung ab, statt auf deren Scan zu warten. Bluetooth-Abläufe, Zeitgrenzen und Grenzwerte bleiben unverändert.
