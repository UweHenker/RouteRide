# FreiRad – Entwicklungsanweisungen

FreiRad hieß bis 2.2.2 RouteRide. Sichtbares heißt FreiRad; Repository, Paket `routeride`, Datenordner und gespeicherte Schlüssel behalten den alten Namen (ADR 0062).

## Verbindliche Grundlagen
Lies vor jeder Aufgabe README.md, docs/LASTENHEFT.md, docs/ARCHITECTURE.md und docs/BACKLOG.md. Bei Widersprüchen oder unklaren Anforderungen Rückfrage stellen; keine eigenmächtige Änderung fachlicher Ziele.

## Arbeitsweise
1. Story-ID und Akzeptanzkriterien identifizieren; betroffene Dateien und geplante Tests nennen.
2. Nur den freigegebenen Umfang bearbeiten. Kleine, überprüfbare Änderungen; bestehende Nutzeränderungen erhalten.
3. Tests für Normal- und Fehlerfälle implementieren, dann Code und Tests ausführen. Ergebnisse und nicht ausführbare Prüfungen transparent nennen.
4. Architekturänderungen als ADR in docs/adr/ vorschlagen; vor wesentlichen Änderungen Freigabe einholen.
5. Autorisierte Story-Arbeit auf Feature-Branches committen und pushen; Planung und Ergebnisse in GitHub dokumentieren. Pull Request erstellen; main erst nach ausdrücklicher Freigabe ändern. Keine destruktiven Befehle ohne Zustimmung.

## Coding Guidelines
Python mit Typannotationen, async für I/O, Ruff und pytest; TypeScript strict, React-Komponenten klein halten, ESLint/Vitest. Abhängigkeiten begründen und per Lockfile fixieren. Domänenlogik unabhängig von FastAPI, BLE und React. Keine globalen veränderlichen Sessionzustände außerhalb des Session-Managers. Einheiten im Namen (power_w, distance_m), keine magischen Zahlen, keine stillen Fehlerbehandlungen.

## Sicherheit
MockTrainer ist Standard. Reale Hardwaresteuerung nur nach ausdrücklicher Freigabe; keine automatischen BLE-Schreibzugriffe beim Start. Befehlsbestätigung, Timeouts, Grenzwerte, Stop-Verhalten und Controller-Lock testen. Keine automatische Wiederaufnahme. Keine personenbezogenen Daten oder Zugangsdaten protokollieren. XML-Uploads als untrusted behandeln. Kein LAN-Modus (ADR 0041); Server nur auf 127.0.0.1.

## Tests und Abschluss
Backend: pytest, Ruff; Frontend: Typecheck, ESLint, Vitest; E2E: Playwright mit Mock. Konkrete Befehle nach Einrichtung im README dokumentieren. Für FTMS Binärtestvektoren und Fake-Transport nutzen. Hardwaretests ausschließlich als solche kennzeichnen, mit Modell/Firmware und tatsächlichem Ergebnis. Abschlussbericht: umgesetzte Story, Dateien, Testbefehle/Ergebnisse, offene Punkte, nächste empfohlene Story.

