# RR-06 – GPX-Training mit MockTrainer

Ein gewähltes GPX-Segment lässt sich jetzt mit simulierten Leistungswerten starten, pausieren, fortsetzen und bis zum Ziel fahren. Der Server steuert Zeit, Fahrphysik und MockTrainer; Browser-Abfragen treiben die Fahrt nicht an. Keine reale Hardware, keine dauerhafte Speicherung, keine automatische Wiederaufnahme.

## Start und Ausprobieren

Vor dem Merge dieses PR beide laufenden Server mit Strg+C bzw. Control+C beenden und im Projektordner ausführen:

~~~sh
git fetch origin
git switch feat/rr-06-training
git pull --ff-only
~~~

Windows, erstes PowerShell-Fenster im Projektordner:

~~~powershell
cd backend
..\.venv\Scripts\python.exe -m pip install -r requirements.lock
..\.venv\Scripts\python.exe -m uvicorn routeride.main:app --host 127.0.0.1 --port 8000
~~~

Zweites PowerShell-Fenster im Projektordner:

~~~powershell
cd frontend
npm.cmd ci
npm.cmd run dev
~~~

Mac: dieselben Git-Schritte; Backend im Ordner backend mit:

~~~sh
../.venv/bin/python -m pip install -r requirements.lock
../.venv/bin/python -m uvicorn routeride.main:app --host 127.0.0.1 --port 8000
~~~

Frontend im zweiten Terminal im Ordner frontend:

~~~sh
export PATH="$(brew --prefix node@22)/bin:$PATH"
npm ci
npm run dev
~~~

