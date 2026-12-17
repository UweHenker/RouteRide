# Eigenständiger KICKR-Leistungstest (#139)

> **Abgelöst durch [ADR 0021](adr/0021-echte-streckenfahrt.md) (RR-RIDE-1, Dezember 2026).** Die hier beschriebene Funktion ist aus RouteRide entfernt. Das Dokument bleibt nur als Verlauf erhalten.

Ein eigenes Windows-Programm prüft die Bluetooth-FTMS-Leistungssteuerung am Wahoo
KICKR CORE 2 (**KICKR CORE 809F**). Dafür sind keine RouteRide-Sitzung, keine GPX-Datei und
keine virtuelle Schaltung nötig. Grundlage ist der vorhandene [Bluetooth-Test](TRAINER_DIAGNOSTICS.md).
Die Architektur ist in [ADR 0020](adr/0020-standalone-stage-power-test.md) beschrieben.

## Starten

- Nach der MSI-Installation: Startmenü → **RouteRide KICKR-Leistungstest**.
- Oder das ZIP **RouteRide-KICKR-Leistungstest-…-win-x64.zip** vollständig entpacken und
  **KICKR-Leistungstest.cmd** öffnen.
- Ohne Trainer zum Ausprobieren: `KICKR-Leistungstest.cmd --simulation`. Dabei wird keine
  Bluetooth-Verbindung aufgebaut.

RouteRide, Zwift, die Wahoo-App und andere Trainer-Apps vorher schließen. Ein Trainer verbindet
sich per Bluetooth meist nur mit einer App gleichzeitig. Ist der KICKR belegt, nennt das Programm
die Freigabe: Apps schließen, Smartphone-Bluetooth aus, KICKR 10 s stromlos machen, erneut suchen.

## Ablauf

1. **Trainer auswählen und verbinden.** Eingabetaste startet die Suche. Gefundene Trainer erscheinen
   nummeriert; KICKR CORE 809F steht als „empfohlen“ oben. Nach der Auswahl liest das Programm die
   FTMS-Fähigkeiten und den unterstützten Leistungsbereich. Es sendet dabei keine Steuerbefehle.
   Der Bereich muss 100–200 W in 5-W-Schritten exakt abbilden, sonst endet das Programm ohne Last.
2. **Startfreigabe.** Gleichmäßig mit etwa 80–90 U/min treten, dann `START` eingeben und die
   Eingabetaste drücken. Ohne diese Eingabe wird keine Last zugeschaltet. Die Kadenz muss beim Start
   frisch und zwischen 70 und 110 U/min liegen.
3. **Test.** Der Trainer erhält nacheinander die festen Sollwerte **100 W → 150 W → 200 W → 150 W**.
   Jede Stufe dauert **15 s ab der FTMS-Bestätigung des Stufensollwerts**. Dazwischen liegen
   kontrollierte Übergänge mit 5 W pro Sekunde, jeder Schritt einzeln bestätigt. Sie zählen
   zusätzlich (zusammen 46 s, nominal 106 s). Jede Sekunde zeigt eine Zeile Phase, Restzeit,
   **angeforderte** Leistung, vom Trainer **bestätigten** Sollwert, **gemessene** Leistung, Kadenz
   und den nächsten Schritt.
4. **Ergebnis.** Laststeuerung beenden (FTMS Stop) und trennen. Das Programm sagt ausdrücklich, ob
   beides bestätigt wurde. Danach folgen die Auswertung je Stufe und die Dateipfade.

**Stop:** Die Eingabetaste oder Strg+C beendet den Test jederzeit, auch während auf eine
Bestätigung gewartet wird. Es gibt keinen automatischen Neustart; nach jedem Ende wird das Programm
neu gestartet. Wurde Stop oder Trennung nicht bestätigt, erscheint ein ACHTUNG-Hinweis: aufhören zu
treten und den KICKR vom Strom trennen.

## Grenzen und Abbrüche

Die Grenzen entsprechen dem integrierten Leistungsstufentest ([ADR 0019](adr/0019-power-steps-duration-and-evaluation.md)):
Sollwert höchstens 200 W, 30 Nm Kurbelmoment beim Senden, Rampe 5 W/s. Sofortiger Abbruch bei
Kadenz unter 55 oder über 120 U/min, über 260 W Messleistung oder Messwerten, die älter als 3 s
sind oder fehlen. 65–110 U/min und 230 W dürfen höchstens 3 s verletzt sein; solange sie verletzt
sind, wird kein neuer Sollwert gesendet. Höchstdauer 300 s. Die Bluetooth-Schicht lässt nur
Steuerung anfordern, Start, Stop und Sollleistungen von 0 bis 200 W zu.

Jede Meldung nennt den nächsten Schritt, zum Beispiel bei ausgeschaltetem Bluetooth, keinem
gefundenen Trainer, belegter Verbindung, ungeeignetem Leistungsbereich, ausbleibender
FTMS-Bestätigung, abgelehntem Sollwert, fehlenden oder veralteten Messwerten und Verbindungsverlust.

## Dateien

Gespeichert wird immer, auch bei Fehlern und Abbruch, in `Downloads\RouteRide-Leistungstest`. Fehlt
der Downloadordner, wird `%LOCALAPPDATA%\RouteRide\Diagnose` verwendet. Mit `--output-dir` lässt
sich ein anderer Ordner wählen. Die Pfade erscheinen am Ende.

- `KICKR-Leistungstest-…Z.json`: Programmversion, Trainername, Leistungsbereich, FTMS-Featurebits,
  Zeitstempel, Phasen, alle FTMS-Befehle und -Antworten als Bytes, Abschluss- oder Abbruchgrund,
  Stop- und Trennbestätigung sowie Stufenauswertung.
- `KICKR-Leistungstest-…Z.csv`: alle Messwerte mit Zeit, Phase, Stufe, angeforderter und
  bestätigter Leistung, gemessener Leistung und Kadenz (Semikolon-getrennt).
- `KICKR-Leistungstest-…Z.zip`: beide Dateien zum Weitergeben.

Bluetooth-Adressen, Streckendaten und Zugangsdaten sind nicht enthalten. Wer die Dateien
weitergibt, gibt die Leistungs- und Kadenzwerte weiter.

## Auswertung und Abnahme

Je Stufe werden die Messwerte ab 5 s nach der Bestätigung gemittelt und mit ±5 % (mindestens
±5 W) verglichen. Das ist ein Hinweis, keine automatische Hardwareabnahme. Reihenfolge, Dauer,
Fehlerfälle und Stop sind mit einem simulierten Trainer und einem Fake-GATT-Transport geprüft
(`backend/tests/test_kickr_power_test.py`). Ob der KICKR die Leistung tatsächlich erreicht, ist
anschließend am Gerät anhand der Messwerte zu prüfen; dieser Hardwaretest steht noch aus.

## Entwicklung

```powershell
cd backend
..\.venv\Scripts\python.exe -m routeride.kickr_power_test --simulation --output-dir ..\tmp-leistungstest
..\.venv\Scripts\python.exe -m pytest -q tests/test_kickr_power_test.py
```

Ein echter Lauf benötigt die optionale Bluetooth-Installation (`requirements-bluetooth.lock`).