## Zielhardware und virtuelle Schaltung (v0.2)
Wahoo KICKR CORE 2 mit Zwift Cog; der Zwift Click ist mit ADR 0057 entfernt. Keine bestätigte Hardwarekompatibilität behaupten. FTMS hat keinen standardisierten Gangbefehl. Gearbox, ShiftInput und LoadStrategy getrennt implementieren; TrainingEngine bleibt alleiniger Schreiber. Keine proprietären Kommandos oder fremden Code ohne dokumentierte Protokoll-/Lizenzprüfung und Freigabe. UI-Gangwahl auf dem Bildschirm ist mit ADR 0041 entfallen; es schaltet nur die Automatik. Bei fehlender Kadenz, unklaren Gerätegrenzen oder unbestätigter Steuerung keine reale Laststrategie freigeben. Keine automatische Gangänderung nach Reconnect. Hardwaretests mit niedriger Last und expliziter Nutzerfreigabe. Aktueller Auftrag #73: Trainingsbilanz aus vollständigen Historienrohwerten, zeitgewichtete Mittelwerte/erfasste Arbeit, Pulsverlauf. Keine Pausen-/Null-/Fehlwertverwechslung, Quelle und Abdeckung sichtbar. Eigener lesender API-/Dialogpfad, kein Schemawechsel/Recorder-/Physikeingriff und keine Hardwareverbindung. Folgende Vorschläge bleiben zurückgestellt: freie Abschnitte, Zeitvergleich, separate Pulsquelle und Tastatursteuerung. Vorheriger Auftrag: #65 Trainerdiagnose, #66 Doppelklick-Start, #67 Sicherung/Wiederherstellung, #68 dritte Metrikspalte (Kadenz/Leistung/optionale FTMS-Herzfrequenz und Originalleistungsschätzung). Getrennte gestapelte Feature-PRs, ohne reale Hardwaresteuerung. Vorheriger Auftrag #63: drei Hauptdistanzen mit einer, Abstand mit zwei Nachkommastellen; regelbare Mock-Leistung/Kadenz über bestehenden Engine-/REST-/Live-Pfad. Keine künstliche Frische, keine Auto-Wiederaufnahme, nur tatsächlicher MockTrainer; Controller-/Pausen-/Enderegeln und Rohdaten-/Exportgenauigkeit erhalten. Karte und Höhenprofil sind vom Nutzer positiv bewertet und bleiben erhalten. Keine reale Steuerung; Hardware-MVP bleibt bis RR-08/VS-04 Phase B offen. Automatische OSM-Karten, initialer 500-m-Maßstab, kräftige Trendpfeile und Zoom-Erhalt aus #59 sowie lesende BLE-Telemetrie bleiben erhalten. Oberfläche #51 bleibt erhalten. Training Grün/Rot bei Vor-/Rückstand, Original Gelb, Gleichstand/fehlender Vergleich neutral. Getrennte Einstellungen, Speichercheckpoints und kontrolliertes Ende bleiben erhalten. RR-14 ist umgesetzt. Asynchroner begrenzter Recorder, Daten-/Settings-Erhalt bei Schema-4-Migration, Fehler sichtbar, keine automatische Wiederaufnahme. RR-CONFIG und VS-04 Phase A sind umgesetzt. Feste Settings je Session, Schema-Upgrade mit Datenerhalt, getrennte Feature-PRs; reale Phase B bleibt offen. LAN-Modus mit ADR 0041 entfallen; nur lokale Bedienung. Gangabhängige Sollwerte ausschließlich im expliziten Mockmodus; VS-04 Phase B/RR-08 bleiben separat. Original-GPX-Zeitstempel und synchronisierte Trainingskarte/-profil erhalten. Implementierung und Qualitätssicherung durch ChatGPT ohne OpenCode. Nach Freigabe Hardware-Spike RR-07/08 sowie VS-01/02 vorziehen. Keine Änderung der Python-/Node-Baseline ohne Freigabe; Node-Baseline seit #221 Node 24 LTS ab 24.24.0 (ADR 0054).

## Aktueller Nutzerauftrag #79
Bluetooth-Auswahl beim Desktopstart und geführter begrenzter Trainer-Ersttest sind ausdrücklich beauftragt. Ersttest standardkonform mit gemeldeten Leistungsgrenzen, einmaliger ausdrücklicher UI-Freigabe, höchstens 20 W, Zeit-/Kadenz-/Datenüberwachung und Stop/Trennen. Passive Vorbereitung/GET ohne Steuerbefehle, TrainingEngine einziger Schreiber. Vor Lieferung ausschließlich Fake-/Softwareprüfungen; reale Geräte-/Strecken-/Cog-/Click-Abnahme bleibt #9/#23 Phase B/#20/#21. Diese Freigabe autorisiert die Implementierung; keine echten Hardwareversuche durch den Agenten. Mac-Arbeitsumgebung während Umsetzung getrennt: GitHub-Featurebranch ist maßgeblich für die Fortsetzung, lokale uncommittete Änderungen bei Rückkehr vor Synchronisation prüfen und erhalten.

## Aktueller Nutzerauftrag #81
Node.js 26.8.1 des Windows-PCs auf Kompatibilität prüfen und zusätzlich freigeben,
sofern die Softwareprüfungen erfolgreich sind. Baseline seit #221 Node 24 (vorher Node 22);
Python und Abhängigkeiten unverändert. Windows-CI für beide Node-Linien,
Versionsgrenzen/Fehlerfälle sowie Installieren/Bauen/Browser/Desktop prüfen.
Keine pauschale Freigabe weiterer Hauptversionen, keine Hardwaretests.


