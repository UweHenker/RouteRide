# ADR 0005 – UI-Gangwahl vor gangabhängiger Last

Status: Implementierung VS-05 (#24) zur Abnahme; keine Hardware-/Cog-Freigabe.

## Kontext

F18 und VS-05 verlangen UI-Gangwahl ohne Click. VS-03 stellt das Getriebe bereit, RR-12 eine einzelne Steuerberechtigung im LAN. Eine belastbare gangabhängige Laststrategie erfordert dagegen VS-04 und reale Hardwarevalidierung RR-08. Diese dürfen ohne Hardwarefreigabe nicht durch angenommene Lastkommandos ersetzt werden.

## Entscheidung

Die Engine besitzt den unveränderlichen Getriebezustand und serialisiert Auswahl/Konfiguration unter ihrem bestehenden Lock. Sie veröffentlicht einen typisierten Gear-Snapshot über REST/WebSocket. Relative und absolute Auswahl ist nur in ready/running möglich, Konfiguration nur vor Start. Pause/Fault/Resume und Reconnect verändern keinen Gang automatisch. Gangkommandos schreiben ausschließlich den Getriebezustand, niemals Steigung, Fahrphysik oder Trainerlast.

Die Browser-UI zeigt große +/- Tasten, Grenzen, Gang und Modellübersetzung. Befehle nutzen denselben Busy-/Stream-Generationsschutz wie Training; im LAN sind zusätzlich Cookie/CSRF/Controller-Lease zwingend. Leser bleiben lesend. Der Snapshot bezeichnet die tatsächliche Strategie ausdrücklich als simulation mit load_effective=false und Click als not_integrated. Ein sichtbarer Hinweis erklärt die ausstehende Lastwirkung.

## Konsequenzen

Schaltbedienung, Konfiguration, Mehrclient-Schutz und Live-Synchronisation lassen sich ohne Hardware vollständig prüfen. Die UI ist keine Behauptung eines funktionierenden Cog-Lastmodells. VS-04 bleibt offen; ein späteres Modell muss Sicherheitsgrenzen, Telemetrie-/Kadenzverhalten und reale Lastwirkung getrennt validieren. Kein proprietäres Kommando, keine neue Abhängigkeit und keine Speicherung von Trainingssitzungen.

Vertrag/Tests: [GEAR_UI.md](../GEAR_UI.md). Gemeinsamer Start: [START.md](../START.md).
