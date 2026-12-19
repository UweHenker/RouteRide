# VS-03 – Virtuelles Getriebe

Das Getriebe besitzt genau 24 konfigurierbare, endliche, positive und streng steigende Übersetzungen. Eine Übersetzung beschreibt virtuelle Radumdrehungen je Kurbelumdrehung. Die Nummerierung reicht von 1 bis 24, Standard-Startgang ist 12. Die initialen Modellstufen sind `round(0.6 * 1.08**index, 6)` für Index 0–23. Dies ist eine konfigurierbare Modellkonfiguration, keine behauptete Wahoo-/Zwift-Kalibrierung.

`GearboxConfig(ratios=(...), start_gear=...)` prüft die vollständige Konfiguration und übernimmt eine unveränderliche Kopie. Gleiche/fallende Stufen, NaN/Infinity, Null/negative Werte, Bool, falsche Zahl von Stufen und ungültige Startgänge werden abgewiesen. `GearboxState.start(config)` erzeugt den Anfangszustand. `shift(-1/+1)` begrenzt am ersten/letzten Gang; `select(number)` verlangt eine gültige ganze Nummer. Vorherige Zustände ändern sich nicht.

Jede TrainingEngine besitzt einen eigenen Getriebezustand. `change_gear` und `configure_gearbox` verwenden denselben Lock wie Training/Befehle. Damit werden gleichzeitige relative Eingaben einzeln angewendet statt durch gegenseitiges Überschreiben verloren zu gehen. Gangwahl ist im Zustand ready/running möglich, Konfiguration nur vor Vorbereitung bzw. im Zustand ready. Pause/Fault/Ende lassen keine Gangwechsel zu; Resume erhält den gewählten Gang, eine neue Session beginnt mit ihrem konfigurierten Startgang.

Das Getriebemodell selbst erzeugt **keine Lastkommandos** und verändert weder Streckensteigung noch virtuelle Geschwindigkeit/Fahrphysik. `Gearbox` hat keine BLE-/FastAPI-Abhängigkeit. UI/API/Live-Anzeige werden in [VS-05 (#24)](GEAR_UI.md) ergänzt, [VS-04 Phase A](MOCK_LOAD.md) ergänzt den Mock-Ausgang; Hardwarevalidierung bleibt #23 Phase B und RR-08 (#9).

Tests prüfen unveränderliche Zustände, eigene Konfiguration, ungültige Werte, Start-/Grenzgänge, gleichzeitige Eingaben unter Engine-Lock, verbotene Zustände und ausdrücklich ausbleibende Shift-Lastkommandos. Ausführen im Backend: `python -m pytest -q tests/test_gearbox.py`; vollständige Prüfung über die bestehenden CI-Befehle im README. Ergebnisse und Pull Request stehen in [Issue #22](https://github.com/UweHenker/RouteRide/issues/22).

Quellen: [Architektur §11](ARCHITECTURE.md), [Lastenheft F18/Q09–11](LASTENHEFT.md), [Backlog](BACKLOG.md), [Issue #22](https://github.com/UweHenker/RouteRide/issues/22).

## Seit ADR 0027

Standard sind die **30 Gänge des eigenen Rads** (26/36/48 × 11–36), Startgang 10. Übersetzungen dürfen gleich bleiben (am Rad 11/12, 14/15, 18/19), aber nie fallen; 24-Gang-Konfigurationen älterer Fahrten bleiben gültig ([ADR 0027](adr/0027-schaltung-30-gaenge.md)).
