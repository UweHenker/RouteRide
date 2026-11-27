# ADR 0008 – Lokale Trainingshistorie und CSV

Status: umgesetzt für RR-14 (#15), vom Nutzer vor RR-13 freigegeben. Keine Hardwarefreigabe.

## Entscheidung

Die aktive TrainingEngine bleibt ausschließlich im Speicher und alleiniger Trainer-Schreiber. Zusätzlich erhält jede Engine einen eigenen Recorder. Erst der erste erfolgreiche Wechsel nach running beginnt eine Historie; reines Vorbereiten oder Stop vor Start erzeugt keine leere Fahrt. Die vorhandenen Engine-Commits liefern Zustandswechsel bzw. laufende Takte; frische Telemetrie während Pause wird ebenfalls aufgezeichnet. Browserabfragen und Live-Clients erzeugen keine Messwerte. Gangwahl wird mit dem nächsten aufgezeichneten Takt sichtbar, nicht durch einen zweiten Telemetrieleser.

Der Recorder erzeugt unveränderliche Nachrichten mit Sequenznummer, UTC-Aufzeichnungszeit, aktiver Trainingszeit, Distanz, Sensor-/Physikwerten, Gang und bestätigten Lastwerten. Metadaten enthalten den bei Start festen Strecken-/Segmentnamen, optionale Bibliotheks-ID, Länge, Mock-Kennzeichnung, Settingsrevision/-werte, Getriebekonfiguration und Lastmodus. Keine GPX-Kopie oder genaue Kartenkoordinaten in der Historie; Routen-ID ist bewusst kein Fremdschlüssel. Löschen der Bibliotheksroute verändert die Historie nicht.

Ein app-eigener Worker speichert außerhalb der Trainersteuerung im Threadpool. Queue maximal 256 Nachrichten, maximal 100.000 Datensätze je Fahrt (bei 1 Hz rund 27 Stunden, Zustandswechsel zählen mit). Training wartet nie auf SQLite; keine DB-Verbindung/Transaktion während Trainer-I/O. Überlauf oder Speicherfehler markieren Aufzeichnung explizit unvollständig, stoppen weitere Aufzeichnung dieser Fahrt und werden in Live-Zustand sowie Historie angezeigt. Bereits angenommene Daten werden soweit möglich gespeichert. Nach tatsächlichem Speicherfehler öffnet der Worker für diese Fahrt den Stromkreis und verwirft weitere wartende Nachrichten; ein unvollständiger Marker wird einmal versucht. Das Training und Stop bleiben verfügbar. Neue Fahrten können erneut aufzeichnen. Kein stiller Ersatz fehlender Werte durch null Watt.

Schema 4 ergänzt `training_history` und `history_samples` in der vorhandenen SQLite-Datei. Metadaten/jeweilige Zusammenfassung und Messwert werden atomar pro Nachricht geschrieben, Sequenz verhindert doppelte Messwerte oder rückwärts laufende Zusammenfassungen. Keine neue Abhängigkeit. Migration 3→4 ist transaktional und erhält Routen und Einstellungen. Ältere Server können Schema 4 nicht öffnen; vorherige Sicherung bzw. eigener Testdatenordner ist nötig, um alte Stände zu testen.

## Abschluss und Wiederanlauf

Status: active, completed (Streckenziel), stopped (manuell), fault, interrupted oder recording_error. Ein bestätigter regulärer Shutdown zeichnet interrupted/shutdown auf, sofern die Fahrt gestartet war. Beim nächsten Start werden übrig gebliebene active-Zeilen als interrupted/server_interrupted geschlossen. Ende ist der letzte persistierte UTC-Zeitpunkt, nicht eine erfundene Absturzzeit. Höchstens die in der Queue befindlichen bzw. noch nicht empfangenen Daten können bei hartem Prozessabbruch fehlen. Uhrenkorrekturen können UTC verschieben; die Sequenznummer bestimmt die Aufzeichnungsreihenfolge, aktive Trainingszeit stammt weiterhin aus der monotonen Engine-Uhr.

Historie startet niemals ein Training neu und enthält keine ausführbaren Steuerbefehle. Pro Datenverzeichnis nur einen Server betreiben; mehrere Prozesse mit derselben SQLite-Datei sind keine unterstützte Trainingskonfiguration.

## Lesevertrag und Export

GET `/api/v1/history` paginiert Zusammenfassungen (Standard 25, maximal 100). GET `/{id}` liest eine Zusammenfassung und eine darauf bis `last_sequence` begrenzte Vorschau. Höchstens 1.000 Punkte: aufeinanderfolgende Buckets, jeweils letzter Wert, ohne erfundene Verbindung über Pause oder unbekannte Werte. Enthält ein Bucket eine Pause oder einen fehlenden Kanalwert, wird die entsprechende Linie unterbrochen. Reduktion ist angezeigt; Extremwerte können entfallen, CSV bleibt vollständig. Die UI berechnet keine Trainingsphysik, nur Anzeigeeinheiten.

GET `/{id}/csv` ist erst nach Abschluss/Unterbrechung verfügbar. Export wird auf die gelesene letzte Sequenz eingefroren und in 500er-Seiten gestreamt, ohne offene Datenbankverbindung während HTTP-Ausgabe. UTF-8 mit BOM, Komma, RFC-CSV-Quoting und Dezimalpunkt; SI-Einheiten in Spaltennamen. Leeres Feld = unbekannt, Zahl 0 = bekannter Nullwert. Potenzielle Formelausdrücke in Routennamen erhalten ein vorangestelltes Apostroph. Dateiname enthält ausschließlich die UUID. Einstellungen/Getriebe werden als JSON-Spalten mitgeführt. Authentisierung, Origin-Prüfung und no-store gelten auch für CSV; angemeldete LAN-Leser dürfen lesen/herunterladen. Keine Lösch-/Upload-/Steuerfunktion an der Historie.

## Prüfung

Migration/atomarer Rollback, Neustart, Recovery, Routenlöschung, idempotente Sequenz, Queue-/Datensatzgrenzen, Schreibfehler ohne Trainerblockade, aktive Zeit/Pausen, Null-/Fehlwerte, Ziel/Stop/Fault/Shutdown, Metadaten, CSV-Quoting, Paging, Auth und reduzierte Vorschau. UI testet Diagrammlücken, Einheiten, Details/Export, Fehler, Paging und Request-Cleanup. Windows-E2E fährt eine Mockfahrt mit Pause/Resume, Reload und Download; HTTPS-Mehrbrowser prüft lesenden Export. Reale Hardware bleibt ungetestet.
