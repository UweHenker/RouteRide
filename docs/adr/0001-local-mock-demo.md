# ADR 0001 – Frühe lokale Mock-Demo
Status: im durch den Nutzer autorisierten Demo-Umfang umgesetzt; fachliche PR-Abnahme offen.

## Anlass
Nach RR-02 möchte der Nutzer den MockTrainer im Browser sehen und bedienen. Die vollständige Trainingszustandsmaschine und GPX-Fahrt sind noch nicht implementiert.

## Entscheidung
Ein eigener, pro FastAPI-App erzeugter DemoSession-Manager besitzt den Mock, serialisiert Kommandos und betreibt genau einen Telemetrieleser. ASGI-Lifespan erzeugt und schließt ihn; keine globale veränderliche Session. Der Manager ist ausdrücklich keine vorgezogene produktive TrainingEngine und akzeptiert ausschließlich MockTrainer.

Die Demo erhält einen eigenen /api/v1/demo-Namensraum und REST-Polling für Zustandslesen. Geplante WebSocket-/Trainings-API, Controller-Lock und reale Adapter bleiben getrennte Stories. Ein eigener Echtzeittakt erlaubt sichtbare Messwerte, während RR-02 mit virtueller Uhr unverändert deterministisch bleibt.

## Folgen
Einfache lokale Bedienung ohne neue Abhängigkeiten oder Hardware. GET bleibt beobachtend; zusätzliche Browser beschleunigen keine Simulation. Stop und Fault werden sichtbar; explizites Reconnect setzt keine Last fort. Ein Prozess/eine Demo; keine Mehrbenutzer- oder LAN-Freigabe. Tests decken API, Lifecycle, UI und Browser-Durchstich ab.
