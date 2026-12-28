# KICKR über FTMS mit minimalem Python-Client (Laborbefund 17. Dezember 2026)

Ein eigenständiges Laborwerkzeug ([`scripts/kickr_lab/kickr_lab.py`](../scripts/kickr_lab/kickr_lab.py))
spricht den Wahoo KICKR direkt über Bluetooth-FTMS an, **ohne RouteRide-Code**. Zweck: das
Verhalten des Trainers mit einem möglichst schlanken Client prüfen, als Vergleichsbasis für
RouteRide und den früheren eigenständigen Leistungstest (mit ADR 0021 entfernt).

> **Hardwaretest.** Die Messungen unten sind reale Hardwaretests, vom Nutzer im Chat einzeln
> freigegeben und von ihm gefahren. Sie sind keine Geräteabnahme im Sinne von #9/#23 Phase B.

## Kurzfassung

- Der Trainer **quittiert alle Befehle mit `80 <Opcode> 01`** (Success): Request Control, Start, Set Target Power, Set Indoor Bike Simulation, Reset.
- **ERG regelt sauber:** 100 W und 140 W wurden nach etwa 2 s erreicht und auf **±1 W** gehalten, auch bei steigender Kadenz (58 → 71 rpm).
- **Steigungssimulation wirkt:** Bei 4 % stieg die Leistung bei ähnlicher Kadenz von etwa 93 W auf etwa 270 W.
- **Folgerung für die Watt-Fehlersuche:** Ein Leistungsproblem in RouteRide liegt sehr wahrscheinlich nicht am Trainer oder an FTMS selbst. Zu prüfen sind Befehlsfolge, Timing, Rampen, Sollwertberechnung oder die Auswertung der Messwerte in RouteRide.

## Testumgebung

| | |
|---|---|
| Trainer | Wahoo KICKR, BLE-Name `KICKR CORE 809F` (im Repo als KICKR CORE 2 geführt; Modellkennung `2A24` nicht ausgelesen) |
| Firmware | 3.6.22, Hersteller „Wahoo Fitness“ (aus `2A26`/`2A29`) |
| Rechner | Windows 11 Pro 10.0.26200, eingebautes Bluetooth, Trainer in Windows gekoppelt |
| Software | Python 3.12.10, bleak 3.1.0 (wie `backend/requirements-bluetooth.lock`) |
| Andere Apps | keine Trainer-App aktiv (Zwift, Wahoo-App, RouteRide geschlossen) |

Die Messungen entstanden mit einer Vorversion des Skripts. Sie hatte dasselbe Protokoll und dieselben Befehlsbytes, aber noch ohne Grenzwerte. Die Fassung im Repo wurde danach am Gerät nur lesend mit `info` geprüft, mit identischem Ergebnis.

## GATT-Dienste des Trainers

| UUID | Dienst |
|---|---|
| `1826` | Fitness Machine Service (FTMS) |
| `1818` | Cycling Power |
| `180D` | Heart Rate |
| `181C` | User Data |
| `FE59` | Nordic DFU |
| `A026EE06-…` | Wahoo-proprietär (nicht verwendet) |

`Fitness Machine Feature` (`2ACC`), gemeldete Target-Setting-Bits: Widerstandsstufe (Bit 2), Leistung (Bit 3), Indoor-Bike-Simulation (Bit 13).
`Supported Power Range` (`2AD8`): **0–2000 W, Schritt 1 W**.

## Verwendete Befehlsfolge

1. Notifications auf Indoor Bike Data `2AD2` und Indications auf Control Point `2AD9` abonnieren.
2. `00` Request Control, Quittung `80 00 01`.
3. `07` Start/Resume, Quittung `80 07 01`.
4. Sollwert setzen, jeweils mit Quittung `80 xx 01`:
   - ERG: `05 LL HH` (sint16 W), z. B. `05 64 00` = 100 W, `05 8C 00` = 140 W.
   - Simulation: `11 WW WW GG GG CR CW`, z. B. `11 00 00 90 01 28 33`. Das bedeutet: Wind 0, Steigung 4,00 %, Crr 0,0040, Cw 0,51 kg/m.
5. Ende: Simulation 0 %, dann `01` Reset.

Die Quittungen kamen ohne spürbare Verzögerung. Das Timeout von 5 s wurde nie erreicht. Indoor Bike Data kommt etwa **einmal pro Sekunde**, im Stand mit 0 W / 0 rpm / 0 km/h. Der KICKR sendet Flags mit Tempo, Kadenz und Leistung. Die Testvektoren in `test_kickr_lab.py` decken auch die optionalen Felder ab.

