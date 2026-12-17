# RouteRide per MSI unter Windows 11 (x64)

1. Unter **Actions → Windows MSI** einen erfolgreichen Lauf öffnen.
2. Unter **Artifacts** das ZIP **RouteRide-Windows-x64** herunterladen, entpacken und die MSI öffnen. Im Assistenten **Zielordner** auswählen oder den Vorschlag bestätigen. Bei der ersten Installation lautet der Vorschlag **C:\Program Files\RouteRide**. Bei einem Versionsupdate erscheint die Ordnerseite erneut. Nach der ersten Installation mit diesem Assistenten wird der zuletzt verwendete Ordner vorgeschlagen. Für die Installation sind Administratorrechte erforderlich.
3. Im Startmenü **RouteRide** öffnen. RouteRide sucht nach **KICKR CORE 809F**. Öffne **Strecke importieren** und wähle eine GPX-/FIT-Datei. Der erste fahrbare Abschnitt wird vorbereitet, und mit **Training starten** beginnt die Fahrt. Über die manuelle Wahl kannst du einen anderen Trainer, den MockTrainer oder einen anderen Abschnitt auswählen.
4. Gespeicherte Fahrten stehen unter **Trainingshistorie**. Ersttest und Diagnose findest du unter **Werkzeuge**. Der eigenständige [KICKR-Leistungstest](KICKR_POWER_TEST.md) hat einen eigenen Startmenüeintrag **RouteRide KICKR-Leistungstest**.
5. Zum Beenden in RouteRide **Beenden → Anwendung beenden** wählen.

Das Paket enthält eine eigene Python-3.12-Laufzeit mit Backend und Bluetooth-Paketen sowie die fertig gebaute Oberfläche. Windows Installer installiert die Dateien auch offline. Globale Installationen von Python, Node.js oder Git sind für die Nutzung entbehrlich. Ein Windows-Browser und für reale Trainersuche ein Bluetooth-Adapter mit Windows-Treiber werden vorausgesetzt. Online-Kartenkacheln benötigen Internet.

Findet RouteRide den KICKR beim Start nicht, öffnet sich die Trainersuche. Scheitert der Verbindungsaufbau, versucht RouteRide einmal eine frische Suche und Vorbereitung mit der bereits eingelesenen Strecke. Die Buildversion steht unten links und entspricht beim MSI der Paketversion.

Der Ordnerdialog gilt für die normale interaktive Installation. Bei einer stillen Installation lässt sich der Zielordner über `INSTALLFOLDER` angeben. Ohne diese Angabe wird der vorgeschlagene Ordner verwendet. Die Reparatur derselben Version verwendet den vorhandenen Installationsordner.

Im Trainingsfenster stehen links Karte und Höhenprofil und rechts Messwerte, Fahrtsteuerung und virtuelle Gangwahl. Die [iPhone-Fernsteuerung](PHONE_REMOTE.md) zeigt denselben Gang und kann ihn bei übernommener Steuerung ändern.

Für die Kopplung der Gangwahl an reale FTMS-Leistungsbefehle siehe [Virtuelle Schaltung mit Trainerlast](FTMS_GEAR_LOAD.md). Der erste Geräteversuch ist auf höchstens 100 W begrenzt; seine physische Abnahme bleibt offen.

Der Schnellstart bleibt eine Messfahrt. Für den ausdrücklich gewählten Modus mit Steigungsvorgaben siehe [Experimentelle FTMS-Streckenlast](FTMS_ROUTE_LOAD.md).

Der lokale Start verwendet http://127.0.0.1:8000. Strecken und Trainings liegen weiterhin im gewohnten RouteRide-Datenordner. Die Einstellung ROUTERIDE_DATA_DIR wird weiter verwendet. Vor einem Update RouteRide beenden und [Trainingsdaten sichern](DATA_BACKUP.md). Die MSI-Builds sind derzeit unsigniert.

Für den ausdrücklich gewünschten [HTTPS-LAN-Zugriff](LAN.md) kann die vollständige Installation ebenfalls genutzt werden. Das Serverzertifikat muss zur privaten IP passen. Für den Trainings-PC mit der Adresse 192.168.10.60 nach Einrichtung von Zertifikat und Windows-Firewall in PowerShell ausführen.

```powershell
$app = Get-ItemPropertyValue 'HKLM:\Software\RouteRide' -Name InstallFolder
$tls = Join-Path $env:LOCALAPPDATA 'RouteRide\tls'
& "$app\runtime\python.exe" -X utf8 -m routeride.serve --frontend "$app\frontend\dist" --lan --host 192.168.10.60 --certfile "$tls\routeride.pem" --keyfile "$tls\routeride-key.pem" --bluetooth --preferred-trainer "KICKR CORE 809F"
```

RouteRide fragt den Zugangscode beim Start ab.

## Windows-Build

Auf einem isolierten Windows-x64-Buildrechner mit PowerShell 7, Python 3.12 x64, unterstütztem Node 22 und WiX 5.0.2 ausführen. Die WiX-UI-Erweiterung wird einmalig hinzugefügt.

```powershell
wix extension add -g WixToolset.UI.wixext/5.0.2
./installer/windows/build.ps1 -Version 0.2.801 -Output dist-msi
./installer/windows/check-install.ps1 -Msi dist-msi/RouteRide-0.2.801-win-x64.msi
```

Bei neuen Builds die MSI-Version erhöhen. Der Smoke-Test prüft die Dialogverknüpfung im MSI, installiert in einem alternativen Pfad mit Leerzeichen, prüft eingebettete Bluetooth-Imports, startet den Mock-Server, prüft einen belegten Port und testet Reparatur und Deinstallation.

Aktueller stationärer Leistungsstufentest und 300-W-Streckenlast: [FIXED_POWER_TEST.md](FIXED_POWER_TEST.md). Die feste Diagnoseprüfung bleibt von der normalen 300-W-Obergrenze getrennt.
