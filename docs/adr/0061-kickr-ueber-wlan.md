# ADR 0061 – KICKR über WLAN (Wahoo Direct Connect)

Status: angenommen am 28. Dezember 2026 (Nutzerauftrag #256); Hardwareabnahme offen. Ergänzt [ADR 0010](0010-readonly-bluetooth-telemetry.md) und [ADR 0021](0021-echte-streckenfahrt.md). [ADR 0041](0041-nur-lokale-bedienung.md) bleibt gültig.

## Kontext

Der KICKR CORE 2 kann seine Bluetooth-Dienste auch über TCP im Heimnetz anbieten („Direct Connect“, DIRCON). Wahoo veröffentlicht dazu keine Beschreibung. Das Nachrichtenformat stammt aus der offenen Nachbildung [Berg0162/DirCon](https://github.com/Berg0162/DirCon) und wurde neu geschrieben, nicht kopiert.

## Entscheidung

1. **`DirconTransport` erfüllt dieselbe Schnittstelle (`GattTransport`) wie Bluetooth.** Trainer, Lastberechnung, Gangschaltung, Grenzen (300 W, 45 Nm), Bestätigungen und Stop sind derselbe Code. Bluetooth bleibt unverändert und voreingestellt.
2. **Eigene Quelle `wifi_gear`** in Session, Historie, Diagnose und Bericht.
3. **Suche** über mDNS/DNS-SD (`_wahoo-fitness-tnp._tcp.local`) auf allen Netzwerkkarten; ersatzweise eine eingetragene IPv4-Adresse aus dem Heimnetz mit Port 36866. Gesucht wird nur in der WLAN-Einstellung.
4. **Nur Standardbibliothek**, kein `zeroconf`: Es genügt eine einmalige Anfrage; ein dauerhaft lauschender Dienst wäre mehr, als RouteRide braucht.
5. **RouteRide öffnet nur ausgehende Verbindungen.** Der eigene Server bleibt auf 127.0.0.1.
6. **Netzausfall:** Die Fahrt geht wie bei Bluetooth in den Fehlerzustand mit sichtbarer Meldung, und es folgen keine Befehle mehr. Es gibt keine automatische Neuverbindung und keine automatische Wiederaufnahme; der Nutzer sucht neu und bereitet neu vor.
7. **Nie beides zugleich:** Eine Session hat genau einen Trainer mit genau einem Transport, und die Engine lässt nur eine aktive Session zu.
8. Das Protokoll nennt Verbindungsereignisse, Fehlergrund, Soll- und Istleistung mit Zeit, aber keine Adresse.

## Nicht bestätigt

- Nachrichtenformat, Port, Dienste und Fähigkeiten am echten KICKR CORE 2.
- Inhalt der TXT-Einträge, nötige Lebenszeichen bei Leerlauf, Zahl gleichzeitiger Verbindungen.
- **Verhalten des Trainers nach einem Netzausfall.** Ein Stop kommt dann nicht mehr an; der Trainer kann die letzte Last halten.
- Ob Windows-Firewall und macOS-Freigabe „Lokales Netzwerk“ die Suche zulassen. Dafür gibt es die feste IP-Adresse.

## Folgen

Bedienung, Testablauf und Testergebnisse: [KICKR über WLAN](../KICKR_WLAN.md).

## Nachtrag 29. Dezember 2026 – Neu verbinden auf Wunsch

Das Issue verlangt nach einem Netzausfall eine kontrollierte Wiederverbindung. Punkt 6 gilt weiter: Nichts verbindet sich von allein neu, nichts fährt von allein weiter. Neu ist nur der kürzere Weg dorthin.

- Endet eine WLAN-Fahrt mit `connection_lost` oder `telemetry_lost`, zeigt die Oberfläche einen Hinweis (nicht weitertreten, der Trainer kann die Last halten) und, wenn genau diese Fahrt fortgesetzt werden kann, die Taste „Neu verbinden und weiterfahren“.
- Die Taste sucht neu (mDNS, also auch unter neuer IP-Adresse, oder die eingetragene Adresse) und lädt den Fortsetzungspunkt nach [ADR 0048](0048-letzte-fahrt-fortsetzen.md). Die bestehende automatische Vorbereitung verbindet dann einen neuen Transport. Vorbereiten sendet keine Last; gestartet wird durch Antreten oder Start (ADR 0038).
- Die abgebrochene Fahrt bleibt mit Status `fault` in der Historie; die Fortsetzung ist eine neue Session. Keine neue Schnittstelle, kein Schemawechsel; die Diagnose kennt die Bedienaktion `reconnect_clicked`.
- Bluetooth bleibt unverändert.

## Nachtrag 29. Dezember 2026 – ERG-Test in der MSI

Nutzerauftrag: „ERG-Test in die MSI aufnehmen“. Ohne Python-Umgebung war die Hardwareabnahme für den Nutzer nicht durchführbar.

- Die MSI installiert `scripts/kickr_lab/erg_test.py` und die Startmenü-Verknüpfung „RouteRide ERG-Test“. Das ist eine bewusste Ausnahme von [ADR 0021](0021-echte-streckenfahrt.md): Der Test nutzt die Trainersteuerung der App, nicht eine eigene wie die dort entfernten Programme.
- Er startet nur durch den Nutzer, sendet vor dem ausdrücklichen „ja“ keine Last und verweigert den Start, solange RouteRide auf Port 8000 läuft. Zwei Programme steuern so nie denselben Trainer.
- Die Protokolldatei muss vor dem Verbinden beschreibbar sein.
- Grenze: Wird das Fenster geschlossen statt Strg+C gedrückt, kommt kein Stop mehr an.

## Nachtrag 29. Dezember 2026 – erste Fahrt mit echtem KICKR

Protokoll des Nutzers: KICKR CORE 2 (Firmware 3.6.36, WLAN 1.4.32) unter Windows 11 mit eingetragener IP-Adresse. Damit sind am Gerät bestätigt: Nachrichtenformat, Port 36866, FTMS-Dienst, Fähigkeiten, Leistungsbereich, Messwerte, Sollleistung und Stop.

Weiter offen: automatische Suche (zwei Versuche ohne Treffer; ob der Trainer schlief, eine Firewall die Antworten verwarf oder er anders antwortet, ist nicht bekannt), Verhalten nach einem Netzausfall, Lebenszeichen auf langen Fahrten.

Zur Klärung protokolliert die Suche jetzt Zählwerte: alle von Windows gehörten Bluetooth-Geräte (`ble_scan`) und alle mDNS-Antworten (`mdns_browse`, Feld `replies`). Bleibt die WLAN-Suche leer, fragt die letzte Runde dafür zusätzlich allgemein nach Diensten im Heimnetz. Namen und Adressen werden nicht protokolliert.
