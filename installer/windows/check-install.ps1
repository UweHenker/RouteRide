param([Parameter(Mandatory)] [string] $Msi)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$Msi = (Resolve-Path $Msi).Path
$installed = Join-Path $env:ProgramFiles 'RouteRide'
$testData = Join-Path ([IO.Path]::GetTempPath()) "RouteRide-data-$([guid]::NewGuid())"
$logDir = Split-Path $Msi
if (Test-Path $installed) { throw 'Use an isolated Windows test machine.' }
New-Item -ItemType Directory -Path $testData | Out-Null

function Invoke-Msi([string] $operation, [string] $name) {
    $result = Start-Process msiexec.exe -PassThru -Wait -ArgumentList "$operation ""$Msi"" /qn /norestart /l*v ""$logDir\$name.log"""
    if ($result.ExitCode -ne 0) { throw "Windows Installer ($name): $($result.ExitCode)" }
}

try {
    Invoke-Msi '/i' 'install'
    & "$installed\runtime\python.exe" -B -c "import bleak, winrt.windows.devices.bluetooth"
    $shortcut = Join-Path ([Environment]::GetFolderPath('CommonPrograms')) 'RouteRide.lnk'
    if (-not (Test-Path $shortcut)) { throw 'Start menu shortcut is missing.' }

    python "$PSScriptRoot\..\..\scripts\check_desktop_start.py" $installed $testData
    $version = [regex]::Match((Split-Path $Msi -Leaf), '^RouteRide-(\d+\.\d+\.\d+)-win-x64\.msi
    Invoke-Msi '/fomus' 'repair'
    if (-not (Test-Path "$installed\frontend\dist\index.html")) { throw 'MSI repair failed.' }
    Invoke-Msi '/x' 'uninstall'
    if ((Test-Path "$installed\runtime\python.exe") -or (Test-Path $shortcut) -or
        -not (Test-Path "$testData\routes.sqlite3")) { throw 'Unexpected uninstall state.' }
} finally {
    Remove-Item $testData -Recurse -Force
}
).Groups[1].Value
    $versionPattern = '(?<![\d.])' + [regex]::Escape($version) + '(?![\d.])'
    if (-not $version -or -not (Get-ChildItem "$installed\frontend\dist\assets" -Filter '*.js' |
        Select-String -Pattern $versionPattern -Quiet)) {
        throw 'The dashboard version does not match the MSI filename.'
    }
    Remove-Item "$installed\frontend\dist\index.html"
    Invoke-Msi '/fomus' 'repair'
    if (-not (Test-Path "$installed\frontend\dist\index.html")) { throw 'MSI repair failed.' }
    Invoke-Msi '/x' 'uninstall'
    if ((Test-Path "$installed\runtime\python.exe") -or (Test-Path $shortcut) -or
        -not (Test-Path "$testData\routes.sqlite3")) { throw 'Unexpected uninstall state.' }
} finally {
    Remove-Item $testData -Recurse -Force
}
