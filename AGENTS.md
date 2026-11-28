# RouteRide – Entwicklungsanweisungen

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
MockTrainer ist Standard. Reale Hardwaresteuerung nur nach ausdrücklicher Freigabe; keine automatischen BLE-Schreibzugriffe beim Start. Befehlsbestätigung, Timeouts, Grenzwerte, Stop-Verhalten und Controller-Lock testen. Keine automatische Wiederaufnahme. Keine personenbezogenen Daten oder Zugangsdaten protokollieren. XML-Uploads als untrusted behandeln. LAN-Modus nicht standardmäßig aktivieren.

## Tests und Abschluss
Backend: pytest, Ruff; Frontend: Typecheck, ESLint, Vitest; E2E: Playwright mit Mock. Konkrete Befehle nach Einrichtung im README dokumentieren. Für FTMS Binärtestvektoren und Fake-Transport nutzen. Hardwaretests ausschließlich als solche kennzeichnen, mit Modell/Firmware und tatsächlichem Ergebnis. Abschlussbericht: umgesetzte Story, Dateien, Testbefehle/Ergebnisse, offene Punkte, nächste empfohlene Story.

## Zielhardware und virtuelle Schaltung (v0.2)
Wahoo KICKR CORE 2 mit Zwift Cog und Click. Keine bestätigte Hardwarekompatibilität behaupten. FTMS hat keinen standardisierten Gangbefehl. Gearbox, ShiftInput und LoadStrategy getrennt implementieren; TrainingEngine bleibt alleiniger Schreiber. Keine proprietären Kommandos oder fremden Code ohne dokumentierte Protokoll-/Lizenzprüfung und Freigabe. Click-Version zunächst identifizieren; UI-Gangwahl unabhängig implementieren. Bei fehlender Kadenz, unklaren Gerätegrenzen oder unbestätigter Steuerung keine reale Laststrategie freigeben. Keine automatische Gangänderung nach Reconnect. Hardwaretests mit niedriger Last und expliziter Nutzerfreigabe. Aktueller Auftrag ist #63: drei Hauptdistanzen mit einer, Abstand mit zwei Nachkommastellen; regelbare Mock-Leistung/Kadenz über bestehenden Engine-/REST-/Live-Pfad. Keine künstliche Frische, keine Auto-Wiederaufnahme, nur tatsächlicher MockTrainer; Controller-/Pausen-/Enderegeln und Rohdaten-/Exportgenauigkeit erhalten. Karte und Höhenprofil sind vom Nutzer positiv bewertet und bleiben erhalten. Keine reale Steuerung; Hardware-MVP bleibt bis RR-08/VS-04 Phase B offen. Automatische OSM-Karten, initialer 500-m-Maßstab, kräftige Trendpfeile und Zoom-Erhalt aus #59 sowie lesende BLE-Telemetrie bleiben erhalten. Oberfläche #51 bleibt erhalten. Training Grün/Rot bei Vor-/Rückstand, Original Gelb, Gleichstand/fehlender Vergleich neutral. Getrennte Einstellungen, Speichercheckpoints und kontrolliertes Ende bleiben erhalten. RR-14 ist umgesetzt. Asynchroner begrenzter Recorder, Daten-/Settings-Erhalt bei Schema-4-Migration, Fehler sichtbar, keine automatische Wiederaufnahme. RR-CONFIG und VS-04 Phase A sind umgesetzt. Feste Settings je Session, Schema-Upgrade mit Datenerhalt, getrennte Feature-PRs; reale Phase B bleibt offen. LAN nur explizit mit HTTPS/Auth/Controller-Lease. Gangabhängige Sollwerte ausschließlich im expliziten Mockmodus; VS-04 Phase B/RR-08 bleiben separat. Original-GPX-Zeitstempel und synchronisierte Trainingskarte/-profil erhalten. Implementierung und Qualitätssicherung durch ChatGPT ohne OpenCode. Nach Freigabe Hardware-Spike RR-07/08 sowie VS-01/02 vorziehen. Keine Änderung der Python-/Node-Baseline ohne Freigabe.
