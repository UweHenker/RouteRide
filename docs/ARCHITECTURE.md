# RouteRide – Architektur
Version 0.1 | Architekturentwurf

## 1. Systemkontext
Windows-PC hostet FastAPI, SQLite und BLE-Kommunikation. React/TypeScript läuft im Browser (PC oder Tablet). Kein Bluetooth-Zugriff im Browser erforderlich. REST für Kommandos, WebSocket für Live-Zustand. Im Produktivbetrieb Frontend und API unter derselben Origin.

## 2. Repository
```text
RouteRide/
  README.md
  AGENTS.md
  docs/{LASTENHEFT,ARCHITECTURE,BACKLOG}.md
  docs/adr/
  backend/
    pyproject.toml
    routeride/{api,domain,application,adapters,persistence}/
    tests/
  frontend/
    src/{components,features,api}/
    tests/
  fixtures/
```

## 3. Komponenten
- Route Engine: GPX parsen (sicherer XML-Parser), Tracksegmente erhalten, geodätische Distanz berechnen, Höhenprofil glätten (initial 50 m Fenster), Streckenposition interpolieren. Keine künstliche Verbindung getrennter Segmente ohne Zustimmung.
- Physics Engine: deterministische, isolierte Berechnung; Gesamtmasse, Steigung, Luftdichte, CdA, Crr, Wind und Wirkungsgrad als Parameter.
- Training Engine: alleiniger Besitzer des Trainingszustands und der Trainerkommandos; monotone Uhr, kontrollierter Takt (initial 1 Hz), Ereignisprotokoll.
- Trainer Adapter: asynchrone Abstraktion mit discover, connect, capabilities, telemetry stream, set_simulation, stop, disconnect. MockTrainer deterministisch, FTMSTrainer über Bleak, später FE-C.
- Persistence: SQLite mit Migrationen, Transaktionen und Repository-Interfaces; keine BLE-Aufrufe in DB-Transaktionen.
- Frontend: Karte (Leaflet), Höhenprofil, Live-Daten, Trainerkonfiguration, Sessionsteuerung. Keine eigenständige Fahrphysik im UI.

## 4. FTMS-Vertrag
Service 0x1826; Feature 0x2ACC; Indoor Bike Data 0x2AD2; Control Point 0x2AD9; Status 0x2ADA. Vor Steuerung Service und Feature-Bits prüfen, Indications abonnieren und Request Control (0x00) bestätigen lassen. Start (0x07), sofern unterstützt/erforderlich. Simulation (0x11): little-endian Wind int16 (0.001 m/s), Grade int16 (0.01 %), Crr uint8 (0.0001), Windwiderstandskoeffizient uint8 (0.01 kg/m). Beispiel 5 %, Wind 0, Crr .004, Windkoeffizient .30: `11 00 00 F4 01 28 1E`. Nur einen ausstehenden Control-Point-Befehl zulassen; Antwort 0x80 mit Originalopcode und Resultcode prüfen. Timeout oder Ablehnung führt in sicheren Zustand. Telemetrie anhand Flags dekodieren; optionale Felder nullable. Keine Herstellererweiterung voraussetzen. Protokoll und konkrete Gerätefähigkeiten vor Hardwarefreigabe anhand Spezifikation prüfen.

## 5. Zustandsmaschine und Sicherheit
DISCONNECTED → CONNECTING → READY → RUNNING ↔ PAUSED → FINISHED. Fehler aus jedem aktiven Zustand → FAULT. Nur explizite Nutzeraktion erlaubt Neustart. Bei Pause/Fehler keine weiteren Steigungskommandos, nach Möglichkeit bestätigten Stop/Pause senden und Steuerung freigeben. Bei verlorenem Funklink ist ein Stop nicht garantiert: Warnung zum Anhalten anzeigen; tatsächliches Trainerverhalten separat testen. Initial Telemetrie-Timeout 5 s, Befehls-Timeout 3 s, Steigung begrenzen auf konfigurierbare Geräte-/Nutzergrenzen; initial ±10 % und Änderung max. 2 Prozentpunkte/s (zu validieren). Keine abrupten Lastwechsel. Ein Controller-Lock verhindert konkurrierende Steuerbefehle.

