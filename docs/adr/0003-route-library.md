# ADR 0003 – Lokale Streckenbibliothek

Status: Implementierung im RR-10-Pull-Request zur Abnahme, keine Hardwarefreigabe.

## Kontext

RR-10 (#11) verlangt Import, Auswahl, Persistenz nach Neustart, sicheres Löschen und Migrationstest. SQLite, Transaktionen und Repository-Abstraktion sind bereits in der Architektur vorgesehen. Der blaue Vergleichspunkt benötigt vollständige originale GPX-Zeitstempel einschließlich aufgezeichneter Stopps. Die auf 2.000 Punkte begrenzte Browservorschau reicht als Datenquelle nicht aus.

## Entscheidung

Eine vom jeweiligen App-Prozess besessene Bibliothek verwendet einen synchronen Repository-Port und SQLite-Implementierung im Workerthread. Die Python-Standardbibliothek genügt. Die unveränderte geprüfte Originaldatei wird als begrenztes BLOB mit SHA-256, UUID und UTC-Erstellungszeit gespeichert. Listen lesen ausschließlich vorab berechnete Metadaten, höchstens 100 Einträge pro API-Anfrage. Detail-/Trainingsprofile und Originalfahrt werden aus der Originalquelle erneut erzeugt. Das geplante normalisierte RoutePoint-Modell wird für diesen Schritt durch diese verlustfreie Quelle ersetzt; es gibt keine zweite autoritative Punktkopie. Eine spätere Normalisierung benötigt eine eigene Migration.

Die bestehende Importvorschau bleibt zustandslos. Speichern ist eine ausdrückliche separate Aktion. Byteidentische GPX-Dateien sind idempotent; andere Dateiinhalte dürfen separate Strecken sein. Rohdaten werden nie in Fehlerantworten protokolliert oder als Dateipfade akzeptiert. Trainingssitzungen bleiben im Speicher und referenzieren optional die gespeicherte UUID.

Jede Repository-Operation öffnet und schließt eine eigene Verbindung. Schreibzugriffe verwenden `BEGIN IMMEDIATE` und gebundene Parameter. Schema-Upgrades 0→1→2 erfolgen atomar einschließlich Versionskennzeichen. Neue/unbekannte Versionsstände führen zum Abbruch statt zu Datenverlust. Migrationstest prüft Daten-/ID-Erhalt und Fehler-Rollback. Das betriebssystemspezifische Benutzerverzeichnis liegt außerhalb des Checkout; `ROUTERIDE_DATA_DIR` ermöglicht getrennte Test-/Nutzdaten.

Ein App-Lock serialisiert gespeicherte Trainingsvorbereitung und Löschen. Nach dem Laden ist die SQLite-Verbindung geschlossen, bevor Traineroperationen beginnen. Aktive Zustände connecting/ready/running/paused blockieren Löschen der referenzierten Route. Die Engine verarbeitet anschließend ein unveränderliches Profil; Bibliotheksauswahl/-änderungen ersetzen kein aktives Training. Die UI verlangt zusätzlich eine Löschbestätigung. Es bleibt bei einem lokalen Backendprozess; LAN-Authentisierung und mehrere Steuerclients gehören zu RR-12.

## Konsequenzen

Neustart erhält Strecken und Vergleichszeitstempel, niemals Trainingsfortschritt oder automatischen Start. Originaldaten werden lokal gespeichert und benötigen Backup durch den Benutzer. Profilberechnung bei Auswahl kostet zusätzliche CPU, vermeidet aber Versionskonflikte gespeicherter Vorschau-/Glättungsergebnisse. Duplikaterkennung bezieht sich auf Bytes, nicht auf semantisch gleiche Routen. Jede GPX-Datei ist auf 20 MiB begrenzt, die Liste ist paginiert; eine Gesamtquote oder Trainingshistorie wird hier nicht eingeführt. Kein neuer externer Dienst und keine Abhängigkeit.

Verifikation und Bedienung: [ROUTE_LIBRARY.md](../ROUTE_LIBRARY.md). Umsetzung und Abnahme: [Issue #11](https://github.com/UweHenker/RouteRide/issues/11).
