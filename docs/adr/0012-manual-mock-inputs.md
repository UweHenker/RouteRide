# ADR 0012 – Sessiongebundene manuelle Mock-Telemetrie

Status: umgesetzt im beauftragten Umfang #63, 28.11.2026.

## Entscheidung

Der tatsächliche MockTrainer kann sein Skript nach expliziter Eingabe mit validierten
synthetischen Leistungs-/Kadenzwerten übersteuern. Ohne Eingabe bleibt das Skriptverhalten
unverändert. Ein neuer Connect setzt die Übersteuerung zurück. Es wird keine erfundene
Trainer-Radgeschwindigkeit ausgegeben und kein Hardwareport erweitert.

TrainingEngine bleibt alleiniger Schreiber und besitzt Revision/Zustandsprüfung. Der
bestehende Lock serialisiert die neue REST-Mutation mit Pause/Stop/Gangwahl; falsche
Quelle, getrennte Verbindung und terminale/geschlossene Engine werden abgewiesen.
READY/RUNNING/PAUSED sind erlaubt. Setter erzeugt keine Telemetrie, keinen zweiten Leser,
keinen Physiktakt und keinen Frischezeitstempel. Der nächste reguläre Sample übernimmt
die Vorgabe. Pausierte Fahrten bleiben pausiert. Manuelle Werte werden nicht persistiert;
aufgezeichnet werden die tatsächlichen Samples über den bisherigen Recorder.

REST/Live veröffentlichen optionale `mock_inputs` mit Leistung/Kadenz/Revision. Nicht-Mock
hat null; alte Snapshot-Clients können das Zusatzfeld ignorieren. Die React-UI verwendet
denselben Busy-/Feed-Generationsschutz wie Trainingsaktionen. Ein eigenes Mock-Fenster
erhält lokale Entwürfe über unveränderte Live-Frames und übernimmt neue serverbestätigte
Revisionen. Leser, Stale, Busy und terminale Zustände sperren Änderungen. Die Zahlen in
den vier Haupt-Distanzfeldern werden nur beim Rendern gerundet.

## Konsequenzen

Keine wesentliche Architektur-/Schema-/Baseline-/Abhängigkeitsänderung, keine realen
Hardwarezugriffe. Domänengrenzen und API-Validierung, Adapterreset, nächster Takt,
Nullwerte, Frische, Pause/Serialisierung, Quell-/Controllerregeln, UI und Browserfahrt
werden getrennt geprüft. [Bedienung und Grenzen](../MOCK_INPUTS.md).
