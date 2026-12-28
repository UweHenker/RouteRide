# ADR 0058 – Eine Fahrttaste, größere Kernwerte

Status: angenommen am 28. Dezember 2026 (Nutzerauftrag #258, #260). Ergänzt [ADR 0051](0051-performance-cockpit.md).

## Entscheidung

1. **Eine Taste statt zwei (#258):** „▶ Start“, „⏸ Pause“, „▶ Fortsetzen“ an fester Stelle und mit fester Breite. Beschriftung und Aktion kommen nur aus dem Sessionzustand der Engine (`features/primaryControl.ts`), nie aus einer Annahme der Oberfläche. Scheitert ein Befehl, zeigt die Taste weiter den echten Zustand.
2. **Kein doppeltes Auslösen:** Während eines Befehls und 500 ms nach einem Wechsel ist die Taste gesperrt (`aria-disabled`, der Fokus bleibt). Sonst würde ein Doppelklick auf Start sofort pausieren.
3. Start und Fortsetzen sind grün, Pause gelb. Symbol und Text tragen dieselbe Aussage wie die Farbe. Beenden und Speichern bleiben getrennt. Startvoraussetzungen sind unverändert.
4. **Erste Dashboard-Zeile (#260):** Zahlen 28 bis 44 px, abhängig von der Breite der Zeile statt des Fensters; Einheiten halb so groß, Ziffern gleich breit. Auf Nutzerwunsch entfallen dort die Herkunftsangaben „berechnet“ (Distanzen) und „geschätzt“ (Ankunft); in den übrigen Kacheln bleiben sie. Berechnungen sind unverändert.

## Folgen

Es gibt weiterhin keine Tastenkürzel; Leertaste und Eingabe wirken auf die fokussierte Taste.
