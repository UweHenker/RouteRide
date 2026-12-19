# ADR 0042 – Live-Durchschnitte und Zusammenfassung als PDF

Status: angenommen am 19. Dezember 2026 („Bitte erzeuge zwei neue Issues und setze sie dann um“, #175, #176).

## Kontext

Während der Fahrt fehlten die Durchschnittsgeschwindigkeit und die Durchschnittsleistung seit Trainingsbeginn (#175). Nach dem Ende wünscht der Nutzer eine Zusammenfassung mit Trainingszeit, Kilometern, Ø Geschwindigkeit, Höhenmetern und Ø Trittfrequenz, die sich als PDF speichern lässt (#176). Die Trainingsbilanz (#73) hatte bereits zeitgewichtete Mittelwerte aus den gespeicherten Rohdaten, aber keine Distanz und keine Höhenmeter, und sie öffnete sich nur per Klick.

## Entscheidung

1. **Live-Durchschnitte in der TrainingEngine.** Eine reine Domänenklasse `RideAverage` (`domain/ride_average.py`) integriert die gemessene Leistung über die Zeit jedes laufenden Ticks. Die Intervalllänge ist der tatsächliche Zuwachs der Trainingszeit. 0 W zählt mit, fehlende oder ungültige Werte zählen nicht, Pausen tragen keine Zeit bei. Die Ø Geschwindigkeit ist Distanz durch aktive Trainingszeit. Beide Werte kommen als `average_speed_mps` und `average_power_w` in den Sessionzustand (REST und Live-Stream) und stehen in denselben Kacheln wie „Geschwindigkeit“ und „Leistung“ („28,4 km/h · Ø 25,1 km/h“). Es bleibt bei zwölf Kacheln. Die Engine bleibt einziger Schreiber; Last, Physik und Recorder bleiben unverändert.
2. **Die Zusammenfassung erweitert den lesenden Analysepfad.** `GET /api/v1/history/{id}/analysis` liefert zusätzlich `distance_m`, `average_speed_mps` (Distanz durch aktive Zeit) und `ascent_m`. `ascent_m` ist die Summe aller positiven Höhendifferenzen zwischen aufeinanderfolgenden gültigen aufgezeichneten Höhen (`elevation_m`, bereits geglättet). Ohne Höhenwerte ist der Wert `null`, nicht 0. Kein Schemawechsel.
3. **Der Dialog öffnet sich automatisch.** Nach „Training endgültig beenden“ und wenn die beobachtete Fahrt das Streckenziel erreicht, öffnet sich der Dialog „Zusammenfassung“ einmal; zuvor hieß er „Trainingsbilanz“. Oben stehen die fünf gewünschten Werte, darunter die bisherige Bilanz. Ein erneutes Laden der Seite öffnet ihn nicht erneut, der Button „Zusammenfassung“ bleibt.
4. **PDF ohne neue Abhängigkeit.** `GET /api/v1/history/{id}/summary.pdf` liefert eine einseitige PDF-1.4-Datei als Download (`routeride-zusammenfassung-<Datum>.pdf`). Ein kleiner Schreiber in `domain/summary_pdf.py` nutzt nur die Standardschriften Helvetica/Helvetica-Bold mit WinAnsiEncoding; Umlaute, „Ø“ und „·“ sind damit darstellbar. Der Streckenname aus dem GPX ist untrusted: Er wird escaped, Steuerzeichen werden entfernt, und er ist auf 90 Zeichen begrenzt. Vor Abschluss der Speicherung antwortet der Endpunkt mit 409, für unbekannte Fahrten mit 404. Simulierte Quellen und unvollständige Aufzeichnungen sind im PDF vermerkt.

## Alternativen

- **PDF-Bibliothek** (reportlab, fpdf2): Für eine Seite mit Text wäre das eine zusätzliche Abhängigkeit im MSI ohne Nutzen. Verworfen.
- **Browserdruck** („Drucken → Als PDF sichern“): Das hängt vom WebView und Druckdialog ab und erzeugt keine Datei mit festem Namen im Download-Ordner. Verworfen.
- **Durchschnitte im Frontend aus Live-Werten:** Beim Neuladen der Seite oder bei Lücken im Stream wäre das ungenau. Verworfen zugunsten der Engine.

## Folgen

- Die Durchschnitte in der Kachel stimmen mit Bilanz und PDF überein; kleine Abweichungen sind möglich, weil die Bilanz aus den gespeicherten Datensätzen rechnet.
- Höhenmeter beruhen auf den geglätteten Höhen der GPX-Strecke an der gefahrenen Position, nicht auf einem Barometer.
- Keine Hardwareversuche; Prüfung mit MockTrainer, pytest, Vitest und Playwright.
