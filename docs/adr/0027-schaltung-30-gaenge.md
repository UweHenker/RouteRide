# ADR 0027: Schaltung wie das eigene Fahrrad – 30 Gänge, Start in Gang 10

Status: **angenommen** (Nutzerauftrag am 18. Dezember 2026: „Ändere die Schaltung analog der Anlage
(PDF). Starte immer mit Gang 10.“ Anlage: „Fahrradschaltung – alle 30 Gang-Kombinationen“). Ersetzt
die 24 gleichmäßig gestuften Standardgänge aus VS-03 ([GEARBOX.md](../GEARBOX.md)).

## Entscheidung

1. **30 Gänge** aus Kettenblättern 26/36/48 und Kassette 11/13/15/17/19/21/24/28/32/36. Übersetzung =
   Kettenblattzähne ÷ Ritzelzähne, exakt berechnet (nicht gerundet), aufsteigend sortiert in der
   Reihenfolge der Anlage: Gang 1 = 26:36 (0,722) … Gang 30 = 48:11 (4,364).
2. **Startgang 10** (26:19 = 1,368) für jede neue Fahrt; auch beim Anhalten schaltet die Automatik
   auf Gang 10 zurück, wenn sie schwerer steht.
3. **Gleiche Übersetzungen** bleiben wie am echten Rad erhalten: Gang 11/12 (1,500), 14/15 (1,714)
   und 18/19 (2,000). Die Übersetzungen dürfen deshalb gleich bleiben, aber nie fallen.
   - Manuelles Schalten („+“/„−“, Zwift Click) geht immer genau einen Gang; zwischen gleichen
     Übersetzungen ändert sich der Widerstand dann nicht.
   - Die **Automatik überspringt** gleiche Übersetzungen und schaltet direkt in den nächsten Gang mit
     anderer Übersetzung (z. B. 11 → 13).
4. **Bestand bleibt gültig:** Gespeicherte Fahrten, Verlauf und Sicherungen mit 24 Gängen lassen
   sich weiter lesen und wiederherstellen; die Schnittstellen akzeptieren 24 oder 30 Gänge
   (`max_gear` 24 oder 30). Die Testschnittstelle `PUT /sessions/{id}/gearbox` nimmt ebenfalls 24
   oder 30 Übersetzungen.
5. Lastgrenzen (300 W, 45 Nm, Steigung ±10 %) bleiben; der größte Gang ist schwerer als bisher
   (4,364 statt 3,03), die Grenzen greifen weiterhin.

## Folgen

- `domain/gearbox.py`: `DEFAULT_COMBINATIONS`, `DEFAULT_RATIOS`, `DEFAULT_START_GEAR = 10`,
  `gear_count` je Konfiguration.
- `domain/auto_shift.py`: Schritte über gleiche Übersetzungen hinweg.
- Hardwaretest durch den Nutzer: Start in Gang 10, Schalten über die gleichen Übersetzungen,
  Automatik am Anstieg.
