# RouteRide – aktueller Start auf Mac und Windows

Dieser Stand ergänzt **regelbare Mock-Leistung/Kadenz und gerundete Hauptdistanzen (#63)** auf main nach Merge #62. Feature-Branch: `feat/rr-first-trainer-ride`, PR gegen main; main bleibt bis Freigabe unverändert. Karte und Höhenprofil bleiben wie abgenommen. [Mock-Bedienung](MOCK_INPUTS.md), [FIT](FIT.md), [Oberfläche](USER_INTERFACE.md).

Beim ersten Start erhält die lokale Datenbank Schema 4. Ältere Schema-3-Stände können diese Datei nicht mehr öffnen. Vorher bei beendetem Server `routes.sqlite3` sichern; die Befehle unten verwenden für den Versuch eine eigene Testbibliothek. Dort GPX erneut importieren. Details: [Einstellungen und Upgrade](TRAINING_SETTINGS.md).

## Mac: aktualisieren, bauen, starten

Alte Backend-/Frontend-Server mit **Ctrl+C** beenden. Vorausgesetzt sind Homebrew/Python 3.12/Node 22 und das vorhandene Projekt unter `~/src/RouteRide`; einen anderen Projektpfad entsprechend einsetzen.

```sh
eval "$(/opt/homebrew/bin/brew shellenv)"
export PATH="$(brew --prefix node@22)/bin:$PATH"
cd ~/src/RouteRide
git fetch origin
git switch feat/rr-first-trainer-ride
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

**[RouteRide öffnen](http://127.0.0.1:8000)** und das Terminal offen lassen. Oberfläche und API werden gemeinsam ausgeliefert. Standardmäßig nur lokal und ohne Anmeldung. Beenden mit Ctrl+C. Nach Änderungen der Oberfläche erneut `npm run build` ausführen und den Server neu starten. Für denselben Testdatenstand die Variable bei jedem Neustart wieder setzen. Nach Freigabe und Merge dieses PRs statt des Feature-Branches `main` aktualisieren.

## Windows: vorhandenes Projekt starten

PowerShell im Projektordner öffnen; alte Server mit Ctrl+C beenden. Python 3.12 und Node 22 ab 22.22.2 oder Node 26 ab 26.8.1 verwenden.

```powershell
git fetch origin
git switch feat/rr-first-trainer-ride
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

1. Menü **Einstellungen** öffnen, Fahrer-/Fahrradgewicht, Rollwiderstand und Steigungsfaktor speichern. Fenster schließen.
2. Menü **Strecke importieren und einlesen** öffnen. GPX-/FIT-Datei einlesen oder eine Bibliotheksstrecke wählen. Für einen synthetischen Vergleich eignet sich `fixtures/gpx/synthetic-original-ride.gpx`.
3. Abschnitt wählen, **Mock-Training vorbereiten**. Der Dialog schließt; große Karte/Profil und acht Werte unten erscheinen. Grün = Vorsprung, Rot = Rückstand, Gelb = Originalfahrt; bei Gleichstand/fehlendem Vergleich bleibt Training neutral.
4. Optional **Einstellungen** öffnen und Lastmodus sowie **24 Gänge konfigurieren** vor Start setzen. Feste Werte dieser Einheit bleiben sichtbar. Schließen.
5. **▶ Training starten**, mit −/+ schalten, pausieren und fortsetzen. Im Abstandsfeld zeigt Grün ↑ Aufholen/Vorsprungsausbau, Rot ↓ Zurückfallen/Vorsprungsverlust, Grau → unveränderten Abstand. Vor dem zweiten Trainingsstand und bei Pause steht —. Neue Karten starten mit **500 m** in der Maßstabsleiste und laden OpenStreetMap automatisch. Die Karte hält den Trainingspunkt mittig. Die Zoomstufe mit den Zoomtasten wählen; sie bleibt bei Fortschritt und Größenänderung erhalten. Freie Kartenansicht bleibt in der manuellen Importvorschau möglich. **Speichern** bestätigt den lokalen Aufzeichnungsstand, ohne die Fahrt zu beenden. **■ Stop** in der Symbolleiste beendet nach Bestätigung nur die Fahrt.
6. **Einstellungen → Trainingshistorie und CSV** aufklappen, aktualisieren, Fahrt ansehen und CSV oder FIT herunterladen. Gespeicherte Strecken/Settings/Historie bleiben nach Neustart erhalten; aktive Fahrt startet nicht automatisch.
7. Menü **Beenden** beendet nach Bestätigung Fahrt und verwalteten Server. Anschließend das Browserfenster schließen. Bei getrenntem Entwicklungsserver zusätzlich Ctrl+C im Terminal.

## Trainerwahl ohne Hardware

Im Importdialog **Bluetooth-Testtrainer suchen**, **Bluetooth-Testtrainer (simuliert)** auswählen und **Training vorbereiten**. Synthetische 150 W / 80 U/min / 18 km/h treiben dieselbe Trainingsengine; Quelle bleibt gekennzeichnet. Ohne Auswahl bleibt der bisherige MockTrainer Standard. Für diesen Versuch weder Bleak installieren noch `--bluetooth` setzen. [Ablauf, optionale echte Suche und Grenzen](BLUETOOTH_TELEMETRY.md).

## Auf dem Tablet

Für Zugriff vom Tablet den LAN-Modus ausdrücklich mit privater IP, lokal vertrauenswürdigem HTTPS-Zertifikat und Zugangscode starten. Dafür gilt die [vollständige LAN-Anleitung](LAN.md). Alle Browser verwenden dieselbe konfigurierte HTTPS-Adresse. Jeder meldet sich zunächst lesend an; ein Browser übernimmt ausdrücklich die Steuerung. Weitere Browser sehen das Live-Training einschließlich Gang, Karte und Höhenprofil. Freigabe/Lease-Ablauf ermöglicht eine spätere ausdrückliche Übernahme; diese startet keine Fahrt.

Keine Firewall-/Routeränderung erfolgt automatisch. Die physische Tablet-/Zertifikatsinstallation beim Nutzer und reale Trainerabnahme bleiben eigene Prüfschritte.

Quellen: [RR-12 #13](https://github.com/UweHenker/RouteRide/issues/13), [VS-03 #22](https://github.com/UweHenker/RouteRide/issues/22), [VS-05 #24](https://github.com/UweHenker/RouteRide/issues/24), [Getriebe](GEARBOX.md), [UI/API](GEAR_UI.md), [Bibliothek](ROUTE_LIBRARY.md).


## FIT ausprobieren

`fixtures/fit/synthetic-course.fit` einlesen, in der Bibliothek speichern und wie GPX mit MockTrainer fahren. Nach Ziel/Stop in der Historie **FIT herunterladen** wählen. Neue Trainingsdateien enthalten virtuelle Streckenpositionen, alte Historien ohne Koordinaten werden ohne GPS exportiert. Die normale Installation aus `requirements.lock` richtet die zwei neuen Python-Pakete ein. [Umfang und unabhängige Prüfung](FIT.md).


## Mock-Regler und Distanzanzeigen

Nach **Mock-Training vorbereiten** im Menü **Mock-Trainer** öffnen. Leistung/Kadenz einstellen und **Mock-Werte übernehmen** wählen oder eine schnelle Vorgabe verwenden. Bereit/laufend/pausiert möglich; Pause bleibt Pause. In der laufenden Fahrt bedeutet **Ausrollen · 0 W** kein Pedalieren. Fenster schließen, um Karten-/Abstandstrend zu beobachten. Vorgaben überleben Browserneuladen, eine neue Session setzt sie zurück. Drei Hauptdistanzen zeigen eine, Abstand zwei Nachkommastellen. [Ausführlicher Ablauf und Grenzen](MOCK_INPUTS.md).

## Doppelklick nach der Einrichtung (#66)
Nach einmaligem Installieren der Projekt-venv/Backend- und Frontend-Abhängigkeiten kannst du im Projektordner **RouteRide.command** (Mac) oder **RouteRide.cmd** (Windows) öffnen. Der lokale Server und Browser starten gemeinsam; das Fenster offen lassen. Änderungen an der Oberfläche werden bei Bedarf gebaut. Beenden über die Oberfläche beendet den verwalteten Server. [Details und Fehlerhilfe](DESKTOP_START.md).

Main enthält #65 Diagnose, #66 Doppelklick-Start, #67 Sicherung/Wiederherstellung und #68 dritte Wertespalte. Der hier beschriebene Feature-Stand ergänzt die Trainingsbilanz #73. Kein Update des Betriebssystems erforderlich; es geht um den RouteRide-Programmstand.

## Aktueller Auftrag #73
Nach einer beendeten gestarteten Fahrt ist der Menüknopf **Trainingsbilanz** verfügbar. Später Einstellungen → Trainingshistorie und CSV → Details öffnen: gleiche Bilanz und Herzfrequenzverlauf. [Definition und Datenqualität](TRAINING_ANALYSIS.md). Die vorherigen Änderungen #65–#68 sind in main enthalten. Diese Erweiterung bleibt bis zur Freigabe auf dem Feature-Branch.

## Trainerlieferung vorbereiten (#79)
Beim Doppelklick 1/Enter für Mock/Testtrainer oder 2 für Bluetooth wählen. Die Wahl allein sucht/verbindet nichts. Für Bluetooth vorher die optionale requirements-bluetooth.lock installieren. Unter Trainer-Ersttest wird eine noch nicht gestartete Bluetooth-Session geprüft; Testlast nur nach ausdrücklicher Bestätigung. [Vollständiger Ablauf und Grenzen](FIRST_TRAINER_RIDE.md). Aktueller Featurebranch: feat/rr-first-trainer-ride. Keine echte Hardwareprüfung durch diese Implementierung.

## Node.js 26 auf Windows (#81)
Node 22 bleibt die Baseline; zusätzlich ist Node 26 ab 26.8.1 freigegeben.
Node 26 muss nicht deinstalliert werden. Im sauberen bestehenden Checkout
(`git status --short` ohne Ausgabe), bei beendetem RouteRide:

```powershell
git switch main
git pull --ff-only
cd frontend
npm.cmd ci
cd ..
.\RouteRide.cmd
```

Vor dem Merge dieses PRs stattdessen den Branch `feat/rr-node26` auschecken
(`git fetch origin`, `git switch feat/rr-node26`, `git pull --ff-only`).
Bei lokalen Änderungen zuerst sichern/klären; kein Reset oder Clean.
Der Starter akzeptiert nur stabile Versionen der ausdrücklich geprüften Linien.
[Prüfumfang und Grenzen](NODE_SUPPORT.md).
