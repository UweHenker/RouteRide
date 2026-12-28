# KICKR CORE 2 über WLAN (#256)

> **Stand 28. Dezember 2026:** Nur gegen einen simulierten Trainer getestet, noch nicht mit einem echten KICKR. Bluetooth bleibt der Standard. Hintergrund: [ADR 0061](adr/0061-kickr-ueber-wlan.md).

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
| … im WLAN nicht gefunden | Trainer aus, anderes Netz oder Gastnetz, oder die Firewall verwirft die Antworten. IP-Adresse eintragen. |
| … nicht erreichbar | Unter der Adresse antwortet nichts. Der Router kann sie neu vergeben haben. |
| … antwortet nicht rechtzeitig | Andere Trainer-App verbunden oder schlechter Empfang. |
| … antwortet nicht wie ein KICKR | Falsches Gerät, oder diese Firmware verhält sich anders als erwartet. Bericht unter „Trainerdiagnose und Bericht“ sichern. |

**Bricht das WLAN während der Fahrt ab, nicht weitertreten.** RouteRide hält die Fahrt an und zeigt den Fehler, kann den Trainer aber nicht mehr erreichen. Er kann die letzte Last halten.

## Geführter ERG-Test

Der Test fährt 100, 150, 200 und 150 W je 15 s und nutzt dieselbe Trainersteuerung wie die App. **Er steuert reale Last** und fragt vor dem ersten Befehl nach. Am Ende, bei Fehlern und bei Strg+C sendet er Stop. RouteRide vorher beenden.

Aus dem Verzeichnis `backend` mit aktiver Python-Umgebung:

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
| Geführter ERG-Test 100–150–200–150 W, Abbruch ohne Zustimmung, Verbindungsabbruch | bestanden, simuliert |
| Windows 11 mit echtem KICKR CORE 2: Suche, ERG-Test, Streckenfahrt | **offen** |
| Echter KICKR: WLAN während der Fahrt ausschalten, Verhalten der Last | **offen** |
| macOS | **offen** |
