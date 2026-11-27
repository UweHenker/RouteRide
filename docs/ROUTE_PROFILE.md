# RR-04 – Streckenprofil

Nach dem GPX-Import zeigt die Oberfläche Distanz, Höhengewinn, eine offline nutzbare Höhenkurve und die Steigung ausgewählter Profilpunkte. Der Schieberegler wählt berechnete Vorschaupunkte, keine laufende Trainingsposition. Die Mock-Demo bleibt unabhängig. Die Datei wird weiterhin nicht gespeichert; Training und Bibliothek folgen separat.

## Ausprobieren (Mac)

Vor dem Merge dieses PR:

```sh
cd ~/src/RouteRide
git fetch origin
git switch feat/rr-04-route-profile
git pull --ff-only
cd backend
../.venv/bin/python -m pip install -r requirements.lock
../.venv/bin/python -m uvicorn routeride.main:app --host 127.0.0.1 --port 8000
```

Voraussetzung: Repository und Python-3.12-venv bestehen bereits. Andernfalls im Repository zuerst `python3.12 -m venv .venv`. Alte Server vorher mit Strg+C beenden. Zweites Terminal:

```sh
cd ~/src/RouteRide/frontend
export PATH="$(brew --prefix node@22)/bin:$PATH"
npm ci
npm run dev
```

