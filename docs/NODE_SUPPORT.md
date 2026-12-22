# Unterstützte Node.js-Versionen (#221, #81)

Node.js wird nur zum **Bauen der Oberfläche** gebraucht (Entwicklung, Desktopstart aus dem
Projektordner, MSI-Build). Das installierte Programm aus dem MSI enthält die fertig gebaute
Oberfläche und ein eingebettetes Python, aber kein Node.js. Es ruft Node nie auf, und der Installer
installiert kein Node.js.

| Linie | Mindestversion | Rolle |
|---|---|---|
| Node.js 24 LTS | **24.24.0** | Baseline (`.node-version`), Build von MSI und Release |
| Node.js 26 | **26.8.1** | zusätzlich freigegeben für den Windows-PC (#81) |

24.24.0 ist das Sicherheitsrelease vom 9. Dezember 2026; ältere 24er-Stände werden abgelehnt.
Node 22 ist seit #221 nicht mehr freigegeben. Andere Hauptversionen und Vorabversionen lehnen der
Desktopstarter und das MSI-Buildskript mit einer verständlichen Meldung ab. Python bleibt 3.12;
Paketversionen bleiben unverändert.

Dieselben Linien stehen an drei Stellen und müssen gemeinsam geändert werden:

- `frontend/package.json` und `frontend/package-lock.json` (`engines`). `npm ci` warnt bei
  abweichender Version nur.
- `scripts/start.py` (Desktopstarter): baut die Oberfläche nur mit freigegebener Version.
- `installer/windows/build.ps1` (MSI-Build): bricht vor dem Bauen ab.

Ein bereits passender Frontend-Build benötigt wie bisher keinen Node-Aufruf. Der Starter lädt
oder installiert nichts automatisch.

## Windows auf Node.js 24 umstellen

Bei beendetem RouteRide:

1. Node.js 24 LTS ab 24.24.0 (Windows Installer x64) von nodejs.org installieren. Eine vorhandene
   Installation von Node 26 ab 26.8.1 darf bleiben; dann ist dieser Schritt nicht nötig.
2. Neues PowerShell-Fenster öffnen und `node --version` prüfen.
3. Im Projektordner zunächst `git status --short` prüfen und lokale Änderungen klären, dann:

```powershell
git switch main
git pull --ff-only
cd frontend
npm.cmd ci
cd ..
.\RouteRide.cmd
```

Wer nur das MSI installiert, muss nichts tun: Das installierte Programm braucht kein Node.js.

## macOS

`RouteRide.command` sucht Node zuerst unter Homebrew `node@24`:

```sh
brew install node@24
export PATH="$(brew --prefix node@24)/bin:$PATH"
node --version
```

## Reproduzierbare Prüfung

Die Windows-CI (`ci.yml`) führt für **Node 24.x** (neuester Stand, `check-latest`) und **26.8.1**
jeweils die vollständige Prüffolge aus: Backendtests/Ruff, vier Mock-/Fake-Beispiele, `npm ci`,
Audit, Typecheck, ESLint, Vitest, Produktionsbuild, Desktop-Smoke und Playwright. MSI-Build
(`windows-msi.yml`) und Release (`release.yml`) bauen mit Node 24.x. Die GitHub Actions laufen
selbst auf der Node-24-Laufzeit (`checkout@v7`, `setup-python@v7`, `setup-node@v7`,
`setup-dotnet@v6`, `upload-artifact@v7`, `download-artifact@v8`).

Die Launcher-Tests prüfen Mindestversionen, weitere Patch-/Minorstände derselben Linie, abgelehnte
Haupt-/Vorabversionen (auch Node 22) und ungültige Versionsausgaben. Bei Ablehnung wird kein Build
ausgeführt.

Lokal unter der ausgewählten Node-Version (Version mit `node --version` prüfen):

```powershell
cd frontend
npm.cmd ci
npm.cmd run typecheck
npm.cmd run lint
npm.cmd test
npm.cmd run build
npm.cmd audit --audit-level=moderate
npx.cmd playwright install chromium
$env:Path = "$((Resolve-Path ../.venv/Scripts).Path);$env:Path"
npm.cmd run test:e2e
cd ..
.\.venv\Scripts\python.exe scripts/check_desktop_start.py
```

Der Desktop-Smoke baut bei fehlendem Source-Marker tatsächlich über den Starter, prüft den lokalen
Server, die eigene Instanz-ID und die ausgelieferte Oberfläche, fährt eine kurze Strecke mit dem
MockTrainer (vorbereiten, starten, Distanz abwarten, stoppen) und beendet das Programm kontrolliert
mit isoliertem Datenordner. Der MSI-Installationstest (`check-install.ps1`) führt denselben Smoke
mit dem installierten Programm aus. Browserprüfungen nutzen Mock/Fake, keine echte
Trainerverbindung. Erfolgreiche Softwaretests bestätigen weder BLE-Hardwarekompatibilität noch reale
Lastwirkung.

Quellen: [Node 24.24.0](https://nodejs.org/en/blog/release/v24.24.0),
[Node 26.8.1](https://nodejs.org/en/blog/release/v26.8.1),
[Issue #221](https://github.com/UweHenker/RouteRide/issues/221),
[Issue #81](https://github.com/UweHenker/RouteRide/issues/81).
