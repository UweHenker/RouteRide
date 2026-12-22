# ADR 0048 – Letzte Fahrt an der Endposition fortsetzen

Status: angenommen am 20. Dezember 2026 (Nutzerwunsch: „an der letzten Position der letzten Fahrt weiterfahren. Die Werte sollen aber bei Null beginnen, also die im Training gemessene Entfernung, die Durchschnittsgeschwindigkeit und -wattzahl.“).

## Kontext

Eine abgebrochene oder beendete Fahrt ließ sich bisher nur vom Streckenanfang neu fahren. Der Nutzer möchte an der Stelle weiterfahren, an der die letzte Fahrt endete. Gefahrene Distanz, Trainingszeit, Ø Geschwindigkeit und Ø Leistung sollen für die neue Fahrt bei null beginnen. Die bestehende Regel „keine automatische Wiederaufnahme“ gilt weiter.

## Entscheidung

1. **Die Reststrecke wird eine eigene Fahrt.** `domain/route_resume.trim_segment` schneidet das Streckensegment an der Fortsetzungsposition ab und verschiebt es so, dass diese Stelle bei 0 m liegt. Höhe, geglättete Höhe, Steigung und Koordinaten bleiben die der Originalstrecke an derselben Stelle; der erste Punkt wird interpoliert. Dadurch beginnen Distanz, Restdistanz, Trainingszeit, Durchschnitte, Zusammenfassung, Historie, CSV und FIT ohne weitere Änderung bei null. Physik, Last, Automatik, Recorder und Engine als einziger Schreiber bleiben unverändert.
2. **Originalfahrt ab derselben Stelle.** `trim_original` setzt die Uhr der Originalfahrt auf den Moment, in dem sie die Fortsetzungsposition passierte. Der Vergleich (Raute, Abstand, Originalleistung) bezieht sich damit auf die Reststrecke. Ohne gültige Zeitstempel bleibt der Vergleich wie bisher „nicht verfügbar“.
3. **Startposition in der Historie.** Die Fahrt speichert `start_offset_m` in ihren Metadaten (JSON, kein Schemawechsel). Ältere Fahrten gelten als `0`. Sicherung und Wiederherstellung akzeptieren das zusätzliche Feld.
4. **Nur die letzte Fahrt.** `GET /api/v1/history/resume` liefert für die zuletzt begonnene Fahrt Strecke, Segment und die Position auf der ganzen Strecke (`start_offset_m + distance_m`) oder `null`. `null` gilt nach erreichtem Ziel, bei weniger als 10 m Rest, für noch laufende Fahrten und für Fahrten ohne Bibliotheksstrecke (siehe Nachtrag). Eine fortgesetzte Fahrt lässt sich erneut fortsetzen.
5. **Ausdrückliche Bedienung.** Im Hauptmenü erscheint „Letzte Fahrt fortsetzen“, wenn es etwas fortzusetzen gibt und keine Fahrt aktiv ist. Der Knopf lädt die Strecke aus der Bibliothek wie eine Bibliotheksauswahl; danach gelten Vorbereitung und Start wie bei jeder Fahrt (Schnellstart bereitet nach gefundenem Trainer vor, gestartet wird durch Lostreten oder Start). `POST /api/v1/sessions/from-route` nimmt dazu `start_offset_m` an und prüft es gegen das gewählte Segment (422 `invalid_start_position`).
6. **Karte und Höhenprofil während der Fahrt zeigen die Reststrecke** ab der Fortsetzungsposition. Vor der Vorbereitung zeigt die Vorschau weiterhin die ganze Strecke.

## Alternativen

- **Startversatz in der Engine, ganze Strecke im Sessionzustand:** Die Karte könnte die ganze Strecke zeigen, aber Distanz, Durchschnitte, Zusammenfassung, Historie, FIT und Originalvergleich müssten an vielen Stellen um den Versatz bereinigt werden. Fehleranfälliger; verworfen.
- **Fortsetzung beliebiger älterer Fahrten aus der Historie:** Nicht gewünscht; zurückgestellt.

## Folgen

- Die Zusammenfassung einer fortgesetzten Fahrt nennt nur deren eigene Werte. Eine Gesamtbilanz über mehrere Teilfahrten gibt es nicht.
- Wurde die Strecke inzwischen aus der Bibliothek gelöscht, erscheint beim Fortsetzen eine Fehlermeldung.
- Keine Hardwareversuche; Prüfung mit MockTrainer, pytest und Vitest.

## Nachtrag 20. Dezember 2026: Fahrten aus einer Datei

Nach der Installation von 1.1.0 fehlte der Knopf. Die Fahrt war aus einer direkt importierten GPX-Datei gestartet worden, und diese Strecke wurde bisher nicht gespeichert. Nach dem Ende der Fahrt kannte RouteRide sie nicht mehr.

- `POST /api/v1/sessions` (Fahrt aus einer Datei) legt die Datei jetzt in der Streckenbibliothek ab und verknüpft die Fahrt mit ihr. Gleiche Dateien werden über den Inhaltshash erkannt und nicht doppelt gespeichert. Ist die Bibliothek nicht verfügbar, startet die Fahrt wie bisher ohne Bibliotheksstrecke; der Fehler steht im Log (`route_keep_failed`). Damit entfällt für gefahrene Dateien das ausdrückliche Speichern aus RR-10.
- Für ältere Fahrten ohne Bibliotheksstrecke sucht `GET /api/v1/history/resume` eine Bibliotheksstrecke mit gleichem Namen, genau einem Segment und gleicher Länge (±0,5 m). Wird dieselbe Datei gespeichert, lässt sich auch eine solche Fahrt fortsetzen.


## Nachtrag 22. Dezember 2026 – auch nach einer Simulation (#227)

Simulationen stehen nicht in der Historie; ihre Endposition wird getrennt gemerkt. „Letzte Fahrt fortsetzen“ nimmt die jüngere von letzter Historienfahrt und letzter Simulation ([ADR 0052](0052-simulation-ohne-trainer.md), Nachtrag).
