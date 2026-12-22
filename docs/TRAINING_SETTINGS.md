# RR-CONFIG – persönliche Einstellungen (#45)

Die Oberfläche bietet **Fahrer- und Trainingseinstellungen** für die nächste GPX-Trainingseinheit. Erst **Einstellungen speichern** übernimmt die Eingaben dauerhaft. Beim **Mock-Training vorbereiten** lädt der Server einen unveränderlichen Snapshot. Die Session zeigt diese Werte unter **Verwendete Einstellungen dieser Einheit**, auch nach Browserneuladen. Ein späteres Speichern wirkt erst auf die nächste Vorbereitung.

**Seit ADR 0025** zeigt die Oberfläche nur noch Fahrer- und Fahrradgewicht. Rollwiderstand und Steigungsfaktor bleiben im Datenmodell, behalten ihre gespeicherten Werte (Standard 0,004 und 1) und werden beim Speichern unverändert mitgesendet ([ADR 0025](adr/0025-einstellungen-und-startablauf.md)).

| Einstellung | Standard | Softwarebereich | Wirkung |
|---|---|---|---|
| Fahrergewicht | 75 kg | 20–400 kg | zusammen mit Fahrradgewicht in der Fahrphysik |
| Fahrradgewicht | 10 kg | 1–100 kg | Gesamtmasse als Summe |
| Rollwiderstand Crr | 0,004 | 0–0,02 | Fahrphysik und angeforderter Mock-Simulationsparameter |
| Steigungsfaktor | 1 | 0–2 | nur angeforderte Mock-Steigung, vor vorhandenen Geräte-/Software-/Rampenlimits |

Standardmäßig bleibt die bisherige Gesamtmasse 85 kg erhalten. Die übrigen Parameter des bestehenden Physikmodells einschließlich 2 kg äquivalenter Rotationsmasse bleiben unverändert. Dies sind Softwaremodellwerte, keine gemessenen Gerätegrenzen oder persönliche Vorgaben. Der Steigungsfaktor verändert weder geografische Steigung/Höhenprofil noch die virtuelle Physik/Originalfahrt. Faktor 0 entfernt die Steigung aus der Mock-Lastanforderung, nicht aus der gefahrenen Topografie.

Die neue Konfiguration erscheint in API und Live-Zustand als `settings` mit Fahrer-/Fahrrad-/Gesamtmasse, Crr, Faktor und Revision. GET `/api/v1/settings` liest den aktuell gespeicherten Stand, PUT speichert die vier Eingabefelder mit `expected_revision`. Bei zwischenzeitlicher Änderung folgt 409 `settings_conflict`; der Browser erhält seinen Entwurf und bietet **Gespeicherte Werte neu laden**. Ungültige Typen, Bool, nicht endliche oder außerhalb der Grenzen liegende Werte werden sicher mit 422 abgewiesen. Im LAN darf ausschließlich der aktuelle Controller schreiben. Leser sehen die gespeicherten und verwendeten Werte.

## Speicherung und Upgrade

Die vorhandene lokale `routes.sqlite3` erhält Schema 3: eine neue Singleton-Tabelle `training_settings` mit Revision. Schema 2→3 ist transaktional, Routen-IDs/Original-GPX und Zeitstempel bleiben unverändert. Verbindungs-/Transaktionscode ist in einem gemeinsamen SQLite-Baustein; Routen und Einstellungen haben eigene Repository-Schnittstellen. I/O läuft im Workerthread, die Verbindung ist vor Traineroperationen geschlossen. Es werden keine Sessionhistorie oder Messwerte dauerhaft gespeichert.

Die Datenbank enthält persönliche Einstellungen und bleibt auf dem eigenen Rechner. Vor einem Upgrade bei beendetem Server eine Kopie von `routes.sqlite3` sichern. Ältere Serverstände mit Schema 2 können eine bereits aktualisierte Schema-3-Datei nicht öffnen; sie löschen oder setzen diese nicht zurück. Für einen isolierten Versuch kann `ROUTERIDE_DATA_DIR` auf ein eigenes Testverzeichnis gesetzt werden. Das ergibt eine eigene Bibliothek; GPX dort erneut importieren oder bei beendetem Server eine Sicherung in das Testverzeichnis kopieren.

## Auf dem Mac ausprobieren

Alte Server mit Ctrl+C beenden. Im vorhandenen Projekt (Pfad gegebenenfalls anpassen):

```sh
eval "$(/opt/homebrew/bin/brew shellenv)"
export PATH="$(brew --prefix node@24)/bin:$PATH"
cd ~/src/RouteRide
git fetch origin
git switch feat/rr-config-settings
git pull --ff-only
cd backend
../.venv/bin/python -m pip install -r requirements.lock
cd ../frontend
npm ci
npm run build
cd ../backend
# Optional: separater Testdatenordner für den Feature-Stand
export ROUTERIDE_DATA_DIR="$HOME/RouteRide-Testdaten"
../.venv/bin/python -m routeride.serve
```

http://127.0.0.1:8000 öffnen. Gewicht/Crr/Faktor speichern, GPX einlesen oder eine Bibliotheksstrecke wählen und vorbereiten. Während dieser Session andere Einstellungen speichern: die verwendeten Werte bleiben gleich. Nach Beenden und erneuter Vorbereitung gelten die neuen Werte. Neustart erhält gespeicherte Einstellungen und GPX, startet keine Fahrt automatisch. Für denselben Testdatenstand die Variable bei späteren Starts wieder setzen.

Windows: dieselben Git-Schritte, im Backend `..\.venv\Scripts\python.exe -m pip install -r requirements.lock`, im Frontend `npm.cmd ci` und `npm.cmd run build`, anschließend im Backend `..\.venv\Scripts\python.exe -m routeride.serve`. Optional zuvor `$env:ROUTERIDE_DATA_DIR = "$env:USERPROFILE\RouteRide-Testdaten"`. Bestehende Python-3.12-venv und Node 24 verwenden. LAN-Anmeldung/HTTPS bleiben wie in [ADR 0041](adr/0041-nur-lokale-bedienung.md).

## Qualitätssicherung

Domänen-/API-/Persistenztests prüfen Defaults, Grenzen/Typen, atomare Migration/Erhalt, Neustart, konkurrierende Revisionen, Controller-Schutz, unveränderliche Sessionwerte und Einstellungen-/Speicherfehler. Engineprüfungen zeigen eine tatsächliche Masse-/Crr-Wirkung und unveränderte virtuelle Fahrt trotz anderem Steigungsfaktor bei veränderter angeforderter Mock-Steigung. UI-/Browsertests prüfen explizites Speichern, Konflikt/Neuladen, Lesemodus, Reload und Sessionwechsel. Es werden nur temporäre Datenbanken und MockTrainer verwendet.

Quellen: [Issue #45](https://github.com/UweHenker/RouteRide/issues/45), [Lastenheft F11](LASTENHEFT.md), [Architektur](ARCHITECTURE.md), [ADR 0006](adr/0006-training-settings.md), [Laststrategie #23](https://github.com/UweHenker/RouteRide/issues/23).

Aktueller Historienstand: #15 erweitert Schema 3 auf Schema 4; Routen und Einstellungen bleiben erhalten. Für den neuesten Feature-Start und Backup-Hinweise siehe [START.md](START.md) und [Historie](TRAINING_HISTORY.md).
