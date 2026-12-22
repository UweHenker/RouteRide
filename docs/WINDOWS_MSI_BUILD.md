# Windows-MSI lokal bauen

PowerShell 7 im Quellcodeordner öffnen. Dieser enthält `backend`, `frontend` und `installer`. Der installierte Programmordner mit `runtime` ist kein Quellcodeordner.

Voraussetzungen: Git, Python 3.12 x64, eine von `frontend/package.json` unterstützte Node-Version, .NET SDK 8, WiX 5.0.2 und die Erweiterung WixToolset.UI.wixext/5.0.2. Die bestehende RouteRide-Installation erst vor der Installation des neuen MSI beenden.

```powershell
$python312 = (& py -3.12 -c "import sys; print(sys.executable)").Trim()
$env:Path = "$(Split-Path -Parent $python312);$env:Path"
python --version
wix --version
$msiOutput = Join-Path (Get-Location).Path 'dist-msi'
./installer/windows/build.ps1 -Version "0.2.3104" -Output $msiOutput *>&1 |
    Tee-Object -FilePath build.log
Get-ChildItem -LiteralPath $msiOutput -Filter *.msi
```

Die Versionsnummer bei späteren Builds erhöhen. Der Build benötigt Internet für npm, Python und Python-Pakete. Er prüft die Python-Signatur und Bluetooth-Imports. Der Hardwaretest am KICKR bleibt erforderlich.

Relative Ausgabepfade werden gegen das aktuelle PowerShell-Verzeichnis aufgelöst. Die Ausgabe `Build-Ausgabe:` nennt das tatsächliche Ziel. Frühere Skripte verwendeten `[IO.Path]::GetFullPath` und damit das Prozessverzeichnis. Nach `Set-Location` konnte das Ziel beispielsweise unter `C:\Windows\System32\dist-msi` liegen. Bei einem bereits abgeschlossenen Build aus dem gleichen Fenster prüfen:

```powershell
Get-ChildItem -LiteralPath ([IO.Path]::GetFullPath('dist-msi')) -Filter *.msi
```

Bei Fehlern `build.log` prüfen. `check-install.ps1` ist für eine isolierte Windows-Testmaschine ohne bestehende RouteRide-Installation bestimmt.

## Ortsschilder und Wegweiser offline (ADR 0056)

Die CI-Workflows legen die OpenStreetMap-Daten für Deutschland und Frankreich automatisch ins MSI. Lokal ist das optional: Ohne `-OsmData` entsteht ein MSI, das wie bisher die Overpass-Server fragt. Die Datei baut man unter Linux oder WSL mit osmium-tool aus den Geofabrik-Auszügen (etwa 9 GB Download):

```bash
python3 scripts/osm/build_offline_osm.py --extract DE=germany-latest.osm.pbf --extract FR=france-latest.osm.pbf --source-date 2026-12-22 --output routeride-osm.sqlite3
```

Danach `build.ps1` zusätzlich mit `-OsmData routeride-osm.sqlite3` aufrufen. Alternativ das Artefakt „RouteRide-OSM-Daten“ eines CI-Laufs verwenden.

