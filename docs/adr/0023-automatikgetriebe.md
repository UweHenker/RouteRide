# ADR 0023: Automatikgetriebe nach Leistung und Trittfrequenz

Status: **Schaltstrategie ersetzt durch [ADR 0029](0029-automatik-nach-trittfrequenz.md)**; die Bedienlogik Automatik/Manuell gilt weiter. Ursprünglicher Status: **angenommen** (Nutzerauftrag am 18. Dezember 2026: „Automatik zuerst“; geändert am selben Tag:
„immer im Automatikmodus starten, manuell schalten übersteuert, nach 30 s zurück“; danach: „bereits nach 15 s, dann direkt nach dem passenden Gang suchen“; danach: „Orientiere dich immer an
ca. 100 W … Die Drehzahl soll 90 U/min nicht überschreiten“ und „bereits vor Erreichen der 15 s
bei Überschreiten von 90 U/min hochschalten“). Erster Teil der
Bereinigung auf zwei Fahrmodi (Automatik und Manuell). Ergänzt ADR 0021 (Trainerlast) und
ADR 0022 (Zwift Click). Die offenen Fragen aus dem Issue sind mit den vorgeschlagenen Standardwerten
umgesetzt und lassen sich nach der Probefahrt anpassen.

## Kontext

Mit Zwift Cog gibt es nur virtuelle Gänge. Bisher schaltet der Fahrer selbst (Bildschirm oder Click).
Gewünscht ist zusätzlich ein Automatikgetriebe: Der Fahrer tritt, RouteRide wählt den Gang.

## Entscheidung

1. **Immer Automatik:** Jede Fahrt mit gangabhängiger Last (`ftms_gear` am Trainer, `mock_gear` in
   der Entwicklung) beginnt in der Automatik. Einen Umschalter gibt es nicht. Ohne gangabhängige
   Last (Streckensimulation in der Entwicklung) gibt es nichts zu automatisieren; dort bleibt es
   manuell.
2. **Ziel:** etwa **100 W** Modellleistung (Toleranz ±10 W) bei **60–90 U/min**. Die Modellleistung
   ist die Sollleistung der Lastberechnung (`calculate_load`) für Geschwindigkeit, Steigung und Gang;
   sie wächst mit der Übersetzung.
3. **Regeln** (reine Domänenlogik `AutoShift`, je Messtakt einer laufenden Fahrt):
   - Kadenz länger als **2 s über 90 U/min**: ein Gang schwerer – Vorrang vor dem Leistungsziel.
   - Kadenz länger als **2 s unter 60 U/min**: ein Gang leichter.
   - Sonst, wenn die Modellleistung länger als 2 s außerhalb 90–110 W liegt: ein Gang in Richtung
     100 W, aber nur, wenn der Nachbargang näher an 100 W liegt (kein Pendeln).
   - Höchstens **ein Gang je 1,5 s**. Nach jedem Schaltvorgang beginnt die 2-s-Wartezeit neu.
   - **Unter 20 U/min** (Ausrollen) wird nicht geschaltet; die Wartezeiten beginnen danach neu.
   - **Anhalten:** Fällt die virtuelle Geschwindigkeit unter 0,5 m/s bei unter 20 U/min, schaltet die
     Automatik auf den Startgang zurück, falls der aktuelle Gang schwerer ist. So beginnt jedes
     Anfahren leicht.
   - Ganggrenzen 1–24. Keine Schaltung in Pause, bei Fehler oder ohne frische Messwerte.
4. **Selbst schalten übersteuert:** Jeder manuelle Schaltvorgang („+“/„−“ auf dem Bildschirm, Zwift
   Click oder Gangnummer) schaltet sofort und wechselt auf **Manuell**. Nach **15 s ohne manuellen
   Schaltvorgang** übernimmt die Automatik wieder; jeder weitere manuelle Schaltvorgang startet die
   15 s neu. **Früher** übernimmt sie, sobald die Trittfrequenz 2 s lang über 90 U/min liegt. Die
   Rückkehr wird im Messtakt einer laufenden Fahrt geprüft. Dabei sucht die Automatik **sofort** den
   Gang, dessen Modellleistung 100 W am nächsten liegt, mindestens einen Gang schwerer über 90 U/min
   bzw. leichter unter 60 U/min, und schaltet ohne Wartezeit, notfalls über mehrere Gänge. Unter
   20 U/min bleibt der Gang; danach gelten die normalen Regeln.
5. **Sichtbarkeit:** Gangzustand enthält `shift_mode`, `cadence_band` (60–90),
   `target_power_w` (100) und `auto_resume_s` (Restzeit
   bis zur Rückkehr, sonst `null`). Die Oberfläche zeigt „Automatik · Gang …“ bzw. „Manuell · Gang …“
   mit großem Countdown („Automatik in 12 s“, Hinweis „früher bei über 90 U/min“). Automatische Schaltvorgänge tragen die Eingabequelle `auto`; im Diagnoseprotokoll
   stehen `auto_shift`, `manual_override` und `auto_resumed`.

## Nicht Teil dieses Schritts

- Vorausschauendes Schalten nach dem Streckenprofil.
- Einstellbare Zielleistung oder Trittfrequenzgrenzen (heute feste Werte).
- Das gemeinsame Auswahlfeld „Fahrmodus“ (eigenes Issue „Nur zwei Fahrmodi“).

## Folgen

- Neue Domänenlogik `domain/auto_shift.py` mit Tests für Pendeln, Antritt, Anstieg, Ausrollen,
  Anhalten und Grenzen; Fahrtests für Leistungsziel, Anstieg, manuelles Übersteuern, Rückkehr nach 15 s und frühe
  Rückkehr über 90 U/min.
- Trainings-Engine ruft `AutoShift` im Messtakt vor der Lastberechnung auf; die Last folgt dem neuen
  Gang über die bestehende Rampe (20 W/s).
- Hardwaretest durch den Nutzer: Flachstück, Anstieg bis 10 %, Abfahrt, Anhalten und Anfahren.
