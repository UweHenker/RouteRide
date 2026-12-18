# ADR 0032: Schnelleres Hochschalten, jedes Click-Signal im Log

Status: **angenommen** (Nutzermeldung am 18. Dezember 2026: „Die Schaltung habe ich betätigt, hat
aber nicht funktioniert. Es hat zwar wieder hochgeschaltet, aber ich hatte leicht über 100 U/min.“).
Ergänzt ADR 0029 und ADR 0031.

## Befund aus der Logdatei (Fahrt 21:25–21:29 Uhr)

- **Hochschalten:** Die Trittfrequenz stieg in Gang 1 bei etwa 80 W innerhalb von 3 s von 77 auf
  112 U/min. Die erste Schaltung kam 4 s nach Überschreiten von 92 U/min, danach je ein Gang alle
  4 s. Der Grund: Unter 100 W verlängerte die Automatik die Wartezeit auf 3 s. Diese Zurückhaltung
  war für das Herunterschalten gedacht; beim Hochschalten ist sie falsch.
- **Zwift Click:** Beim Start war nur einer der beiden Teile (`0B`) verbunden. Laut
  `docs/ZWIFT_CLICK_LAB.md` meldet dieser Teil beide Tasten. In der ganzen Fahrt kam kein
  Schaltereignis in RouteRide an: kein `click_shift`, kein `click_shift_ignored`, kein
  `manual_shift`. Was der Click gesendet hat, wurde bis jetzt nicht protokolliert. Die Ursache ist
  deshalb **noch offen**.

## Entscheidung

1. Unter 100 W wartet die Automatik vor dem **Hoch**schalten nur die halbe Zeit (1 s).
   Beim Herunterschalten bleibt sie zurückhaltend (3 s).
2. **Über 100 U/min** schaltet sie nach 1 s und um bis zu zwei Gänge auf einmal. Ausnahme: Über
   250 W bleibt sie vorsichtig (3 s, ein Gang). Neue Parameter in `AutoShiftConfig`:
   `low_power_upshift_dwell_factor`, `fast_upshift_above_rpm`, `fast_dwell_s`, `fast_max_step`.
3. Jedes Signal des Click kommt in die Logdatei (`click_frame`, `click_frame_dropped`): welcher Teil,
   Nachrichtentyp, Länge, gedrückte Tasten und daraus entstandene Schaltbefehle. Rohdaten und
   Adressen werden nicht gespeichert. Damit zeigt die nächste Fahrt, ob der Click nichts sendet,
   ob Signale verworfen werden oder ob ein unbekannter Nachrichtentyp ankommt.

## Folgen

- Mit den Werten der aufgezeichneten Fahrt schaltet die Automatik nach etwa 1 s statt nach 4 s.
- Tests: `tests/test_auto_shift.py` (Werte der echten Fahrt) und `tests/test_click.py`
  (Protokollierung).
