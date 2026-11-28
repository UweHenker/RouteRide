# ADR 0009 – Monochrome Hauptansicht und getrennte Einstellungen

Status: umgesetzt für #49, auf Nutzerfreigabe einschließlich Zielauflösung 1920 × 1080. Produktname vorläufig RouteRide. Reale Hardware bleibt gesperrt.

## Oberfläche

Ein erweiterbares Hauptmenü öffnet native modale Dialoge für GPX-Import/Bibliothek und Einstellungen sowie die Bestätigung des Anwendungsendes. `WindowDialog` verwendet showModal, native Fokusbegrenzung/Escape und Fokus-Rückkehr zum Auslöser. Während einer laufenden Mutation verhindert es ein versehentliches Schließen; Öffnen/Schließen pausiert oder startet kein Training. Dialoge dürfen scrollen. Die aktive Karte/das Sessionprofil bleiben außerhalb der Dialoge gemountet; Zoom und Kachel-Opt-in gehen nicht verloren.

Die Hauptansicht zeigt zwei gleich große dünn umrandete Fenster: Karte links, Höhenprofil rechts. Darunter exakt acht Werte in 2 Spalten/4 Zeilen und Play/Pause/Stop/Speichern. Primäres Layout: 1920×1080 CSS-Pixel bei 100 % Browserzoom. Bei kleinerem verfügbaren Browserinhalt oder Vergrößerung umbrechen/scrollen statt Inhalte abzuschneiden. Kein festes Scrollverbot. Große Ziffern, km mit drei Dezimalstellen, Zeit hh:mm:ss. Geschwindigkeit ist die virtuelle Streckengeschwindigkeit. Abstand = Trainingsdistanz − Originaldistanz bei gleicher aktiver Zeit; Vorzeichen und Vorsprung/Rückstand/Gleichauf. Fehlende Vergleichszeiten bleiben unbekannt.

Nach Nutzerpräzisierung #51 bleiben die Grundflächen neutral, ergänzt um Grün bei Trainingsvorsprung, Rot bei Rückstand und Gelb für die Originalfahrt. Gleichstand/fehlender Vergleich neutral. Training bleibt Kreis, Originalfahrt umrandete Raute; Textlegenden nennen den Zustand zusätzlich. Buttons und Rahmen leicht abrunden; Karte/Profil erhalten flexibel die verbleibende Höhe, acht Werte stehen unten. Diese freigegebene Präzisierung ersetzt die anfängliche rein monochrome Gestaltung. Leaflet-Originalmarker ist ein DivIcon; SVG-Profil verwendet ein gedrehtes Rechteck. Die OSM-Kachelebene wird lokal in Graustufen dargestellt, URL/Opt-in/Attribution/Datenschutz bleiben erhalten. Hauptseite und historische Diagramme bleiben neutral.

Einstellungen enthalten persistente Fahrerwerte, unveränderliche verwendete Sessionwerte, Lastmodus und Getriebekonfiguration. Konfiguration bleibt vor Start gesperrt/fest wie bisher. Technische Sensor-/Mockanzeigen, Historie/CSV und Testwerkzeuge sind dort verfügbar, ohne die Hauptansicht zu belegen. Kompakte +/- Gangwahl bleibt direkt auf der Hauptseite. Der extrahierte `useTrainingController` erhält die bisherigen Live-Generationen, Abort-/Busy-/Controller-/Stale-Gates. TrainingEngine bleibt alleiniger Trainer-Schreiber, keine neue UI-Physik.

## Speichern

POST `/api/v1/sessions/{id}/save` gibt 202 mit aktueller Aufzeichnungssequenz zurück. Es erzeugt weder eine neue Fahrt noch zusätzliche Samples und hält den Engine-Lock nur für die Abfrage. GET `/api/v1/history/{id}/checkpoint?sequence=N` bestätigt persistierte Sequenz oder meldet Aufzeichnungsfehler. Vor Trainingsstart 409, bei ersetzter Session 404, bei Fehler 503. Auch LAN-Leser benötigen Anmeldung; POST bleibt dem Controller vorbehalten.

