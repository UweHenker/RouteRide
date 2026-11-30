# Unterstützte Node.js-Versionen (#81)

Node 22 ab **22.22.2** bleibt die Baseline; `.node-version` bleibt auf 22.23.5.
Zusätzlich wird Node 26 ab **26.8.1** unterstützt. Eine vorhandene Installation
von 26.8.1 muss nicht deinstalliert werden. Andere Hauptversionen und Vorabversionen
werden beim erforderlichen Frontend-Build weiterhin mit einer verständlichen Meldung abgelehnt.
Python bleibt 3.12; direkte und transitive Paketversionen bleiben unverändert.

Die npm-Engines im Manifest/Lockfile und die Prüfung im Desktopstarter erlauben
dieselben stabilen Versionslinien. Ein bereits passender Frontend-Build benötigt
wie bisher keinen Node-Aufruf. Der Starter lädt oder installiert nichts automatisch.

## Windows aktualisieren und starten

Bei beendetem RouteRide im vorhandenen Projektordner zunächst `git status --short`
prüfen. Lokale Änderungen sichern/klären; keine destruktive Bereinigung.
Nach dem Merge dieses PRs:

```powershell
git switch main
git pull --ff-only
cd frontend
npm.cmd ci
cd ..
.\RouteRide.cmd
```

Vor dem Merge den Prüfbranch mit `git fetch origin`, `git switch feat/rr-node26`
und `git pull --ff-only` wählen. Im Startfenster 1/Enter für Mock/Testtrainer.

## Reproduzierbare Prüfung

Windows-CI führt für **22.23.5 und 26.8.1** jeweils die vollständige bestehende
Prüffolge aus: Backendtests/Ruff, vier Mock-/Fake-Beispiele, `npm ci`, Audit,
Typecheck, ESLint, Vitest, Produktionsbuild, Desktop-Smoke und Playwright.
Artefaktnamen enthalten die Node-Version, damit parallele Jobs nicht kollidieren.
Die Launcher-Tests prüfen Mindestversionen, die konkrete Windows-Version 26.8.1,
weitere Patch-/Minorstände derselben Linie, abgelehnte Haupt-/Vorabversionen und
ungültige Versionsausgaben. Bei Ablehnung wird kein Build ausgeführt.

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

Der Desktop-Smoke baut bei fehlendem Source-Marker tatsächlich über den Starter,
prüft den lokalen Server, die eigene Instanz-ID, ausgelieferte Oberfläche und
kontrolliertes Ende mit isoliertem Datenordner. Browserprüfungen nutzen Mock/Fake,
keine echte Trainerverbindung. Erfolgreiche Softwaretests bestätigen weder BLE-
Hardwarekompatibilität noch reale Lastwirkung. Einzelne neuere Node-Patches sind
nicht alle separat getestet; die beiden konkreten CI-Versionen sind festgehalten.

Quellen: [Node 26.8.1](https://nodejs.org/en/blog/release/v26.8.1),
[Issue #81](https://github.com/UweHenker/RouteRide/issues/81).
