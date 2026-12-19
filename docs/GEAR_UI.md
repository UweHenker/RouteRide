# VS-05 – Gangwahl im Browser

Die vorbereitete GPX-Session zeigt die Gangnummer, Übersetzung und große +/- Tasten auf PC/Tablet. Das funktioniert unabhängig von einem Click-Gerät. Die Engine besitzt das Getriebe und veröffentlicht dessen Zustand in jedem REST-/Live-Snapshot. Der Browser berechnet weder einen eigenen Gang noch eine Last.

Standard bleibt Streckensimulation. #23 Phase A ergänzt einen vor Start ausdrücklich wählbaren [Mock-Lastmodus](MOCK_LOAD.md). Ein Gangwechsel ändert zunächst nur den Getriebezustand; der nächste gültige Datentakt übernimmt den Gang in die begrenzte Mockanforderung. `load_effective=false` bezeichnet die weiterhin unbestätigte reale Lastwirkung. Topografie und virtuelle Physik bleiben unverändert.

## Bedienung und Zustände

Nach **Mock-Training vorbereiten** erscheinen Gang 12/24 und die aktuelle Modellübersetzung. +/- ist nur in ready/running, bei aktuellem Datenstrom und mit Steuerberechtigung aktiv. Am unteren/oberen Rand ist die entsprechende Richtung gesperrt. Pause/Fault/Ende sperren beide Tasten; nach Resume bleibt derselbe Gang erhalten. Ein Browser-/Stream-Reconnect setzt keinen Gang und startet nichts automatisch.

Die Konfiguration lässt sich im Zustand ready vor dem Trainingsstart ausdrücklich ändern: 24 durch Leerzeichen getrennte positive, streng steigende Zahlen mit Dezimalpunkt und Startgang 1–24. Die Konfiguration setzt den aktuellen Gang auf den gewählten Startgang. Alle Werte werden im Browser und nochmals serverseitig geprüft. Eine neue Session beginnt mit ihrer eigenen Standardkonfiguration; keine dauerhafte Fahrereinstellung oder Trainingshistorie wird hier eingeführt.

Gang-/Konfigurationskommandos verwenden denselben UI-Busy-/Live-Generationsschutz und denselben Engine-Lock wie Start/Pause/Stop. Ein älteres Live-Frame kann eine abgeschlossene Aktion nicht überschreiben. Im LAN schützt zusätzlich der globale Controller-Lock die gesamte schreibende Anfrage einschließlich Antwort; Leser dürfen auch per direktem API-Aufruf nicht schalten. Die UI meldet Serverfehler ohne optimistisch einen neuen Gang zu behaupten.

## API

| Methode | Pfad | Körper / Verhalten |
|---|---|---|
| POST | `/api/v1/sessions/{id}/gear` | exakt eine Auswahl: `{"direction":1}`, `{"direction":-1}` oder `{"number":12}` |
| PUT | `/api/v1/sessions/{id}/gearbox` | `{"ratios":[24 Zahlen],"start_gear":12}`, nur vor Trainingsstart |
| GET / WS | bestehende Session-/Live-Endpunkte | zusätzlicher `gear`-Snapshot |

Der verschachtelte Snapshot enthält `number`, `ratio`, die 24 `ratios`, `start_gear`, `revision`, nullable `input_source` (`ui`, `click` oder `auto`), `shift_mode` (`manual`|`auto`), `cadence_band` ([untere, obere] U/min), `auto_resume_s` (Sekunden bis die Automatik wieder übernimmt, sonst `null`; [ADR 0023](adr/0023-automatikgetriebe.md)), `min_gear=1`, `max_gear=24`, `load_strategy=simulation|mock_gear`, `load_effective=false`, `click_status` (`not_integrated` ohne Bluetooth, sonst `disconnected|connecting|connected|incompatible|lost`, siehe [ADR 0022](adr/0022-zwift-click-gangwechsel.md)). Revision steigt bei tatsächlichen Zustandsänderungen; eine relative Auswahl am Rand verändert nichts. Absolute Auswahl außerhalb 1–24 ist ungültig. Fehlende/ersetzte Session: 404; gesperrter Zustand: 409; fehlerhafte Auswahl/Konfiguration: bestehender sicherer 422-Vertrag `invalid_session_input`. Im LAN gelten zusätzlich Anmeldung/CSRF/Steuerberechtigung.

## Prüfung und Start

Domänen-/Enginetests prüfen Konfiguration, Grenz-/Startgänge, parallele relative Inputs und keine Schalt-Lastbefehle. API-Tests prüfen Auswahl/Konfiguration, streng validierte Typen/Werte, Pause/Fault, unverändertes Profil, neue Session und unveränderte Gear-Daten über REST/WebSocket. UI-Tests prüfen Tasten/Busy/Stale/Leser/Fehler, Konfiguration und Antwortverträge. Browsertests fahren den vollständigen Ablauf im Tablet-Viewport einschließlich Reload/Pause und prüfen im HTTPS-Mehrbrowserfall, dass nur der Controller schalten kann und Leser denselben Gang sehen.

[Gemeinsame Mac-/Windows-Startanleitung](START.md). Ergebnisse/Abnahme: [Issue #24](https://github.com/UweHenker/RouteRide/issues/24). Grundlagen: [Getriebe](GEARBOX.md), [LAN](adr/0041-nur-lokale-bedienung.md), [Architektur](ARCHITECTURE.md), [ADR 0005](adr/0005-gear-ui-without-load.md).
