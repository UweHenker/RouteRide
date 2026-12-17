param([ValidatePattern('^\d+\.\d+\.\d+$')] [string] $Version = '0.2.3901')

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
if ($PSVersionTable.PSVersion.Major -lt 7) { throw 'Bitte PowerShell 7 verwenden (pwsh).' }
foreach ($tool in @('py', 'node', 'npm.cmd', 'wix')) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "Buildwerkzeug fehlt: $tool" }
}
$root = (Resolve-Path "$PSScriptRoot\..\..").Path
$python312 = (& py -3.12 -c "import sys,struct; assert struct.calcsize('P') == 8; print(sys.executable)")
if ($LASTEXITCODE -ne 0 -or -not $python312 -or -not (Test-Path $python312)) {
    throw 'Python 3.12 x64 ist erforderlich.'
}
$previousPath = $env:Path
$env:Path = "$(Split-Path -Parent $python312);$env:Path"
$output = Join-Path $root 'dist-msi'
$log = Join-Path $root "build-$Version.log"
Start-Transcript -Path $log -Force | Out-Null
try {
    & "$PSScriptRoot\build.ps1" -Version $Version -Output $output
    $msi = Join-Path $output "RouteRide-$Version-win-x64.msi"
    if (-not (Test-Path $msi)) { throw 'Build abgeschlossen, MSI-Datei fehlt. Protokoll prüfen.' }
    Write-Host "MSI erstellt: $msi"
    Get-FileHash -LiteralPath $msi -Algorithm SHA256
} finally {
    $env:Path = $previousPath
    Stop-Transcript | Out-Null
}
