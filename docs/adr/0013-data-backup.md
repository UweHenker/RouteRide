# ADR 0013: SQLite-Snapshot und atomarer Datenimport

Status: umgesetzt im beauftragten Umfang #67; Merge nach Nutzerfreigabe.

Die vorhandenen Repositories öffnen kurze Verbindungen auf derselben Schema-4-Datei.
Ein Austausch der Datei während des Serverbetriebs könnte Betriebssystemlocks und
unterschiedliche Verbindungen erzeugen. Deshalb exportiert die SQLite-Backup-API einen
konsistenten Snapshot; die Wiederherstellung kopiert ausschließlich geprüfte Zeilen in
die bekannten Tabellen einer einzigen Live-Transaktion. Die Datei und Repositorypfade
bleiben erhalten, keine Migration und kein ausgeführtes fremdes SQL.

Ein HTTP-Gate lässt normale Datenleser parallel arbeiten, serialisiert Mutationen und
schließt für Restore alle Datenantworten einschließlich Streaming aus. Sessionauswahl
ist zusätzlich gesperrt; aktive Fahrten werden abgewiesen. Recorder wird vor dem Import
geleert, der abgeschlossene In-Memory-Zustand anschließend verworfen. Begonnene
Filesystem-Operationen werden auch bei Requestabbruch bis zum Ende abgewartet.

Kanonisches Schema, Integrität, FK, Payloadhashes, lesbare Routen, Domainsettings und
History-Modelle/Sequenzen werden geprüft. Vor dem Austausch wird der aktuelle Snapshot
in einer separaten Recovery-Datei gespeichert; Fehler vor Commit rollen alle Tabellen
zurück. Settingsrevision erhöht sich, alte aktive Archivdaten werden unterbrochen.
Keine gespeicherten Auth-/BLE-Daten und keine automatische Wiederaufnahme.

Konsequenz: gesamter Bestand statt Merge, Schema 4 und 256 MiB Grenze; andere Browser
nach Restore neu laden. Kein neuer Dienst oder Dependency. Prüfungen umfassen
Roundtrip/Neustart/Exporte, ungültige Daten, Rollback, Controller/CSRF und Konkurrenz.
