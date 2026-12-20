# ADR 0038: Schaltkennlinie nach Last, Start beim Lostreten

Status: **angenommen**. Der Nutzer schrieb am 19. Dezember 2026: „Wir müssen noch eine
Abhängigkeit einbauen, die bei schneller Umdrehung und zu wenig Leistung hochschaltet und bei
langsamer Umdrehung und hoher Leistung runterschaltet. Eigentlich wie früher bei einem
Verbrennungsmotor mit Schaltgetriebe. Außerdem möchte ich, dass der LOS-Button quasi beim
Losfahren automatisch gedrückt wird.“ Ergänzt ADR 0029, 0033 und 0037.

## Befund (sechste Fahrt)

Von 260 Sekunden mit Treten lagen 99 bei 78–85 U/min und unter 100 W. Die Automatik schaltete dort
nicht hoch, weil die Leistungsuntergrenze erst ab 85 U/min griff. Der Fahrer schaltete deshalb
von Hand von Gang 4 auf Gang 27.

## Entscheidung

### 1. Schaltkennlinie wie beim Schaltgetriebe

Die Schaltpunkte hängen von der Last ab. Maßgeblich ist die Leistung, die das Streckenmodell für
Gang und Trittfrequenz verlangt, also die Leistung, die der KICKR gleich vorgibt.

| Leistung | schwerer ab | leichter unter |
|---|---|---|
| unter 60 W | 78 U/min (Sprung Richtung 100 W) | 70 U/min |
| 60–100 W | 80 U/min (Sprung Richtung 100 W) | 70 U/min |
| 100–180 W | 92 U/min | 70 U/min |
| 180–250 W | 92 U/min | 75 U/min |
| über 250 W | 92 U/min (vorsichtig) | 78 U/min (vorsichtig, je ein Gang) |

- Die Konfiguration steht in `power_floor_shift_map` und `high_power_downshift_map`.
- Zwischen den Schaltpunkten liegt immer eine Lücke von mindestens 5 U/min, damit nicht hin und
  her geschaltet wird. Die Prüfung der Konfiguration erzwingt diese Lücke.
- Wartezeiten, Leistungsfaktoren und der Sprung Richtung 100 W (ADR 0033) bleiben unverändert.

### 2. Start beim Lostreten

- Ist eine Fahrt mit dem KICKR (`ble_gear`) **bereit**, startet RouteRide sie selbst, sobald
  2 s lang mit mindestens 40 U/min und gemessener Leistung getreten wird.
- Das ist derselbe Ablauf wie beim Start-Knopf. Im Protokoll erscheint er als
  `training_action` mit `source = pedalling`.
- Eine **pausierte** Fahrt setzt RouteRide nie von selbst fort. Die Regel, dass ein Training
  nicht automatisch fortgesetzt wird, bleibt bestehen.
- MockTrainer und reine Messgeräte (`telemetry_only`) starten weiter nur per Knopf.
- In der Oberfläche steht im Zustand „bereit“: „Einfach lostreten: Nach 2 s Treten ab 40 U/min
  startet die Fahrt von selbst.“ Nachtrag: Der Hinweis entfällt mit dem Trainerlast-Block (#198); das Verhalten bleibt.

## Folgen

- Tests:
  - `test_auto_shift.py`: Kennlinie, keine Pendelschaltung, Prüfung der Konfiguration.
  - `test_auto_start.py`: Start nach 2 s, kein Start bei langsamem oder unterbrochenem Treten,
    kein Start ohne die Funktion, kein Fortsetzen nach Pause.
  - Frontend: Hinweistext.