Voraussetzung ist die vorhandene Python-3.12-venv aus dem README; Node 22 bleibt Projektbaseline. Nach Merge statt des Feature-Branches main verwenden und aktualisieren. Beide Serverfenster offen lassen. [RouteRide öffnen](http://127.0.0.1:5173) und die Seite aktualisieren.

1. Oben fixtures/gpx/synthetic-training.gpx einlesen (ca. 100 m, flach, rein synthetisch).
2. Im Bereich **GPX-Training mit MockTrainer** den Trainingsabschnitt wählen und **Mock-Training vorbereiten** drücken.
3. Frische Leistungswerte abwarten (normalerweise ca. 1 s), dann **Training starten**.
4. Distanz, Restdistanz, Trainingszeit und virtuelle Geschwindigkeit beobachten.
5. **Pause** drücken: Distanz und Trainingszeit bleiben stehen, virtuelle Geschwindigkeit wird 0.
6. **Fortsetzen** drücken: aus dem Stillstand weiterfahren, ohne die Pausenzeit nachzuholen.
7. **Training beenden** beendet manuell an der aktuellen Position. Am Streckenziel endet die Fahrt automatisch mit bestätigtem Mock-Stop.
8. **Trainingsverbindung unterbrechen** simuliert einen Fehler. Danach gibt es kein Fortsetzen; ausdrücklich ein neues Training vorbereiten.

fixtures/gpx/synthetic-training-short.gpx ist absichtlich nur ca. 0,11 m lang und beendet sich innerhalb des nächsten Datentakts. Eigene GPX-1.1-Dateien funktionieren, sofern das gewählte Segment eine positive Länge und vollständige, auswertbare Höhen besitzt. Bei größeren Dateien zeigt die Segmentwahl dieselbe begrenzte Vorschau wie RR-04 (erste 100 Segmente); der Server prüft das vollständig ausgewählte Segment erneut.

Die Mock-Demo und das Fahrphysik-Rechenbeispiel bleiben unabhängig. Das Training nutzt einen eigenen MockTrainer mit konstant 150 W und Beispielparametern von RR-05 (85 kg Gesamtmasse). Werte aus dem separaten Rechenbeispiel verändern das Training nicht.

**Wichtig für die Bedienung:** Training läuft im Backend auch bei geschlossenem Browser weiter. Nach Seitenneuladen werden die aktuellen Trainingskontrollen wiederhergestellt, ohne die Fahrt neu zu starten. Zum Anhalten Pause/Beenden verwenden oder den Backendserver beenden. Nach Serverneustart ist die Trainingseinheit verworfen. Ausdrücklich gespeicherte Strecken bleiben in der [Streckenbibliothek](ROUTE_LIBRARY.md) erhalten und können erneut ausgewählt werden.

## Zustände

| Auslöser | Übergang / Verhalten |
|---|---|
| Vorbereitung | DISCONNECTED → CONNECTING → READY, nur eigener MockTrainer |
| Start | READY → RUNNING; nur bei frischen, bekannten Leistungswerten |
| Pause | RUNNING → PAUSED; bestätigter Stop, Geschwindigkeit 0, Fortschritt erhalten |
| Fortsetzen | PAUSED → RUNNING; ausdrückliche Aktion, frische Leistung, neuer Zeitbezug |
| Beenden | READY/RUNNING/PAUSED → FINISHED, Grund stopped; bisherige Position bleibt erhalten |
| Streckenziel | RUNNING → FINISHED, Grund completed; Position exakt Segmentlänge, Geschwindigkeit 0 |
| Leistung fehlt | RUNNING → PAUSED, Grund missing_power; kein Fortschritt für das unbekannte Intervall |
| Zeit-/Telemetrie-/Befehlsfehler | aktiver Zustand → FAULT, Best-Effort-Stop und Disconnect |
| Neue Vorbereitung nach FINISHED/FAULT | neue Session-ID, neue Verbindung, Fortschritt beginnt bei 0 |

Ungültige Aktionen werden abgewiesen. FINISHED und FAULT können nicht fortgesetzt werden. Bei bekanntem 0 W läuft die Fahrphysik weiter: Ausrollen, Stillstand oder Beschleunigung bergab. Bei fehlender Leistung wird nicht 0 W angenommen. Frische Daten nach einer Pause starten die Fahrt niemals automatisch.

## Zeit und Fahrphysik

- Eine injizierbare monotone Uhr bestimmt die Fortschrittsintervalle. Standard-Mock liefert einmal je Sekunde einen Messwert; Zeit und Integration liegen ausschließlich im Backend.
- Veraltete (>5 s), zukünftige, nicht endliche oder nicht aufsteigende Messwertzeiten werden abgewiesen. Eine zu große Lücke beim laufenden Training wird nicht nachgeholt. I/O-Timeouts verwenden asyncio; Tests prüfen sie mit kurzen, realen Timeouts.
- Nach Pause/Resume wird der Zeitbezug neu gesetzt. Pausenzeit verändert weder Distanz noch Trainingszeit. Bei bekanntem Stillstand im Zustand RUNNING zählt die aktive Trainingszeit weiter.
- RR-04 liefert die geglättete Steigung an der aktuellen Segmentposition. RR-05 integriert in maximal 20-ms-Subschritten. Die Geschwindigkeit ist entlang der Straße; die daraus berechnete Wegstrecke wird mit cos(atan(Steigung/100)) auf die horizontale GPX-Distanz projiziert. So bleiben Profilposition und Distanzkonvention von RR-04 konsistent.
- Das Ende wird im letzten Subschritt mit der Zeitgleichung bei konstanter Subschrittbeschleunigung bestimmt. Keine Distanz hinter dem Ziel; Erkennung/Anzeige erfolgt beim nächsten Messwert-/Browser-Abfragetakt. Alle numerischen Modellgrenzen von RR-05 gelten weiter.
- Getrennte GPX-Segmente werden niemals verbunden. Es wird genau das ausdrücklich gewählte Segment gefahren. Fehlende/widersprüchliche Höhen, Null-Länge oder Steigungen außerhalb des RR-05-Modellbereichs verhindern die Vorbereitung.

## Trainerkommandos und Lebensdauer

Nur die TrainingEngine schreibt an ihren Adapter; Befehle und eingehende Messwerte werden über denselben asyncio-Lock serialisiert. Laständerungen werden erst nach Bestätigung als gültig übernommen. Befehls-Timeout initial 3 s; Telemetrie-Timeout 5 s. Start/Fortsetzen beginnt mit bestätigter Lastvorgabe 0 %. Während der Fahrt wird die Mock-Vorgabe auf die Schnittmenge aus Fähigkeiten und Softwarebereich ±10 % sowie maximal 2 Prozentpunkte/s begrenzt. Das virtuelle Streckenprofil wird dabei nicht verändert.

Pause, Beenden, Ziel und Fehler versuchen einen bestätigten Stop. Kann ein Stop nicht bestätigt werden, steht die Session im Fehlerzustand; stop_confirmed=false wird ausdrücklich angezeigt. Ein unterbrochener Link erlaubt keine Bestätigung. Kein Zustand behauptet damit eine reale Bremswirkung oder Hardwarekompatibilität.

Der SessionManager hält genau eine kurzlebige Trainingssession und höchstens 200 Zustandsereignisse (Sequenz, Phase, Grund, monotone Zeit). Neue Vorbereitung ersetzt nur eine beendete/fehlerhafte Session; deren alte ID ist danach nicht mehr erreichbar. Ereignisse enthalten keine GPX-Koordinaten oder Dateiinhalte. Startup verbindet keinen Trainer. Shutdown beendet Leser, versucht Stop/Disconnect und verwirft den Zustand. Abgebrochene Serveraktionen führen ebenfalls zu einem sicheren Fehlerzustand und Cleanup.

Der Server-Lock verhindert konkurrierende Schreiboperationen; er ist noch keine Client-Authentisierung oder exklusiver Benutzerbesitz. Es gibt keine neue LAN-Freigabe. WebSocket, vollständiges Live-Dashboard, Kartenansicht und Client-Authentisierung bleiben RR-09/11/12. RR-10 ergänzt die [Streckenbibliothek](ROUTE_LIBRARY.md) mit Vorbereitung per gespeicherter ID; die Trainingseinheit bleibt kurzlebig.

## API

| Methode | Pfad | Zweck |
|---|---|---|
| POST | /api/v1/sessions?track_index=0&segment_index=0 | GPX-Rohdatei hochladen, gewähltes Segment vorbereiten (201) |
| GET | /api/v1/sessions/current | aktuelle Session oder null, auch nach Browser-Neuladen |
| GET | /api/v1/sessions/{id} | Zustand lesen |
| POST | /api/v1/sessions/{id}/actions | JSON mit action: start, pause, resume, stop oder fault |

Track-/Segmentindex ist in der API nullbasiert und ausdrücklich erforderlich; UI zählt ab 1. Uploadgrenzen, XML-Schutz und Content-Types sind mit RR-03 identisch (gemeinsamer Uploadleser). Parsing und Profilberechnung laufen im Threadpool; keine Datei wird dauerhaft abgelegt. Sessionantworten enthalten trainer_type=mock und stored=false.

Wichtige Antwortfelder: id, route_name, track_index, segment_index, state, reason, distance_m, length_m, remaining_m, speed_mps, elapsed_s, power_w, cadence_rpm, sample_age_s, grade_pct, applied_grade_pct, stop_confirmed, telemetry_ready und events. Einheiten SI, Steigung Prozent. Werte können wie angegeben unbekannt/null sein. GET berechnet nur das Datenalter neu und verändert den Trainingszustand nicht.

409 session_conflict/invalid_transition: aktive Session bzw. unzulässiger Übergang/fehlende frische Leistung. 404 session_not_found: unbekannte/ersetzte ID. 422 invalid_session_input/invalid_segment/segment_not_trainable: fehlerhafte Aktion, Segmentwahl oder ungeeignetes Profil. Weitere GPX-Fehler wie in GPX_IMPORT.md. Fehlerhafte JSON-Zahlen werden sicher gemeldet. Ein Transportfehler kann als Zustandsantwort mit FAULT zurückkommen; HTTP-Erfolg allein bedeutet keine bestätigte Last- oder Stoppwirkung.

## Tests

Domänentests prüfen alle Übergänge, Pause ohne Fortschritt, Fortsetzen aus dem Stillstand, Ziel, unbekannte/Nullleistung, unveränderte Topografie und horizontale Distanzprojektion. Applicationtests verwenden eine steuerbare monotone Uhr und den Mock/Fakes für Timeouts, Ablehnung, verlorene Verbindung, falsche Zeitstempel, Konkurrenz, Abbruch und Cleanup. API-Tests prüfen Lebensdauer, Segmentauswahl, sichere Fehler und lesende Abfragen. Vitest prüft Bedienung, Wiederherstellung, Input-/Antwortvertrag und das Verwerfen veralteter Abfrageantworten; Playwright fährt echte Browser/API-Abläufe einschließlich Pause und Ziel.

~~~powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\python.exe -m ruff check .
..\.venv\Scripts\python.exe -m routeride.training_demo
~~~

Das CLI fährt die synthetische 100-m-Strecke mit virtueller Zeit, prüft Pause/Resume und den bestätigten Ziel-Stop ohne reale Wartezeit oder Hardware. Frontend-Prüfbefehle und E2E-Voraussetzungen stehen im README. Tatsächliche Ergebnisse werden in Issue #7 und im Pull Request dokumentiert.

Quellen: [Architektur](ARCHITECTURE.md), [RR-04](ROUTE_PROFILE.md), [RR-05](PHYSICS.md), [Issue #7](https://github.com/UweHenker/RouteRide/issues/7).
