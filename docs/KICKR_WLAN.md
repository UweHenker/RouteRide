# KICKR CORE 2 über WLAN (#256)

> **Stand 29. Dezember 2026:** Eine erste kurze Fahrt mit einem echten KICKR CORE 2 unter Windows 11 ist gelungen, mit eingetragener IP-Adresse. Die automatische Suche fand den Trainer dabei nicht; die Ursache ist offen. Bluetooth bleibt der Standard. Hintergrund: [ADR 0061](adr/0061-kickr-ueber-wlan.md).

## Voraussetzungen

- Der KICKR ist in der Wahoo-App mit demselben Heimnetz verbunden wie der PC.
- Firmware des Referenzgeräts laut Wahoo-App: Trainer **3.6.36**, WLAN **1.4.32**. Welche Version mindestens nötig ist, ist nicht bekannt.
- Zwift, Wahoo-App und andere Trainer-Apps sind beendet. Wie viele Verbindungen der KICKR zugleich zulässt, ist nicht bekannt.

## Einrichten

1. **Einstellungen → Trainer → Verbindung zum Trainer → WLAN (KICKR CORE 2)**. RouteRide sucht sofort und merkt sich die Wahl.
2. Findet die Suche nichts, die IP-Adresse aus der Wahoo-App eintragen und **Trainer suchen** drücken. Erlaubt sind nur Adressen aus dem Heimnetz.
3. Strecke laden und fahren wie mit Bluetooth. Virtuelle Gänge, Automatik und Lastgrenzen sind gleich.

Zurück zu Bluetooth geht es an derselben Stelle. Während einer Fahrt ist die Auswahl gesperrt. „Nur Trainerwerte lesen“ gibt es nur über Bluetooth.

## Wenn etwas nicht geht

| Meldung | Bedeutung und Abhilfe |
|---|---|
| … im WLAN nicht gefunden | Trainer schläft (kurz antreten), anderes Netz oder Gastnetz, oder die Firewall verwirft die Antworten. IP-Adresse eintragen. |
| … nicht erreichbar | Unter der Adresse antwortet nichts. Der Router kann sie neu vergeben haben. |
| … antwortet nicht rechtzeitig | Andere Trainer-App verbunden oder schlechter Empfang. |
| … antwortet nicht wie ein KICKR | Falsches Gerät, oder diese Firmware verhält sich anders als erwartet. Bericht unter „Trainerdiagnose und Bericht“ sichern. |

**Bricht das WLAN während der Fahrt ab, nicht weitertreten.** RouteRide hält die Fahrt an und zeigt den Fehler, kann den Trainer aber nicht mehr erreichen. Er kann die letzte Last halten.

### Neu verbinden nach einem Abbruch

Nach einem WLAN-Abbruch zeigt RouteRide die Meldung „WLAN-Verbindung zum Trainer unterbrochen“ und die Taste **Neu verbinden und weiterfahren**. Sie

1. sucht den Trainer neu, im Heimnetz auch unter einer neuen IP-Adresse (zum Beispiel nach einem Routerneustart oder Wechsel des WLAN); mit fester Adresse unter dieser,
2. lädt die Strecke ab der Stelle des Abbruchs wie „Letzte Fahrt fortsetzen“ und bereitet sie vor.

Vorbereiten sendet keine Last. Weiter geht es erst durch Antreten oder Start, mit 0 W Anlauf wie bei jeder Fahrt. Die unterbrochene Fahrt bleibt in der Historie; die Fortsetzung ist eine eigene Fahrt, deren Distanz, Zeit und Durchschnitte bei null beginnen ([ADR 0048](adr/0048-letzte-fahrt-fortsetzen.md)). Von allein verbindet RouteRide nie neu. Findet die Suche den Trainer nicht, gelten die Hinweise in der Tabelle oben.

### Trainer wird nicht gefunden: was das Protokoll sagt

In der Logdatei unter `%LOCALAPPDATA%\RouteRide\logs`:

- `ble_scan` (Bluetooth): `devices` zählt alle Geräte, die Windows hört, `trainers` die mit Trainerdienst. `devices` 0 spricht für Adapter oder Treiber, `devices` über 0 ohne Trainer für einen schlafenden oder belegten Trainer. `kickr_without_ftms` über 0: Ein KICKR ist da, meldet aber keinen Trainerdienst.
- `mdns_browse` (WLAN): `instances` zählt gefundene Trainer, `replies` alle Antworten aus dem Netz. `replies` 0 spricht für Firewall, Gastnetz oder ein Netz ohne antwortende Geräte.

Namen und Adressen von Geräten stehen dort nicht.

