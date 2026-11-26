# RouteRide – Anweisungen für OpenCode

## Verbindliche Grundlagen
Lies vor jeder Aufgabe README.md, docs/LASTENHEFT.md, docs/ARCHITECTURE.md und docs/BACKLOG.md. Bei Widersprüchen oder unklaren Anforderungen Rückfrage stellen; keine eigenmächtige Änderung fachlicher Ziele.

## Arbeitsweise
1. Story-ID und Akzeptanzkriterien identifizieren; betroffene Dateien und geplante Tests nennen.
2. Nur den freigegebenen Umfang bearbeiten. Kleine, überprüfbare Änderungen; bestehende Nutzeränderungen erhalten.
3. Tests für Normal- und Fehlerfälle implementieren, dann Code und Tests ausführen. Ergebnisse und nicht ausführbare Prüfungen transparent nennen.
4. Architekturänderungen als ADR in docs/adr/ vorschlagen; vor wesentlichen Änderungen Freigabe einholen.
5. Keine Commits, Pushes, externen Uploads oder destruktiven Befehle ohne Zustimmung.

## Coding Guidelines
Python mit Typannotationen, async für I/O, Ruff und pytest; TypeScript strict, React-Komponenten klein halten, ESLint/Vitest. Abhängigkeiten begründen und per Lockfile fixieren. Domänenlogik unabhängig von FastAPI, BLE und React. Keine globalen veränderlichen Sessionzustände außerhalb des Session-Managers. Einheiten im Namen (power_w, distance_m), keine magischen Zahlen, keine stillen Fehlerbehandlungen.

## Sicherheit
MockTrainer ist Standard. Reale Hardwaresteuerung nur nach ausdrücklicher Freigabe; keine automatischen BLE-Schreibzugriffe beim Start. Befehlsbestätigung, Timeouts, Grenzwerte, Stop-Verhalten und Controller-Lock testen. Keine automatische Wiederaufnahme. Keine personenbezogenen Daten oder Zugangsdaten protokollieren. XML-Uploads als untrusted behandeln. LAN-Modus nicht standardmäßig aktivieren.

## Tests und Abschluss
Backend: pytest, Ruff; Frontend: Typecheck, ESLint, Vitest; E2E: Playwright mit Mock. Konkrete Befehle nach Einrichtung im README dokumentieren. Für FTMS Binärtestvektoren und Fake-Transport nutzen. Hardwaretests ausschließlich als solche kennzeichnen, mit Modell/Firmware und tatsächlichem Ergebnis. Abschlussbericht: umgesetzte Story, Dateien, Testbefehle/Ergebnisse, offene Punkte, nächste empfohlene Story.
