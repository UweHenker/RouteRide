# Datensicherung und Wiederherstellung (#67)

Unter **Einstellungen → Datensicherung und Wiederherstellung** kannst du den gesamten
lokalen Datenbestand als `.sqlite3` herunterladen: Original-GPX/FIT der Bibliothek,
Fahrer-/Trainingseinstellungen, Historie und vollständige aufgezeichnete Messwerte.
Die Sicherung enthält persönliche Strecken/GPS und Trainingsdaten, ist unverschlüsselt
und sollte geschützt aufbewahrt werden. Kein automatischer Upload. Zugangscode,
Browseranmeldung, Gerätesuche und laufende Verbindungen sind nicht enthalten.

Auch eine vorbereitete oder pausierte Fahrt zuerst beenden. Mit Steuerrechten und
aktuellem Trainingszustand **Datensicherung herunterladen** wählen und die Datei
außerhalb des Programmordners aufbewahren. Grenze: **256 MiB**. Größere Datenbanken
weiterhin nach beendetem Server manuell sichern; nichts wird automatisch gelöscht.

Zum Wiederherstellen:

1. Datei auswählen und **Sicherung prüfen**. Die Vorschau zeigt Strecken, Trainings,
   Messwerte und Datenbankversion. Keine Daten werden dadurch ersetzt.
2. Inhalt prüfen. Die Wiederherstellung ersetzt den **gesamten** aktuellen Bestand;
   es findet keine Zusammenführung statt. Bei Bedarf zuvor selbst herunterladen.
3. Bestätigung anhaken und **Datenbestand jetzt ersetzen** wählen. Die Datei wird
   nochmals geprüft; ihr Hash muss zur Vorschau passen.
4. Die Ansicht lädt neu. Keine Fahrt wird wieder gestartet. Andere geöffnete Browser
   anschließend ebenfalls neu laden. Eine neue Fahrt bewusst vorbereiten.

Vor jedem erfolgreichen Austausch wird `before-restore.sqlite3` im vorhandenen
Datenordner gesichert. **Stand vor letzter Wiederherstellung herunterladen** lädt
sie herunter. Es bleibt jeweils der Stand vor dem letzten Versuch, der den Austausch
begonnen hat; eine weitere Wiederherstellung ersetzt diese automatische Sicherung.
Bei einem Schreibfehler kann sie ebenfalls vorhanden sein. Ohne vorherigen Versuch
erscheint ein Hinweis. Sie ersetzt kein regelmäßiges externes Backup.

Akzeptiert wird Schema **4**, mit exakt den unterstützten Tabellen/Indizes, gültiger
SQLite-Integrität/Fremdschlüsseln und lesbaren Strecken, Settings und Trainingsdaten.
Fremde/defekte/neue/alte Schemata, zusätzliche Trigger und unvollständige Messwertfolgen
werden abgewiesen. Es wird kein SQL aus der hochgeladenen Datei ausgeführt.
Ungültige Dateien oder Schreibfehler lassen den bisherigen Datenbestand unverändert.
Der Austausch erfolgt in einer Transaktion in derselben bestehenden SQLite-Datei.

Datenänderungen sind mit der Wiederherstellung serialisiert; laufende HTTP-Datenantworten
werden vor dem Austausch abgeschlossen. Leser sehen keine gemischten CSV-Daten.
Die Settingsrevision wird erhöht, damit alte Formulare keine wiederhergestellten
Einstellungen überschreiben. Noch aktive Archivzeilen aus einer älteren manuellen
Sicherung werden als unterbrochen markiert, niemals fortgesetzt.

API: `POST /api/v1/backups/create` mit `expected_session_id`, `POST /inspect` mit
roher SQLite-Datei (`application/octet-stream`), `POST /restore` mit derselben Datei,
`expected_sha256`, `confirm=ERSETZEN` und optionalem `expected_session_id` als
Queryparameter; `POST /recovery` für den vorherigen Stand. Alle Endpunkte liegen unter
`/api/v1/backups`; im LAN sind Controller und CSRF erforderlich.
