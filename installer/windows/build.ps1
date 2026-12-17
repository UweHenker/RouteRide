param(
    [Parameter(Mandatory)] [ValidatePattern('^\d+\.\d+\.\d+$')] [string] $Version,
    [Parameter(Mandatory)] [string] $Output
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
    Copy-Item "$PSScriptRoot\Wahoo-Bluetooth-Test.cmd" $payload
    Copy-Item "$PSScriptRoot\KICKR-Leistungstest.cmd" $payload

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
    # Program version for the standalone tools and their diagnosis files.
    Set-Content "$runtime\packages\routeride\BUILD_VERSION" $Version -Encoding ascii -NoNewline
    Get-ChildItem "$runtime\packages" -Directory -Recurse -Filter __pycache__ |
        Remove-Item -Recurse -Force
    & $embedded -B -c "import sqlite3, ssl, bleak, winrt.windows.devices.bluetooth; import routeride.serve"
    & $embedded -X utf8 -B -m routeride.wahoo_probe --help
    & $embedded -X utf8 -B -m routeride.kickr_power_test --help

    wix build -arch x64 -culture de-DE -ext WixToolset.UI.wixext/5.0.2 -d "Version=$Version" -d "Payload=$payload" -o "$Output\RouteRide-$Version-win-x64.msi" "$PSScriptRoot\RouteRide.wxs"
    Compress-Archive -LiteralPath $runtime, "$payload\Wahoo-Bluetooth-Test.cmd" -CompressionLevel Fastest -DestinationPath "$Output\RouteRide-Wahoo-Bluetooth-Test-$Version-win-x64.zip" -Force
    Compress-Archive -LiteralPath $runtime, "$payload\KICKR-Leistungstest.cmd" -CompressionLevel Fastest -DestinationPath "$Output\RouteRide-KICKR-Leistungstest-$Version-win-x64.zip" -Force
} finally {
    Remove-Item $work -Recurse -Force
}
