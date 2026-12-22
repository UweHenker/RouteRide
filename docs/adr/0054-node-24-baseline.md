# ADR 0054 – Node.js 24 LTS als Baseline

Status: angenommen am 22. Dezember 2026 (Nutzerauftrag: „Stelle RouteRide für das nächste Release von Node.js 22.22.2 auf Node.js 24 LTS (24.x) um.“, #221). Ersetzt die Node-22-Baseline; die Freigabe von Node 26 aus #81 bleibt.

## Kontext

RouteRide baute die Oberfläche mit Node 22 ab 22.22.2 (`.node-version` 22.23.5); Node 26 ab 26.8.1 war zusätzlich für den Windows-PC freigegeben (#81). GitHub warnte, dass `checkout@v4`, `setup-dotnet@v4`, `setup-node@v4`, `setup-python@v5` und `upload-artifact@v4` noch auf der Node-20-Laufzeit laufen. Node.js wird nur beim Bauen gebraucht: Das MSI enthält die gebaute Oberfläche und ein eingebettetes Python, aber kein Node.js, und der Installer installiert keins. Ein eigenes ZIP-Paket gibt es nicht; das ZIP der GitHub-Artefakte enthält nur das MSI.

## Entscheidung

1. **Baseline Node.js 24 LTS ab 24.24.0** (Sicherheitsrelease vom 9. Dezember 2026). `.node-version` 24.24.0. Node 22 ist nicht mehr freigegeben.
2. **Node 26 ab 26.8.1 bleibt zusätzlich freigegeben** (#81), damit der Windows-PC nicht umgestellt werden muss.
3. **Dieselben Linien an allen Prüfstellen:** npm-Engines (`package.json`/`package-lock.json`), Desktopstarter `scripts/start.py` und neu das MSI-Buildskript `installer/windows/build.ps1`, das vor dem Bauen abbricht. `npm ci` allein warnt nur.
4. **Workflows:** `ci.yml` prüft Node `24.x` und `26.8.1`, `windows-msi.yml` und `release.yml` bauen mit `24.x`. Bei `24.x` gilt `check-latest: true`, weil das Runner-Image ein älteres 24er-Release als 24.24.0 enthalten kann.
5. **Actions mit Node-24-Laufzeit**, jeweils die neueste Hauptversion: `checkout@v7`, `setup-python@v7`, `setup-node@v7`, `setup-dotnet@v6`, `upload-artifact@v7` und zusätzlich `download-artifact@v8` im Release. Die verwendeten Eingaben (`persist-credentials`, `python-version`, `architecture`, `node-version`, `dotnet-version`, `name`, `path`, `if-no-files-found`, `retention-days`) bleiben gültig; neue Eingaben haben passende Vorgaben (`archive: true`, `skip-decompress: false`). Die automatische npm-Zwischenspeicherung von `setup-node` ab v5/v6 greift nicht, weil `package.json` kein `packageManager` setzt.
6. **Startprüfung mit MockTrainer:** `scripts/check_desktop_start.py` fährt nach dem Start eine kurze Strecke mit dem MockTrainer (vorbereiten, frische Werte abwarten, starten, Distanz abwarten, stoppen). Das gilt für den Quellstart in `ci.yml` und für das installierte MSI in `check-install.ps1`.

## Alternativen

- **Node 26 als alleinige Baseline:** neuer, aber nicht beauftragt. Verworfen.
- **Node 26 streichen:** würde den Windows-PC zum Umstieg zwingen, ohne dass es nötig ist. Verworfen; bleibt eine spätere Entscheidung.
- **Feste Patchversion im Workflow (z. B. `24.24.0`):** reproduzierbarer, aber ohne künftige Sicherheitsupdates. Beauftragt war `24.x`; die Mindestversion sichern Engines, Starter und Buildskript.

## Folgen

- Entwickler mit Node 22 müssen Node 24 LTS installieren; Nutzer des MSI müssen nichts tun.
- Python 3.12 und alle Paketversionen bleiben unverändert. Keine Hardwareversuche.
