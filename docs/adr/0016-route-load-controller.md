# ADR 0016: Straßenlast, Ausrollen und bestätigte Ausgänge (#116)

Status: implementierter Vorschlag auf Featurebranch, vom Nutzer als Refactoring beauftragt. Ergänzt ADR 0015; keine Erhöhung der Hardwaregrenzen.

## Problem

Der Engine-Pfad behandelte jede Kadenz unter 20 U/min wie einen fehlenden Sensor und pausierte. Dadurch wurde Ausrollen unmöglich und Fortsetzen bei stehendem Pedal blockiert. Die über mehrere Enginezweige verteilte Lastplanung und nur angezeigte Sollleistung verschleierten zugleich die 100-W-/10-Nm-Begrenzung.

## Entscheidung

- Reine `domain/ride_load.py` plant gangabhängige Last und physische Leistungsrampe. `load_strategy.py` bleibt das Straßenkraft-/Drehmomentmodell, `domain/training.py` die virtuelle Bewegung.
- TrainingEngine serialisiert weiterhin als einziger Schreiber die FTMS-Befehle. Der Zustand der bestätigten Last und die kontinuierliche Rampe werden erst nach erfolgreicher Quittierung aktualisiert. Fehler, Stop und Abbruch löschen diesen Zustand. Keine gleichzeitigen SIM- und ERG-Befehle.
- Fehlende Kadenz bleibt ein Fehlerzustand. Ein frischer Nullwert ist Ausrollen, kein Ausfall. Unter 20 U/min wird reale gangabhängige Last auf null gesetzt, ohne Pause/Stop des laufenden Trainings. Erneutes Pedalieren im weiterhin laufenden Training ist keine automatische Wiederaufnahme aus einer Pause.
- Frische 0 W/0 U/min erlauben den expliziten Start mit null Last. Bei explizit stehender Kurbel wird ein nachlaufender gemessener Wattwert nicht zur Beschleunigung der virtuellen Fahrt verwendet. Telemetrie wird dabei weder erfunden noch umgeschrieben.
- Modellbedarf vor Grenzen wird getrennt von quittiertem Sollwert und gemessener Leistung angezeigt und lokal diagnostiziert. Die vorhandenen niedrigen Grenzen und das Meldungsraster bleiben erhalten.
- Native Streckenlast bleibt ein gesonderter SIM-Modus mit ±3 %, ohne virtuelle reale Gangkopplung. Read-only bleibt read-only. Alle Grenzen werden sichtbar erläutert.

## Prüfung / Grenzen

Analytische Straßenkräfte, Gefälle, Masse/Gang, Coasting/Rampe und Nullstart; Engine- und API-Tests mit FakeGattTransport, Befehlsfolgen/Fehler/Stop und ausgebliebene automatische Wiederaufnahme; Frontenddatenprüfung und Lastanzeige, Browserabläufe. Synthetische GPX-Testdatei für eine kurze wiederholbare manuelle Abnahme. Keine Hardwarekompatibilitäts- oder Kraftmessbehauptung aus Softwaretests. Keine persistente Settings-/Datenbankschemaänderung.
