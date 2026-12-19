# Zwift Click über Bluetooth (Laborbefund 18. Dezember 2026)

Ein eigenständiges Laborwerkzeug ([`scripts/click_lab/click_lab.py`](../scripts/click_lab/click_lab.py))
liest den Zwift Click direkt über Bluetooth aus, **ohne RouteRide-Code und ohne Zwift-App oder -Konto**.
Grundlage für [ADR 0022](adr/0022-zwift-click-gangwechsel.md).

> **Hardwaretest.** Die Mitschnitte sind reale Hardwaretests mit dem Click des Nutzers, im Chat
> einzeln freigegeben. Erst lesend; das einmalige Senden von „RideOn“ hat der Nutzer ausdrücklich
> erlaubt. Seriennummern und Bluetooth-Adressen stehen bewusst nicht in diesem Dokument.

## Kurzfassung

- Der Click besteht aus **zwei Teilen**, die getrennt werben. Herstellerdaten (Firmenkennung
  `0x094A`, Zwift) beginnen mit `0A` bzw. `0B`.
- **Ohne Anmeldung** sendet der Click keine Tasten, nur alle 5 s den Batteriestand.
- **Nach einmal `RideOn`** (6 Byte ASCII, an Kanal `0003`) antworten beide Teile mit `RideOn` und
  melden danach etwa zehnmal pro Sekunde den Tastenzustand. **Keine Verschlüsselung**, kein
  Schlüsselaustausch, keine weiteren Befehle nötig.
- **Belegung:** „+“ = Bit 12, „−“ = Bit 8 (aktiv-niedrig). Teil `0A` meldet nur „+“. Teil `0B`
  meldet beide Tasten, also auch die des anderen Teils.
- Sechs gezielte Tastendrücke (3 × „+“, 3 × „−“) kamen vollständig und ohne Doppelung an. Ein Druck
  dauerte 0,3–0,4 s von „gedrückt“ bis „losgelassen“.

## Testumgebung

| | |
|---|---|
| Gerät | Zwift Click, zwei Teile, Hersteller „Zwift Inc“ |
| Hardware / Firmware | B.0 / 1.2.0 (aus `2A27` / `2A26`) |
| Batterie | 100 % |
| Rechner | Windows 11 Pro, eingebautes Bluetooth, Click **nicht** in Windows gekoppelt |
| Software | Python 3.12, bleak 3.1.0; Zwift nicht installiert |

## GATT-Profil

| Dienst / Kanal | Eigenschaften | Bedeutung (Befund) |
|---|---|---|
| `180A` Device Information | read | Hersteller, Seriennummer, Hardware, Firmware |
| `180F` Battery | read, notify | Batterie in Prozent |
| `FC82` Zwift | | herstellerspezifischer Dienst, auch in der Werbung |
| `00000002-19ca-4651-86e5-fa29dcdd09d1` | notify | Ereignisse: Tasten, Batterie, Geräteinfo |
| `00000003-19ca-4651-86e5-fa29dcdd09d1` | write without response | Befehle; hier nur `RideOn` |
| `00000004-19ca-4651-86e5-fa29dcdd09d1` | read, indicate | Antwort auf `RideOn` |
| `00000100` bis `00000102` (gleiche Basis) | write, notify | nicht benutzt, vermutlich Firmware-Update |

## Meldungen auf Kanal `0002`

Erstes Byte ist der Meldungstyp, danach Protobuf-Felder.

| Typ | Beispiel | Bedeutung |
|---|---|---|
| `23` | `23 08 ff ff ff ff 0f` | Tastenzustand. Feld 1 (`08`) ist ein Varint mit 32 aktiv-niedrigen Bits; `0xFFFFFFFF` = keine Taste |
| `23` | `23 08 ff df ff ff 0f` | Bit 12 gelöscht = **„+“** gedrückt |
| `23` | `23 08 ff fd ff ff 0f` | Bit 8 gelöscht = **„−“** gedrückt |
| `19` | `19 10 64` | Batterie, Feld 2 = 100 % |
| `2A`, `FF` | | Geräteinfo und weitere Daten; für das Schalten nicht nötig |

## Mitschnitt (gekürzt)

```
[0b] RideOn gesendet          [0b] Antwort b'RideOn'
[0a] RideOn gesendet          [0a] Antwort b'RideOn'
32,75 s  0a+0b gedrückt +     33,02 s  0a+0b losgelassen +
34,05 s  0a+0b gedrückt +     34,45 s  0a+0b losgelassen +
35,70 s  0a+0b gedrückt +     36,11 s  0a+0b losgelassen +
38,67 s  0b    gedrückt -     39,08 s  0b    losgelassen -
40,03 s  0b    gedrückt -     40,44 s  0b    losgelassen -
41,42 s  0b    gedrückt -     41,81 s  0b    losgelassen -
```

## Folgerungen

- RouteRide kann den Click **ohne Zwift** einbinden. Nötig ist nur einmal `RideOn` je Verbindung.
- Weil Teil `0B` auch „+“ des anderen Teils meldet, muss die Auswertung über beide Verbindungen
  **den gemeinsamen Zustand** bilden. Sonst würde ein „+“ doppelt schalten.
- Ein Gangwechsel entsteht nur bei der Flanke „nicht gedrückt → gedrückt“. Der wiederholte
  Zustand ist kein neuer Tastendruck.

## Offene Punkte

- Verhalten nach längerer Pause: Schläft der Click bei bestehender Verbindung ein?
- Gleichzeitiger Betrieb mit dem KICKR am selben Bluetooth-Adapter während einer Fahrt.
- Andere Click-Generationen und Firmwares (nur 1.2.0 geprüft); bei verschlüsselnden Geräten
  meldet RouteRide den Click als nicht kompatibel.

## Werkzeug benutzen

```
python scripts/click_lab/click_lab.py info        # liest nur
python scripts/click_lab/click_lab.py listen 30   # hört nur zu, sendet nichts
python scripts/click_lab/click_lab.py keys 40     # sendet einmal RideOn, zeigt Tasten
```

Benötigt `bleak` (wie `backend/requirements-bluetooth.lock`). Tests ohne Hardware:
`python -m pytest scripts/click_lab`.

## Nachtrag: ein Teil allein (18. Dezember 2026, abends)

Ist nur Teil `0B` verbunden, beantwortet er `RideOn`, sendet aber meist keine Tastenmeldungen. Mit beiden Teilen kamen alle Tastendrücke an. RouteRide verbindet deshalb den fehlenden Teil im Hintergrund nach ([ADR 0034](adr/0034-click-zweiten-teil-nachverbinden.md)).

## Nachtrag: stummer Teil (vierte Fahrt)

Teil `0B` hörte während der Fahrt auf zu senden, ohne als getrennt gemeldet zu werden. RouteRide erkennt das an fehlenden „+“-Meldungen und verbindet neu ([ADR 0035](adr/0035-click-stummer-teil-und-gefaelle.md)).

## Nachtrag: Tastensperre des linken Teils

Teil `0B` sperrt seine Tasten etwa eine Minute nach dem Verbinden, wenn die Zwift-App ihn nicht innerhalb eines Tages freigeschaltet hat. Der Neustart-Befehl `0x18` gibt eine weitere Minute ([ADR 0036](adr/0036-click-linker-teil-neustart.md)).