## Aktueller Nutzerauftrag #23 (6. Dezember 2026)
„#23 komplett umsetzen“ autorisiert den realen Lastpfad als explizit gewählten ble_gear-Modus. ADR 0015 ergänzt den historischen Mockauftrag: reine Laststrategie → bestätigte FTMS-Sollleistung, geprüfte Power-Range, 0-W-Anlauf und feste niedrige Grenzen. Keine stillen Schreibzugriffe beim Start/Vorbereiten, kein SIM-/ERG-Mischen. Software vollständig prüfen und MSI erstellen. Tatsächliche KICKR-Abnahme bleibt separat, nicht durch Fake-Ergebnisse ersetzen; Issue bis zur realen Abnahme offen halten.

## Aktueller Nutzerauftrag #116 (13. Dezember 2026)
Trainersteuerung sorgfältig refaktorieren. Frische 0 rpm sind Ausrollen, keine fehlende Kadenz. Unter 20 rpm im ble_gear-Modus 0-W-Ziel, Fahrt läuft weiter; fehlende Werte pausieren weiterhin, keine automatische Wiederaufnahme aus einer echten Pause. Reine Lastplanung getrennt von Bewegung und quittierten Befehlen. Keine Erhöhung von 100 W/10 Nm oder ±3 % SIM. Grenzen und Modellbedarf sichtbar, Teststrecke und Bedienanleitung. Featurebranch, Fake-/Softwaretests und neue Testversion; keine Hardwareversuche durch den Agenten.

## Aktueller Nutzerauftrag #119
Große schrittweise Testführung im Hauptscreen, exakt erklärter Startstatus, automatische lokale Dateien bevorzugt Downloads, sichtbarer Pfad und neues MSI. Gemeinsamer Freigabe-Guard für Symbolleiste/Assistent. Ausschließlich explizite Traineraktionen, lesender serverseitiger Testrecorder außerhalb des Steuerpfads. Keine höheren Hardwaregrenzen, kein stiller Upload, keine automatisch behauptete Geräteabnahme. Vollständiger Featurebranch gegen main einschließlich #116; kein Merge ohne Freigabe.

## Aktueller Nutzerauftrag #122

Recorder über explizite Verbindungswiederholungen hinweg, tatsächlicher Segmentexport und einheitliche 1,5-km-GPX. Große positionsgebundene Meldungen für Gangwechsel/Ausrollen/Pause; reine lesende Hinweise, keine automatischen Schalt-/Startbefehle. Frische, Session- und Routenzuordnung prüfen. Fehlgeschlagene Versuche und verpasste Aufgaben nachvollziehbar sichern; Geräte- und Lastgrenzen unverändert. Softwaretests und MSI im ZIP, kein Main-Merge ohne Freigabe.

## Aktueller Nutzerauftrag #130

Geführter fester 100-W-Vergleich nach erfolgreichem Wahoo-Test, explizite Freigabe und automatische Belege. Ergänzende Nutzerfreigabe: normale Streckenlast bis 300 W mit passender 45-Nm-Grenze; überschreibt deren historische 100-W-/10-Nm-Vorgabe. Fester Vergleichstest bleibt separat von der Streckenlast, Rampe höchstens 5 W/s und Kadenzüberwachung; seine ursprünglichen Werte 50/100/50 W, 100 W / 15 Nm und 90 s sind durch den Leistungsstufentest ersetzt (siehe Auftrag vom 17. Dezember 2026 und ADR 0019). Alter 20-W-Ersttest, Mock und SIM unverändert. Bestehende Engine als alleiniger Schreiber, keine Auto-Wiederaufnahme, Software-/Fakeprüfungen und MSI im ZIP. Anleitung docs/FIXED_POWER_TEST.md, ADR 0018. Kein Main-Merge ohne Freigabe.

## Aktueller Nutzerauftrag Leistungsstufentest (17. Dezember 2026, #133/#134)

Leistungsstufentest 100 W 3 min, 150 W 3 min, 200 W 1 min, 150 W 2 min mit Programmführung. Sollvorgabe höchstens 200 W / 30 Nm, Rampe 5 W/s mit bestätigten Schritten, Watchdog 720 s. Harte Abbruchgrenzen unter 55 / über 120 U/min und über 260 W Messleistung, weiche Grenzen 65–110 U/min und 230 W nach 3 s. Auswertung je Stufe (±5 %, mindestens ±5 W) ohne automatische Hardwareabnahme. Engine bleibt einziger Schreiber; 20-W-Ersttest, Streckenlast und SIM unverändert. Details in ADR 0019 und docs/TESTPLAN_LEISTUNGSTEST.md.

