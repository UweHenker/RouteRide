param(
    [Parameter(Mandatory)] [string] $Msi,
    # #274: last release under the former name RouteRide, to check the update to FreiRad.
    [string] $PreviousMsi
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$Msi = (Resolve-Path $Msi).Path
$defaultInstall = Join-Path $env:ProgramFiles 'FreiRad'
$installed = Join-Path $env:ProgramFiles "FreiRad CI $([guid]::NewGuid())"
$installKey = 'HKLM:\Software\RouteRide'
$testData = Join-Path ([IO.Path]::GetTempPath()) "FreiRad-data-$([guid]::NewGuid())"
$logDir = Split-Path $Msi
if ((Test-Path $defaultInstall) -or (Test-Path $installKey)) { throw 'Use an isolated Windows test machine.' }
New-Item -ItemType Directory -Path $testData | Out-Null

function Invoke-Msi([string] $operation, [string] $name, [string] $properties = '', [string] $file = $Msi) {
    $result = Start-Process msiexec.exe -PassThru -Wait -ArgumentList "$operation ""$file"" /qn /norestart /l*v ""$logDir\$name.log"" $properties"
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
    if ($Msi -notmatch [regex]::Escape("FreiRad-$buildVersion-win-x64.msi")) {
        throw 'The build version does not match the MSI filename.'
    }
    $shortcut = Join-Path ([Environment]::GetFolderPath('CommonPrograms')) 'FreiRad.lnk'
    if (-not (Test-Path $shortcut)) { throw 'Start menu shortcut is missing.' }
    $ergShortcut = Join-Path ([Environment]::GetFolderPath('CommonPrograms')) 'FreiRad ERG-Test.lnk'
    if (-not (Test-Path $ergShortcut)) { throw 'Start menu shortcut of the ERG test is missing.' }
    # Only the start through the installed launcher; no arguments that would search for a trainer.
    $ergHelp = '' | & "$installed\KICKR-ERG-Test.cmd" --help | Out-String
    if ($ergHelp -notmatch 'wlan,bluetooth') { throw "The ERG test does not start: $ergHelp" }

    python "$PSScriptRoot\..\..\scripts\check_desktop_start.py" $installed $testData
    $version = [regex]::Match((Split-Path $Msi -Leaf), '^FreiRad-(\d+\.\d+\.\d+)-win-x64\.msi$').Groups[1].Value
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

    if ($PreviousMsi) {
        $programs = [Environment]::GetFolderPath('CommonPrograms')
        $checkStart = "$PSScriptRoot\..\..\scripts\check_desktop_start.py"
        $checkData = "$PSScriptRoot\..\..\scripts\check_kept_data.py"
        Invoke-Msi '/i' 'previous-install' ('INSTALLFOLDER="{0}"' -f $installed) (Resolve-Path $PreviousMsi).Path
        if (-not (Test-Path "$programs\RouteRide.lnk")) { throw 'The previous release was not installed.' }
        Remove-Item "$testData\*" -Recurse -Force
        python $checkStart $installed $testData
        python $checkData save "$testData"
        # No folder given: the update must find the previous one by itself.
        Invoke-Msi '/i' 'update'
        if ((Get-ItemPropertyValue $installKey -Name InstallFolder).TrimEnd('\') -ne $installed -or (Test-Path $defaultInstall)) {
            throw 'The update did not use the previous installation directory.'
        }
        foreach ($name in 'RouteRide', 'RouteRide ERG-Test') {
            if (Test-Path "$programs\$name.lnk") { throw "Former shortcut is still there: $name" }
        }
        foreach ($name in 'FreiRad', 'FreiRad ERG-Test') {
            if (-not (Test-Path "$programs\$name.lnk")) { throw "Shortcut is missing after the update: $name" }
        }
        if (Test-Path "$installed\RouteRide.cmd") { throw 'The former launcher is still installed.' }
        $entries = Get-ItemProperty 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*' |
            Where-Object { $_.PSObject.Properties['DisplayName'] -and $_.DisplayName -in 'RouteRide', 'FreiRad' }
        if (@($entries).Count -ne 1 -or $entries.DisplayName -ne 'FreiRad') { throw 'Expected exactly one installed program: FreiRad.' }
        python $checkStart $installed $testData
        python $checkData check "$testData"
        Invoke-Msi '/x' 'update-uninstall'
        if (-not (Test-Path "$testData\routes.sqlite3")) { throw 'Uninstalling removed the training data.' }
    }
} finally {
    Remove-Item $testData -Recurse -Force
}
