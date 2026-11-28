# RR-14 – Trainingshistorie und CSV (#15)

Gestartete GPX-Fahrten bleiben jetzt lokal gespeichert. In **Trainingshistorie** stehen Name, Beginn, Status, gefahrene Distanz und aktive Trainingszeit. **Details zu …** zeigt drei Verläufe (Leistung, Trittfrequenz, virtuelle Geschwindigkeit) und die bei Fahrtbeginn verwendeten Einstellungen/Getriebewerte. Die eingebauten Rechen-/Mock-Demos erzeugen keine Historie.

## Bedienung

1. GPX-Training vorbereiten und ausdrücklich starten. Erst erfolgreicher Start beginnt die Historie. Optional vor Start den gangabhängigen Mockmodus wählen.
2. Fahren, pausieren und fortsetzen. Messwerte werden unabhängig vom geöffneten Browser aufgezeichnet; Pause hält Zeit und Strecke an. Es gibt keine erfundenen Fortschrittswerte während der Pause.
3. **Training beenden** oder bis zum Ziel fahren. Nach Abschluss **Historie aktualisieren**, eine Fahrt öffnen und **CSV herunterladen**. Beendete Fahrten stehen auch nach Serverneustart zur Verfügung.
4. Ein Neustart stellt niemals die aktive Fahrt wieder her. Bei regulärem Beenden oder hartem Serverabbruch erscheint sie als **Unterbrochen**. Ende/Distanz reichen bis zum letzten gespeicherten Datensatz. Neue Fahrt stets ausdrücklich vorbereiten/starten.

Status unterscheidet Ziel erreicht, manuell beendet, Fehler, unterbrochen und unvollständige Aufzeichnung. Geskriptete Mock-Sensoren sind ausdrücklich als MockTrainer gekennzeichnet und reagieren weiterhin nicht auf die Sollwerte. Eine Liste enthält maximal 25 Fahrten; mit **Weitere Trainingseinheiten** blättern. Löschen einer Bibliotheksstrecke entfernt keine Trainingshistorie.

Aufzeichnung läuft asynchron. Direkt nach einer Aktion kann eine Zusammenfassung kurz nachlaufen; **Historie aktualisieren** liest erneut. Die Live-Anzeige meldet Aufzeichnung läuft, Gespeichert oder Speicherfehler. Bei Fehler können Fahrten teilweise fehlen; Speicher prüfen und den Fehler nicht als vollständige Fahrt werten. Kein automatisches Anhalten wegen einer reinen Aufzeichnungsstörung. Grenzen: 256 wartende Nachrichten und 100.000 Datensätze je Fahrt; Überlauf wird sichtbar unvollständig markiert. Die Datenbank wächst mit den Fahrten, es erfolgt keine automatische Löschung. Sicherungen bei beendetem Server erstellen.

## Diagramme und CSV

Diagramme zeigen aktive Trainingszeit als hh:mm:ss. Pausen und fehlende Werte unterbrechen die Linien; null ist nicht 0. Für lange Fahrten ist die Vorschau auf höchstens 1.000 Stützpunkte reduziert. Lücken bleiben erhalten; Spitzen können fehlen. Der vollständige Export enthält alle **gespeicherten** Datensätze einschließlich Zustandswechseln und Pausentelemetrie.

CSV: UTF-8 mit BOM, Trennzeichen Komma, Dezimalpunkt, CSV-Textquotierung. In Excel/LibreOffice gegebenenfalls als CSV mit diesen Einstellungen importieren. `recorded_at`, `started_at`, `ended_at` sind ISO-UTC-Zeitstempel mit `+00:00`; `sequence` bestimmt die Reihenfolge. `elapsed_s` ist aktive Trainingszeit, nicht Dauer seit der Wanduhr. Gleiche aktive Zeit bei Pause oder mehreren Ereignissen ist korrekt.

