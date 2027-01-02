# FreiRad per MSI unter Windows 11 (x64)

Veröffentlichte Versionen liegen unter [Releases](https://github.com/UweHenker/routeride/releases) als `FreiRad-X.Y.Z-win-x64.msi`. Testbuilds aus Pull Requests:

1. Unter **Actions → Windows MSI** einen erfolgreichen Lauf öffnen.
2. Unter **Artifacts** das ZIP **FreiRad-Windows-x64** herunterladen, entpacken und die MSI öffnen. Im Assistenten **Zielordner** auswählen oder den Vorschlag bestätigen. Bei der ersten Installation lautet der Vorschlag **C:\Program Files\FreiRad**. Bei einem Versionsupdate erscheint die Ordnerseite erneut. Nach der ersten Installation mit diesem Assistenten wird der zuletzt verwendete Ordner vorgeschlagen. Für die Installation sind Administratorrechte erforderlich.
3. Im Startmenü **FreiRad** öffnen. FreiRad sucht nach **KICKR CORE 809F**. Öffne **Strecke importieren** und wähle eine GPX-/FIT-Datei. Der erste fahrbare Abschnitt wird vorbereitet, und mit **Training starten** beginnt die Fahrt. Über die manuelle Wahl kannst du einen anderen Trainer, den MockTrainer oder einen anderen Abschnitt auswählen.
4. Gespeicherte Fahrten stehen unter **Trainingshistorie**. **Trainer prüfen** und die Diagnose findest du unter **Werkzeuge**.
5. Zum Beenden in FreiRad **Beenden → Anwendung beenden** wählen.

**Update von RouteRide:** Die MSI von FreiRad ersetzt RouteRide. Der Installationsordner bleibt der bisherige, im Startmenü stehen danach **FreiRad** und **FreiRad ERG-Test** statt der alten Einträge. Strecken, Trainingshistorie und Einstellungen bleiben erhalten; der Datenordner heißt weiter `%LOCALAPPDATA%\RouteRide`. Eine angeheftete Verknüpfung in der Taskleiste einmal neu anlegen.

Das Paket enthält eine eigene Python-3.12-Laufzeit mit Backend und Bluetooth-Paketen sowie die fertig gebaute Oberfläche. Windows Installer installiert die Dateien auch offline. Globale Installationen von Python, Node.js oder Git sind für die Nutzung entbehrlich; das Paket enthält kein Node.js und installiert keins, Node.js wird nur beim Bauen gebraucht. Ein Windows-Browser und für reale Trainersuche ein Bluetooth-Adapter mit Windows-Treiber werden vorausgesetzt. Online-Kartenkacheln benötigen Internet.

Findet FreiRad den KICKR beim Start nicht, öffnet sich die Trainersuche. Scheitert der Verbindungsaufbau, versucht FreiRad einmal eine frische Suche und Vorbereitung mit der bereits eingelesenen Strecke. Die Buildversion steht unten links und entspricht beim MSI der Paketversion.

Der Ordnerdialog gilt für die normale interaktive Installation. Bei einer stillen Installation lässt sich der Zielordner über `INSTALLFOLDER` angeben. Ohne diese Angabe wird der vorgeschlagene Ordner verwendet. Die Reparatur derselben Version verwendet den vorhandenen Installationsordner.

Im Trainingsfenster stehen links Karte und Höhenprofil und rechts Messwerte, Fahrtsteuerung und virtuelle Gangwahl.

Für die Kopplung der Gangwahl an reale FTMS-Leistungsbefehle siehe [Virtuelle Schaltung mit Trainerlast](FTMS_GEAR_LOAD.md). Der erste Geräteversuch ist auf höchstens 100 W begrenzt; seine physische Abnahme bleibt offen.

Der Schnellstart bleibt eine Messfahrt. Für echte Streckenfahrten mit Trainerlast siehe [Virtuelle Schaltung mit Trainerlast](FTMS_GEAR_LOAD.md).

Der lokale Start verwendet http://127.0.0.1:8000. Strecken und Trainings liegen weiterhin im gewohnten RouteRide-Datenordner. Die Einstellung ROUTERIDE_DATA_DIR wird weiter verwendet. Vor einem Update FreiRad beenden und [Trainingsdaten sichern](DATA_BACKUP.md). Die MSI-Builds sind derzeit unsigniert.

Ein Zugriff aus dem Hausnetz (LAN, iPhone) ist nicht mehr möglich ([ADR 0041](adr/0041-nur-lokale-bedienung.md)).

## Windows-Build

Auf einem isolierten Windows-x64-Buildrechner mit PowerShell 7, Python 3.12 x64, Node.js 24 ab 24.24.0 (oder 26 ab 26.8.1) und WiX 5.0.2 ausführen. Die WiX-UI-Erweiterung wird einmalig hinzugefügt.

```powershell
wix extension add -g WixToolset.UI.wixext/5.0.2
./installer/windows/build.ps1 -Version 0.2.801 -Output dist-msi
./installer/windows/check-install.ps1 -Msi dist-msi/FreiRad-0.2.801-win-x64.msi
```

Bei neuen Builds die MSI-Version erhöhen. Veröffentlichte Versionen entstehen über ein Tag, siehe [Veröffentlichung](RELEASE.md). Der Smoke-Test prüft die Dialogverknüpfung im MSI, installiert in einem alternativen Pfad mit Leerzeichen, prüft eingebettete Bluetooth-Imports, startet den Mock-Server, prüft einen belegten Port und testet Reparatur und Deinstallation.

Die früheren eigenständigen Testprogramme werden seit ADR 0021 nicht mehr installiert. Seit #256 legt die MSI zusätzlich **FreiRad ERG-Test** ins Startmenü, einen [geführten Test mit realer Last](KICKR_WLAN.md#geführter-erg-test). Der Smoke-Test prüft Verknüpfung und Start, verbindet aber keinen Trainer.
