# ADR 0046 – Erwartete Ankunftszeit und betonte Hauptwerte

Status: angenommen am 20. Dezember 2026 („Erstelle Issues und setze sie dann um“, #188, #189).

## Kontext

Nach den Probefahrten wünscht der Nutzer, dass Geschwindigkeit und Leistung fett stehen und die Durchschnitte (#175) darunter in derselben Kachel (#188). Außerdem soll die an die aktuelle Fahrt angepasste erwartete Ankunftszeit in gleicher Schrift in der fünften Zeile stehen, unter „Gefahrene Distanz der Originalfahrt“ und über den Steuertasten (#189).

## Entscheidung

1. **Darstellung (#188).** Der aktuelle Wert in „Geschwindigkeit“ und „Leistung“ ist fett, der Durchschnitt steht als eigene Zeile darunter („Ø 25,1 km/h“), kleiner und normal. Die Zeile darunter (Steigung, Höhe, Herzfrequenz) rückt 16 px nach unten. Nur CSS/Markup.
2. **Restfahrzeit in der Domäne (#189).** `domain/arrival.py` berechnet `expected_remaining_s` (aktive Fahrzeit bis zum Ziel):
   - Mit Zeitstempeln der Originalfahrt wird deren Restzeit ab der eigenen Position mit dem eigenen Tempo skaliert: eigene Trainingszeit / Zeit der Originalfahrt bis zur selben Stelle. Anstiege und Abfahrten auf dem Rest gehen so ein. Stillstand der Originalfahrt vor dem Losfahren und nach dem Ziel zählt nicht.
   - Ohne Zeitstempel (oder hinter dem Ende der Originalaufzeichnung): Restdistanz / Ø Geschwindigkeit.
   - Unter 100 m gefahrener Strecke `null`, am Ziel 0.
   Die TrainingEngine liefert den Wert im Sessionzustand (REST und Live-Stream); sie bleibt einziger Schreiber.
3. **Uhrzeit in der Oberfläche.** Die Kachel „Erwartete Ankunft“ zeigt Rechneruhr + Restfahrzeit als „14:35 Uhr“, „Unbekannt“ ohne Schätzung oder bei veralteten Daten und „Ziel erreicht“ am Ziel. Die Uhr wird alle 5 s aufgefrischt, damit eine Pause die Ankunft sichtbar nach hinten schiebt.

## Alternativen

- **Restdistanz / aktuelle Geschwindigkeit:** springt bei jedem Anstieg. Verworfen.
- **Nur Ø Geschwindigkeit:** übersieht Anstiege auf dem Rest der Strecke; bleibt als Rückfall ohne Zeitstempel.
- **Uhrzeit im Backend:** Die Anzeige soll der Uhr des Rechners folgen, auf dem gefahren wird; das Backend liefert deshalb nur die Dauer.

## Folgen

- Kein Schemawechsel, kein Eingriff in Last, Physik, Automatik oder Recorder.
- Am Anfang einer Fahrt schwankt die Schätzung stärker; sie stabilisiert sich mit zunehmender Strecke.
- Prüfung mit pytest, Vitest und Playwright (MockTrainer); keine Hardwareversuche.
