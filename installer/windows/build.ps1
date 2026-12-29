param(
    [Parameter(Mandatory)] [ValidatePattern('^\d+\.\d+\.\d+$')] [string] $Version,
    [Parameter(Mandatory)] [string] $Output,
    # #225, ADR 0056: OpenStreetMap data for place-name signs and signposts (scripts/osm). Optional:
    # without it RouteRide asks the public Overpass servers as before.
    [string] $OsmData
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$root = (Resolve-Path "$PSScriptRoot\..\..").Path
$Output = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Output)
New-Item -ItemType Directory -Force $Output | Out-Null
Write-Host "Build-Ausgabe: $Output"
$work = Join-Path ([IO.Path]::GetTempPath()) "RouteRide-build-$([guid]::NewGuid())"
$payload = Join-Path $work 'payload'
$runtime = Join-Path $payload 'runtime'

# Same Node lines as frontend/package.json "engines" and scripts/start.py (#221). npm ci only warns
# about engines, so the build stops here instead of producing an MSI with an unsupported Node.
$nodeVersion = (node --version).Trim()
if ($nodeVersion -notmatch '^v(\d+)\.(\d+)\.(\d+)$') { throw "Unbekannte Node-Version: $nodeVersion" }
$node = [version]"$($Matches[1]).$($Matches[2]).$($Matches[3])"
if (-not (($node.Major -eq 24 -and $node -ge [version]'24.24.0') -or ($node.Major -eq 26 -and $node -ge [version]'26.8.1'))) {
    throw "Node.js $nodeVersion wird nicht unterstützt. Bitte Node.js 24 ab 24.24.0 oder 26 ab 26.8.1 verwenden."
}
Write-Host "Node.js $nodeVersion"

New-Item -ItemType Directory -Path $runtime, "$payload\scripts", "$payload\frontend" | Out-Null
try {
    $oldBuildVersion = $env:VITE_ROUTERIDE_VERSION
    $env:VITE_ROUTERIDE_VERSION = $Version
    Push-Location "$root\frontend"
    try {
        npm.cmd ci
        npm.cmd run build
    } finally {
        Pop-Location
        $env:VITE_ROUTERIDE_VERSION = $oldBuildVersion
    }
    Copy-Item "$root\frontend\dist" "$payload\frontend\dist" -Recurse
    Copy-Item "$root\scripts\start.py" "$payload\scripts"
    Copy-Item "$PSScriptRoot\RouteRide.cmd" $payload
    # Guided ERG test with real load (#256, ADR 0061); only started by the rider.
    New-Item -ItemType Directory -Path "$payload\scripts\kickr_lab" | Out-Null
    Copy-Item "$root\scripts\kickr_lab\erg_test.py" "$payload\scripts\kickr_lab"
    Copy-Item "$PSScriptRoot\KICKR-ERG-Test.cmd" $payload
    if ($OsmData) {
        $OsmData = (Resolve-Path $OsmData).Path
        New-Item -ItemType Directory -Path "$payload\osm" | Out-Null
        Copy-Item $OsmData "$payload\osm\routeride-osm.sqlite3"
        Copy-Item "$root\installer\windows\OpenStreetMap-Lizenz.txt" "$payload\osm"
        Write-Host ("OSM-Daten: {0:N1} MB" -f ((Get-Item $OsmData).Length / 1MB))
    }

    $pythonVersion = '3.12.10'
    $archive = Join-Path $work 'python.zip'
    Invoke-WebRequest "https://www.python.org/ftp/python/$pythonVersion/python-$pythonVersion-embed-amd64.zip" -OutFile $archive
    Expand-Archive $archive $runtime
    $embedded = Join-Path $runtime 'python.exe'
    $signature = Get-AuthenticodeSignature $embedded
    if ($signature.Status -ne 'Valid' -or
        $signature.SignerCertificate.Subject -notmatch 'Python Software Foundation') {
        throw 'Invalid signature on the embedded Python executable.'
    }
    @('python312.zip', '.', 'packages') | Set-Content "$runtime\python312._pth" -Encoding ascii

    # Install wheels with the build interpreter. The target runtime has no pip.
    Get-Content "$root\backend\requirements.lock" |
        Where-Object { $_ -notmatch '^\s*-e\s+\.\s*$' } |
        Set-Content "$work\requirements.lock" -Encoding ascii
    python -c "import struct,sys; assert sys.version_info[:2] == (3,12) and struct.calcsize('P') == 8"
    $pipArgs = @('--only-binary=:all:', '--no-compile', '--target', "$runtime\packages",
                 '-r', "$work\requirements.lock", '-r', "$root\backend\requirements-bluetooth.lock")
    python -m pip install @pipArgs
    Copy-Item "$root\backend\routeride" "$runtime\packages" -Recurse
    # Program version for diagnosis files.
    Set-Content "$runtime\packages\routeride\BUILD_VERSION" $Version -Encoding ascii -NoNewline
    Get-ChildItem "$runtime\packages" -Directory -Recurse -Filter __pycache__ |
        Remove-Item -Recurse -Force
    & $embedded -B -c "import sqlite3, ssl, bleak, winrt.windows.devices.bluetooth; import routeride.serve"
    & $embedded -B "$payload\scripts\kickr_lab\erg_test.py" --help | Out-Null
    if ($OsmData) {
        & $embedded -B -c "import pathlib, sys; from routeride.application.offline_osm import OfflineOsm; print(OfflineOsm(pathlib.Path(sys.argv[1])).info)" "$payload\osm\routeride-osm.sqlite3"
    }

    wix build -arch x64 -culture de-DE -ext WixToolset.UI.wixext/5.0.2 -d "Version=$Version" -d "Payload=$payload" -o "$Output\RouteRide-$Version-win-x64.msi" "$PSScriptRoot\RouteRide.wxs"
} finally {
    Remove-Item $work -Recurse -Force
}