## Geführter ERG-Test

Der Test fährt 100, 150, 200 und 150 W je 15 s und nutzt dieselbe Trainersteuerung wie die App. **Er steuert reale Last** und fragt vor dem ersten Befehl nach. Am Ende, bei Fehlern und bei Strg+C sendet er Stop.

**Mit der MSI (ab 2.2.0):**

1. RouteRide, Zwift und die Wahoo-App beenden. Läuft RouteRide noch, startet der Test nicht.
2. Im Startmenü **RouteRide ERG-Test** öffnen und WLAN oder Bluetooth wählen. Bei WLAN die IP-Adresse eintragen oder leer lassen, dann sucht der Test im Heimnetz.
3. Aufsitzen, locker treten und mit `ja` bestätigen.
4. Am Ende stehen Soll- und Durchschnittsleistung je Stufe im Fenster. Das Protokoll liegt in `%LOCALAPPDATA%\RouteRide\logs` als `erg-test-….jsonl`; das Fenster nennt den genauen Ort.

Zum Abbrechen **Strg+C** drücken. Das Fenster nicht einfach schließen: Dann kommt kein Stop mehr beim Trainer an.

**Im Quellcode**, aus dem Verzeichnis `backend` mit aktiver Python-Umgebung:

```bash
python ../scripts/kickr_lab/erg_test.py wlan --log erg-wlan.jsonl
```

```bash
python ../scripts/kickr_lab/erg_test.py bluetooth --log erg-bluetooth.jsonl
```

Mit fester Adresse: `--ip` und die IP-Adresse anhängen. Das Protokoll enthält Zeiten, Soll- und Istleistung, Verbindungsereignisse und Fehler, aber keine Adresse.

## Protokoll

- Suche: DNS-SD-Dienst `_wahoo-fitness-tnp._tcp.local`; TCP-Port aus der Antwort, sonst 36866.
- Nachricht: 6 Byte Kopf (Version 1, Art, laufende Nummer, Antwortcode, Länge mit dem höchsten Byte zuerst) und Inhalt; UUIDs mit 16 Byte.
- Arten: Dienste suchen, Merkmale suchen, lesen, schreiben, Meldungen einschalten, Meldung.
- Darüber läuft FTMS wie bei Bluetooth: `2AD2` Messwerte, `2AD9` Steuerung, `2ACC` Fähigkeiten, `2AD8` Leistungsbereich.

Quelle ist die Nachbildung [Berg0162/DirCon](https://github.com/Berg0162/DirCon), nicht Wahoo. Allgemeines zum WLAN des KICKR CORE 2: [DC Rainmaker](https://www.dcrainmaker.com/2025/11/wahoo-kickr-core-2-in-depth-review.html), [Wahoo](https://support.wahoofitness.com/hc/en-us/articles/28414095351826). ANT+ ist nicht enthalten.

## Testergebnisse

| Prüfung | Stand |
|---|---|
| Nachrichtenformat, zerteilte und fehlerhafte Pakete, Zeitüberschreitung, Ablehnung | bestanden, simuliert |
| Suche mit einer und mehreren Antworten, feste Adresse, fremde Adressen abgelehnt | bestanden, simuliert |
| Ganze Fahrt über die API, Pause, Stop, Verbindungsabbruch, nur eine Verbindung | bestanden, simuliert |
| Neu verbinden nach Abbruch: nur auf Wunsch, Fortsetzung ab Abbruchstelle, keine Last beim Vorbereiten | bestanden, simuliert |
| Echter KICKR: Neu verbinden nach Abbruch, auch mit neuer IP-Adresse | **offen** |
| Geführter ERG-Test 100–150–200–150 W, Abbruch ohne Zustimmung, Verbindungsabbruch | bestanden, simuliert |
| Windows 11 mit echtem KICKR CORE 2, feste IP-Adresse, 29. Dezember 2026: verbinden, Messwerte, Start durch Antreten, Laststeuerung, Automatik, Stop | **bestanden**: 70 s, 166 m, 58 von 58 Befehlen bestätigt (Median rund 50 ms, höchstens 125 ms); Istleistung am gleichmäßigen Anstieg meist höchstens 6 W, einmal 11 W neben dem Sollwert |
| Windows 11 mit echtem KICKR CORE 2: automatische Suche | **offen**: zwei Versuche ohne Treffer |
| Windows 11 mit echtem KICKR CORE 2: ERG-Test, lange Fahrt | **offen** |
| Echter KICKR: WLAN während der Fahrt ausschalten, Verhalten der Last | **offen** |
| macOS | **offen** |
