# ADR 0022: Gangwechsel mit Zwift Click

Status: **angenommen** (Nutzerauftrag am 18. Dezember 2026: Issue anlegen und Funktion umsetzen).
Ergänzt ADR 0005 (UI-Gangwahl) und ADR 0021 (echte Streckenfahrt). Setzt Lastenheft F19 und
Backlog VS-01/VS-02 um.

## Kontext

Der Nutzer fährt den KICKR mit Zwift Cog, also mit nur einem Ritzel. Geschaltet wird virtuell; bisher
nur über „+“/„−“ in der RouteRide-Oberfläche. Der [Laborbefund](../ZWIFT_CLICK_LAB.md) vom
18. Dezember 2026 zeigt, dass der Click des Nutzers (Firmware 1.2.0) nach einem einfachen `RideOn`
seine Tasten unverschlüsselt meldet.

## Entscheidung

1. **Ausdrückliches Verbinden.** RouteRide verbindet den Click nur auf Klick „Zwift Click verbinden“
   (wie beim Trainer: der Start sucht keine Geräte). Nur wenn Bluetooth aktiviert ist
   (`--bluetooth`, im Windows-Installer gesetzt).
2. **Beide Teile.** RouteRide sucht 8 s nach Geräten mit Zwift-Herstellerkennung `0x094A` und Dienst
   `FC82`, verbindet bis zu zwei Teile, abonniert Kanal `0002` und `0004` und sendet je Teil genau
   einmal `RideOn`. Antwortet kein Teil mit `RideOn` innerhalb von 5 s, gilt der Click als nicht
   kompatibel und wird getrennt. Weitere Schreibbefehle gibt es nicht.
3. **Ein Druck, ein Gang.** Der Tastenzustand aller verbundenen Teile wird vereinigt. Nur der Wechsel
   von „nicht gedrückt“ zu „gedrückt“ schaltet: „+“ (Bit 12) einen Gang schwerer, „−“ (Bit 8) einen
   leichter. Langes Halten schaltet nicht wiederholt. Der erste Zustand nach dem Verbinden gilt als
   Ausgangslage, damit beim (Wieder-)Verbinden nie geschaltet wird (Lastenheft Q10).
4. **Gleicher Weg wie die Oberfläche.** Der Click ruft dieselbe Gangwahl der Trainings-Engine auf wie
   die „+“/„−“-Tasten. Es gelten dieselben Regeln: nur bei bereitem oder laufendem Training,
   Ganggrenzen 1–24, die Last folgt dem Gang wie bisher (ADR 0021). Als Eingabequelle wird `click`
   gespeichert. Ein abgelehnter Tastendruck (z. B. in der Pause) wird im Diagnoseprotokoll vermerkt,
   nicht still verworfen.
5. **Status sichtbar.** `click_status` im Trainingszustand und unter `GET /api/v1/click`:
   `not_integrated` (Bluetooth aus), `disconnected`, `connecting`, `connected`, `incompatible`,
   `lost`. Bei Verbindungsverlust keine automatische Wiederverbindung; die Oberfläche bietet
   „Zwift Click verbinden“ erneut an. Die Gangwahl über die Oberfläche bleibt immer verfügbar.
6. **Datenschutz.** Bluetooth-Adressen und Seriennummern werden weder angezeigt noch protokolliert.
   Der Status nennt nur die Anzahl verbundener Teile und den Batteriestand.

## Folgen

- Neue Bausteine: Protokoll-Dekodierung (`domain/click_protocol.py`), Bluetooth-Anbindung
  (`adapters/bleak_click.py`), Dienst (`application/click.py`), API (`api/click.py`), Oberfläche im
  Bereich Trainereinstellungen.
- Tests mit Fake-Transport: Doppelmeldung beider Teile, Flanken, Ausgangslage, Verbindungsverlust,
  Pause, Ganggrenzen, fehlende `RideOn`-Antwort.
- Hardwaretest durch den Nutzer: Fahrt mit KICKR und Click gleichzeitig, längere Pause ohne
  Tastendruck, Verbindungsverlust.
