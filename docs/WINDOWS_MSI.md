# RouteRide per MSI unter Windows 11 (x64)

1. Unter **Actions → Windows MSI** einen erfolgreichen Lauf öffnen.
2. Unter **Artifacts** das ZIP **RouteRide-Windows-x64** herunterladen, entpacken und die MSI öffnen. Die Installation unter **C:\Program Files\RouteRide** benötigt Administratorrechte.
3. Im Startmenü **RouteRide** öffnen. RouteRide sucht nach **KICKR CORE 809F**. Wähle eine GPX-/FIT-Datei. Der erste fahrbare Abschnitt wird vorbereitet, und mit **Training starten** beginnt die Fahrt. Über die manuelle Wahl kannst du einen anderen Trainer, den MockTrainer oder einen anderen Abschnitt auswählen.
4. Zum Beenden in RouteRide **Beenden → Anwendung beenden** wählen.

Das Paket enthält eine eigene Python-3.12-Laufzeit mit Backend und Bluetooth-Paketen sowie die fertig gebaute Oberfläche. Windows Installer installiert die Dateien auch offline. Globale Installationen von Python, Node.js oder Git sind für die Nutzung entbehrlich. Ein Windows-Browser und für reale Trainersuche ein Bluetooth-Adapter mit Windows-Treiber werden vorausgesetzt. Online-Kartenkacheln benötigen Internet.

Findet RouteRide den KICKR beim Start nicht, öffnet sich die Trainersuche. Scheitert der Verbindungsaufbau, versucht RouteRide einmal eine frische Suche und Vorbereitung mit der bereits eingelesenen Strecke. Die Buildversion steht unten links und entspricht beim MSI der Paketversion.

Der lokale Start verwendet http://127.0.0.1:8000. Strecken und Trainings liegen weiterhin im gewohnten RouteRide-Datenordner. Die Einstellung ROUTERIDE_DATA_DIR wird weiter verwendet. Vor einem Update RouteRide beenden und [Trainingsdaten sichern](DATA_BACKUP.md). Die MSI-Builds sind derzeit unsigniert.

Für den ausdrücklich gewünschten [HTTPS-LAN-Zugriff](LAN.md) kann die vollständige Installation ebenfalls genutzt werden. Das Serverzertifikat muss zur privaten IP passen. Für den Trainings-PC mit der Adresse 192.168.10.60 nach Einrichtung von Zertifikat und Windows-Firewall in PowerShell ausführen.

```powershell
$app = Join-Path $env:ProgramFiles 'RouteRide'
$tls = Join-Path $env:LOCALAPPDATA 'RouteRide\tls'
& "$app\runtime\python.exe" -X utf8 -m routeride.serve --frontend "$app\frontend\dist" --lan --host 192.168.10.60 --certfile "$tls\routeride.pem" --keyfile "$tls\routeride-key.pem" --bluetooth --preferred-trainer "KICKR CORE 809F"
```

RouteRide fragt den Zugangscode beim Start ab.

## Windows-Build

Auf einem isolierten Windows-x64-Buildrechner mit PowerShell 7, Python 3.12 x64, unterstütztem Node 22 und WiX 5.0.2 ausführen.

```powershell
./installer/windows/build.ps1 -Version 0.1.1 -Output dist-msi
./installer/windows/check-install.ps1 -Msi dist-msi/RouteRide-0.1.1-win-x64.msi
```

Bei neuen Builds die MSI-Version erhöhen. Der Smoke-Test installiert das MSI, prüft eingebettete Bluetooth-Imports, startet den Mock-Server, prüft einen belegten Port und testet Reparatur und Deinstallation.
