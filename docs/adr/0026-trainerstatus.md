# ADR 0026: Trainerstatus statt Trainereinstellungen im Hauptscreen

Status: **angenommen** (Nutzerauftrag am 18. Dezember 2026: „Der Start hat super geklappt … brauchen
wir die Trainereinstellung noch?“ – Vorschlag „auf eine Statuszeile reduzieren“ angenommen). Ergänzt
ADR 0022 und ADR 0025.

## Entscheidung

1. **Hauptscreen:** Statt des Kastens „Trainereinstellungen“ steht eine kleine **Trainerstatus**-Zeile,
   z. B. „KICKR CORE 809F bereit.“ und „Zwift Click: Verbunden · 2 Teile · Batterie 100 %“.
2. **Nur bei Problemen** erscheinen Bedienelemente: „Trainer erneut suchen“ (Trainer nicht gefunden),
   die Geräteliste (mehrere Trainer gefunden) und „Zwift Click verbinden“ (Click nicht verbunden).
3. **Trainereinstellung** (Virtuelle Schaltung mit Trainerlast, Nur Trainerwerte lesen, Mock- und
   Testtrainer manuell) steht unter **Einstellungen → Trainer**. Standard bleibt die virtuelle
   Schaltung; die übrigen Modi dienen Entwicklung und Tests. Dort steht auch der vollständige
   Zwift-Click-Bereich mit „Zwift Click trennen“.
4. **Training vorbereiten** wird während einer Fahrt ausgeblendet. Im Schnellstart erscheint der Knopf
   nur, wenn die automatische Vorbereitung endgültig fehlgeschlagen ist; sonst steht dort „Wird
   automatisch vorbereitet …“. Bei manueller Mock-/Testtrainerwahl bleibt der Knopf.
5. Erklärtexte (Lastgrenzen, „Aktive Fahrt … zuerst Training beenden“, Tastenerklärung des Click)
   entfallen im Hauptscreen. Die Lastinfo rechts unten bleibt vorerst.

## Folgen

- `ClickControl` hat eine kompakte Ansicht (`compact`).
- E2E-Hilfsfunktion `selectTrainerMode` wählt den Modus über die Einstellungen.
