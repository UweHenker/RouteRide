# RouteRide – Initialer Product Backlog
Version 0.1 | Reihenfolge innerhalb P0 entspricht vorgeschlagener Umsetzung, Hardware-Spike kann parallel erfolgen. Story Points bewusst noch nicht geschätzt.

| ID | Prio | Story / Ergebnis | Abnahmekriterien | Abhängigkeit |
|---|---|---|---|---|
| RR-01 | P0 | Repository und Entwicklungsumgebung | Backend und Frontend starten unter Windows; Health-Endpoint; Tests laufen; Setup dokumentiert | – |
| RR-02 | P0 | Trainerinterface und MockTrainer | Deterministische Telemetrie, Steigungsbefehle und Verbindungsfehler simulierbar; Interface-Tests | 01 |
| RR-03 | P0 | GPX-Import | Gültiger Track importiert; defektes XML, leere Tracks und Größenlimit getestet; fehlende Höhen gemeldet | 01 |
| RR-04 | P0 | Streckenprofil | Distanz, Höhengewinn, geglättete Steigung und Interpolation mit synthetischen Referenzdaten geprüft | 03 |
| RR-05 | P0 | Fahrphysik | Flache Strecke, Anstieg, Gefälle, Stillstand und fehlende Leistung getestet; keine negative Geschwindigkeit | 04 |
| RR-06 | P0 | Trainingszustandsmaschine | Start/Pause/Resume/Stop deterministisch; keine Distanzzunahme bei Pause; Ende am Streckenziel | 02,05 |
| RR-07 | P0 | FTMS-Spike ohne Hardware | BLE-Discovery und Capability-Auswertung; Fake-Transport prüft Opcode 0x11, Flags, Bestätigungen, Timeout | 02 |
| RR-08 | P0 | FTMS-Hardwarevalidierung | Konkrete Firmware dokumentiert; Telemetrie und bestätigte Steigungsbefehle; Stop und Funkabbruch getestet | 07, Hardware |
| RR-09 | P0 | Live-Dashboard | Profil und aktuelle Position, Live-Werte und Datenalter; Start/Pause/Stop; unbekannte Werte sichtbar | 04,06 |
| RR-10 | P0 | Streckenbibliothek | Import, Auswahl, Persistenz nach Neustart, sicheres Löschen; Migrationstest | 03 |
| RR-11 | P0 | Kartenansicht | Streckenlinie und Marker; bei fehlendem Internet bleibt Profil nutzbar; Attribution korrekt | 09 |
| RR-12 | P0 | Tablet/LAN | Authentisierte Bedienung im LAN; ein Steuerclient; zweiter Client lesend; unerlaubte Zugriffe abgewiesen | 09 |
| RR-13 | P0 | MVP-Abnahme | E2E-GPX-Fahrt mit Mock; reale FTMS-Fahrt nach RR-08; Fehlerfälle und Installationsanleitung dokumentiert | 06,08–12 |
| RR-14 | P1 | Trainingshistorie/CSV | Sessions und Messwerte lokal gespeichert; Export mit Einheiten und Zeitstempeln | 13 |
| RR-15 | P1 | Virtueller Partner | Originalfahrt mit gültigen Zeitstempeln entlang Distanz vergleichen; fehlende Zeitdaten melden | 13 |
| RR-16 | P2 | FIT-Import/Export | Referenzdateien einlesen; exportierte FIT-Datei mit unabhängigem Decoder validiert | 14 |
| RR-17 | P2 | ANT+ FE-C | Zweiter Adapter erfüllt denselben Vertrag; Hardwareabnahme getrennt | 13 |
| RR-18 | P2 | Reisefotos | Georeferenzierte lokale Bilder bei Streckenposition anzeigen; keine externen Uploads | 13 |

## Meilensteine
1. Fundament: RR-01/02. Keine Hardware nötig.
2. Simulation: RR-03–06, RR-09–11. Vollständige virtuelle Fahrt im Mock-Modus.
3. Hardware und LAN: RR-07/08/12, sobald Trainer verfügbar.
4. MVP: RR-13. Kein Release ohne dokumentierte Hardwarevalidierung; alternativ klar gekennzeichneter Mock-only-Prototyp.

## Definition of Done
Akzeptanzkriterien erfüllt; Tests grün; Änderungen geprüft; keine Geheimnisse oder personenbezogenen Routendaten eingecheckt; Dokumentation aktualisiert; offene Risiken benannt. Hardwaretests niemals durch Mock-Tests als erledigt deklarieren.
