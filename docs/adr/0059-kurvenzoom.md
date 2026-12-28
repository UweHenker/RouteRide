# ADR 0059 – Zweistufiger Kartenzoom vor engen Kurven

Status: angenommen am 28. Dezember 2026 (Nutzerauftrag #259).

## Entscheidung

1. **Enge Kurve** ist eine Richtungsänderung von mindestens 60° innerhalb von 40 m. `domain/tight_curves.py` tastet die Strecke dafür alle 5 m ab und glättet über 25 m, damit GPS-Rauschen keine Kurven erzeugt. Lücken über 150 m zählen nicht. Das Ergebnis steht nur im Profil der Session (`tight_curves`); Physik und Trainerlast lesen es nicht.
2. **Zoom:** ab 100 m (oder 8 s Fahrt) vor der Kurve eine Stufe näher, ab 30 m (oder 3 s) zwei Stufen, 10 m nach der Kurve zurück. Folgt die nächste Kurve innerhalb von 50 m, bleibt die Karte nah.
3. **Ausgangsstufe** ist die Stufe vor der ersten Annäherung, auch wenn der Nutzer sie selbst gewählt hat. Zoomt der Nutzer während einer Kurve selbst, ruht die Automatik bis nach dieser Kurve.
4. Übergang 900 ms; bei „Bewegung reduzieren“ sofort. Der höchste Zoom der Karte wird nicht überschritten.
5. Schalter **Einstellungen → Karte → „Vor engen Kurven automatisch heranzoomen“**, voreingestellt an, je Browser gespeichert.

## Alternativen

- Erkennung im Browser: hätte die Streckengeometrie doppelt ausgewertet. Verworfen.
- Nur Entfernung ohne Zeit: bei schneller Abfahrt zu spät. Verworfen.

## Folgen

Die Schwellen sind mit künstlichen Kehren, S-Kurven, Kurvenfolgen und Geraden getestet. Die Feinabstimmung auf einer echten Strecke ist offen.