## Messergebnisse

### Nur lesen, freies Treten, 30 s

Leistung 75 → 114 W (Spitze 132 W), Kadenz 44 → 56 rpm, Tempo 15,1 → 18,6 km/h. Die Werte passen zueinander.

### ERG, Plan `20:100,20:140`

| Stufe | Sollwert | Istwert eingeregelt | bis zum Sollwert | Kadenz |
|---|---|---|---|---|
| 1 | 100 W | 99–101 W | ca. 2 s (113 → 108 → 100 W) | 57–65 rpm |
| 2 | 140 W | 139–141 W | ca. 2 s (99 → 128 → 138 W) | 65–71 rpm |

Der Sollwert sprang direkt von 100 auf 140 W, ohne Rampe. Der Trainer hat den Sprung selbst glatt umgesetzt.

### Steigung, Plan `20:0%,20:4%`

| Phase | Leistung | Kadenz | Tempo |
|---|---|---|---|
| 0 % | ca. 93 W (82–119 W) | 66–69 rpm | ca. 23 km/h |
| 4 % | ca. 270 W (253–295 W) | 59–62 rpm | ca. 19,5 km/h |

Der Widerstand stieg über etwa 6 s an. Rund 270 W bei 20 km/h und 4 % entsprechen ungefähr 85 kg Systemgewicht. Das Fahrergewicht überträgt das Werkzeug nicht, der Trainer nutzt seine eigenen Einstellungen.

## Hinweise für RouteRide

- Steuern kann immer nur **ein Client**. Läuft eine andere App, sind `80 00 05` (Control Not Permitted) oder Machine Status `FF` zu erwarten.
- Ein Sollwertsprung von +40 W braucht keine Rampe. Die Rampe von 5 W/s in RouteRide ist eine Vorsichtsmaßnahme und keine Anforderung des Trainers.
- Bei Steigungssimulation schwankt die Leistung deutlich (±20 W). Das ist normal und kein Regelfehler.
- Die Kopplung in Windows stört bleak nicht.
- Geführter Stufentest über Bluetooth oder WLAN mit der Steuerung der App: [KICKR über WLAN](KICKR_WLAN.md#geführter-erg-test).
- **Offen:** Vergleich FTMS-Leistung (`2AD2`) gegen Cycling Power (`2A63`), Verhalten unter 50 rpm, Machine Status (`2ADA`) während der Tests, ein Test auf dem Mac.

## Werkzeug benutzen

Sicherheitsgrenzen im Werkzeug: ERG höchstens 300 W, Steigung zwischen −5 und +10 %. Am Ende wird immer Simulation 0 % und Reset gesendet. Der Befehl `lesen` und der Befehl `info` senden keine Steuerbefehle.

macOS (aus dem Repository-Wurzelverzeichnis):

```bash
python3.12 -m venv .venv-kickr && source .venv-kickr/bin/activate
pip install bleak==3.1.0 pytest ruff

python scripts/kickr_lab/kickr_lab.py info
python scripts/kickr_lab/kickr_lab.py lesen 30
python scripts/kickr_lab/kickr_lab.py erg 150 60          # reale Last!
python scripts/kickr_lab/kickr_lab.py steigung 4 120      # reale Last!
python scripts/kickr_lab/kickr_lab.py plan 120:100,60:4%,60:200

pytest -q scripts/kickr_lab
ruff check --config backend/pyproject.toml scripts/kickr_lab
```

Auf dem Mac liefert CoreBluetooth keine MAC-Adressen. Die Suche über die Adresse läuft dann ins Leere, und das Werkzeug sucht nach dem Namen `KICKR CORE 809F` weiter (bis zu 15 s länger). Beim ersten Start fragt macOS nach der Bluetooth-Berechtigung für das Terminal.

Windows: dieselben Befehle mit `py -3.12 -m venv .venv-kickr` und `.venv-kickr\Scripts\activate`.

## Softwareprüfung

- `pytest -q scripts/kickr_lab`: 12 bestanden. Binärtestvektoren für Set Target Power, Simulation, Indoor Bike Data mit optionalen Feldern, Grenzwerte und Planformat.
- `ruff check` und `ruff format --check` mit `backend/pyproject.toml`: ohne Befund.
