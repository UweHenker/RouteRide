# Review RouteRide: FTMS-Pfad im Abgleich mit dem Laborbefund

- **Stand:** `main` @ `c113d46` (Merge von PR #141)
- **Datum:** 17. Dezember 2026
- **Vorheriges Review:** [2026-12-17.md](2026-12-17.md)
- **Referenz:** [KICKR_FTMS_PYTHON_LAB.md](../KICKR_FTMS_PYTHON_LAB.md), ein minimaler FTMS-Client mit realen Hardwaretests am KICKR CORE 809F (Firmware 3.6.22)
- **Umfang:** `adapters/ftms_codec.py`, `adapters/ftms_trainer.py`, `adapters/bleak_transport.py`, `domain/load_strategy.py`, `domain/ride_load.py`, `application/training.py` (Lastpfad). Nur gelesen, kein Code geändert, keine Tests ausgeführt.

## Kurzfazit

Die Übertragung an den Trainer ist korrekt. Befehlsbytes, Quittungsprüfung, Power Range und Messwert-Skalierung stimmen mit dem überein, was am KICKR nachweislich funktioniert. Einen Fehler, bei dem falsche Bytes ankommen, gibt es nicht. Die Unterschiede zur Referenz liegen woanders. Zwei bewusst sehr vorsichtige Grenzen sorgen dafür, dass RouteRide weniger Last anfordert, als die Strecke ergibt (Befund 1 und 2). Außerdem beendet die strenge Auswertung der Messwerte die Sitzung schon bei Feldern, deren Auftreten am KICKR nicht geprüft ist (Befund 3).

## Abgleich (in Ordnung)

| Element | RouteRide | Laborbefund |
|---|---|---|
| Set Target Power | `05` + sint16 LE (`ftms_codec.py:57`) | identisch, am Gerät quittiert |
| Indoor Bike Simulation | `11` + Wind/Steigung/Crr/Cw | identisch, am Gerät quittiert |
| Quittung | `80 <Opcode> <Ergebnis>`, gegen den Opcode geprüft | identisch |
| Supported Power Range | `<hhH`, Schritt ≤ 20 W gefordert | KICKR: 0–2000 W, 1 W |
| Tempo, Kadenz, Leistung | /360 m/s, /2 rpm, sint16 W | identisch |
| Write mit Response | `response=True` | identisch |

## Befunde

### 1. Lastrampe von 1 Nm/s: langsamer Aufbau, voller Verlust beim Ausrollen (hoch, Entscheidung offen)

`FTMS_GEAR_LOAD_LIMITS.torque_rate_nm_s = 1` (`load_strategy.py:37`). Diese Grenze bestimmt im Schaltmodus mit Trainerlast, wie schnell die Last steigt. Die zusätzliche Grenze `FTMS_GEAR_POWER_RATE_W_S = 20` greift praktisch nie.

| Kadenz | Anstieg | 0 → 200 W |
|---|---|---|
| 60 rpm | ca. 6,3 W/s | ca. 32 s |
| 80 rpm | ca. 8,4 W/s | ca. 24 s |
| 90 rpm | ca. 9,4 W/s | ca. 21 s |

Unter 20 rpm wird die Last auf 0 gesetzt (`ride_load.py:47`). Damit wird auch der gespeicherte Rampenwert 0 (`training.py:595`). Nach jedem kurzen Ausrollen beginnt der Aufbau also wieder bei null.

Im Labor hat der KICKR einen Sollwertsprung von +40 W in etwa 2 s sauber umgesetzt. Hardwareseitig ist die Rampe nicht nötig. Sie ist aber beauftragt und dokumentiert (`docs/FTMS_GEAR_LOAD.md`, `AGENTS.md`). Das ist deshalb kein Bugfix, sondern eine Freigabeentscheidung.

**Empfehlung:** Den Nutzerentscheid einholen. Mögliche Optionen: eine Rampe von 3–5 Nm/s, oder beim Ausrollen den letzten Lastwert halten statt auf 0 zurückzusetzen (Last abschalten, Rampenwert behalten). Danach ADR und Tests anpassen und eine Bestätigung am Gerät mit niedriger Last einholen.

### 2. Steigungssimulation auf ±3 % gekappt (mittel, Entscheidung offen)

Bei Trainern ohne Schaltmodus wird die Streckensteigung auf `EXPERIMENTAL_GRADE_LIMIT_PCT = 3.0` begrenzt (`ftms_trainer.py:43`, `training.py:977`). Ein Anstieg mit 6 % kommt als 3 % am Trainer an. Im Labor haben 4 % problemlos funktioniert, bei etwa 270 W und 20 km/h.

**Empfehlung:** Grenze in Stufen anheben (z. B. ±6 %), nach Freigabe und mit Gerätebestätigung. Bis dahin sollte die Oberfläche anzeigen, wenn die Steigung gekappt wird.

### 3. Strenge Messwert-Auswertung beendet die Sitzung (mittel, am Gerät unbestätigt)

`decode_indoor_bike_data` (`ftms_codec.py:79`) wirft `FTMSProtocolError` bei:
- gesetztem Bit 5 (Widerstandsstufe),
- negativer Leistung,
- reservierten Flags oder überzähligen Bytes.

Jeder dieser Fehler führt über `_fault` zum Verbindungsverlust (`ftms_trainer.py:195`). Welche Flags der KICKR in ERG, SIM und beim Rückwärtstreten tatsächlich sendet, ist nicht protokolliert. Der Laborbefund bestätigt nur, dass Tempo, Kadenz und Leistung enthalten sind.

**Empfehlung:** Zuerst am Gerät 10 s rein lesend die Rohflags im Leerlauf, in ERG und in SIM mitschneiden. Wenn Bit 5 auftritt: die Feldbreite anhand der Rohbytes bestimmen (laut FTMS 1.0 sint16, ältere Geräte senden teils 1 Byte) und das Feld für dieses Gerät überspringen. Negative Leistung auf 0 begrenzen und als Warnung protokollieren, statt die Sitzung zu beenden.

### 4. Reihenfolge Sollwert vor Start (niedrig)

`set_target_power` sendet `00` → `05 …` → `07` (`ftms_trainer.py:341–350`), die Referenz `00` → `07` → `05 …`. Beides ist zulässig. Ob der KICKR einen vor `07` gesetzten Sollwert beibehält, ist nicht geprüft. Im Schaltmodus ist das unkritisch, weil bei jedem neuen Messwert ein neuer Sollwert folgt. Bei festem Sollwert verhindert die Deduplizierung (`_last_power_w`) ein erneutes Senden.

**Empfehlung:** Bei der Gerätebestätigung zu Befund 3 mitprüfen. Bei Bedarf den Sollwert nach `07` einmal erneut senden.

## Nicht geprüft

- Frontend und Darstellung der Leistung
- `kickr_power_test.py` (#139) im Detail
- Laufzeitverhalten am Gerät: kein RouteRide-Lauf in diesem Review
- Tests und CI wurden nicht ausgeführt

## Nächste Schritte

1. Lesender Flag-Mitschnitt am KICKR (Befund 3). Klärt auch Befund 4.
2. Nutzerentscheid zu Rampe und Ausrollverhalten (Befund 1) sowie zur SIM-Grenze (Befund 2), danach ADR.
3. Umsetzung als getrennte Feature-PRs mit Fake-Transport-Tests, anschließend Gerätebestätigung mit niedriger Last.
