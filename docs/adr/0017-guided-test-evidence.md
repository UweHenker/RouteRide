# ADR 0017: Lesbare Testführung und lokale Testbelege (#119)

Status: **abgelöst durch [ADR 0021](0021-echte-streckenfahrt.md)** (RR-RIDE-1, Dezember 2026). Die Funktion ist entfernt; der folgende Text ist historisch.

Status: implementierter Vorschlag auf Featurebranch, vom Nutzer ausdrücklich beauftragt. Baut auf ADR 0016 auf.

Der Assistent leitet seine Freigabe aus demselben reinen Start-Guard wie die Symbolleiste ab. Explizite Testaktionen nutzen den vorhandenen Controller. Er beobachtet, steuert aber niemals automatisch den Trainer, wechselt keine reale Laststrategie und ersetzt keine Messwerte. Beobachtungen bleiben Angaben des Nutzers, keine automatisch behauptete Geräteabnahme.

Ein app-eigener TestGuideRecorder startet nur nach Beginn der Testführung. Er liest cached Enginezustand und Diagnosezeitleiste, schreibt außerhalb des Eventloops und hat keinen BLE-Verbraucher oder Lastkanal. Ein synchroner, I/O-freier Checkpoint nach Session-Mutationen bindet auch sehr kurze Fahrten/Fehlvorbereitungen korrekt. Die Aufzeichnung bleibt auf eine Session begrenzt. Snapshots und Beobachtungen werden begrenzt; nach höchstens einer Stunde Abschluss. Diagnose-/Zustands-JSON werden atomisch ersetzt, CSV angehängt, Historie nach terminalem Flush vollständig exportiert, Abschluss als ZIP.

Native Downloads werden unter Windows per Known-Folder-API bestimmt. Pfade sind ausschließlich serverseitig bestimmt, nicht vom Request. Status zeigt realen Pfad, Speicherzeitpunkt und Fehler. Keine neuen Abhängigkeiten oder Datenbankschemaänderung. Die Recording-Endpunkte unterliegen Auth/CSRF/Controllerrechten, halten aber die globale Mutations-/Controller-Sperre nicht während Datei-I/O, damit Pause/Stop nicht durch langsamen Speicher verzögert werden. Der Restore-Gate bleibt erhalten. Hintergrundaufzeichnung bleibt von Browserpolling unabhängig.

Prüfungen: gemeinsame Startbedingungen/Nullwerte, Schrittführung, Schrift/Viewport, eingebaute GPX, Speicherfehler, terminale/Shutdown-Sicherung, begrenzte Aufzeichnung, Known-Folder-Aufruf, Auth/Controller und langsame Speicherung bei gleichzeitigem Stop. Windows-/Hardwareabnahme separat ausweisen.

## Ergänzung #122

Ein Vorbereitungsfehler schließt eine explizit gestartete Testführung nicht ab. Der Recorder übernimmt erneut vorbereitete Engines und erhält jeden Versuch als ID-bezogenen Segment-/Zustandsexport. Vorlage und tatsächlich gewählte Geometrie werden getrennt bezeichnet. Positionsmeldungen verwenden dieselbe kanonische GPX und frische Live-Session-Distanz. Ungelesene Meldungen bleiben gespeichert; deren Bestätigung ist kein bestandenes Testergebnis und sendet keine Trainerkommandos.