## Aktueller Nutzerauftrag #139 (17. Dezember 2026)

Eigenständiger Windows-Leistungstest ohne RouteRide-Sitzung, GPX oder virtuelle Schaltung: 100/150/200/150 W, je 15 s ab FTMS-Bestätigung, Übergänge 5 W/s zusätzlich. Grenzen aus ADR 0019 unverändert, eigener auf 0–200 W begrenzter Transport, Last erst nach ausdrücklicher Startbestätigung, Stop jederzeit, keine automatische Wiederaufnahme, Protokoll als JSON/CSV/ZIP auch bei Fehlern. Simulierter Trainer und Fake-Transport; keine Hardwareversuche durch den Agenten. Details in ADR 0020 und docs/KICKR_POWER_TEST.md. Kein Main-Merge ohne Freigabe.

## Nutzerentscheidung Echte Streckenfahrt (17. Dezember 2026, ADR 0021 angenommen)

Entscheidungen des Nutzers: (1) Echte Strecken werden im Modus „Virtuelle Schaltung mit Trainerlast“ (FTMS-Sollleistung) gefahren, weil der KICKR mit Zwift Cog betrieben wird. (2) Die Streckensteigung geht mit −10 % bis +10 % in die Lastberechnung ein. (3) Alle Test- und Abnahmefunktionen entfallen, eine lesende Funktion „Trainer prüfen“ bleibt. Technische Ausgestaltung, entfallende Dateien und Prüfungen stehen in ADR 0021 und BACKLOG (RR-RIDE-1/2). Der Nutzer hat ADR 0021 am 17. Dezember 2026 freigegeben. Umsetzung in getrennten Feature-PRs, kein Main-Merge ohne Freigabe, keine Hardwareversuche durch den Agenten.

## Aktueller Nutzerauftrag #162–#167 (19. Dezember 2026)

