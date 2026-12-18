# ADR 0024: Werkzeuge entfernt

Status: **angenommen** (Nutzerauftrag am 18. Dezember 2026: „Wir können die Werkzeuge aus der
Oberfläche und den Code entfernen. Entferne auch den Menüpunkt.“ – Diagnose bleibt).

## Entscheidung

- Der Menüpunkt **Werkzeuge** entfällt. Das Hauptmenü hat nur noch Strecke importieren,
  Trainingshistorie, Einstellungen und Beenden.
- Entfernt samt Code und Tests: **Trainer prüfen** (`/api/v1/trainers/check`, Suchmodus `ble_check`),
  **Mock-Trainer**-Fenster, **Fahrphysik ausprobieren** (`/api/v1/physics/preview`) und
  **Testwerkzeuge ohne Hardware** (`/api/v1/demo`, simulierte Verbindungsunterbrechung).
- **Trainerdiagnose und Bericht** bleibt und steht unter **Einstellungen**. Der Bericht enthält kein
  Ergebnis von „Trainer prüfen“ mehr.
- Für automatische Tests bleiben MockTrainer, `PUT /api/v1/sessions/{id}/mock-inputs`, die Aktion
  `fault` und der simulierte Bluetooth-Testtrainer `ble_test` (AGENTS.md: MockTrainer bleibt Standard
  für Tests). Die Kommandozeilen-Demos unter `routeride.*_demo` bleiben unverändert.

## Folgen

- ADR 0021 Teil „Trainer prüfen“ ist abgelöst. Geräteeigenschaften lassen sich bei Bedarf mit
  `scripts/` (Laborskripte) oder dem Diagnosebericht klären.
- Ältere Testanleitungen, die Werkzeuge nennen, sind historisch.