| Spalten | Inhalt / Einheit |
|---|---|
| id, route_name, route_id, track_index, segment_index, length_m | Fahrt, Streckensnapshot, nullbare Bibliotheks-ID, nullbasierte Segmentindizes, Streckenlänge m |
| trainer_type, status, load_mode | Mock-Kennzeichnung, Abschlussstatus, verwendeter Lastmodus |
| settings_json, gearbox_json | Feste Settings mit kg/Crr/Faktor/Revision sowie Übersetzungen und Startgang |
| sequence, recorded_at, kind, state, reason | Reihenfolge, UTC-Zeit, telemetry/state, Trainingszustand und Grund |
| elapsed_s, distance_m | Aktive Sekunden und gefahrene Meter |
| power_w, cadence_rpm | Sensorleistung W, Kadenz U/min |
| virtual_speed_mps, trainer_speed_mps | Virtuelle bzw. Sensor-Geschwindigkeit m/s |
| grade_pct, elevation_m, applied_grade_pct | Geografische Steigung %, geglättete Höhe m, bestätigte Mock-SIM-Steigung % |
| gear, gear_ratio, target_torque_nm, target_power_w | Virtueller Gang, Modellübersetzung, bestätigtes Mockmoment Nm, Mock-Sollleistung W |

Leere Felder sind unbekannt/nicht aktiv, echte Nullwerte bleiben 0. Routennamen, die Tabellenkalkulationen als Formel ausführen könnten, werden beim Export mit Apostroph abgesichert. Bei Reduktion/Speicherabbruch erzeugt CSV keine fehlenden Daten nachträglich. Export während laufender Fahrt erhält 409; nach Abschluss erneut laden. Für korrekte Auswertung Pausen-/Ereigniszeilen über `kind/state` unterscheiden; doppelte aktive Zeit nicht als zusätzlich gefahrene Sekunde zählen.

## Speicherung, Upgrade und Start

Schema **4** ergänzt Historie/Messwerte in `routes.sqlite3`; Routen/Settings bleiben erhalten. Historie speichert Namen/Segment/Settings unabhängig von späteren Änderungen. Keine Kartenkoordinaten oder zusätzliche GPX-Dateien werden archiviert. Die Daten bleiben auf dem eigenen Rechner; angemeldete LAN-Leser können sie sehen und herunterladen.

Vor Upgrade Server beenden und `routes.sqlite3` sichern. Ältere Serverstände können Schema 4 nicht öffnen. Für den Versuch die separate Testbibliothek aus [START.md](START.md) nutzen. Neue Installation: Python 3.12, Node 22. Bestehendes Projekt auf `feat/rr-14-training-history` wechseln, Backend-Lockfile installieren, Frontend bauen und `routeride.serve` starten. Die vollständigen Befehle für Mac und Windows stehen in [START.md](START.md).

API: GET `/api/v1/history?limit=25&offset=0`, GET `/api/v1/history/{id}`, GET `/api/v1/history/{id}/csv`. Anmeldung/Origin/no-store gelten auch für Exporte. Es gibt keine automatische Trainingswiederaufnahme und keine Hardwarezugriffe. Eine eigene Historien-Löschfunktion oder FIT-Export sind nicht Teil dieses Schritts.

Quellen: [Issue #15](https://github.com/UweHenker/RouteRide/issues/15), [ADR 0008](adr/0008-training-history.md), [Architektur](ARCHITECTURE.md), [Lastenheft F13](LASTENHEFT.md).

#73 ergänzt eine [Trainingsbilanz](TRAINING_ANALYSIS.md) aus vollständigen Rohdaten (zeitgewichtete Leistung/Kadenz/Puls, Maximalpuls und erfasste mechanische Arbeit). Der Herzfrequenzverlauf ergänzt die bisherigen drei Kurven; fehlende alte Pulsfelder bleiben unbekannt und Vorschau-Lücken unterbrechen die Linie. CSV/FIT und die gespeicherten Rohdaten bleiben unverändert.
