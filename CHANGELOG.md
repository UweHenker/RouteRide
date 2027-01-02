# Änderungsprotokoll

Alle nennenswerten Änderungen an Rando (bis 2.2.2: RouteRide). Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), Versionen nach [Semantic Versioning](https://semver.org/lang/de/). Ablauf einer Veröffentlichung: [docs/RELEASE.md](docs/RELEASE.md).

## [Unveröffentlicht]

### Oberfläche

- Die App heißt jetzt **Rando** und hat ein neues Logo. Strecken, Trainingshistorie und Einstellungen bleiben beim Update erhalten; der Datenordner behält seinen alten Namen (#274).
- Neuer Menüpunkt **Info** mit Version, Idee der App und Herkunft des Namens (#274).
- Geschwindigkeit und Leistung haben im Dashboard die Plätze getauscht (#275).

### Installation

- Das Update ersetzt RouteRide. Im Startmenü stehen **Rando** und **Rando ERG-Test**; eine angeheftete Verknüpfung in der Taskleiste bitte neu anlegen (#274).

## [2.2.2] – 2026-12-30

### Oberfläche

- Die Karte im dunklen Design ist deutlich heller: wie die helle Karte, aber mit etwa halber Helligkeit. Die Reststrecke ist dort fast weiß.
- Keine feinen Gitterlinien mehr an den Grenzen der Kartenkacheln.

## [2.2.1] – 2026-12-30

### Oberfläche

- Wird der Trainer nicht gefunden, rät RouteRide, kurz anzutreten und die Wahoo-App zu schließen (#256).
- Unten rechts steht bei geladener Strecke der nächste Schritt statt „Streckendatei über das Menü auswählen“ (#256).

### Entwicklung und Build

- Protokoll der Trainersuche: Zahl aller gehörten Bluetooth-Geräte und aller Antworten aus dem Heimnetz, ohne Namen und Adressen (#256).
- Entwicklungswerkzeug `minimatch` auf 11.0.31 angehoben ([GHSA-p9q2-3w37-w9wr](https://github.com/advisories/GHSA-p9q2-3w37-w9wr)); die ausgelieferte App enthält es nicht.

## [2.2.0] – 2026-12-29

### Fahren

- Die MSI enthält den geführten ERG-Test (100–150–200–150 W) als „RouteRide ERG-Test“ im Startmenü. Er fragt nach WLAN oder Bluetooth, startet nur bei beendetem RouteRide und legt sein Protokoll in den Logordner (#256).

## [2.1.1] – 2026-12-29

### Oberfläche

- Bricht das WLAN zum KICKR ab, nachdem die Seite während der Fahrt neu geladen wurde, verdeckt der Importdialog nicht mehr die Warnung „Nicht weitertreten“ und „Neu verbinden und weiterfahren“. Das gilt für jede Fahrt im Fehlerzustand (#256).

### Entwicklung und Build

- Browser-Tests warten auf den echten Zustand statt auf Glück bei der Reihenfolge und vertragen eine kurz gesperrte Datenbankdatei (bis 10 s, #232), wie sie auf den Windows-Testrechnern vorkommt.

## [2.1.0] – 2026-12-29

### Fahren

- Neu: KICKR CORE 2 über WLAN statt Bluetooth, mit Suche im Heimnetz oder fester IP-Adresse (Einstellungen → Trainer). Bisher nur gegen einen simulierten Trainer getestet; Bluetooth bleibt der Standard (#256).
- Nach einem WLAN-Abbruch verbindet „Neu verbinden und weiterfahren“ den KICKR auf Wunsch neu, auch unter neuer IP-Adresse, und bereitet die Fahrt ab der Abbruchstelle vor; weiter geht es erst durch Antreten oder Start (#256).
- Bildschirm und PC bleiben während einer laufenden oder pausierten Fahrt wach (#261).
- Der Zwift Click ist entfernt. Geschaltet wird durch die Automatik; Zwift Cog, 30 Gänge und Trainerlast sind unverändert (#257).
- „Letzte Fahrt fortsetzen“ behält den bisherigen Fortsetzungspunkt, wenn eine vorbereitete Simulation vor dem Start abgebrochen wird (#246).

### Oberfläche

- Eine Taste für Start, Pause und Fortsetzen an fester Stelle: grün zum Fahren, gelb zum Pausieren (#258).
- Die Karte zoomt vor engen Kurven in zwei Stufen heran und danach zurück; abschaltbar unter Einstellungen → Karte (#259).
- Größere Zahlen in der ersten Zeile des Dashboards; „berechnet“ und „geschätzt“ entfallen dort (#260).

### Entwicklung und Build

- Geführter ERG-Test 100–150–200–150 W über WLAN oder Bluetooth: `scripts/kickr_lab/erg_test.py` (#256).

## [2.0.0] – 2026-12-28

### Fahren

- Stop wartet nicht mehr, wenn gerade eine andere Anfrage läuft, zum Beispiel das Verbinden des Zwift Click (#242).

### Entwicklung und Build

- Release-Workflow: Ein beim Anlegen des Tags schon erstelltes GitHub-Release wird übernommen (MSI und Prüfsumme angehängt, Titel und Text aus dem Änderungsprotokoll) statt mit „existiert bereits“ abzubrechen (#240).

## [1.4.2] – 2026-12-23

### Oberfläche

- Zwift Click als Statuschip oben rechts neben dem Trainer: kurzer Zustand mit Farbpunkt, Teile und Batterie; ein Klick verbindet, die vollständige Meldung steht im Tooltip. Der Block mit Knopf und rotem Meldungskasten im Hauptscreen entfällt (#239).
- Vergleichskarte: Gefahrene Distanz, Ø Tempo und geschätzte Leistung der Originalfahrt stehen doppelt so groß (40 px auf breiter Karte); auf schmaler Karte so groß, dass „Unbekannt“ in eine Zeile passt (#237).

## [1.4.1] – 2026-12-22

### Aufzeichnung und Speicher

- Kurze Sperren der lokalen Datenbank (zum Beispiel durch einen Virenscanner) führen nicht mehr zu „Streckenbibliothek vorübergehend nicht verfügbar“ oder zum Abbruch der Aufzeichnung: RouteRide wartet bis zu 10 s statt 3 s auf die Sperre (#232).

### Oberfläche

- Leistung, Ø Leistung, Trittfrequenz und Höhe stehen in den Kacheln ohne Nachkommastelle; Geschwindigkeit und Steigung behalten eine.
- Vergleichslinie: Die Strecke zwischen „Original“ und „Du“ ist bei Vorsprung grün wie der Punkt „Du“, bei Rückstand rot wie der Trainingspunkt auf Karte und Profil.

### Entwicklung und Build

- Der Workflow „OSM-Daten“ läuft zusätzlich auf `main` (bei Datenänderungen und monatlich), damit PR-Branches den Zwischenspeicher nutzen und Test-MSIs nicht bei jedem neuen Branch von Geofabrik abhängen (#234).

## [1.4.0] – 2026-12-22

### Fahren

- Simulation ohne Trainer: Checkbox „Simulation ohne Trainer“ in der Steuerleiste; Start fährt die geladene Strecke mit einem virtuellen Fahrer im Zeitraffer 1×/2×/5×/10× ab, auch während der Fahrt umschaltbar. Simulationen werden nicht in der Historie gespeichert (#216, ADR 0052).
- Simulation schaltet mit der Automatik; die Trittfrequenz des virtuellen Fahrers folgt aus Tempo und Gang statt fest 80 U/min (#216, ADR 0052 Nachtrag).
- „Letzte Fahrt fortsetzen“ setzt auch nach einer Simulation an deren Endposition an; gemerkt werden nur Strecke und Endposition, kein Historieneintrag (#227).

### Ortsschilder und Wegweiser

- Wegweiser: 100 m vor einer Kreuzung zeigt die Livekarte 10 s lang das Ziel der Straße, auf die die Strecke abbiegt, mit Pfeil und Straßennummer. In Deutschland gelb, an Autobahnen blau. Daten aus OpenStreetMap, soweit erfasst; Protokoll als `signpost_*` (#223, ADR 0055).
- Ortsschilder und Wegweiser für Deutschland und Frankreich ohne Internet: Die OpenStreetMap-Daten werden mit dem MSI installiert (© OpenStreetMap-Mitwirkende, ODbL). Andere Strecken fragen weiter die Overpass-Server (#225, ADR 0056).
- Scheitert der Abruf beim Ortsdienst, lädt RouteRide selbst erneut: nach 30 s, 1 min, 2 min, danach alle 5 min (#225).

### Oberfläche

- Schlankere Typografie mit Inter: Werte halbfett, Kachelüberschriften mittel, Einheiten und Zusatzinfos normal; die Schrift wird mit RouteRide ausgeliefert und funktioniert offline (#229).
- Vergleichskarte: Auf breiten Bildschirmen stehen die drei Werte unter dem Abstand ohne Zeilenumbruch in der Überschrift nebeneinander.

### Diagnose

- Ortsschilder im Protokoll: Die Logdatei nennt geladene Ortsdaten mit den erwarteten Ortseinfahrten, jedes angezeigte Schild und jede Einfahrt ohne Schild mit Grund (Positionssprung, veraltete Livedaten, Ortsdaten zu spät). Ohne Ortsnamen und Koordinaten (#219, ADR 0053).

### Entwicklung und Build

- Node.js 24 LTS ab 24.24.0 ersetzt Node.js 22 als Baseline für Entwicklung, Desktopstart aus dem Projektordner und MSI-Build; Node.js 26 ab 26.8.1 bleibt freigegeben. Das MSI-Programm braucht weiterhin kein Node.js (#221, ADR 0054).
- GitHub Actions auf Versionen mit Node-24-Laufzeit: `checkout@v7`, `setup-python@v7`, `setup-node@v7`, `setup-dotnet@v6`, `upload-artifact@v7`, `download-artifact@v8` (#221).
- Start- und Installationsprüfung fahren zusätzlich eine kurze Strecke mit dem MockTrainer (#221).
- Neuer Workflow „OSM-Daten“ baut die Offline-Daten monatlich aus den Geofabrik-Auszügen mit `osmium` (#225).

## [1.3.0] – 2026-12-21

### Oberfläche

- Performance Cockpit mit hellem und dunklem Design, Kartenfokus, Streckenkarte mit Fortschritt, Vergleich mit Abstand in Metern und schematischer Linie, Live-Kacheln mit Herkunft der Werte, Getriebekarte und Steuerleiste am unteren Rand (#202–#208, ADR 0051).
- Höhenprofil mit Umschaltung „Gesamt“/„Nächste 1 km“, markierten Anstiegen und Steigung der nächsten 250 m; gefahrener Teil auf Karte und Profil hervorgehoben (#205).

### Fahren

- Erwartete Ankunft rechnet nur mit der Bewegungszeit der Originalfahrt; Stopps unterwegs verfälschen sie nicht mehr (#209, ADR 0046 Nachtrag).

### Ortsdaten und Zwift Click

- Ortsdaten: Zwischenspeicher vor der Sperre, Sperre je Abfrage, Treffer erneuern die Dateizeit; `maps.mail.ru` aus der Standardliste entfernt (#210, ADR 0050 Nachtrag).
- Zwift Click: Neustart-Schalter und „Verbinden“ warten nicht mehr auf einen laufenden Scan (#211, ADR 0047 Nachtrag).

### Entwicklung

- `frontend/tsconfig.tsbuildinfo` entfernt und ignoriert (#212).

## [1.2.0] – 2026-12-20

### Fahren

- „Letzte Fahrt fortsetzen“ auch nach Fahrten aus einer direkt geöffneten GPX-Datei; die Datei wird dafür in der Bibliothek abgelegt (#199, ADR 0048 Nachtrag).
- Ortsschilder: Ortsdaten über das Backend mit Ausweichservern und Zwischenspeicher auf der Platte; der Hinweis nennt bei einem Fehler den Grund je Server (ADR 0050).

## [1.1.0] – 2026-12-20

### Fahren

- Ortsschild beim Hineinfahren in einen Ort: 10 s links neben dem Track, in Deutschland gelb mit schwarzem Rand; Orte aus OpenStreetMap (#194, ADR 0049).
- Trainerlast-Text (Streckenmodell, Sollwert, Lasthinweise) rechts unten entfernt (#198).

## [1.0.0] – 2026-12-20

Erste veröffentlichte Version. Windows 11 x64, Installation per MSI. Getestet mit Wahoo KICKR CORE 2, Zwift Cog und Zwift Click in eigenen Probefahrten; eine allgemeine Hardwarekompatibilität wird nicht zugesichert.

### Strecken

- GPX- und FIT-Dateien einlesen, prüfen und in der lokalen Streckenbibliothek speichern.
- Streckenprofil mit Distanz, Höhengewinn, geglätteter Höhenkurve und Steigung.
- OpenStreetMap-Karte mit 500-m-Startmaßstab; fehlgeschlagene Kacheln werden erneut geladen.

### Fahren

- Fahrt auf einer eigenen Strecke gegen die Originalfahrt aus den GPX-Zeitstempeln: Trainingspunkt grün/rot, Originalfahrt gelb, Abstand mit Trendpfeil.
- Livekarte in Fahrtrichtung mit Nordpfeil-Umschalter, Höhenprofil über die volle Breite.
- Fahransicht für 1920 × 1080 mit Geschwindigkeit, Leistung, Trittfrequenz, Steigung, Höhe und Herzfrequenz; Ø Geschwindigkeit und Ø Leistung live.
- Start beim Lostreten, Pause und kontrolliertes Ende; frische 0 U/min gelten als Ausrollen.
- Click: Neustart des „−“-Teils abschaltbar, Standard aus (#187, ADR 0047).
- Fahransicht: Hauptwerte fett, Ø darunter, erwartete Ankunftszeit (#188, #189, #190).
- Letzte Fahrt fortsetzen.

### Trainer und Schaltung

- Wahoo KICKR über Bluetooth FTMS: Suche, Schnellstart, Verbindungsdiagnose und erneuter Verbindungsversuch.
- Streckenlast aus Steigung, Gewicht, Rollwiderstand und Steigungsfaktor mit sichtbaren Grenzen.
- 24 virtuelle Gänge; Schalten mit dem Zwift Click bei reduzierter Funklast.
- Automatikgetriebe nach Trittfrequenz als Standard, mit Vorausschau auf Anstiege aus dem GPX-Profil, Untergrenze nach Fahrleistung; manuelles Schalten übersteuert die Automatik vorübergehend.

### Auswertung und Daten

- Trainingshistorie mit Leistungs-, Trittfrequenz-, Geschwindigkeits- und Pulsverlauf.
- Trainingsbilanz aus den vollständigen Rohwerten, Zusammenfassung als PDF.
- Export als CSV und FIT-Activity.
- Sicherung und Wiederherstellung der Trainingsdaten; Datenerhalt bei Schema-Upgrades.

### Installation

- Windows-MSI mit eingebettetem Python, Ordnerwahl, Reparatur und Deinstallation; Start per Doppelklick.
- Programmversion unten links und in den Diagnosedateien.
- Nur lokale Bedienung auf dem eigenen PC (ADR 0041); Fernsteuerung per iPhone/LAN entfernt.

[1.0.0]: https://github.com/UweHenker/routeride/releases/tag/v1.0.0
