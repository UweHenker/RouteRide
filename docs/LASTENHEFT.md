# RouteRide – Lastenheft
Version 0.1 | Entwurf zur Freigabe

## 1. Ziel und Rahmen
Der Nutzer fährt zuvor mit Garmin aufgezeichnete Touren auf seinem eigenen Fahrrad mit einem Direct-Drive-Smart-Trainer nach. Der Widerstand folgt dem aktuellen Streckenabschnitt, nicht der ursprünglichen Fahrzeit. Windows 11 hostet die Anwendung; PC und Tablet bedienen sie über den Browser. Keine laufenden Lizenzkosten, kein Pflichtkonto, keine Cloud für das Training. Entwicklung mit OpenCode, Python und TypeScript.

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
| F16 | Eigene georeferenzierte Fotos entlang der Strecke anzeigen | Kann |
| F17 | ANT+ FE-C als alternativen Traineradapter ergänzen | Kann |

## 3. Qualitätsanforderungen
- Q01: Training ohne Internet; Online-Karten optional, Höhenprofil und Streckenlinie stets offline verfügbar.
- Q02: Responsives UI für PC und Tablet; genau eine steuernde Trainingssession, weitere Clients lesend.
- Q03: Keine automatische Wiederaufnahme nach Verbindungsabbruch; explizite Nutzerfreigabe.
- Q04: Telemetriealter sichtbar; fehlende Leistung ist nicht gleich 0 W.
- Q05: Keine Weitergabe persönlicher Routen oder Trainingsdaten ohne Zustimmung.
- Q06: GPX-Upload begrenzen (initial 20 MB), externe XML-Entitäten unterbinden, unplausible Werte erkennen.
- Q07: Automatisierte Tests für GPX, Fahrphysik, Zustandsmaschine und FTMS-Kodierung; Hardwaretests getrennt.
- Q08: Bedienung im LAN nur nach expliziter Freigabe und Authentisierung; keine Internetfreigabe.

## 4. Abnahme des MVP
Eine gültige GPX-Datei lässt sich laden und auf dem MockTrainer vollständig abfahren. Start, Pause, Ende, Profil und Live-Werte funktionieren; eine reale FTMS-Session demonstriert nach Hardwarebeschaffung bestätigte Steigungsbefehle, Telemetrie und kontrolliertes Verhalten bei Unterbrechung. Ein Trainer ohne Simulationsfähigkeit wird klar als inkompatibel gemeldet. PC und Tablet zeigen denselben Trainingszustand.

## 5. Nichtziele
Keine 3D-Spielwelt, kein Multiplayer, keine virtuelle Zwift-Schaltung, keine Cloud-Synchronisation, keine medizinische Trainingsberatung im MVP.

## 6. Offene Entscheidungen
Konkreter Trainer und Firmware, Kartenanbieter/Offline-Kartenlizenz, physikalische Parameter und Grenzwerte sind zu validieren. Wahoo KICKR CORE 2 ist Kandidat, nicht getestete Referenzhardware. FIT und ANT+ sind spätere Ausbaustufen.
