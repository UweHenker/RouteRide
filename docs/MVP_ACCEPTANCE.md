# RR-13 – Software-Abnahme und offene Hardware-Abnahme

Issue [#14](https://github.com/UweHenker/RouteRide/issues/14), Stand 28.11.2026.
Dieses Arbeitspaket prüft den bestehenden Mock-Prototyp als zusammenhängende Anwendung.
Die vollständige MVP-Abnahme bleibt bis zur realen FTMS-/Cog-Validierung offen.
Mock-Lastwerte und bestätigter Mock-Stop belegen keine physische Trainerwirkung.

## Reproduzierbare Software-Abnahme

Python 3.12 und Node 22 gemäß [Installation](../README.md) verwenden. Alle Tests benutzen
temporäre Datenbanken und synthetische GPX-Daten; die persönliche Bibliothek bleibt erhalten.
Kein Test sucht Bluetooth-Geräte oder steuert Hardware. OSM-Kacheln werden im Browser
durch lokale Testantworten ersetzt; die Anwendung selbst lädt OSM weiterhin automatisch.

Backend, im Verzeichnis `backend`:

```powershell
# Windows
..\.venv\Scripts\python.exe -m pytest -q tests/test_mvp_acceptance.py
```

```sh
# Mac
../.venv/bin/python -m pytest -q tests/test_mvp_acceptance.py
```

Browser, im Verzeichnis `frontend`, nach `npm ci`:

```powershell
# Windows: Python aus der Projekt-venv für die Testserver
$env:Path = "$((Resolve-Path ../.venv/Scripts).Path);$env:Path"
npx playwright install chromium
npm run test:acceptance
```

```sh
# Mac: Python aus der Projekt-venv für die Testserver
export PATH="$(cd ../.venv/bin && pwd):$(brew --prefix node@22)/bin:$PATH"
npx playwright install chromium
npm run test:acceptance
```

Die Ports 8000, 5173 und 8443 müssen frei sein. Laufende eigene Server vorher mit Ctrl+C
beenden. Playwright startet lokale Entwicklungs- und HTTPS-Testserver selbst. Der Browserlauf
fährt die etwa 101 m lange synthetische Strecke in Echtzeit bis zum Ziel; Zeitlimit 90 s.
Keine Beschleunigung der Produktuhr und keine gefälschten Session-/Historienantworten.

`npx playwright show-report` öffnet danach den HTML-Bericht in `frontend/playwright-report`.
Der erfolgreiche RR-13-Test hängt die heruntergeladene synthetische CSV und den geprüften
Session-/Historienstand als JSON an. Bei Fehlern zeigt der Bericht die fehlgeschlagene
Prüfung. Windows-CI führt diese Abnahme als Teil von `npm run test:e2e` aus und stellt
den Bericht sieben Tage als Artefakt **browser-acceptance-report** bereit. Die konkreten
Läufe und Ergebnisse stehen im zugehörigen PR und in Issue #14; Berichte beziehen sich
immer auf den dort angegebenen Commit. Vollständige Qualitätsprüfungen: [README](../README.md#qualitätssicherung).

## Was die Prüfungen nachweisen

| Anforderung | Automatisierter Nachweis | Grenze |
|---|---|---|
| GPX importieren, lokal speichern und aus Bibliothek vorbereiten | `mvp-acceptance.spec.ts`, `test_mvp_acceptance.py` | Ausschließlich synthetische GPX-Datei |
| Live-Fahrt, Karte/Profil, Originalvergleich, 500-m-Start | Durchgehender Browserlauf mit echter lokaler API und Live-Stream; ergänzend `comparison.spec.ts`, `map.spec.ts` | Straßenkacheln lokal ersetzt |
| Gangwahl und gangabhängige Last | Durchgehender Lauf im expliziten Mocklastmodus; Gang 12 → 13; ergänzend `load.spec.ts`, `test_load_strategy.py` | Kein Nachweis physischer Cog-Last |
| Pause/Fortsetzen und Browserneuladen | Gleiche Session-ID, Distanz, aktive Zeit und Originalposition während Pause; Gang bleibt erhalten | Browserreload startet keinen Server neu |
| Automatischer Zielabschluss | Exakt Streckenlänge, Restdistanz 0, bestätigter Mock-Stop, kein erneuter Start | Physischer Stop weiterhin ungeprüft |
| Speichern/Historie/CSV | UI-Speicherbestätigung, Status completed, feste Settings und Gang; Download identisch zur CSV-API | CSV-Zeilen/Sequenzen separat mit Python-CSV-Decoder geprüft |
| Erhalt bei tatsächlichem App-Neustart | Backendintegration beendet ersten App-Lebenszyklus, öffnet dieselbe Datenbank in neuer App: Route/Settings/Historie/CSV identisch, keine aktive Session | Kein Betriebssystem-/Stromausfalltest |
| Fehlende Leistung und Verbindungsabbruch | Skriptgesteuerter Mock, keine weitere Distanz/Zeit und keine automatische Wiederaufnahme; Archiv nach Neustart; fehlende Leistung bleibt leeres CSV-Feld | Keine Funkstrecke |
| Veralteter Live-Stream, fehlende Fähigkeit, Bestätigungsfehler/Timeout | `dashboard.spec.ts`, `test_training_engine.py`, `test_ftms_trainer.py` | Fake-Transport statt realem FTMS-Gerät |
| PC-/Tablet-Ansicht, ein Steuerbrowser | `shell.spec.ts`, `gears.spec.ts`, `access.spec.ts`, `test_access.py` | Browseransichten, keine physische Tablet-/Zertifikatsabnahme |

## Manuell auf Mac oder Windows ausprobieren

1. Den Feature-Stand nach [START.md](START.md) mit separatem Testdatenordner starten.
2. Für die kurze Vergleichsfahrt `fixtures/gpx/synthetic-mvp.gpx` einlesen und in der
   Bibliothek speichern. Browser neu laden, Strecke aus der Bibliothek wählen und
   **Mock-Training vorbereiten**. Karte zeigt initial 500 m, Quelle ist MockTrainer.
3. Vor Start in Einstellungen **Gangabhängige Mocklast** wählen. Starten, auf Gang 13
   schalten, pausieren. Distanz/Zeit und Originalposition bleiben stehen; Gangwahl ist gesperrt.
4. Während Pause Browser neu laden: dieselbe Fahrt bleibt pausiert. Fortsetzen und bis
   **Streckenziel erreicht** warten. Die kleine Steigung gehört zur synthetischen Strecke.
5. **Speichern**, dann **Trainingshistorie** öffnen, Fahrt mit
   **Ziel erreicht** ansehen und CSV herunterladen. Mockquelle, Pausen, Gang und Einheiten prüfen.
6. Server mit Ctrl+C beenden und mit **demselben** Testdatenordner neu starten. Strecke,
   Einstellungen und Historie bleiben verfügbar; keine Fahrt wird automatisch gestartet.
7. Separater Fehlerversuch: neue Mockfahrt vorbereiten/starten, in Einstellungen
   **Trainingsverbindung unterbrechen** wählen. Fehler bleibt sichtbar; kein Fortsetzen
   derselben Fahrt. Historie zeigt den Abbruch. Dies ist eine Simulation, kein Funkversuch.

## Protokoll für die spätere Hardware-Abnahme

Erst nach Hardwarelieferung und ausdrücklicher Freigabe durchführen. Die aktuelle reale
Bluetooth-Anbindung liest ausschließlich Telemetrie; sie kann die Punkte zu Laststeuerung
und physischem Stop nicht erfüllen. Umsetzung und Validierung laufen separat über
[#9](https://github.com/UweHenker/RouteRide/issues/9) und [#23 Phase B](https://github.com/UweHenker/RouteRide/issues/23).
Click wird in [#20/#21](https://github.com/UweHenker/RouteRide/issues/20) gesondert bewertet.

| Prüfschritt | Zu dokumentieren | Tatsächliches Ergebnis |
|---|---|---|
| Testumgebung | Commit, Datum, Windows-/Bluetooth-Version, Trainer/Modell/Firmware, Cog und Click-Generation/Firmware | Offen – nicht durchgeführt |
| Reale Discovery/Telemetrie | OS-Berechtigung, Dienste/Features, Leistung/Kadenz/Geschwindigkeit und Messwertalter | Offen – nicht durchgeführt |
| Freigegebener Steuerungsmodus | Tatsächliche Fähigkeiten/Grenzen, bestätigte Befehle, begründete Strategie | Offen – nicht durchgeführt |
| Niedrige Last/Steigung | Kontrollierte Lastwechsel und erhaltene Streckentopografie, tatsächliche Wirkung | Offen – nicht durchgeführt |
| Cog und UI-Gänge | Reproduzierbare Last je Gang, Übergänge, Anfahren, niedrige/fehlende Kadenz | Offen – nicht durchgeführt |
| Pause/Stop/Funkunterbrechung | Befehlsantwort und physisches Verhalten getrennt; kein automatisches Wiederanfahren | Offen – nicht durchgeführt |
| PC und echtes Tablet | Gleicher Zustand, ein Controller, HTTPS-Vertrauen, explizite Steuerübergabe | Offen – nicht durchgeführt |
| Click | Generation/Protokoll/Lizenz, Duplikate/Abbruch, UI-Fallback; separat bewerten | Offen – nicht durchgeführt |
| Nutzerabnahme | Name, Datum, verbleibende Mängel, ausdrückliche Freigabe | Offen |

Quellen: [Lastenheft §4](LASTENHEFT.md#4-abnahme-des-mvp), [Backlog RR-13](BACKLOG.md),
[FTMS-Spike](FTMS_SPIKE.md), [Mocklast](MOCK_LOAD.md), [Bluetooth-Telemetrie](BLUETOOTH_TELEMETRY.md),
[LAN](adr/0041-nur-lokale-bedienung.md), [Historie/CSV](TRAINING_HISTORY.md).