Die UI fragt die Bestätigung separat lesend mit begrenztem Timeout ab. Pause/Stop bleiben während eines ausstehenden Speichercheckpoints möglich. Eine erfolgreiche Rückmeldung bedeutet: mindestens alle Datensätze bis zum Klick-Checkpoint sind gespeichert, nicht dass die laufende Aufzeichnung beendet wäre. Automatische Historie aus #15 bleibt aktiv. Wiederholtes Speichern ohne neuen Takt ist idempotent. Kein DB-I/O in der Engine und kein Warten unter dem Controller-Lock auf eine langsame Platte.

## Anwendungsende

POST `/api/v1/application/exit` erhält die erwartete Session-ID (oder null). `SessionManager.for_exit` serialisiert gegen Sessionersatz, prüft Identität, stoppt aktuelle ready/running/paused-Fahrt und kontrolliert Stopbestätigung. History-Flush nach Stop hat 10 s Grenze; unvollständige Aufzeichnung oder nicht bestätigter Stop werden nicht als Erfolg gemeldet. Erst anschließend werden Manager/Demo geschlossen und ein serverseitig injizierter Shutdown-Callback nach Ausgabe der Antwort ausgeführt. Keine vom Client gelieferten Befehle/Prozesskennungen.

`routeride.serve` verwendet eine eigene uvicorn.Server-Instanz und setzt über diesen Callback ausschließlich `should_exit`. Keine kill-/Shell-/System-Shutdown-Aufrufe. Beim separaten Uvicorn-Entwicklungsstart fehlt der Callback: Die Anwendung wird geschlossen, der Server bleibt mit klarer Ctrl+C-Erklärung aktiv. Browserfenster lassen sich nicht zuverlässig programmatisch schließen; die UI zeigt einen beendeten Zustand und fordert zum Schließen des Fensters auf. Das Menüende betrifft den gemeinsamen Server/alle Browser; Training-Beenden betrifft nur die aktuelle Fahrt. LAN-Controller/Auth/Origin/CSRF gelten unverändert.

## Nachweise

Backend: idempotenter/pending/fehlerhafter Checkpoint, Pause bei langsamer Speicherung, Sessionidentität, bestätigter Stop/Flush vor Callback, Fehler und LAN-Leser. Frontend: exakte acht Werte, Vergleichsvorzeichen, getrennte Dialoge, Escape/Fokusrückkehr, Lesemodus, Speicherfehler/Abort und bestätigtes Ende. Windows-E2E prüft reale Menüwege, 1920×1080-Geometrie ohne Scrollen im normalen lokalen Zustand, Desktop/Tablet, Einstellungen, Kartenidentität, Vergleich, Historie/CSV und einen eigenen Produktionsserver, der durch Beenden tatsächlich endet. Synthetische Screenshots als kurzlebiges privates CI-Artefakt. Keine Migration/Abhängigkeit oder Änderung realer Hardwarepfade.


## Ergänzung #53 – mitwandernde Trainingskarte
Auf Nutzerwunsch bleibt Training in der Live-Karte stets mittig. Positions-/Resize-Updates verschieben nur den Mittelpunkt, nie den gewählten Zoom. Vergleichsfarben und Originalpunkt bleiben erhalten. Live-Drag/Boxzoom sind gesperrt; Zoominteraktionen arbeiten um die Mitte; seit Nutzerpräzisierung #17 entfällt der zusätzliche Zentrierbutton. Freie Ansicht/Gesamtstrecke bleiben in der manuellen Importvorschau. Kein Kartenneubau bei Snapshots, kein Nachführen mit Stale-Daten; initialer Zoom nach Browserneuladen wie bisher.


## Ergänzung #59 – automatischer Kartenstart
Der ausdrückliche Nutzerauftrag ersetzt frühere OSM-Opt-in-Aussagen dieser Entscheidung: geeignete Straßenkacheln laden automatisch. Attribution, Übertragungshinweis und normaler Browsercache bleiben erhalten; Polbereiche bleiben offline, Kachelfehler verdecken die lokale Geometrie nicht. Neue Karten starten mit 500 m in der Maßstabsleiste am Streckenbeginn bzw. aktuellen Training, Folgedaten/Resize erhalten den gewählten Zoom. Die gefüllten SVG-Abstandspfeile ersetzen die dünnen Schriftzeichen für Verbesserung/Verschlechterung, Semantik und zugängliche Beschriftung bleiben erhalten.
