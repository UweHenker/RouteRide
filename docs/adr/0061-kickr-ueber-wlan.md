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
