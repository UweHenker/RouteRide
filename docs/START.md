# RouteRide – aktueller Start auf Mac und Windows

Dieser Stand ergänzt **Trainingshistorie und CSV-Export (#15)** auf dem aktuellen main mit Einstellungen und gangabhängiger Mocklast. Feature-Branch: `feat/rr-14-training-history`. Main bleibt bis zur Freigabe unverändert; reale Hardwarephase bleibt offen. [Bedienung, Daten und CSV-Spalten](TRAINING_HISTORY.md).

Beim ersten Start erhält die lokale Datenbank Schema 4. Ältere Schema-3-Stände können diese Datei nicht mehr öffnen. Vorher bei beendetem Server `routes.sqlite3` sichern; die Befehle unten verwenden für den Versuch eine eigene Testbibliothek. Dort GPX erneut importieren. Details: [Einstellungen und Upgrade](TRAINING_SETTINGS.md).

## Mac: aktualisieren, bauen, starten

Alte Backend-/Frontend-Server mit **Ctrl+C** beenden. Vorausgesetzt sind Homebrew/Python 3.12/Node 22 und das vorhandene Projekt unter `~/src/RouteRide`; einen anderen Projektpfad entsprechend einsetzen.

```sh
eval "$(/opt/homebrew/bin/brew shellenv)"
export PATH="$(brew --prefix node@22)/bin:$PATH"
cd ~/src/RouteRide
git fetch origin
git switch feat/rr-14-training-history
git pull --ff-only
test -x .venv/bin/python || python3.12 -m venv .venv
cd backend
../.venv/bin/python -m pip install -r requirements.lock
cd ../frontend
npm ci
npm run build
cd ../backend
export ROUTERIDE_DATA_DIR="$HOME/RouteRide-Testdaten"
../.venv/bin/python -m routeride.serve
```

**[RouteRide öffnen](http://127.0.0.1:8000)** und das Terminal offen lassen. Oberfläche und API werden gemeinsam ausgeliefert. Standardmäßig nur lokal und ohne Anmeldung. Beenden mit Ctrl+C. Nach Änderungen der Oberfläche erneut `npm run build` ausführen und den Server neu starten. Für denselben Testdatenstand die Variable bei jedem Neustart wieder setzen. Nach Freigabe und Merge des Historien-PRs statt des Feature-Branches `main` aktualisieren.

## Windows: vorhandenes Projekt starten

PowerShell im Projektordner öffnen; alte Server mit Ctrl+C beenden. Python 3.12 und Node 22 verwenden.

```powershell
git fetch origin
git switch feat/rr-14-training-history
git pull --ff-only
cd backend
..\.venv\Scripts\python.exe -m pip install -r requirements.lock
cd ../frontend
npm.cmd ci
npm.cmd run build
cd ../backend
$env:ROUTERIDE_DATA_DIR = "$env:USERPROFILE\RouteRide-Testdaten"
..\.venv\Scripts\python.exe -m routeride.serve
```

Danach ebenfalls http://127.0.0.1:8000 öffnen. Wenn die venv noch fehlt, zuvor im Projektordner `py -3.12 -m venv .venv` ausführen. Die Entwicklungsvariante mit getrenntem Uvicorn-/Vite-Server bleibt möglich; die Befehle oben verwenden die gemeinsam gebaute Oberfläche.

## Ausprobieren

1. Fahrer-/Fahrradgewicht, Rollwiderstand und Steigungsfaktor im neuen Editor speichern. Verwendete Sessionwerte bleiben nach Vorbereitung fest. GPX-Datei einlesen oder eine gespeicherte Strecke aus der Bibliothek auswählen. Für einen synthetischen Test mit blauem Vergleichspunkt eignet sich `fixtures/gpx/synthetic-original-ride.gpx`.
2. Abschnitt wählen und **Mock-Training vorbereiten**. Der Bereich **Virtuelle Gangwahl** zeigt zunächst **Gang 12 / 24**.
3. Mit **− / +** schalten. Am ersten bzw. letzten Gang wird die jeweilige Richtung gesperrt. Vor Trainingsstart lassen sich in **24 Gänge konfigurieren** eigene positive, streng steigende Übersetzungen und ein Startgang einstellen. Dezimalpunkte und Leerzeichen verwenden.
4. Training ausdrücklich starten. Gangwechsel sind im Zustand bereit/laufend möglich. **Pause**, Fehler, Ende, veraltete Daten oder Lesemodus sperren Schaltbefehle. Neuladen zeigt dieselbe Session und denselben Gang; eine neue Session beginnt mit ihrer eigenen Startkonfiguration.
5. Gold/Blau, Distanz und Trainingszeit funktionieren weiter. Standard bleibt Streckensimulation. Für die sichtbare gangabhängige Mockanforderung vor Start unter **Laststrategie** den Modus **Gangabhängige Mocklast (experimentell)** wählen. Rohmoment, bestätigtes Mockmoment, Sollleistung und Grenzen werden angezeigt. Geskriptete Sensorwerte reagieren nicht darauf; keine bestätigte Hardwarewirkung. [Details](MOCK_LOAD.md).
6. Nach dem Beenden **Historie aktualisieren**, **Details zu …** öffnen und die drei Verläufe ansehen. **CSV herunterladen** exportiert alle gespeicherten Datensätze. Nach Serverneustart bleiben GPX, Settings und gestartete Fahrten erhalten; eine unterbrochene Fahrt wird entsprechend markiert. Die aktive Session und Browser-Anmeldung werden nicht automatisch wiederhergestellt oder gestartet.

## Auf dem Tablet

Für Zugriff vom Tablet den LAN-Modus ausdrücklich mit privater IP, lokal vertrauenswürdigem HTTPS-Zertifikat und Zugangscode starten. Dafür gilt die [vollständige LAN-Anleitung](LAN.md). Alle Browser verwenden dieselbe konfigurierte HTTPS-Adresse. Jeder meldet sich zunächst lesend an; ein Browser übernimmt ausdrücklich die Steuerung. Weitere Browser sehen das Live-Training einschließlich Gang, Karte und Höhenprofil. Freigabe/Lease-Ablauf ermöglicht eine spätere ausdrückliche Übernahme; diese startet keine Fahrt.

Keine Firewall-/Routeränderung erfolgt automatisch. Die physische Tablet-/Zertifikatsinstallation beim Nutzer und reale Trainerabnahme bleiben eigene Prüfschritte.

Quellen: [RR-12 #13](https://github.com/UweHenker/RouteRide/issues/13), [VS-03 #22](https://github.com/UweHenker/RouteRide/issues/22), [VS-05 #24](https://github.com/UweHenker/RouteRide/issues/24), [Getriebe](GEARBOX.md), [UI/API](GEAR_UI.md), [Bibliothek](ROUTE_LIBRARY.md).
