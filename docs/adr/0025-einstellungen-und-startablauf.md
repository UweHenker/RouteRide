# ADR 0025: Schlanke Einstellungen und automatischer Startablauf

Status: **angenommen** (Nutzerauftrag am 18. Dezember 2026, Issues 2, 3, 5, 6 und 7 der Runde
„Fahrkomfort“: Hinweisbox entfernen, Lastinfo nach rechts unten, Einstellungen bereinigen –
„Vitalparameter des Fahrers nicht löschen“ –, Trainer und Zwift Click beim Start suchen und gleich
importieren, keine Abschnittswahl). Ergänzt ADR 0022, 0023 und 0024.

## Entscheidung

1. **Hauptansicht:** Die Hinweisbox über den Messwerten („Die Fahrt läuft bereits …“) entfällt; die
   Messwerte rücken nach oben. Warum der Start gesperrt ist, steht im Tooltip der Start-Taste. Die
   Lastinfo („Streckenmodell …“) steht klein rechts unten.
2. **Einstellungen** enthalten nur noch Datensicherung, **Fahrer- und Fahrradgewicht** (mit
   Gesamtmasse) und **Trainerdiagnose und Bericht**. Aus der Oberfläche entfernt: „Verwendete
   Einstellungen dieser Einheit“, Lastmodus, 24-Gang-Konfiguration, technische Trainingsanzeigen,
   Quellenzeile, Rollwiderstand und Steigungsfaktor. Crr und Steigungsfaktor behalten ihre
   gespeicherten Werte (Standard 0,004 und 1) und werden beim Speichern unverändert mitgesendet;
   Datenmodell, Sicherungen und gespeicherte Fahrten bleiben kompatibel.
3. **Testschnittstellen:** `PUT /sessions/{id}/load-mode` und `PUT /sessions/{id}/gearbox` bleiben im
   Backend für automatische Tests (MockTrainer, gangabhängige Mocklast); die E2E-Tests nutzen sie
   über die API. Die Oberfläche bietet sie nicht mehr an.
4. **Start:** Mit konfiguriertem Trainer (Schnellstart) sucht RouteRide beim Öffnen wie bisher den
   Trainer, verbindet den **Zwift Click automatisch einmal** (RideOn wie beim Knopf; schlägt es fehl,
   bleibt der Knopf) und öffnet sofort **Strecke importieren**, wenn keine Fahrt besteht. Eine
   unterbrochene Fahrt wird nie automatisch fortgesetzt.
5. **Keine Abschnittswahl:** RouteRide fährt den **längsten fahrbaren Abschnitt** (positive Länge,
   vollständige Höhen). Im Schnellstart wird die Fahrt nach der Auswahl automatisch vorbereitet,
   sobald der Trainer gefunden ist; nur die manuelle Mock-/Testtrainerwahl behält den Knopf
   „Training vorbereiten“.

## Folgen

- Entfernt: `SessionSettings`, `LoadControls`, die Konfigurationsansicht von `GearControls`,
  `configureGearbox`/`configureLoadMode` im Frontend und die Abschnittsauswahl.
- Hardwaretest durch den Nutzer: Start mit KICKR und Zwift Click, automatischer Importdialog.
