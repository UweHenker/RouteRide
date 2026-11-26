# RouteRide

Version 0.2 – Projektdefinition, 26.11.2026

Lokale Indoor-Cycling-Anwendung für Windows 11: eigene Garmin-GPX-Strecken mit einem Wahoo KICKR CORE 2 (Zwift Cog und Click) nachfahren, ohne Trainingsabonnement. Bedienung am PC und Tablet über eine Weboberfläche.

## Dokumente
- [Lastenheft](docs/LASTENHEFT.md)
- [Architektur](docs/ARCHITECTURE.md)
- [Product Backlog](docs/BACKLOG.md)
- [OpenCode-Anweisungen](AGENTS.md)

## Einstieg
Die fünf Dateien aus dem ZIP in das bestehende lokale Repository kopieren (bestehende Dateien ersetzen, .git erhalten). In PowerShell im Projektordner `opencode` ausführen. Kein erneutes git init. Voraussetzung: Git und OpenCode installiert. Für die Implementierung sind Python 3.12 und Node.js 22 als initiale Baseline vorgesehen; Versionen bei Projektinitialisierung prüfen und festschreiben.

Erster Prompt: Lies AGENTS.md und die drei Dokumente unter docs/. Plane und implementiere ausschließlich RR-01 und RR-02 einschließlich Tests. Zeige die geplanten Änderungen vor der Umsetzung. Keine Hardwarezugriffe.

## Status
Nur Spezifikation; noch kein ausführbarer Quellcode und keine Hardwarevalidierung. Zielhardware gekauft; Click-Generation, Firmware und Lieferstatus nicht bestätigt. Virtuelle Schaltung ist für den Cog-Betrieb Teil des MVP. Früher Hardware-Spike nach RR-02; Bedienung per UI als unabhängiger Rückfallweg.