[RouteRide öffnen](http://127.0.0.1:5173), `fixtures/gpx/synthetic-profile.gpx` auswählen und „GPX einlesen“ drücken. Erwartet: „Synthetischer Hügel“, **1,00 km**, **20 m Höhengewinn**, Anstieg +4 %, am Ende −4 %. Profilpunkt-Auswahl per Maus oder Pfeiltasten; die geglättete Gipfelhöhe liegt bei 119,5 m. Auch eigene GPX-1.1-Dateien funktionieren. `synthetic-track.gpx` demonstriert getrennte Segmente und eine fehlende Höhe.

Windows: dieselben Git-Schritte; Backend mit `..\.venv\Scripts\python.exe` gemäß README starten. Nach Merge auf main zurückwechseln und `git pull --ff-only` ausführen.

## Rechenmodell

- **Distanz:** horizontale Großkreisstrecke nach Haversine auf einer Kugel mit festgelegtem Radius 6.371.008,8 m. Das ist eine Näherung und keine ellipsoidische WGS84-Vermessung. Höhenunterschiede verlängern diese Distanz nicht. Datumsgrenze wird korrekt über den kürzeren Längengradabstand behandelt.
- **Segmente:** lokale Distanz beginnt pro Segment bei 0. Die Gesamtdistanz ist die Summe aller segmentinternen Strecken. Ein globaler Offset dient nur der Darstellung. Zwischen verschiedenen Tracks/Segmenten wird weder Distanz noch Anstieg ergänzt; eine gemeinsame Kilometerposition an einer Grenze verbindet sie nicht.
- **Doppelte Positionen:** aufeinanderfolgende Positionen im Abstand von höchstens 1 µm werden für das Profil zusammengefasst und gemeldet. Unterschiedliche oder teilweise fehlende Höhen derselben Position bleiben unbekannt. Das ursprüngliche Importmodell und seine Punktzahlen werden nicht verändert. Keine Division durch Null oder Anrechnung senkrechter Höhensprünge.
- **Höhengewinn:** Summe positiver Originalhöhen-Differenzen benachbarter, bekannter Profilpunkte innerhalb desselben Segments. Nicht aus der geglätteten Kurve abgeleitet. GPS-Höhenrauschen kann den Wert erhöhen; es gibt noch keine barometrische Korrektur oder Ausreißerentfernung. Fehlende Höhen machen den Wert unvollständig (`ascent_complete=false`). Gibt es keine auswertbare Kante, ist der unvollständige Wert `null`, keine behauptete Null.
- **Glättung:** das Originalhöhenprofil ist zwischen Punkten linear. Für jeden Profilpunkt wird das Integral dieses Profils über ein zentriertes **50-m-Fenster** durch dessen tatsächliche Breite geteilt. Das Ergebnis hängt von Streckenlänge statt Punktdichte ab. Fenster werden an Segmentgrenzen und fehlenden Höhen abgeschnitten, niemals über Lücken gezogen. Dadurch werden Endhöhen und kurze Segmente gedämpft; das verändert den separat berechneten Höhengewinn nicht. Einzelne bekannte Punkte behalten ihre Höhe, ihre Steigung bleibt unbekannt.
- **Steigung:** distanzgewichteter Mittelwert der ursprünglichen Abschnittssteigungen im selben Fenster, also `100 * (Höhe rechts - Höhe links) / Fensterbreite`. Sie ist separat geglättet und nicht durch nachträgliches Differenzieren der geglätteten Vorschau berechnet. Einheit Prozent, keine Grad. Keine Begrenzung auf Trainergrenzen in der Route Engine.
- **Interpolation:** `interpolate(segment, position_m)` liefert Originalhöhe, geglättete Höhe und geglättete Steigung durch lineare Interpolation der berechneten Profilpunkte. Laufzeit O(log n). Segment muss explizit gewählt werden; außerhalb liegende/nicht endliche Positionen und leere Segmente ergeben `ValueError`. Enthält eine Interpolationskante unbekannte Werte, bleibt der jeweilige Wert unbekannt. Keine Extrapolation, keine Verbindung von Segmenten, Koordinateninterpolation wie unten beschrieben.

Alle Berechnungen sind reine Domänenfunktionen ohne API-, BLE- oder UI-Abhängigkeit. Glättung O(n log n), Speicher O(n); keine zusätzlichen Abhängigkeiten. Der 50-m-Wert ist initial festgelegt, noch keine Nutzerkonfiguration.

## API und Vorschau

`POST /api/v1/routes` bleibt ein zustandsloser Upload mit `stored=false`. Zusätzlich liefert `profile`:

- `distance_m`, `ascent_m`, `ascent_complete`, `smoothing_window_m`, `preview_limited`;
- `segments` mit nullbasiertem `track_index`, `segment_index`, `offset_m`, `distance_m`;
- Vorschaupunkte mit lokaler `distance_m`, geglätteter `elevation_m`, `grade_pct`, originalen `latitude_deg`/`longitude_deg` und `break_before`.

RR-MAP ergänzt Koordinaten in der Domäneninterpolation: Breite und Länge werden linear entlang der Profilkante interpoliert, Länge über den kürzeren Übergang der Datumsgrenze. Das ist eine Näherung, keine geodätische Interpolation. Die frühere Einschränkung auf reine Höhendaten ist damit erweitert. Die Karte trennt GPX-Segmente; fehlende Höhen unterbrechen nur die Höhenkurve. Die gemeinsame Vorschau kann auch feine Kartenkurven auslassen. Bedienung: [MAP.md](MAP.md).

Parser und Profilberechnung laufen gemeinsam im Threadpool. Bestehende Upload-/XML-Grenzen und Fehlercodes bleiben bestehen. Keine persönlichen Routen, Serverzustände oder Zwischenprofile werden gespeichert oder protokolliert.

Die HTTP-/SVG-Vorschau enthält höchstens **2.000 Punkte insgesamt und die ersten 100 Segmente**. Das Punktbudget wird gleichmäßig auf diese Segmente verteilt; Auswahl gleichmäßig über Punktindizes, einschließlich Endpunkten. Dadurch können schmale Gipfel in der Zeichnung fehlen. Segmentgrenzen und ausgelassene unbekannte Höhen werden mit `break_before` erhalten und vom UI niemals verbunden. Ein Hinweis kennzeichnet jede Reduktion. Kennzahlen und vollständiges Domänenprofil verwenden sämtliche importierten Punkte. Der Schieberegler betrachtet nur Vorschaupunkte und behauptet keine interpolierte Trainingsfahrt.

## Referenztests

`backend/tests/test_route_profile.py` verwendet analytische Äquatorstrecken: 200 m Länge mit ±10 % oder 0 %, 20 m Anstieg; ein 100-m-Dreieck mit 10-m-Gipfel hat bei 50-m-Fenster einen geglätteten Gipfel von 7,5 m. Zusätzliche Punkte auf denselben Geraden ändern das Ergebnis nicht. Weitere Fälle: Interpolation, Unbekannt-Lücken, Segmentsprünge, leere/kurze Segmente, Duplikate, Datumsgrenze, Antipoden, ungültige Werte und begrenzte Vorschau. API-Tests prüfen den tatsächlichen Uploadvertrag. Vitest prüft Anzeige und getrennte SVG-Pfade; Playwright importiert den synthetischen Hügel über Browser/Vite/API und bedient die Profilpunktauswahl.

Prüfbefehle im README. Windows-CI bleibt maßgeblich für die freigegebene Windows-/Python-3.12-/Node-22-Baseline. Kein Test greift auf reale Hardware zu.