## 6. Fahrphysik
Mit v in m/s, Steigungswinkel theta = atan(grade/100):

`F = m*g*sin(theta) + Crr*m*g*cos(theta) + 0.5*rho*CdA*(v+w)*abs(v+w)`

`m_eff * dv/dt = F_drive - F`, bei Fahrt `F_drive = eta*P/v`. Für v nahe 0 regularisieren und Antriebskraft begrenzen. Numerisch in kleinen Subschritten integrieren, Geschwindigkeit nicht negativ werden lassen, Distanz aus v integrieren. Bergab kann die virtuelle Geschwindigkeit ohne Pedalieren steigen. Keine reale Schwungradgeschwindigkeit als Streckenfortschritt verwenden. Bei fehlenden Leistungswerten nicht weiter integrieren. Modellannahmen dokumentieren; Trainer-interne Simulation kann abweichen. Steigungsfaktor verändert zunächst nur physische Trainerlast, nicht die virtuelle Topografie.

## 7. API-Entwurf
| Methode | Pfad | Zweck |
|---|---|---|
| GET | /api/v1/health | Status |
| POST | /api/v1/routes | GPX importieren |
| GET | /api/v1/routes | Bibliothek |
| GET | /api/v1/routes/{id} | Profil und Geometrie |
| DELETE | /api/v1/routes/{id} | Route löschen |
| GET | /api/v1/trainers | Discovery/Adapterliste |
| POST | /api/v1/trainer/connect | Trainer verbinden |
| POST | /api/v1/trainer/disconnect | Trennen |
| POST | /api/v1/sessions | Session anlegen |
| POST | /api/v1/sessions/{id}/actions | Start/Pause/Resume/Stop |
| GET | /api/v1/sessions/{id} | Zustand |
| WS | /api/v1/live | Versionierte Telemetrie und Zustandsereignisse |

Fehler mit stabilem Fehlercode und Beschreibung; ungültige Zustandsübergänge HTTP 409. SI-Einheiten intern, UTC-Zeitstempel plus monotone Zeit für Integration. Pydantic-Schemas als Vertrag, TypeScript-Typen daraus ableiten.

## 8. Datenmodell
Route(id, name, source_hash, distance_m, ascent_m, created_at); RoutePoint(route_id, segment, seq, lat, lon, elevation_m, distance_m, original_time); Session(id, route_id, trainer_type, settings_snapshot, state, started_at, ended_at); Sample(session_id, elapsed_ms, distance_m, power_w, cadence_rpm, virtual_speed_mps, grade_pct). Messwerte nullable. Löschregeln explizit; Trainingshistorie nicht unbeabsichtigt löschen.

## 9. Betrieb und Tests
Standardmäßig localhost; Tablet-Modus explizit mit Authentisierung, restriktiver Firewall, Origin-Prüfung und abgesicherter LAN-Verbindung. Keine öffentliche Portweiterleitung. Keine Geheimnisse in Git. pytest für Domäne/Adapter, Vitest für UI, Playwright für E2E mit MockTrainer. Fake-BLE-Transport für Binärtelegramme, Timeouts, fehlerhafte Antworten. Windows-Hardwaretest mit konkretem Trainer und Firmware separat protokollieren. Karten-Caching nur im Rahmen der Anbieterbedingungen.

## 10. Technische Referenzen
- https://www.bluetooth.com/specifications/specs/fitness-machine-service-1-0-1/
- https://bleak.readthedocs.io/
- https://fastapi.tiangolo.com/
- https://leafletjs.com/
- https://developer.garmin.com/fit/overview/
- https://opencode.ai/docs/
