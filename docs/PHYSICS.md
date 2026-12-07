# RR-05 – Fahrphysik

Die Physics Engine berechnet virtuelle Geschwindigkeit und Distanz aus Leistung, Steigung und Fahrwiderständen. Sie ist eine reine, deterministische Domänenkomponente. Ein sichtbares Rechenbeispiel im Browser und ein CLI-Beispiel verwenden dieselbe Python-Berechnung. Keine Hardware, keine Gerätegeschwindigkeit als Streckenfortschritt, keine eigenständige Fahrphysik im Browser.

## Auf dem Mac ausprobieren

Im bestehenden Repository zunächst beide laufenden Server mit **Control+C** beenden. Im Projektordner:

```sh
git fetch origin
git switch feat/rr-05-physics
git pull --ff-only
cd backend
../.venv/bin/python -m pip install -r requirements.lock
../.venv/bin/python -m uvicorn routeride.main:app --host 127.0.0.1 --port 8000
```

Zweites Terminal, im Projektordner:

```sh
cd frontend
export PATH="$(brew --prefix node@22)/bin:$PATH"
npm ci
npm run dev
```

[RouteRide öffnen](http://127.0.0.1:5173) bzw. mit Cmd+R aktualisieren. Unter **Werkzeuge → Fahrphysik ausprobieren** Leistung, Steigung und andere Werte einstellen und **„Fahrt berechnen“** drücken. Jede Berechnung beginnt neu mit der gewählten Ausgangsgeschwindigkeit und Distanz 0; es gibt keinen automatisch laufenden Timer oder gespeicherten Trainingszustand.

Beispiele bei **200 W**, **18 km/h** Ausgangsgeschwindigkeit, **85 kg** Gesamtmasse, **0 m/s Wind** und **10 s**:

| Steigung | Geschwindigkeit am Ende | Zurückgelegte Distanz |
|---|---:|---:|
| 0 % | ca. 25,7 km/h | ca. 62,3 m |
| +5 % | ca. 15,1 km/h | ca. 45,2 m |
| −5 % | ca. 37,4 km/h | ca. 80,6 m |

Bei 0 W und 18 km/h auf der Ebene: ca. 14,6 km/h und 45,0 m. Bei „Leistungswert fehlt“ wird dagegen gar nicht integriert: 0 m, die Ausgangsgeschwindigkeit bleibt als eingefrorener Zustand erhalten. Das bedeutet keinen bestätigten Stopp eines realen Trainers.

Ohne Server im Ordner `backend`:

```sh
../.venv/bin/python -m routeride.physics_demo
```

Windows: dieselben Git-Schritte, Python-Aufrufe mit `..\.venv\Scripts\python.exe`, Frontend gemäß README. Nach Merge auf main zurückwechseln und `git pull --ff-only` ausführen. Python 3.12 und Node 22 bleiben Projektbaseline. Auf einem frischen Rechner zuerst die Installation aus dem README durchführen.

## Modell und Einheiten

Gemäß Architektur §6, mit `theta = atan(grade_pct / 100)`:

```text
F_gravity = m * g * sin(theta)
F_rolling = Crr * m * g * cos(theta)
u = v + wind
F_air = 0.5 * rho * CdA * u * abs(u)
F_drive = min(max_drive_force, eta * power / max(v, drive_speed_floor))
a = (F_drive - F_gravity - F_rolling - F_air) / (m + rotating_mass)
```

Positive Steigung ist bergauf, positiver Wind ist Gegenwind, negativer Wind ist Rückenwind. Ist Rückenwind schneller als die virtuelle Fahrt, wirkt die aerodynamische Kraft in Fahrtrichtung. Alle Werte intern in SI: m/s, m, s, W, kg, N; Steigung in Prozent, keine Grad. Nur Anzeige/Eingabe der Geschwindigkeit wird zwischen km/h und m/s umgerechnet.

Die Gesamtmasse wirkt auf Hang- und Rollwiderstand. Die äquivalente Rotationsmasse erhöht ausschließlich die Beschleunigungsträgheit. `g = 9,80665 m/s²`. Initiale Werte sind nachvollziehbare Beispielannahmen, keine persönlichen Messdaten oder bestätigten Geräteparameter:

| Parameter | Standard | Erlaubter Bereich in der Domäne |
|---|---:|---:|
| Gesamtmasse Fahrer + Fahrrad | 85 kg | 20–500 kg |
| Äquivalente Rotationsmasse | 2 kg | 0–100 kg |
| Luftdichte | 1,225 kg/m³ | 0–2 kg/m³ |
| CdA | 0,4 m² | 0–2 m² |
| Crr | 0,004 | 0–0,1 |
| Wirkungsgrad | 0,97 | >0 bis 1 |
| Wind | 0 m/s | −50 bis +50 m/s |
| Regularisierungsgeschwindigkeit | 1 m/s | 0,1–5 m/s |
| Maximale virtuelle Antriebskraft | 300 N | 1–2.000 N |
| Maximale Subschrittweite | 0,02 s | 0,001–0,1 s |

Die Regularisierung verhindert Division durch Null und unbeschränkte Anfahrkräfte. Die abgegebene virtuelle Antriebsleistung `F_drive * v` überschreitet `eta * power` nicht. Nahe Stillstand oder an der Kraftgrenze kann sie kleiner sein; das Anfahrverhalten ist noch nicht anhand von Kadenz, Gang und realen Geräten kalibriert. Die Kraftgrenze ist eine Modellgrenze, keine behauptete Trainergrenze.

## Integration und unbekannte Werte

`advance(state, duration_s, power_w, grade_pct, parameters)` liefert unveränderliche Ergebnisdaten (`state`, `integrated_s`, `blocked_reason`). Eingaben bleiben unverändert. Der Aufrufer übergibt Zeit und Werte; kein Zugriff auf Uhr, Zufall, Netzwerk, Trainer oder globale Sessionzustände.

- Pro Aufruf höchstens 10 s, aufgeteilt in gleich große Schritte unterhalb der maximalen Subschrittweite. Standardmäßig maximal 20 ms.
- Expliziter Euler-Schritt für Geschwindigkeit, mittlere Anfangs-/Endgeschwindigkeit für Distanz. Bei einem Stopp wird nur der bewegte Zeitanteil des Subschritts integriert. Geschwindigkeit und zusätzliche Distanz werden niemals negativ; bei Stillstand wird ein negativer Kraftüberschuss durch die Vorwärtsbedingung abgefangen.
- Bekannte **0 W** erlauben Ausrollen und Beschleunigung bergab. **None** für Leistung blockiert die Integration vollständig, auch bergab (`missing_power`). Unbekannte Steigung blockiert ebenfalls (`missing_grade`), statt eine flache Strecke zu erfinden. Bei beiden Lücken hat `missing_power` Vorrang.
- Bei Blockade bleibt auch die vorherige Geschwindigkeit als Zustand erhalten; `integrated_s=0`. Es gibt keinen Zeitrückstand, der später automatisch nachgeholt wird. Fehlende Daten bedeuten keinen realen Brems- oder Stoppbefehl. Freigabe/Wiederaufnahme eines Trainings gehört zu RR-06.
- Dauer 0 ist in der Domäne erlaubt und verändert den Zustand nicht. Negative/nicht endliche Zustände sowie ungültige Parameter werden abgewiesen. Leistung 0–5.000 W, Steigung −100 bis +100 %; die Bereiche begrenzen Eingaben und sind keine Trainings- oder Hardwareempfehlung.
- Steigung ist je Aufruf konstant. Ein Integrationstest übernimmt sie aus `interpolate` des RR-04-Profils. Positionsabhängige Auswahl und Wechsel von GPX-Abschnitten, Streckenende und Pausieren übernimmt erst RR-06. Ein Trainer-Steigungsfaktor verändert dieses virtuelle Profil nicht.

## API

`POST /api/v1/physics/preview` mit JSON:

```json
{
  "power_w": 200,
  "grade_pct": 5,
  "duration_s": 10,
  "initial_speed_mps": 5,
  "total_mass_kg": 85,
  "wind_mps": 0
}
```

Antwort 200: `speed_mps`, `distance_m`, `integrated_s`, `blocked_reason` (`null`, `missing_power`, `missing_grade`). Keine Strecken- oder Session-ID, keine Persistenz. Leistung/Steigung sind nullable; ausgelassene Felder gelten ebenfalls als unbekannt. Andere Standardwerte entsprechen obigem Beispiel (Dauer 10 s, Anfangsgeschwindigkeit 0). Dauer muss in der API >0 und höchstens 10 s sein; Anfangsgeschwindigkeit 0–100 m/s. Der Browser bietet 0,1–10 s und 0–360 km/h an.

Strikte numerische Typen, keine booleschen Ersatzwerte, unbekannte Zusatzfelder werden abgewiesen. Ungültige Eingaben einschließlich nicht endlicher Zahlen und fehlerhaftem JSON liefern 422 mit `detail.code=invalid_physics_input` und verständlicher Meldung. Fehlerantworten geben die ungeprüften Eingaben nicht zurück. Sync-Endpunkt läuft im FastAPI-Threadpool; maximal 500 Subschritte pro gültiger Vorschauanfrage, keine globale Berechnungssession. Browser-Timeout 10 s und Request-Abbruch beim Entfernen der Komponente.

## Grenzen und Tests

Das Modell ist eine längsgerichtete Simulation ohne Seitenwind, Bremsen, Rückwärtsrollen oder gemessene Reifen-/Fahrer-/Gerätekalibrierung. Parameter sind während eines Aufrufs konstant. Keine Gang-/Kadenzstrategie, kein Cog-/Click-Protokoll oder FTMS-Kommando. Numerische Ergebnisse sind Näherungen; Tests prüfen Konvergenz und analytische Referenzen. Noch keine vollständige GPX-Trainingsfahrt oder Trainingszustandsmaschine.

`backend/tests/test_physics.py` prüft analytische freie Fahrt, konstante Hangbeschleunigung, korrekte Stoppdistanz, konstante Leistung über die kinetische Energie, Gleichgewichtskräfte und feinere Subschritte. Weitere Fälle: Anfahren, Kraft-/Leistungsgrenzen, signierter Wind, Masse/Steigung, Nullleistung gegen fehlende Werte, Determinismus, RR-04-Profil und ungültige Eingaben. `test_physics_api.py` prüft API-Vertrag, Fehlermeldungen, unbekannte Felder, Nicht-Endlichkeit und zustandslose Wiederholung ohne Trainerverbindung. Vitest prüft Eingaben, SI-Umrechnung, Ergebnis, Fehler/Retry, fehlende Leistung und Abbruch; Playwright vergleicht Ebene/Anstieg und Nullleistung/fehlenden Wert über Browser/Vite/API.

Backend: `python -m pytest -q`, `python -m ruff check .`, `python -m routeride.physics_demo`.
Frontend: `npm run typecheck`, `npm run lint`, `npm test`, `npm run build`, `npm audit --audit-level=moderate`, `npm run test:e2e`.
Windows-CI führt außerdem beide bestehenden Mock-/Fake-FTMS-Beispiele und alle Browserregressionen aus. Tatsächliche Prüfergebnisse stehen im Issue #6 und Pull Request. Kein Hardwaretest.

## Projektquellen

- [Architektur, insbesondere §6](ARCHITECTURE.md)
- [Akzeptanzkriterien RR-05](https://github.com/UweHenker/RouteRide/issues/6)
- [Streckenprofil und Interpolation RR-04](ROUTE_PROFILE.md)
