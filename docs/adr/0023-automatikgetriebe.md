# ADR 0023: Automatikgetriebe nach Trittfrequenz

Status: **angenommen** (Nutzerauftrag am 18. Dezember 2026: „Automatik zuerst“; geändert am selben Tag:
„immer im Automatikmodus starten, manuell schalten übersteuert, nach 30 s zurück“; danach: „bereits nach 15 s, dann direkt nach dem passenden Gang suchen“). Erster Teil der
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
2. **Zielband der Trittfrequenz:** Standard 80–95 U/min.
3. **Regeln** (reine Domänenlogik `AutoShift`, je Messtakt einer laufenden Fahrt):
   - Kadenz länger als **2 s über** dem Band: ein Gang schwerer.
   - Kadenz länger als **2 s unter** dem Band: ein Gang leichter.
   - Höchstens **ein Gang je 1,5 s**. Nach jedem Schaltvorgang beginnt die 2-s-Wartezeit neu.
   - **Unter 20 U/min** (Ausrollen) wird nicht geschaltet; die Wartezeiten beginnen danach neu.
   - **Anhalten:** Fällt die virtuelle Geschwindigkeit unter 0,5 m/s bei unter 20 U/min, schaltet die
     Automatik auf den Startgang zurück, falls der aktuelle Gang schwerer ist. So beginnt jedes
     Anfahren leicht.
   - Ganggrenzen 1–24. Keine Schaltung in Pause, bei Fehler oder ohne frische Messwerte.
4. **Selbst schalten übersteuert:** Jeder manuelle Schaltvorgang („+“/„−“ auf dem Bildschirm, Zwift
   Click oder Gangnummer) schaltet sofort und wechselt auf **Manuell**. Nach **15 s ohne manuellen
   Schaltvorgang** übernimmt die Automatik wieder; jeder weitere manuelle Schaltvorgang startet die
   15 s neu. Die Rückkehr wird im Messtakt einer laufenden Fahrt geprüft. Dabei sucht die Automatik
   **sofort** den Gang, dessen Trittfrequenz bei gleicher Geschwindigkeit der Bandmitte (87,5 U/min)
   am nächsten liegt, und schaltet ohne Wartezeit, notfalls über mehrere Gänge. Liegt die
   Trittfrequenz im Band oder unter 20 U/min, bleibt der Gang; danach gelten die normalen Regeln.
5. **Sichtbarkeit:** Gangzustand enthält `shift_mode`, `cadence_band` und `auto_resume_s` (Restzeit
   bis zur Rückkehr, sonst `null`). Die Oberfläche zeigt „Automatik · Gang …“ bzw. „Manuell · Gang …“
   mit Countdown. Automatische Schaltvorgänge tragen die Eingabequelle `auto`; im Diagnoseprotokoll
   stehen `auto_shift`, `manual_override` und `auto_resumed`.

## Nicht Teil dieses Schritts

- Vorausschauendes Schalten nach dem Streckenprofil.
- Dauerhaft gespeichertes Zielband in den Einstellungen (heute je Fahrt).
- Das gemeinsame Auswahlfeld „Fahrmodus“ (eigenes Issue „Nur zwei Fahrmodi“).

## Folgen

- Neue Domänenlogik `domain/auto_shift.py` mit Tests für Pendeln, Antritt, Anstieg, Ausrollen,
  Anhalten und Grenzen; Fahrtests für manuelles Übersteuern und Rückkehr nach 30 s.
- Trainings-Engine ruft `AutoShift` im Messtakt vor der Lastberechnung auf; die Last folgt dem neuen
  Gang über die bestehende Rampe (20 W/s).
- Hardwaretest durch den Nutzer: Flachstück, Anstieg bis 10 %, Abfahrt, Anhalten und Anfahren.
