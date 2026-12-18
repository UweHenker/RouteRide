# RouteRide – Lastenheft
Version 0.2 | Entwurf zur Freigabe

## 1. Ziel und Rahmen
Der Nutzer fährt zuvor mit Garmin aufgezeichnete Touren auf seinem eigenen Fahrrad mit einem Wahoo KICKR CORE 2 mit Zwift Cog und Click nach. Der Widerstand folgt dem aktuellen Streckenabschnitt, nicht der ursprünglichen Fahrzeit. Windows 11 hostet die Anwendung; PC und Tablet bedienen sie über den Browser. Keine laufenden Lizenzkosten, kein Pflichtkonto, keine Cloud für das Training. Entwicklung und Qualitätssicherung durch ChatGPT, mit Python und TypeScript; Planung und Arbeitsprotokoll in GitHub.

## 2. Funktionale Anforderungen
| ID | Anforderung | Priorität |
|---|---|---|
| F01 | GPX 1.1 importieren, Tracksegmente, Koordinaten und Höhen einlesen; Fehler verständlich melden | Muss |
| F02 | Distanz, Höhengewinn und geglättetes Höhenprofil berechnen; fehlende Höhen nicht stillschweigend erfinden | Muss |
| F03 | Streckenbibliothek lokal speichern, auswählen und löschen | Muss |
| F04 | MockTrainer ohne Hardware bereitstellen | Muss |
| F05 | BLE-Trainer suchen, auswählen, verbinden und Fähigkeiten anzeigen | Muss |
| F06 | Leistung, Geschwindigkeit und Trittfrequenz lesen, sofern verfügbar; fehlende Werte als unbekannt anzeigen | Muss |
| F07 | FTMS-Simulationsparameter entsprechend Streckensteigung setzen; Trainerbestätigung prüfen | Muss |
| F08 | Virtuellen Streckenfortschritt aus Fahrphysik und Leistung ermitteln | Muss |
| F09 | Training starten, pausieren, fortsetzen und beenden | Muss |
| F10 | Kartenposition, Höhenprofil, Steigung, Distanz, Restdistanz und Live-Messwerte anzeigen | Muss |
| F11 | Fahrer- und Fahrradmasse, Rollwiderstand und Steigungsfaktor konfigurieren | Muss |
| F12 | Training bei Verbindungsverlust oder veralteter Telemetrie sicher pausieren | Muss |
| F13 | Training lokal speichern und als CSV exportieren | Soll |
| F14 | Originalfahrt als virtuellen Partner anhand Zeit-/Distanzprofil vergleichen | Soll |
| F15 | Garmin FIT importieren und absolvierte Fahrten als FIT exportieren | Kann |
| F17 | ANT+ FE-C als alternativen Traineradapter ergänzen | Kann |
| F18 | Virtuelle Gangwahl mit 24 konfigurierbaren Stufen, Anzeige und Gangwechsel über PC/Tablet | Muss |
| F19 | Zwift Click erkennen und Gangwechsel auslösen, sofern konkrete Generation/Firmware kompatibel (umgesetzt mit [ADR 0022](adr/0022-zwift-click-gangwechsel.md), geprüft mit Firmware 1.2.0) | Soll |
| F20 | Gangabhängige Laststeuerung mit Cog; Streckentopografie unverändert lassen | Muss |

## 3. Qualitätsanforderungen
- Q01: Training ohne Internet; Höhenprofil und Streckenlinie stets offline verfügbar. Auf ausdrücklichen Nutzerauftrag #59 werden OSM-Straßenkacheln automatisch geladen, soweit verfügbar und für die Koordinaten geeignet. Neue Karten starten mit 500 m in der Maßstabsleiste.
- Q02: Responsives UI für PC und Tablet; genau eine steuernde Trainingssession, weitere Clients lesend.
- Q03: Keine automatische Wiederaufnahme nach Verbindungsabbruch; explizite Nutzerfreigabe.
- Q04: Telemetriealter sichtbar; fehlende Leistung ist nicht gleich 0 W.
- Q05: Keine Weitergabe persönlicher Routen oder Trainingsdaten ohne Zustimmung.
- Q06: GPX-Upload begrenzen (initial 20 MB), externe XML-Entitäten unterbinden, unplausible Werte erkennen.
- Q07: Automatisierte Tests für GPX, Fahrphysik, Zustandsmaschine und FTMS-Kodierung; Hardwaretests getrennt.
- Q08: Bedienung im LAN nur nach expliziter Freigabe und Authentisierung; keine Internetfreigabe.

