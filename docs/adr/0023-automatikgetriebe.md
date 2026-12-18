# ADR 0023: Automatikgetriebe nach Trittfrequenz

Status: **angenommen** (Nutzerauftrag am 18. Dezember 2026: „Automatik zuerst“). Erster Teil der
Bereinigung auf zwei Fahrmodi (Automatik und Manuell). Ergänzt ADR 0021 (Trainerlast) und
ADR 0022 (Zwift Click). Die offenen Fragen aus dem Issue sind mit den vorgeschlagenen Standardwerten
umgesetzt und lassen sich nach der Probefahrt anpassen.

## Kontext

Mit Zwift Cog gibt es nur virtuelle Gänge. Bisher schaltet der Fahrer selbst (Bildschirm oder Click).
Gewünscht ist zusätzlich ein Automatikgetriebe: Der Fahrer tritt, RouteRide wählt den Gang.

## Entscheidung

1. **Schaltart je Fahrt:** `manual` (Standard) oder `auto`. Umschalten ist bei bereiter, laufender
   oder pausierter Fahrt möglich (`PUT /api/v1/sessions/{id}/shift-mode`). Die Automatik wirkt nur
   mit gangabhängiger Last (`ftms_gear` am Trainer, `mock_gear` in der Entwicklung).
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
4. **Eingriff des Fahrers:** In der Automatik verschieben „+“/„−“ (Bildschirm und Zwift Click) das
   Zielband um 5 U/min: „+“ (schwerer) senkt das Band, „−“ (leichter) hebt es. Grenzen: untere
   Bandgrenze 50–105 U/min, Bandbreite bleibt 15 U/min. Eine direkte Gangwahl per Nummer ist in der
   Automatik gesperrt.
5. **Sichtbarkeit:** Gangzustand enthält `shift_mode` und `cadence_band`; automatische Schaltvorgänge
   tragen die Eingabequelle `auto` und stehen im Diagnoseprotokoll (`auto_shift`).

## Nicht Teil dieses Schritts

- Vorausschauendes Schalten nach dem Streckenprofil.
- Dauerhaft gespeichertes Zielband in den Einstellungen (heute je Fahrt).
- Das gemeinsame Auswahlfeld „Fahrmodus“ (eigenes Issue „Nur zwei Fahrmodi“).

## Folgen

- Neue Domänenlogik `domain/auto_shift.py` mit Tests für Pendeln, Antritt, Anstieg, Ausrollen,
  Anhalten, Grenzen und Bandverschiebung.
- Trainings-Engine ruft `AutoShift` im Messtakt vor der Lastberechnung auf; die Last folgt dem neuen
  Gang über die bestehende Rampe (20 W/s).
- Hardwaretest durch den Nutzer: Flachstück, Anstieg bis 10 %, Abfahrt, Anhalten und Anfahren.
