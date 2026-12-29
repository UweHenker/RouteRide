param([Parameter(Mandatory)] [string] $Msi)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$Msi = (Resolve-Path $Msi).Path
$defaultInstall = Join-Path $env:ProgramFiles 'RouteRide'
$installed = Join-Path $env:ProgramFiles "RouteRide CI $([guid]::NewGuid())"
$installKey = 'HKLM:\Software\RouteRide'
$testData = Join-Path ([IO.Path]::GetTempPath()) "RouteRide-data-$([guid]::NewGuid())"
$logDir = Split-Path $Msi
if ((Test-Path $defaultInstall) -or (Test-Path $installKey)) { throw 'Use an isolated Windows test machine.' }
New-Item -ItemType Directory -Path $testData | Out-Null

function Invoke-Msi([string] $operation, [string] $name, [string] $properties = '') {
    $result = Start-Process msiexec.exe -PassThru -Wait -ArgumentList "$operation ""$Msi"" /qn /norestart /l*v ""$logDir\$name.log"" $properties"
    if ($result.ExitCode -ne 0) { throw "Windows Installer ($name): $($result.ExitCode)" }
}

function Assert-FolderDialog {
    $installer = New-Object -ComObject WindowsInstaller.Installer
    $database = $installer.GetType().InvokeMember('OpenDatabase', 'InvokeMethod', $null, $installer, @($Msi, 0))
    $query = @'
SELECT `Argument` FROM `ControlEvent` WHERE `Dialog_` = 'WelcomeDlg' AND `Control_` = 'Next' AND `Event` = 'NewDialog' ORDER BY `Ordering`
'@
    $view = $database.GetType().InvokeMember('OpenView', 'InvokeMethod', $null, $database, @($query))
    try {
        $null = $view.GetType().InvokeMember('Execute', 'InvokeMethod', $null, $view, $null)
        $destination = $null
        while ($record = $view.GetType().InvokeMember('Fetch', 'InvokeMethod', $null, $view, $null)) {
            $destination = $record.GetType().InvokeMember('StringData', 'GetProperty', $null, $record, @(1))
        }
        if ($destination -ne 'InstallDirDlg') { throw 'The folder dialog is missing from the setup flow.' }
    } finally {
        $null = $view.GetType().InvokeMember('Close', 'InvokeMethod', $null, $view, $null)
    }
}

try {
    Assert-FolderDialog
    Invoke-Msi '/i' 'install' ('INSTALLFOLDER="{0}"' -f $installed)
    $savedFolder = Get-ItemPropertyValue $installKey -Name InstallFolder
    if ($savedFolder.TrimEnd('\') -ne $installed -or (Test-Path $defaultInstall)) {
        throw 'Windows Installer did not use the requested installation directory.'
    }
    & "$installed\runtime\python.exe" -B -c "import bleak, winrt.windows.devices.bluetooth"
    foreach ($removed in 'Wahoo-Bluetooth-Test.cmd', 'KICKR-Leistungstest.cmd') {
        if (Test-Path "$installed\$removed") { throw "Removed test launcher is still installed: $removed" }
    }
    $buildVersion = (Get-Content "$installed\runtime\packages\routeride\BUILD_VERSION" -Raw).Trim()
    if ($Msi -notmatch [regex]::Escape("RouteRide-$buildVersion-win-x64.msi")) {
        throw 'The build version does not match the MSI filename.'
    }
    $shortcut = Join-Path ([Environment]::GetFolderPath('CommonPrograms')) 'RouteRide.lnk'
    if (-not (Test-Path $shortcut)) { throw 'Start menu shortcut is missing.' }
    $ergShortcut = Join-Path ([Environment]::GetFolderPath('CommonPrograms')) 'RouteRide ERG-Test.lnk'
    if (-not (Test-Path $ergShortcut)) { throw 'Start menu shortcut of the ERG test is missing.' }
    # Only the start through the installed launcher; no arguments that would search for a trainer.
    $ergHelp = '' | & "$installed\KICKR-ERG-Test.cmd" --help | Out-String
    if ($ergHelp -notmatch 'wlan,bluetooth') { throw "The ERG test does not start: $ergHelp" }

    python "$PSScriptRoot\..\..\scripts\check_desktop_start.py" $installed $testData
    $version = [regex]::Match((Split-Path $Msi -Leaf), '^RouteRide-(\d+\.\d+\.\d+)-win-x64\.msi$').Groups[1].Value
    $versionPattern = '(?<![\d.])' + [regex]::Escape($version) + '(?![\d.])'
    if (-not $version -or -not (Get-ChildItem "$installed\frontend\dist\assets" -Filter '*.js' |
        Select-String -Pattern $versionPattern -Quiet)) {
        throw 'The dashboard version does not match the MSI filename.'
    }
    Remove-Item "$installed\frontend\dist\index.html"
    Invoke-Msi '/fomus' 'repair'
    if (-not (Test-Path "$installed\frontend\dist\index.html")) { throw 'MSI repair failed.' }
    Invoke-Msi '/x' 'uninstall'
    if ((Test-Path "$installed\runtime\python.exe") -or (Test-Path $shortcut) -or (Test-Path $ergShortcut) -or (Get-ItemPropertyValue $installKey -Name InstallFolder -ErrorAction SilentlyContinue) -or
        -not (Test-Path "$testData\routes.sqlite3")) { throw 'Unexpected uninstall state.' }
} finally {
    Remove-Item $testData -Recurse -Force
}
