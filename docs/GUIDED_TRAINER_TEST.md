# Großer Testassistent im Hauptfenster (#119)

Rechts im Hauptfenster steht **Dein geführter Trainertest**. Die Schrift ist mindestens 20 px, Aufgaben 23 px, Überschriften 25/26 px, die Tasten mindestens 56 px hoch. Der Abschnitt kann eingeklappt werden; das klassische Dashboard bleibt scrollbar erreichbar.

## Bedienung

1. **Testführung beginnen oder fortsetzen** anklicken. Ein laufendes Testprotokoll kann nach Browserneuladen wieder aufgenommen werden. Es beginnt keine Trainerfahrt durch diesen Klick.
2. **Integrierte Teststrecke laden** wählen. Kein separater GPX-Download nötig. Sie ist künstlich, etwa 1,5 km lang: je 300 m Ebene, +2 %, Ebene, -2 %, Ebene. Übergänge sind geglättet. Die längeren Abschnitte lassen Zeit zum Lesen. Die bisherige 400-m-Datei bleibt für separate kurze manuelle Tests erhalten.
3. Unter Trainereinstellungen die gewünschte Quelle suchen/auswählen, für reale gangabhängige Last **Virtuelle Schaltung mit Trainerlast**. Die Testfahrt vorbereiten. Der Testassistent erklärt den jeweils nötigen Schritt. Mock oder Bluetooth-Testtrainer werden ausdrücklich als reine Softwarequelle gekennzeichnet.
4. Dem aktuellen Schritt folgen: Start/Gang 4, Ebene, Anstieg, Gangwechsel, Gefälle, Ausrollen, Pause, Fortsetzen, Stop, Bericht. **Beobachtung passt – weiter** und **Problem notieren – weiter** protokollieren Deine Angaben. Daraus wird keine automatische Hardwareabnahme behauptet.
5. Große Tasten für **Fahrt starten/fortsetzen**, **Fahrt pausieren**, **Fahrt sofort beenden** befinden sich direkt bei der Freigabeerklärung. Sie verwenden denselben Controller wie die Symbolleiste. Start/Fortsetzen bleiben ausdrücklich manuell. Stop bleibt auch während einer anderen Aktion erreichbar.

## Warum der grüne Pfeil gesperrt ist

Der Assistent und die Symbolleiste verwenden dieselbe Freigabeprüfung. Angezeigt werden beispielsweise fehlende Vorbereitung, laufende Verbindung/andere Aktion, fehlende Steuerberechtigung, veralteter Browserzustand, zu alte Messwerte oder fehlender Leistungs-/Kadenzwert. Während die Fahrt bereits läuft, ist der Startpfeil absichtlich inaktiv. Nullwerte sind gültig; fehlende Werte werden nicht zu null und nicht künstlich frisch gemacht. Messwertalter, Leistung, Kadenz, Steigung und Distanz stehen groß neben der Erklärung.

## Automatische Ablage auf dem Trainer-PC

Nach Beginn der Testführung wird standardmäßig der tatsächliche Windows-Downloadordner über SHGetKnownFolderPath/FOLDERID_Downloads verwendet, einschließlich umgeleiteter Ordner. Unter anderen Systemen wird `~/Downloads` verwendet. Darunter:

```text
Downloads/RouteRide-Tests/JJJJ-MM-TT_HH-MM-SS_Kennung/
```

Der Screen zeigt den **wirklich verwendeten vollständigen Pfad**, den letzten erfolgreichen Speicherzeitpunkt und die vorhandenen Dateien. Neben dem Ordner wird beim Abschluss eine gleichnamige ZIP erstellt. Typischer Inhalt:

- `teststrecke.gpx`: die integrierte künstliche Teststrecke.
- `diagnose.json`: technischer Diagnosecache und aktuelle begrenzte Ereigniszeitleiste.
- `ereignisse.jsonl`: fortlaufend gesicherte Ereignisse seit Beginn der Testführung; frühere Befehle bleiben auch nach Umlauf des Diagnose-Ringpuffers erhalten.
- `testablauf.json`: Programmversion, aktueller Schritt, Deine Beobachtungen, Abschlussgrund.
- `messwerte.csv`: etwa sekündliche Zustands-Snapshots plus Zwischensicherungen, mit Modus/Gang/Steigung, Datenalter, Modellbedarf, Sollwert und Grenzen. Keine erfundenen Sensorrohdaten.
- `trainingszustand.json`: letzter vollständiger Trainingszustand.
- `training.csv`: vollständige Historien-CSV nach Ende einer tatsächlich gestarteten Fahrt. Vor dem Trainingsstart gibt es noch keine Historie; dann fehlt diese Datei korrekt.

Der Server sichert unabhängig vom Browser weiter, auch bei Verbindungsfehlern. Er schließt die Aufzeichnung nach Fahrtende/Fehler, explizitem Dateiabschluss, Sessionwechsel, Anwendungsende oder spätestens nach einer Stunde. Ein neuer Versuch erhält einen neuen Ordner. **Testdateien jetzt abschließen** beendet nur die Aufzeichnung; eine laufende Fahrt ausdrücklich mit Stop beenden. Nach dem Beheben eines Speicherfehlers **Neuen Test aufzeichnen** verwenden. Bei Prozessabsturz/Stromausfall bleiben letzte Zwischensicherungen, ein abschließendes ZIP ist dann nicht garantiert.

Die Dateien bleiben lokal. Sie werden nicht automatisch hochgeladen. Trainingszustand und Historien-CSV können persönliche Trainings- und Streckenkoordinaten enthalten. Nur die für die Auswertung benötigten Dateien bewusst weitergeben. Schreibfehler werden im Screen gemeldet und nicht als erfolgreiche Sicherung ausgegeben.

## Unveränderte Grenzen

ERG: 100 W/geschätzt 10 Nm und vorhandene Rampen. SIM: ±3 %, keine reale virtuelle Gangkopplung. Der Assistent ersetzt keine Freigabe höherer Grenzen und keine reale KICKR-Abnahme. Lastbefehle bleiben ausschließlich in der TrainingEngine.

## Lokaler Build als Ersatz

In PowerShell 7 im vorhandenen Quellcodeordner:

```powershell
git fetch origin feat/guided-trainer-test-final
git switch -c test-guide-3501 FETCH_HEAD
./installer/windows/build-local.ps1 -Version "0.2.3501"
```

MSI und Buildlog liegen im Quellcodeordner unter `dist-msi` bzw. `build-0.2.3501.log`. Das ist unabhängig vom Speicherort der späteren Testberichte in Downloads. RouteRide vor Installation beenden. Der GitHub-MSI-Workflow vergibt seine Version anhand seiner Laufnummer.
