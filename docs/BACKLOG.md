# RouteRide – Initialer Product Backlog
Version 0.2 | Hardware-Spike wird nach RR-02 vorgezogen; übrige P0-Stories können parallel vorbereitet werden. Story Points bewusst noch nicht geschätzt.

Der [Entwicklungsplan #1](https://github.com/UweHenker/RouteRide/issues/1) führt den aktuellen Stand. Als Nächstes folgen die Windows-Schnellstartprüfung (#94) und FTMS-Hardwarevalidierung (#9). Die reale gangabhängige Last (#23 Phase B) und MVP-Abnahme (#14) bauen darauf auf. Der Zwift Click ist entfallen (#257, [ADR 0057](adr/0057-zwift-click-entfernt.md)), ANT+ (#18) bleibt eine spätere Erweiterung.

| ID | Prio | Story / Ergebnis | Abnahmekriterien | Abhängigkeit |
|---|---|---|---|---|
| RR-01 | P0 | Repository und Entwicklungsumgebung | Backend und Frontend starten unter Windows; Health-Endpoint; Tests laufen; Setup dokumentiert | – |
| RR-02 | P0 | Trainerinterface und MockTrainer | Deterministische Telemetrie, Steigungsbefehle und Verbindungsfehler simulierbar; Interface-Tests | 01 |
| RR-03 | P0 | GPX-Import | Gültiger Track importiert; defektes XML, leere Tracks und Größenlimit getestet; fehlende Höhen gemeldet | 01 |
| RR-04 | P0 | Streckenprofil | Distanz, Höhengewinn, geglättete Steigung und Interpolation mit synthetischen Referenzdaten geprüft | 03 |
| RR-MAP | P0 | GPX-Streckenkarte neben Höhenprofil ([#34](https://github.com/UweHenker/RouteRide/issues/34)) | Offline-Streckenlinie, getrennte Segmente, Start/Ziel und ausgewählter Profilpunkt; Zoom/Schwenken; Straßenkarte auf Klick mit Attribution; Fehler-/Datumsgrenzen-/Poltests | 03,04 |
| RR-05 | P0 | Fahrphysik | Flache Strecke, Anstieg, Gefälle, Stillstand und fehlende Leistung getestet; keine negative Geschwindigkeit | 04 |
| RR-06 | P0 | Trainingszustandsmaschine | Start/Pause/Resume/Stop deterministisch; keine Distanzzunahme bei Pause; Ende am Streckenziel | 02,05 |
| RR-07 | P0 | FTMS-Spike ohne Hardware | BLE-Discovery und Capability-Auswertung; Fake-Transport prüft Opcode 0x11, Flags, Bestätigungen, Timeout | 02 |
| RR-08 | P0 | FTMS-Hardwarevalidierung | Konkrete Firmware dokumentiert; Telemetrie und bestätigte Steigungsbefehle; Stop und Funkabbruch getestet | 07, Hardware |
| RR-09 | P0 | Live-Dashboard ([#10](https://github.com/UweHenker/RouteRide/issues/10)) | Versionierter Live-Zustand, Session-Höhenprofil mit laufender Position, Leistung/Kadenz/Geschwindigkeiten und Datenalter; Start/Pause/Fortsetzen/Stop; Unbekannt-/Verbindungsfehler und Reload geprüft | 04,06 |
| RR-10 | P0 | [Streckenbibliothek](ROUTE_LIBRARY.md) ([#11](https://github.com/UweHenker/RouteRide/issues/11)) | Explizit speichern, paginiert auswählen, Original-GPX nach Neustart erhalten; Mock-Vorbereitung per ID; bestätigtes Löschen mit Schutz aktiver Strecken; Migrationserhalt/Rollback getestet | 03,04,06 |
| RR-11 | P0 | Live-Kartenintegration ([#12](https://github.com/UweHenker/RouteRide/issues/12), Umsetzung #37) | Gemeinsame Sessionkarte/-profil mit laufendem Marker; Zoom/Opt-in bleiben bei Live-Frames erhalten; Offline/Attribution und Reload geprüft | 09,RR-MAP |
| RR-12 | P0 | [Tablet/LAN](adr/0041-nur-lokale-bedienung.md) ([#13](https://github.com/UweHenker/RouteRide/issues/13)) | Explizites HTTPS, Anmeldung, ein Steuerbrowser mit Lease; Leser/Origin/CSRF/Ablauf geprüft | 09 |
| RR-CONFIG | P0 | [Fahrer-/Trainingseinstellungen](TRAINING_SETTINGS.md) ([#45](https://github.com/UweHenker/RouteRide/issues/45)) | Lokale Speicherung, validierte Werte, feste Sessionsnapshots, Controller-/Migrationsprüfung | 05,06,10 |
| RR-UI | P0 | [Monochrome Oberfläche / Einstellungen](USER_INTERFACE.md) ([#49](https://github.com/UweHenker/RouteRide/issues/49)) | Full HD, Menü/Dialoge, acht Werte, bestätigtes Speichern/Beenden, Controller und Browserprüfung | 09,11,12,RR-CONFIG,14 |
| RR-13 | P0 | MVP-Abnahme | E2E-GPX-Fahrt mit Mock; reale Cog-Fahrt mit UI-Gangwahl und validierter Laststrategie; Click separat bewerten; Fehlerfälle und Installationsanleitung dokumentiert | 06,08–12,VS-03–05 |
| RR-14 | P1 | [Trainingshistorie/CSV](TRAINING_HISTORY.md) ([#15](https://github.com/UweHenker/RouteRide/issues/15)) | Lokale Sessions/Messwerte, Settings-Snapshots, Neustart/Abbruch, Verläufe und CSV mit UTC/Einheiten/Fehlwerten | 06,10,12,RR-CONFIG (vor 13 freigegeben) |
| RR-15 | P1 | Originalfahrt vergleichen ([#16](https://github.com/UweHenker/RouteRide/issues/16), vorgezogen in #37) | Blauer Punkt für Original-GPX-Fahrt bei gleicher aktiver Trainingszeit; Stopps, fehlende/ungültige Zeitdaten, Pause und Ziel geprüft | 04,06,09 |
| RR-16 | P2 | [FIT-Import/Export](FIT.md) ([#17](https://github.com/UweHenker/RouteRide/issues/17)) | Referenzdateien einlesen; exportierte FIT-Datei mit unabhängigem Decoder validiert | 14 |
| RR-17 | P2 | ANT+ FE-C | Zweiter Adapter erfüllt denselben Vertrag; Hardwareabnahme getrennt | 13 |

| VS-01 | P1 | Click-Discovery | Generation/Firmware soweit verfügbar, Dienste und Verbindungsstatus erfassen; unbekanntes Gerät verständlich melden | 02, Hardware |
| VS-02 | P1 | Click-Eingabe | +/- korrekt dekodiert; Duplikate, Disconnect und Wiederverbindung getestet; Lizenz/Protokoll dokumentiert | VS-01 |
| VS-03 | P0 | [Virtuelles Getriebe](GEARBOX.md) ([#22](https://github.com/UweHenker/RouteRide/issues/22)) | 24 konfigurierbare monotone Stufen; Grenzwerte, Startgang und gleichzeitige Eingaben getestet | 02 |
| VS-04 | P0 | Gangabhängige Laststrategie | Strategie per ADR begründet; Mock- und Hardwaretest mit niedriger Last; keine abrupten Lastwechsel; Topografie unverändert; Fehlerzustand bei fehlender Telemetrie | VS-03, RR-05, RR-08 |
| VS-05 | P0 | [UI-Gangwahl](GEAR_UI.md) ([#24](https://github.com/UweHenker/RouteRide/issues/24)) | +/- und Gangnummer auf PC/Tablet; Controller-Lock; Eingabe ohne Click möglich; kein Lastbefehl bei Pause/Fault | VS-03,09 |

## Meilensteine
1. Fundament: RR-01/02. Keine Hardware nötig.
2. Früher Hardware-Spike: RR-07/08 und VS-01/02, sobald Hardware verfügbar; RR-03–05 und VS-03 parallel.
3. Sichtbarer Kartenschritt: RR-MAP (#34) wird nach RR-06 und vor RR-09 umgesetzt. Die vollständige Live-Kartenintegration bleibt RR-11 (#12).
4. Nutzerwunsch RR-LIVE-MAP (#37) nach RR-09 und vor RR-10: RR-11-Livekarte und GPX-Zeitvergleich aus RR-15 vorziehen. Gemeinsame Ansicht statt Verwechslung mit manueller Importvorschau.
5. Simulation und Cog-Laststrategie: RR-03–06, RR-09–11, VS-03–05; Hardwarevalidierung der Laststrategie nach RR-08.
6. LAN und MVP: RR-12/13. Kein Release ohne dokumentierte Hardwarevalidierung; alternativ klar gekennzeichneter Mock-only-Prototyp.

## Definition of Done
Akzeptanzkriterien erfüllt; Tests grün; Änderungen geprüft; keine Geheimnisse oder personenbezogenen Routendaten eingecheckt; Dokumentation aktualisiert; offene Risiken benannt. Hardwaretests niemals durch Mock-Tests als erledigt deklarieren.

Hinweis: VS-01/02 sind P1, aber die Machbarkeitsprüfung erfolgt früh. UI-Gangwahl ist P0, da der Click nicht Voraussetzung für den Cog-MVP sein soll.

## Vorgezogener sichtbarer Zwischenschritt
RR-DEMO (#27), vom Nutzer freigegeben: MockTrainer im Browser verbinden, Messwerte/Datenalter sehen, Steigung setzen, Stop und Verbindungsfehler testen. Dieser isolierte lokale Demo-Umfang wird vor RR-07 umgesetzt; er ersetzt keine Abnahme von RR-06/RR-09/RR-12. Hardwareverbot bleibt bestehen.

## Live-Dashboard RR-09
Nach RR-MAP folgt RR-09 (#10): Session-Höhenprofil und Live-Werte über den lesenden WebSocket. Die Live-Kartenintegration bleibt RR-11 (#12), Bibliothek/Persistenz RR-10 (#11), LAN-Authentisierung RR-12 (#13). Hardwarestories bleiben von ausdrücklicher Hardwarefreigabe abhängig. Details/Bedienung: [LIVE_DASHBOARD.md](LIVE_DASHBOARD.md).

## Synchronisierter Streckenvergleich #37
Auf Nutzerwunsch umgesetzt vor RR-10: RR-11 und der Original-GPX-Zeitvergleich RR-15. Die Session bleibt auf ein ausdrücklich gewähltes Segment begrenzt. Streckenbibliothek, CSV/Trainingshistorie, zusätzliche Kartenanbieter/Offline-Kachelpakete und Hardwarevalidierung sind eigenständige weitere Arbeiten. [Bedienung und Vergleichsdefinition](LIVE_ROUTE_COMPARISON.md).

## Streckenbibliothek RR-10 (#11)
Nach #37 folgt RR-10: persistente lokale GPX-Bibliothek, gespeicherte ID als Trainingsquelle und sicherer Löschablauf. Keine Trainingshistorie, automatische Wiederaufnahme oder Hardwarefreigabe. [Architekturentscheidung](adr/0003-route-library.md), [Bedienung und Mac-/Windows-Start](ROUTE_LIBRARY.md). Danach RR-12 (#13) für authentisierten Tablet-/LAN-Zugriff; Hardwarevalidierung bleibt separat freigabepflichtig.

## Beauftragte Dreieriteration nach RR-10
RR-12 (#13), danach VS-03 (#22) und VS-05 (#24) auf gestapelten Feature-Branches. Das vervollständigt die nächsten hardwarefreien P0-Bausteine. RR-13/MVP sowie VS-04 bleiben durch Hardwarevalidierung RR-08 blockiert; diese werden nicht als abgenommen erklärt. Getriebe und UI-Gangwahl erzeugen noch keine gangabhängige reale Last.

Die Dreieriteration liefert gemeinsame Auslieferung/HTTPS-Controller, 24-Gang-Modell und UI-Auswahl. [Aktueller Start für Mac/Windows](START.md), [Getriebe](GEARBOX.md), [LAN](adr/0041-nur-lokale-bedienung.md), [Gangwahl](GEAR_UI.md). PR-Reihenfolge #42 → #43 → UI-Gangwahl-PR; kein Merge ohne Freigabe. Nächste technische Abhängigkeit für Cog-Last bleibt RR-08/VS-04 mit gesonderter Hardwarefreigabe; MVP-Abnahme RR-13 ist deshalb weiterhin offen.

## Persönliche Einstellungen und Laststrategie
#45 schließt Lastenheft F11, danach folgt der hardwarefreie Mock-Teil von VS-04 (#23). Reale Trainer-/Cog-Freigabe RR-08/VS-04 Phase B und MVP-Abnahme bleiben offen. [Konfiguration und Start](TRAINING_SETTINGS.md).


## Umsetzung #45 → #23 Phase A
Persönliche Einstellungen sind in PR #46 umgesetzt. Der darauf gestapelte Branch `feat/vs-04-mock-load` ergänzt das reine gangabhängige Lastmodell, begrenzte bestätigte Mockausgänge und deren Anzeige. [ADR 0007](adr/0007-mock-gear-load.md), [Bedienung](MOCK_LOAD.md), [aktueller Start](START.md). Softwareprüfungen sind getrennt von realer Wirkung: #23 Phase B, RR-08 und MVP-Abnahme bleiben offen. Keine automatischen Hardwarezugriffe, kein Merge ohne Freigabe.


## Vorgezogen: Trainingshistorie #15
Nutzerfreigabe: RR-14 vor der vollständigen Hardware-/MVP-Abnahme umsetzen. Schema-4-Historie, begrenzte asynchrone Aufzeichnung, Status bei Abbruch, lesende Details/Verläufe und CSV sind ohne Trainer prüfbar. [ADR 0008](adr/0008-training-history.md), [aktueller Start](START.md). Danach als Vorschlag interaktive Mock-Leistung/Kadenz (eigenes neues Issue), anschließend Softwareteil der MVP-Abnahme #14. Diese Folge ist noch kein Auftrag für weitere Implementierungen. #9/#23 Phase B und reale MVP-Abnahme bleiben offen.


## Beauftragt: Usability #49
Nutzerfreigabe zur Umsetzung des monochromen Entwurfs, präzisiert auf 1920×1080. Hauptmenü/gleich große Fenster/2×4-Metriken sowie separate Einstellungen, Historie und kontrollierte Speicher-/Endeaktionen. [ADR 0009](adr/0009-monochrome-shell.md), [Bedienung](USER_INTERFACE.md), [aktueller Start](START.md). Der Produktname bleibt vorläufig RouteRide. Nach dieser Iteration fachliche Abnahme; Hardware, Farbzuordnung und Umbenennung bleiben separat.


## Oberflächenpräzisierung #51
Nutzerauftrag nach Merge #50: dezente Rundungen, große flexible Karte/Profil und acht Werte unten nahe der Medienleiste. Vergleichspunkte Grün bei Vorsprung/Rot bei Rückstand zur Originalfahrt bei gleicher aktiver Zeit, Original Gelb; neutral bei Gleichstand/unverfügbarem Vergleich, Text/Form zusätzlich. Keine neue Fahrphysik oder Hardware. [Bedienung](USER_INTERFACE.md), [Start](START.md), [Issue #51](https://github.com/UweHenker/RouteRide/issues/51). Danach Nutzerabnahme; weitere Mock-/Hardwarestories bleiben separat.


## Mitwandernde Trainingskarte #53
Live-Training stets mittig, gewählter Zoom bei Fortschritt/Resize erhalten, Pause/Stale korrekt. Zentrierbutton und Zoom um die Mitte, freie Ansicht in manueller Importvorschau. Tests einschließlich Antimeridian/Pol und Browsermessung von Mittelpunkt/Zoom, Bewegung der Strecke und Pause/Resume. [Bedienung](USER_INTERFACE.md), [Start](START.md), [Issue #53](https://github.com/UweHenker/RouteRide/issues/53). Danach visuelle Abnahme; weitere Stories bleiben getrennt.


## Abstandstrend #55
Nutzerauftrag nach Merge #54: Im bestehenden Abstandsfeld Grün ↑ beim Aufholen oder Vorsprungsausbau, Rot ↓ beim Zurückfallen oder Vorsprungsverlust, Grau → bei unverändertem Abstand. Vergleich aufeinanderfolgender frischer laufender Snapshots derselben Session nach aktiver Trainingszeit; Unterbrechungen/Sessionwechsel setzen zurück. Tooltip/Screenreader, Überholen, Pause/Stale und Full-HD-/Tablet-Layout prüfen. [Issue #55](https://github.com/UweHenker/RouteRide/issues/55), [Bedienung](USER_INTERFACE.md), [Start](START.md). Keine Backend-/Daten-/Hardwareänderung; Nutzerabnahme und Mergefreigabe bleiben offen.


## Beauftragt: Bluetooth-Telemetrie ohne vorhandenen Trainer #57
Erste reale OS-Anbindung vor Hardwarelieferung implementieren und vollständig per Fake prüfen: explizite FTMS-Suche/Auswahl, optionaler Bleak-Transport, lesende Messwerte als Quelle derselben GPX-Fahrt. Gekennzeichneter Testtrainer ohne Bluetooth, MockTrainer bleibt Standard. Keine physische Steuerung, Quelle je Session fest, Historie/CSV korrekt gekennzeichnet, Fehler/Timeout/Disconnect ohne automatische Wiederaufnahme. [Issue #57](https://github.com/UweHenker/RouteRide/issues/57), [ADR 0010](adr/0010-readonly-bluetooth-telemetry.md), [Ausprobieren](BLUETOOTH_TELEMETRY.md). Der Softwareteil von F05/F06 wird vorbereitet; #9 und #23 Phase B bleiben bis zur Prüfung am tatsächlichen Trainer offen. Nächster Schritt nach Lieferung: OS-Berechtigungen, echte Discovery/Paketvarianten/Messwerte validieren, dann Laststrategie und Click getrennt.


## Kartenstandard und Abstandspfeil #59
Nutzerauftrag auf dem aktuellen #58-Stand: OpenStreetMap automatisch laden, 500 m in der Maßstabsleiste beim Erstellen/Neuladen der Karte und kräftiger ausgefüllter Abstandspfeil. Nachführung erhält manuell gewählten Zoom; Attribution/Übertragungshinweis, Kachelfehler und Polprojektion bleiben korrekt. Browserprüfungen ersetzen externe Tile-Anfragen vollständig. [Issue #59](https://github.com/UweHenker/RouteRide/issues/59), [Bedienung](MAP.md), [Start](START.md). Gestapelter Feature-PR gegen `feat/rr-ble-telemetry`; Mergefolge #58, danach dieser PR. Keine Backend-/Hardwareänderung; Abnahme bleibt offen.


## Beauftragt: RR-13 Software-Abnahme (#14)
Nutzerauftrag „nächstes Issue“ nach Merge #58/#60. Der noch offene hardwarefreie P0-Teil wird auf `feat/rr-13-software-acceptance` umgesetzt: durchgehende synthetische GPX-Fahrt mit Bibliothek, Mocklast/Gangwahl, Pause/Reload, Zielabschluss, Historie/CSV; App-Neustart und Telemetrie-/Verbindungsfehler separat als Integration. [Abnahmematrix, Testbefehle und offenes Hardwareprotokoll](MVP_ACCEPTANCE.md), [Mac-/Windows-Start](START.md). Keine neue Trainersteuerung oder Datenmigration. #14 bleibt für Hardware-/Nutzerabnahme offen; #9 und #23 Phase B sind weiterhin Voraussetzung für ein reales Cog-MVP. Danach reale Validierung bei vorhandener Hardware; weitere Softwarefunktionen als getrennte Stories.


## Beauftragt: RR-16 FIT-Import/Export (#17)
Nutzerfreigabe nach Software-Abnahme #14/Merge #61. FIT-Activity/Course mit GPS im bestehenden Import-/Bibliotheks-/Trainingspfad, Originalbytes-Erhalt und unabhängig geprüfter FIT-Historienexport. Altbestände bleiben ohne erfundene GPS-Werte exportierbar; Authregeln unverändert. Kein Schemawechsel oder reale Trainersteuerung. [Bedienung](FIT.md), [ADR 0011](adr/0011-fit-import-export.md), [Mac-/Windows-Start](START.md). Zusätzliche Nutzerwünsche: Live-Zentrierbutton entfällt bei automatischer Nachführung; Höhenprofil ohne Messpunktkreise und mit monotoner glatter Zeichenkurve ohne Topografie-/Physikänderung. Hardwareabnahme #9/#23 Phase B bleibt offen.


## Beauftragt: Mock-Regler und Distanzgenauigkeit #63
Nutzer hat Höhenprofil/Kartennachführung positiv bewertet und die regelbare Mock-Leistung/Kadenz beauftragt. Zusätzlich drei Hauptdistanzen auf eine, Abstand zur Originalfahrt auf zwei Nachkommastellen. Sessiongebundene Vorgaben über bestehenden Engine-/REST-/Live-Pfad, keine realen Trainerkommandos oder Datenmigration. [Bedienung](MOCK_INPUTS.md), [ADR 0012](adr/0012-manual-mock-inputs.md), [Mac-/Windows-Start](START.md). Prüfungen für Frische/Nullwerte/Pause/Controller/Reset/Export sowie echten Browserablauf; Main erst nach Freigabe.

## Beauftragte Vorbereitung vor Lieferung (#65–#68)
Trainerdiagnose #65, Doppelklick-Start #66, Sicherung/Wiederherstellung #67 und zusätzliche dritte Metrikspalte #68 sind beauftragt. Getrennte gestapelte Feature-PRs, Main nur nach Freigabe. Diagnose/Mock-/Fakeprüfungen ersetzen keine reale Gerätevalidierung. [Diagnose](TRAINER_DIAGNOSTICS.md).

## Beauftragt: Trainingsbilanz (#73)
Nach Ablehnung/Verschiebung von freien Abschnitten, Zeitabstand und Fotos wurde die Trainingsbilanz als nächster Schritt freigegeben. Zeitgewichtete Rohdatenauswertung und erfasste mechanische Arbeit, Pulsstatistik/-verlauf; klare Lücken/Simulationskennzeichnung. Bestehende Historie/API/Worker/Dialoge, keine Migration oder Hardwareverbindung. [Bedienung und Definition](TRAINING_ANALYSIS.md). Separate Pulsgurtanbindung und Tastatursteuerung bleiben unbeauftragt.

## Beauftragt: Erste Trainerfahrt vorbereiten (#79)
Explizite Bluetoothauswahl im Doppelklickstarter, passiver Fähigkeits-/Leistungsbereichscheck und geführter begrenzter Leistungstest mit Einmalfreigabe, Watchdog, Stop/Trennen. Vor Lieferung ausschließlich Fake-/Softwareprüfungen. [Ablauf](FIRST_TRAINER_RIDE.md), [ADR 0014](adr/0014-first-trainer-ride.md). #9 und #23 Phase B bleiben für echte Geräte-/Strecken-/Cog-Steuerung offen.

## Beauftragt: Node.js 24 LTS als Baseline (#221)
Node 22 durch Node 24 ab 24.24.0 ersetzt; Node 26 ab 26.8.1 bleibt (#81). Engines, Starter und
MSI-Buildskript prüfen dieselben Linien, Workflows bauen mit 24.x, Actions auf Node-24-Laufzeit,
Startprüfung mit MockTrainer-Fahrt ([ADR 0054](adr/0054-node-24-baseline.md)). Keine Hardwaretests.

## Beauftragt: Node.js 26 (#81)
Vorhandenes Windows-Node 26.8.1 zusätzlich zur Node-22-Baseline prüfen.
Launcher und npm-Engines konsistent, Windows-CI für beide Linien,
Typprüfung/Lint/Vitest/Build/Playwright/Desktop und Versionsfehlerfälle.
[Prüfumfang](NODE_SUPPORT.md). Kein Merge ohne Freigabe.

## iPhone-Fernsteuerung (#85)
Installierbare Web-App unter `/remote.html` mit großen vertikalen Start/Pause/Stop-Tasten.
Bestehendes HTTPS-LAN und explizite Controllerübergabe; keine zweite Trainingsengine,
keine Offlinekommandos oder Hardwarefreigabe. [Einrichtung und Bedienung](adr/0041-nur-lokale-bedienung.md).

## Windows-MSI: Ordnerwahl (#96)

Bei interaktiver Neuinstallation und jedem Versionsupgrade den Programmordner bestätigen oder ändern. Windows-CI prüft die Dialogverknüpfung sowie Start, Reparatur und Deinstallation in einem alternativen Pfad. [Installation und Build](WINDOWS_MSI.md).

## Kompaktes Dashboard und Gangwahl auf PC/iPhone (#98)

Karte links quadratisch bei gleicher Spaltenbreite, flaches Höhenprofil darunter. Rechts Messwerte, Fahrtsteuerung und Gangwahl. Die iPhone-Web-App verwendet dieselbe virtuelle Gangwahl und Steuerberechtigung. Der Bluetooth-Messmodus bleibt lesend. Die reale gangabhängige Last bleibt #9 und #23 Phase B zugeordnet. [Trainingsoberfläche](USER_INTERFACE.md) · [iPhone-Web-App](adr/0041-nur-lokale-bedienung.md).

## Experimentelle FTMS-Streckenlast (#100)

Für einen ausdrücklich gewählten Bluetooth-Trainer kann RouteRide positiven und negativen Streckengrad über den standardisierten FTMS Control Point übertragen. Softwaregrenzen: −3 % bis +3 %, maximal 0,5 Prozentpunkte pro Sekunde, Start bei 0 %. Der reale Geräteeffekt bleibt in #9 zu prüfen. Das virtuelle 24-Gang-Modell aus #22 ist integriert. Die Kopplung des Gangs an die reale Last bleibt #23.


## #23 – reale Laststrategie, Softwarestand 6. Dezember 2026
Die implementierte Quelle ble_gear verbindet virtuelle Übersetzung, Strecke und Kadenz mit begrenzten bestätigten FTMS-Leistungsbefehlen. Getrennt von ble_simulation und lesender Messfahrt. ADR 0015 begründet Modus, Fähigkeitenprüfung, Raster, Nullanlauf und Fehlerverhalten. Softwareprüfung und MSI werden auf feat/ftms-gear-load erstellt. #23 bleibt bis zur realen KICKR-Abnahme mit niedriger Last und dokumentierter Firmware/Stop/Funkverlust offen. [Anleitung](FTMS_GEAR_LOAD.md).

## #116: überarbeitete Streckenlast-Steuerung

Frische Nullkadenz als Ausrollen, reiner Lastplaner, getrennte Modell-/Soll-/Messwerte und sichtbare Grenzen auf Featurebranch. Testanleitung: [ROUTE_LOAD_TEST.md](ROUTE_LOAD_TEST.md), kurze synthetische GPX unter `fixtures/gpx/routeride-control-test.gpx`, Architektur [ADR 0016](adr/0016-route-load-controller.md). Softwareprüfung und Windows-Testversion gehören zum Lieferumfang; reale KICKR-Abnahme und unbeschränkte Streckenlast bleiben offen.

## #119: Geführter Test und automatische lokale Belege

Große Screenanweisungen, gemeinsamer Start-Guard und native Downloads-Ablage auf `feat/guided-trainer-test-final` gegen main, einschließlich #118. Bedienung/Dateien: [GUIDED_TRAINER_TEST.md](GUIDED_TRAINER_TEST.md), Architektur [ADR 0017](adr/0017-guided-test-evidence.md). Echte Hardwareprüfung bleibt offen.

## #122: Protokollkorrektur und Positionsführung

Auf Nutzerauftrag: Wiederholte Vorbereitungen im Recorder korrekt übernehmen, tatsächliches Segment pro Session exportieren, gemeinsame 1,5-km-GPX und frische positionsabhängige Meldungen. Dokumentation [GUIDED_TRAINER_TEST.md](GUIDED_TRAINER_TEST.md). Echte Hardwarewirkung nicht aus FTMS-Quittierungen ableiten.

## #130: Fester 100-W-Vergleich

Explizit freigegebene stationäre 50/100/50-W-Prüfung mit großen Anweisungen und automatischen Belegen. Nutzerpräzisierung: normale Streckenlast bis 300 W / 45 Nm. Software-/Fakeprüfungen und MSI im ZIP; tatsächliche RouteRide-Wirkung bleibt am KICKR zu prüfen. [Anleitung](FIXED_POWER_TEST.md).

## #139: Eigenständiger KICKR-Leistungstest

Konsolenprogramm mit Trainerauswahl, Leistungsbereichsprüfung, ausdrücklicher Startfreigabe und vier 15-s-Stufen (100/150/200/150 W) ab FTMS-Bestätigung. Stop jederzeit, Diagnose als JSON/CSV/ZIP, Startmenüeintrag und eigenes ZIP. [Anleitung](KICKR_POWER_TEST.md), [ADR 0020](adr/0020-standalone-stage-power-test.md). Software- und Fakeprüfungen; die Messwertprüfung am KICKR bleibt offen.

## In Arbeit: Echte Streckenfahrt (17. Dezember 2026, ADR 0021 angenommen)

Nutzerentscheidungen: echte Strecken im Modus „Virtuelle Schaltung mit Trainerlast“ (Zwift Cog), Steigung −10 bis +10 %, alle Testfunktionen entfernen, „Trainer prüfen“ lesend behalten. Grundlage: [Laborbefund](KICKR_FTMS_PYTHON_LAB.md) und [Review](reviews/2026-12-17-ftms-abgleich.md). Details: [ADR 0021](adr/0021-echte-streckenfahrt.md). ADR am 17. Dezember 2026 freigegeben.

**RR-RIDE-1: Testfunktionen entfernen, „Trainer prüfen“**
- 20-W-Ersttest, geführter Test, fester Vergleich/Leistungsstufen sowie eigenständiger Leistungs- und Bluetooth-Test sind aus Backend, Frontend, Installer, CI und Doku entfernt. Die SIM-Streckenlast entfällt in RR-RIDE-2.
- Werkzeuge → Trainer prüfen: suchen, lesend verbinden, Fähigkeiten, Leistungsbereich und 15 s Live-Werte mit Rohflags anzeigen, trennen. Ein Test belegt, dass dabei nie auf den Control Point geschrieben wird.
- Mock-Demo, Diagnosebericht, lesender Modus `ble`, Historie und Laborwerkzeug funktionieren unverändert.
- Alle Software-Prüfungen sind grün, ein MSI ohne die entfernten Programme ist gebaut.

**RR-RIDE-2: Fahrmodus für echte Strecken**
- SIM-Streckenlast (`ble_simulation`) entfernt; gespeicherte Historie bleibt lesbar.
- Lastaufbau mit 5 Nm/s und 20 W/s: 0 → 200 W in etwa 10 s (Fake-Transport-Test).
- Ausrollen unter 20 U/min: 0 W. Der Rampenwert wird 10 s gehalten. Wiederantritt startet bei `min(Wert, 45 Nm × ω)`, danach Neuaufbau ab 0.
- Steigung im Gangmodus auf −10 bis +10 % begrenzt, Kappung sichtbar.
- Nach der Quittung von Start wird der Sollwert erneut gesendet.
- Messwerte: negative Leistung → 0 W mit Warnung. Bit 5 wird nach Gerätemitschnitt übersprungen (offen: Mitschnitt mit „Trainer prüfen“ am KICKR).
- Grenzen 300 W / 45 Nm unverändert. Keine automatische Wiederaufnahme.
- Gerätefahrt durch den Nutzer: Strecke mit Anstieg bis 10 %, Gangwechsel, Ausrollen. Das Ergebnis wird mit Modell und Firmware dokumentiert.

## Entfallen mit ADR 0057: Gangwechsel mit Zwift Click (18. Dezember 2026, ADR 0022)

Umsetzung von VS-01/VS-02 und Lastenheft F19. Grundlage: [Laborbefund](ZWIFT_CLICK_LAB.md), Details: [ADR 0022](adr/0022-zwift-click-gangwechsel.md).

- Trainereinstellungen → „Zwift Click verbinden“: bis zu zwei Teile, je Teil einmal `RideOn`, keine weiteren Schreibbefehle.
- „+“ = ein Gang schwerer, „−“ = ein Gang leichter; gemeinsamer Zustand beider Teile, ein Druck = ein Gang, kein Wiederholen beim Halten.
- Gleiche Gangwahl wie die Bildschirmtasten (nur bereit/laufend, Gang 1–24), Eingabequelle `click`, abgelehnte Drücke im Diagnoseprotokoll.
- Status und Batterie sichtbar, kein automatisches Wiederverbinden, keine Adressen oder Seriennummern im Protokoll.
- Offen: Gerätefahrt durch den Nutzer mit KICKR und Click gleichzeitig, längere Pause, Verbindungsverlust.

## In Arbeit: Automatikgetriebe (18. Dezember 2026, ADR 0023)

Erster Schritt der Bereinigung auf zwei Fahrmodi. Details: [ADR 0023](adr/0023-automatikgetriebe.md).

- Jede Fahrt mit Trainerlast startet in der Automatik. Selbst schalten (Bildschirm, Click) übersteuert sie; nach 15 s ohne Schalten übernimmt die Automatik wieder und springt sofort auf den passenden Gang.
- Ziel ca. 100 W bei 60–90 U/min (geändert, vorher 80–95 U/min); über 90 U/min schwerer, unter 60 leichter, höchstens ein Gang je 1,5 s, kein Schalten unter 20 U/min, beim Anhalten zurück zum Startgang.
- Offen: Gerätefahrt durch den Nutzer; vorausschauendes Schalten; gespeichertes Band; gemeinsames Feld „Fahrmodus“.

## In Arbeit: Aufräumen (18. Dezember 2026)

- Werkzeuge entfernt ([ADR 0024](adr/0024-werkzeuge-entfernt.md)): Menüpunkt, Trainer prüfen, Mock-Trainer-Fenster, Fahrphysik ausprobieren, Testwerkzeuge samt Backend-Endpunkten. Trainerdiagnose unter Einstellungen.
- Automatik übernimmt nach 15 s und wählt sofort den passenden Gang (ADR 0023).
- Ganganzeige groß: Gangnummer 56 px, größere „+“/„−“-Tasten.

## Fahrkomfort (ADR 0023, ADR 0025)

- Automatik nach ca. 100 W, höchstens 90 U/min; frühe Rückkehr in die Automatik über 90 U/min; großer Countdown.
- Hinweisbox über den Messwerten entfernt; Lastinfo rechts unten.
- Einstellungen auf Gewichte, Datensicherung und Diagnose reduziert.
- Start: Trainer suchen, Zwift Click verbinden, Importdialog öffnen; längster Abschnitt, automatische Vorbereitung.
- Trainereinstellungen im Hauptscreen auf eine Statuszeile reduziert; Modusauswahl unter Einstellungen ([ADR 0026](adr/0026-trainerstatus.md)).
- Schaltung wie das eigene Rad: 30 Gänge (26/36/48 × 11–36), Startgang 10 ([ADR 0027](adr/0027-schaltung-30-gaenge.md)).
- Trainingspunkt im unteren Drittel der Live-Karte, Hinweise rechts in 18 px ([ADR 0028](adr/0028-kartenpunkt-und-schriftgroesse.md)).
- Automatik nach Trittfrequenz: Ziel 85 U/min, Schwellen 78/92 U/min, Leistung als Zusatzgröße, vorausschauend bei gegenläufigem Trend ([ADR 0029](adr/0029-automatik-nach-trittfrequenz.md)).
- Bergab: Trittlast bei der Geschwindigkeit des Gangs, schwere Gänge geben Last und Tempo ([ADR 0030](adr/0030-last-bei-gang-geschwindigkeit.md)).
- Logdatei je Programmstart; Automatik: ein Gang pro Schritt, Leistungsuntergrenze 100 W ([ADR 0031](adr/0031-erste-fahrt-automatik-und-logdatei.md)).
- Schnelleres Hochschalten über 100 U/min; Click-Signale im Log; Ursache für fehlende Click-Schaltungen offen ([ADR 0032](adr/0032-schnelleres-hochschalten-click-protokoll.md)).
- Leistungsuntergrenze springt Richtung 100 W; Click sendet ohne zweiten Teil keine Tasten – Hardwaretest offen ([ADR 0033](adr/0033-leistungsuntergrenze-schneller-click-befund.md)).
- Zwift Click: fehlenden Teil im Hintergrund nachverbinden, Hinweis bei einem Teil ([ADR 0034](adr/0034-click-zweiten-teil-nachverbinden.md)).
- Stummen Click-Teil erkennen und neu verbinden; bergab halber Hangabtrieb ([ADR 0035](adr/0035-click-stummer-teil-und-gefaelle.md)).
- Zwift Click: linken Teil alle 40 s neu starten, sonst sperrt er „−“ nach etwa einer Minute ([ADR 0036](adr/0036-click-linker-teil-neustart.md)).
- Offen: Suche nach `0A` hält die Sperre bis zu 8 s und verlängert dann die Neustart-Lücke.
- Automatik schaltet erst unter 70 U/min leichter; Selbst-Schalten hat 10 s Vorrang ([ADR 0037](adr/0037-runterschalten-unter-70-und-10-s.md)).
- Schaltkennlinie nach Last wie beim Schaltgetriebe; Start beim Lostreten ([ADR 0038](adr/0038-schaltkennlinie-und-start-beim-lostreten.md)).
- Version unter „RouteRide“ (#162), Höhenprofil über die volle Breite (#163), fehlgeschlagene Kartenkacheln werden erneut geladen (#164).
- Automatik schaut 40 m auf das GPX-Profil voraus und schaltet vor Anstiegen früher leichter (#165); früher schwerer bei steigender Trittfrequenz und fallender Leistung (#166) ([ADR 0040](adr/0040-schaltvorausschau-und-frueher-hochschalten.md)).
- Livekarte in Fahrtrichtung mit Nordpfeil-Umschalter (#167, [ADR 0039](adr/0039-karte-in-fahrtrichtung.md)).
- Meldung „Ungültiger Zwift-Click-Zustand“: Der neu gestartete linke Teil zählte bis zur RideOn-Antwort doppelt (3 Teile). Jetzt höchstens 2 Teile im API-Schema; die Meldung verschwindet mit dem nächsten gültigen Zustand (#169).
- iPhone-/App-Fernsteuerung, LAN-Modus, Anmeldung und Steuerberechtigung entfernt; Backend-Statuszeile ersetzt durch einen Dialog bei Ausfall (#172, [ADR 0041](adr/0041-nur-lokale-bedienung.md)).
- Gangtasten auf dem Bildschirm entfernt; Automatik-Countdown in der Gangzeile. Ohne Zwift Click schaltet nur die Automatik (#173, [ADR 0041](adr/0041-nur-lokale-bedienung.md)).
- Ø Geschwindigkeit und Ø Leistung seit Trainingsbeginn neben den aktuellen Werten (#175); Zusammenfassung beim Beenden mit Zeit, km, Ø Geschwindigkeit, Höhenmetern und Ø Trittfrequenz, als PDF speicherbar (#176, [ADR 0042](adr/0042-durchschnitte-und-zusammenfassung.md)).
- Zwift Click: weniger Bluetooth-Last – nach dem Neustart direkt neu verbinden statt aktiv suchen, Hintergrundsuche 10–60 s gedrosselt, jeder Scan im Log (#178, [ADR 0043](adr/0043-click-funklast-senken.md)). Probefahrt offen.
- Zwift Click: Neustart des „−“-Teils abschaltbar, Standard aus, nach Fahrtabbruch während des Neuverbindens am 20. Dezember 2026 ([ADR 0047](adr/0047-click-neustart-abschaltbar.md)). Gegentest ohne Click ohne Abbruch (54 min); Probefahrt mit Click offen.
- Automatik: Vorausschau nach Steigung am Ende (8 s Fahrt, 40–150 m), bis zu drei Gänge zurück unter 55 U/min, leichter Gang beim Ausrollen am Berg, Vorausschau im Log (#180, [ADR 0044](adr/0044-vorausschau-anstieg.md)). Probefahrt offen.
- Automatik: 8 s unter 78 U/min einen Gang leichter, keine Bremse über 250 W beim Zurückschalten, Anstiegsregel mit Vorrang und gemerktem Anstieg, Untergrenze 80 % der Leistung der letzten 2 Minuten (#182, [ADR 0045](adr/0045-automatik-anstieg-vorrang.md)). Probefahrt offen. Zurückgestellt: Gangwahl aus dem Lastmodell (#183).
- Fahransicht schlanker: Profil-Bildunterschrift, Regelzeile der Automatik und Trainerzeile „Bluetooth · virtuelle Schaltung mit Trainerlast“ entfernt, Ø-Werte nicht mehr fett (Nutzerwunsch 19. Dezember 2026).
- Geschwindigkeit und Leistung fett, Ø-Werte darunter in derselben Kachel, Zeile darunter etwas tiefer (#188); erwartete Ankunftszeit in Zeile 5 unter der Distanz der Originalfahrt, an das eigene Tempo und den Rest der Originalfahrt angepasst (#189, [ADR 0046](adr/0046-erwartete-ankunftszeit.md)).
- Letzte Fahrt an ihrer Endposition fortsetzen; Distanz, Zeit und Durchschnitte beginnen bei null (Nutzerwunsch 20. Dezember 2026, [ADR 0048](adr/0048-letzte-fahrt-fortsetzen.md)). Probefahrt offen.
- Ortsschild beim Hineinfahren in jeden Ort, 10 s links neben dem Track, nationale Gestaltung, Orte aus OpenStreetMap entlang eines groben Rasters (#194, [ADR 0049](adr/0049-ortsschilder.md)). Probefahrt offen.
- Ortsschilder im Protokoll: geladene Ortsdaten, angezeigte und verpasste Schilder mit Grund in der Logdatei (#219, [ADR 0053](adr/0053-ortsschilder-im-protokoll.md)). Auswertung nach der nächsten Fahrt offen.
- Wegweiser: Ziel der Straße, auf die die Strecke abbiegt, 100 m vor der Kreuzung für 10 s, national gestaltet, aus OSM-`destination`-Tags (#223, [ADR 0055](adr/0055-wegweiser.md)). Probefahrt offen; Rad-/Wanderwegweiser zurückgestellt.
- Ortsschilder und Wegweiser offline: OSM-Daten für Deutschland und Frankreich im MSI, Online-Abruf als Rückfall mit automatischer Wiederholung (#225, [ADR 0056](adr/0056-osm-daten-offline.md)). Offline-Kartenkacheln zurückgestellt.
- KICKR CORE 2 über WLAN mit Suche oder fester IP-Adresse und geführtem ERG-Test (#256, [ADR 0061](adr/0061-kickr-ueber-wlan.md)). Offen: alles mit echtem KICKR, Windows 11 und macOS ([Testliste](KICKR_WLAN.md#testergebnisse)).
- Zwift Click entfernt (#257, [ADR 0057](adr/0057-zwift-click-entfernt.md)).
- Eine Fahrttaste und größere Kernwerte (#258, #260, [ADR 0058](adr/0058-eine-fahrttaste-grosse-kernwerte.md)).
- Zweistufiger Kurvenzoom (#259, [ADR 0059](adr/0059-kurvenzoom.md)). Probefahrt zur Feinabstimmung offen.
- Bildschirm und PC wachhalten (#261, [ADR 0060](adr/0060-bildschirm-wachhalten.md)). Offen: Windows 11 mit Bildschirmschoner, macOS.
- RouteRide heißt FreiRad, mit Logo und Menüpunkt Info; Geschwindigkeit und Leistung getauscht (#274, #275, [ADR 0062](adr/0062-freirad.md)).