## 4. Abnahme des MVP
Eine gültige GPX-Datei lässt sich laden und auf dem MockTrainer vollständig abfahren. Start, Pause, Ende, Profil und Live-Werte funktionieren; eine reale FTMS-Session demonstriert nach Hardwarebeschaffung bestätigte Steigungsbefehle, Telemetrie und kontrolliertes Verhalten bei Unterbrechung. Ein Trainer ohne Simulationsfähigkeit wird klar als inkompatibel gemeldet. PC und Tablet zeigen denselben Trainingszustand. Cog-Betrieb: Gangwechsel über UI sind ohne Zwift-Konto möglich, Lastwechsel kontrolliert und reproduzierbar; Click gesondert validieren. Ohne funktionsfähige virtuelle Schaltung kein Cog-MVP; alternative Abnahme mit passender Kassette nur nach Nutzerfreigabe.

## 5. Nichtziele
Keine 3D-Spielwelt, kein Multiplayer, keine zwingende Nachbildung proprietärer Zwift-Protokolle, keine Cloud-Synchronisation, keine medizinische Trainingsberatung im MVP.

## 6. Offene Entscheidungen
Click-Generation, Firmware und unterstützte Steuerungsmodi, Kartenanbieter/Offline-Kartenlizenz, physikalische Parameter und Grenzwerte sind zu validieren. Wahoo KICKR CORE 2 mit Cog und Click ist festgelegte, noch nicht getestete Referenzhardware. Eine passende 10-fach-Kassette bleibt eine optionale mechanische Alternative. FIT und ANT+ sind spätere Ausbaustufen.

## 7. Virtuelle Schaltung – ergänzende Qualitätsanforderungen
- Q09: Gangwechsel nur innerhalb des konfigurierten Bereichs; keine abrupten Lastsprünge, auch bei Mehrfachbetätigung.
- Q10: Click-Verlust anzeigen; UI-Gangwahl bleibt verfügbar, sofern Trainerverbindung und Trainingszustand gültig sind. Kein automatischer Gangwechsel bei Wiederverbindung.
- Q11: Keine Abhängigkeit von und keine Zugangsdaten für Zwift; externe Bibliotheken und Protokollkompatibilität vor Integration prüfen.


### Konkretisierung VS-04 vom 6. Dezember 2026
Gangabhängige reale Trainerlast wird als ausdrücklich gewählter FTMS-Leistungsmodus umgesetzt. Strecke, virtuelles Getriebe und Kadenz bestimmen den begrenzten Sollwert. Topografie und virtuelle Fahrphysik bleiben unverändert. Fähigkeiten und Leistungsraster müssen gelesen werden. Keine automatische Steuerübernahme beim Programmstart, keine automatische Wiederaufnahme. Niedrige Softwaregrenzen und physische Geräteabnahme nach [ADR 0015](adr/0015-ftms-gear-load.md).

### Nutzerpräzisierung #130

Normale gangabhängige FTMS-Streckenlast bis 300 W / 45 Nm, Steigung −10 bis +10 %, Lastaufbau 20 W/s und Halten der Last bis 10 s beim Ausrollen (ADR 0021); die SIM-Streckenlast ist entfernt; die früheren getrennten Testfunktionen (20-W-Ersttest, stationärer Vergleich, Testbelege) sind mit ADR 0021 entfallen. Zum Prüfen dient das rein lesende „Trainer prüfen“.