Nach der Probefahrt vom 19. Dezember 2026: Version unter „RouteRide“ (#162), Höhenprofil der Fahrt über die volle Breite (#163), fehlgeschlagene Kartenkacheln erneut laden (#164), Automatik mit 40-m-Vorausschau auf das GPX-Profil, Schwelle +2 Prozentpunkte, Rampen unter 50 m ignoriert, 70 U/min bleiben ohne Anstieg voraus (#165), früher hochschalten bei steigender Trittfrequenz und fallender Leistung (#166), Livekarte in Fahrtrichtung mit Nordpfeil-Umschalter (#167). ADR 0039/0040. Ein Featurebranch, kein Main-Merge ohne Freigabe, keine Hardwareversuche durch den Agenten.

## Aktueller Nutzerauftrag #172/#173 (19. Dezember 2026)

iPhone-/App-Fernsteuerung vollständig entfernen: kein LAN-Modus, keine Anmeldung, kein Controller-Lease, keine `remote.html`. Server nur auf 127.0.0.1, Zugriffe anderer Rechner weiter abweisen. Statt der Zeile „Backend erreichbar“ und „Erneut prüfen“ bei Ausfall ein Dialog mit Anleitung zum Neustart über das Startmenü, „Erneut verbinden“ und „Schließen“; kein Neustart durch das Startfenster, keine automatische Wiederaufnahme. Gangtasten auf dem Bildschirm entfernen, Ganganzeige behalten, Automatik-Countdown in derselben Zeile. Ohne Zwift Click schaltet nur die Automatik, auch im Mockmodus. TrainingEngine bleibt einziger Schreiber, Grenzen unverändert. ADR 0041. Ein Featurebranch, kein Main-Merge ohne Freigabe, keine Hardwareversuche durch den Agenten.

## Aktueller Nutzerauftrag #175/#176 (19. Dezember 2026)

Ø Geschwindigkeit und Ø Leistung seit Trainingsbeginn in den Kacheln Geschwindigkeit/Leistung (zeitgewichtet, Pausen ausgenommen, 0 W zählt, fehlende Werte nicht). Beim Beenden und am Streckenziel öffnet sich die Zusammenfassung mit Trainingszeit, km, Ø Geschwindigkeit, Höhenmetern und Ø Trittfrequenz; Download als PDF ohne neue Abhängigkeit. Nur lesend, kein Schemawechsel, Engine bleibt einziger Schreiber. ADR 0042. Ein Featurebranch, kein Main-Merge ohne Freigabe, keine Hardwareversuche durch den Agenten.

## Aktueller Nutzerauftrag #178 (19. Dezember 2026)

Nach zwei Abbrüchen, bei denen der Bluetooth-Adapter alle Verbindungen verlor: Funklast des Zwift Click senken. Nach dem Neustart direkt neu verbinden, Suche nur als Rückfall; Hintergrundsuche drosseln; jeden Scan protokollieren. 40-s-Neustart, Grenzen und Engine als einziger Schreiber unverändert, keine automatische Wiederaufnahme. ADR 0043. Ein Featurebranch, kein Main-Merge ohne Freigabe, keine Hardwareversuche durch den Agenten.

## Aktueller Nutzerauftrag #180 (19. Dezember 2026)

Vorausschau erkennt gleichmäßig steiler werdende Anstiege: Steigung am Ende statt Mittel, Vorausschau 8 s Fahrt (40–150 m), Schwelle 2 Prozentpunkte und 50-m-Rampe bleiben. Unter 55 U/min bei mindestens 100 W bis zu drei Gänge zurück; beim Ausrollen am Berg leichten Gang vorwählen (nur Gangwahl, kein Start, keine Wiederaufnahme). Vorausschau im Log. Grenzen und Engine als einziger Schreiber unverändert. ADR 0044. Ein Featurebranch, neues MSI, kein Main-Merge ohne Freigabe, keine Hardwareversuche durch den Agenten.

## Aktueller Nutzerauftrag #182 (19. Dezember 2026)

Nach der Abendfahrt: 8 s unter 78 U/min (ab 100 W) einen Gang leichter; keine Bremse über 250 W beim Zurückschalten; Anstiegsregel hat generell Vorrang, angekündigter Anstieg bleibt gemerkt bis Beginn plus 50 m; Leistungsuntergrenze 80 % der Leistung der letzten 2 Minuten, mindestens 100 W. Gangwahl aus dem Lastmodell zurückgestellt (#183). Grenzen und Engine als einziger Schreiber unverändert, keine automatische Wiederaufnahme. ADR 0045. Ein Featurebranch, neues MSI, kein Main-Merge ohne Freigabe, keine Hardwareversuche durch den Agenten.

## Aktueller Nutzerauftrag #188/#189 (20. Dezember 2026)

Geschwindigkeit und Leistung fett, Ø-Werte darunter in derselben Kachel, Zeile darunter etwas tiefer (#188). Erwartete Ankunftszeit in gleicher Schrift in Zeile 5 unter der Distanz der Originalfahrt: Restzeit der Originalfahrt mit eigenem Tempo skaliert, ohne Zeitstempel Restdistanz / Ø Geschwindigkeit (#189). Nur lesend, kein Schemawechsel, Engine bleibt einziger Schreiber. ADR 0046. Ein Featurebranch, neues MSI, kein Main-Merge ohne Freigabe, keine Hardwareversuche durch den Agenten.

## Aktueller Nutzerauftrag Letzte Fahrt fortsetzen (20. Dezember 2026)

An der Endposition der letzten Fahrt weiterfahren; gefahrene Distanz, Trainingszeit, Ø Geschwindigkeit und Ø Leistung beginnen bei null. Reststrecke als eigene Fahrt, Startposition in den Historienmetadaten ohne Schemawechsel, nur ausdrücklich über das Menü, keine automatische Wiederaufnahme. Engine bleibt einziger Schreiber, Grenzen unverändert. ADR 0048. Ein Featurebranch, kein Main-Merge ohne Freigabe, keine Hardwareversuche durch den Agenten.

## Aktueller Nutzerauftrag #194 (20. Dezember 2026)

Ortsschild beim Hineinfahren in jeden Ort (auch Weiler) anhand der Geokoordinaten, 10 s links neben dem Track auf der Livekarte, farbig ohne Pfosten, national gestaltet (Deutschland gelb mit schwarzem Rand und schwarzer Schrift). Orte aus OpenStreetMap/Overpass über ein grobes 0,1°-Raster, nie die GPX-Datei; ohne Internet sichtbarer Hinweis, Training unverändert. Nur Anzeige im Frontend, kein Schemawechsel, Engine bleibt einziger Schreiber. ADR 0049. Ein Featurebranch, kein Main-Merge ohne Freigabe, keine Hardwareversuche durch den Agenten.

Nachtrag #194 (20. Dezember 2026, ADR 0050): Ortsdaten über das Backend (`GET /api/v1/places`, nur geprüfte Raster-Rechtecke), Ausweichserver, User-Agent, Zwischenspeicher im Datenordner, Grund im Hinweis und Log ohne Koordinaten. Tests erreichen keinen öffentlichen Server (`ROUTERIDE_OVERPASS_URLS` leer).

## Aktueller Nutzerauftrag #202–#212 (21. Dezember 2026)

„Bitte setze die Issues #202 bis #212 um.“ Performance Cockpit (#202–#208, ADR 0051): Design-Tokens, Hell/Dunkel lokal gespeichert, Cockpit-Layout mit Kartenfokus, Vergleich in m/km mit schematischer Linie, 1-km-Höhenvorschau, Getriebeanzeige ohne −/+-Tasten (Nutzerentscheidung: ADR 0041 bleibt), Steuerleiste und Statuschips aus echten Zuständen. Nur Darstellung, kein Eingriff in Last, Physik, GPX-Auswertung oder Recorder. Review-Befunde: Ankunft mit Bewegungszeit der Originalfahrt (#209), Ortsdaten-Sperre je Abfrage und `maps.mail.ru` entfernt (Nutzerentscheidung, #210), Click-Sperre (#211), `tsbuildinfo` entfernt (#212). Ein Featurebranch, kein Main-Merge ohne Freigabe, keine Hardwareversuche durch den Agenten.

## Aktueller Nutzerauftrag #216 (21. Dezember 2026)

Simulationsmodus: Checkbox „Simulation ohne Trainer“; Start fährt die geladene Strecke mit virtuellem Fahrer auf dem MockTrainer ab, Zeitraffer 1×/2×/5×/10× (auch während der Fahrt), keine Speicherung in Historie/Bibliothek. Kein Bluetooth, keine Last, keine Änderung am realen Trainerpfad, Engine bleibt einziger Schreiber, vorbereitete echte Fahrt wird nie automatisch beendet. ADR 0052. Featurebranch, neues MSI, kein Main-Merge ohne Freigabe, keine Hardwareversuche durch den Agenten.

## Aktueller Nutzerauftrag #219 (22. Dezember 2026)

Ortsschild erneut nicht gezeigt: Anzeige und verpasste Schilder für die Fehlersuche in die Logdatei aufnehmen. Geladene Ortsdaten mit Einfahrten in Streckenmetern, Abruffehler, angezeigtes Schild und verpasste Einfahrt mit Grund (Sprung, veraltete Daten, Daten zu spät) über `POST /api/v1/places/events`. Keine Ortsnamen oder Koordinaten im Log, keine Wirkung auf Session, Engine oder Trainer. ADR 0053. Ein Featurebranch, kein Main-Merge ohne Freigabe, keine Hardwareversuche durch den Agenten.

## Aktueller Nutzerauftrag #221 (22. Dezember 2026)

Für das nächste Release von Node.js 22 auf Node.js 24 LTS umstellen: Projektkonfiguration, Workflows, lokale Build- und Startskripte, Installationsanleitung. Mindestversion 24.24.0 (Sicherheitsrelease 9. Dezember 2026), Node 26 ab 26.8.1 bleibt (#81). `setup-node` mit `24.x`; `checkout`, `setup-dotnet`, `setup-node`, `setup-python`, `upload-artifact` (und `download-artifact`) auf Versionen mit Node-24-Laufzeit. MSI/ZIP liefern kein Node.js. Tests und Paketbuild mit Node 24, Start aus dem MSI mit MockTrainer. ADR 0054. Python und Abhängigkeiten unverändert, ein Featurebranch, kein Main-Merge ohne Freigabe, keine Hardwareversuche durch den Agenten.

## Aktueller Nutzerauftrag #223 (22. Dezember 2026)

Wegweiser analog zu den Ortsschildern. Nutzerentscheidungen: Straßenwegweiser aus OSM-`destination`-Tags, nur Ziel in Fahrtrichtung mit Pfeil und Straßennummer, 100 m vor der Kreuzung für 10 s, national gestaltet (DE gelb, Autobahn blau). Daten über `GET /api/v1/signposts` mit den Rastern, Servern und dem Zwischenspeicher der Ortsdaten; Fehlerhinweis mit Wiederholen; Protokoll `signpost_*` ohne Ziele/Koordinaten. Nur Anzeige, kein Schemawechsel, Engine bleibt einziger Schreiber. Rad-/Wanderwegweiser zurückgestellt. ADR 0055. Ein Featurebranch, neues MSI, kein Main-Merge ohne Freigabe, keine Hardwareversuche durch den Agenten.

## Aktueller Nutzerauftrag #225 (22. Dezember 2026)

Ortsschilder und Wegweiser offline: OSM-Daten für Deutschland und Frankreich (Nutzerentscheidung) aus den Geofabrik-Auszügen mit `osmium` filtern, als SQLite-Datei je 0,1°-Zelle im MSI ausliefern, im Backend vor Overpass abfragen; Online-Abruf als Rückfall mit automatischer Wiederholung (30 s, 1, 2, dann 5 min). ODbL-Hinweis und Datenstand sichtbar, Protokoll ohne Koordinaten. Karte bleibt online (Offline-Kacheln zurückgestellt). Nur Anzeige, kein Schemawechsel, Engine bleibt einziger Schreiber. ADR 0056. Featurebranch, neues MSI, kein Main-Merge ohne Freigabe, keine Hardwareversuche durch den Agenten.

## Aktueller Nutzerauftrag #227 (22. Dezember 2026)

„Letzte Fahrt fortsetzen“ setzte nach einer Simulation weit zurück an. Nutzerentscheidung: auch nach einer Simulation an deren Endposition; nur Strecke und Endposition in `last_simulation.json` merken, kein Historieneintrag, die jüngere Fahrt (echt oder simuliert) zählt. Simulation aus Datei legt die Strecke in der Bibliothek ab. Keine automatische Wiederaufnahme, Engine bleibt einziger Schreiber. ADR 0052/0048 Nachtrag. Featurebranch, neues MSI, kein Main-Merge ohne Freigabe, keine Hardwareversuche durch den Agenten.

## Aktueller Nutzerauftrag #229 (22. Dezember 2026)

Schlankere Typografie im Performance Cockpit: Inter als bevorzugte Schrift, lokal ausgeliefert (offline), Gewichte 600 für große Werte/Abstand/Gangzahl, 500 für Kachelüberschriften, 400 für Einheiten und Zusatzinfos; Größenhierarchie und `tabular-nums` bleiben. Nur Darstellung. ADR 0051 Nachtrag. Featurebranch, neues MSI, kein Main-Merge ohne Freigabe.

## Aktueller Nutzerauftrag #256–#261 (28. Dezember 2026)

„Setze die Issues #256 bis einschließlich #261 um.“ KICKR CORE 2 über WLAN (DIRCON) als zweiter Transport hinter derselben FTMS-Steuerung, Bluetooth bleibt Standard und unverändert, nie beide zugleich, keine automatische Neuverbindung oder Wiederaufnahme, Server weiter nur auf 127.0.0.1 (ADR 0061). Zwift Click vollständig entfernt (ADR 0057). Eine Taste für Start/Pause/Fortsetzen und größere Kernwerte (ADR 0058), zweistufiger Kurvenzoom (ADR 0059), Bildschirm und PC wachhalten (ADR 0060). Lastgrenzen unverändert. IP-Adressen, Hostnamen und MAC-Adressen nicht ins Repository oder Protokoll. Featurebranch und Pull Request, kein Main-Merge ohne Freigabe, keine Hardwareversuche durch den Agenten.

## Aktueller Nutzerauftrag #274, #275 (2. Januar 2027)

„Setze die Issues #274 und #275 um.“ Danach: „Ändere den Namen nicht in Rando sondern in FreiRad.“ Sichtbarer Name FreiRad mit Logo und Menüpunkt Info, Update ohne Datenverlust, Repository unverändert (ADR 0062). Geschwindigkeit und Leistung tauschen im Dashboard die Plätze. Nur Darstellung und Auslieferung, kein Eingriff in Last, Physik oder Recorder. Featurebranch und Pull Request, kein Main-Merge ohne Freigabe.
