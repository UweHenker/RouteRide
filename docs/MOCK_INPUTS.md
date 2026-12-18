# Mock-Leistung und Kadenz regeln

[Issue #63](https://github.com/UweHenker/RouteRide/issues/63).

> Das Mock-Trainer-Fenster ist entfernt ([ADR 0024](adr/0024-werkzeuge-entfernt.md)). `PUT /api/v1/sessions/{id}/mock-inputs` bleibt als Testschnittstelle.

Eine GPX-/FIT-Strecke einlesen und **Mock-Training vorbereiten**. Danach öffnet der
Menüpfad **Werkzeuge → Mock-Trainer** das eigene Steuerfenster. Zahlenfelder und Regler bearbeiten
zunächst nur den Entwurf. **Mock-Werte übernehmen** sendet beide Vorgaben gemeinsam.

| Vorgabe | Bereich |
|---|---|
| Leistung | 0–1000 W |
| Kadenz | 0–220 U/min |

Die Grenzen gelten nur für die Simulation, nicht als zugesicherte Trainerfähigkeiten.
Leistung und Kadenz sind unabhängig einstellbar: Watt treiben die Fahrphysik an;
Kadenz beeinflusst die gangabhängige Mocklast. Für einen Versuch ohne Pedalieren beide
Werte auf 0 setzen. Keine reale Hardwaresteuerung.

Drei Buttons übernehmen unmittelbar synthetische Beispielwerte:

- **Anfahren · 150 W**: 150 W / 80 U/min;
- **Ausrollen · 0 W**: 0 W / 0 U/min;
- **Schneller · 300 W**: 300 W / 100 U/min.

Die Session antwortet mit den übernommenen Vorgaben. Tatsächliche Messwerte und Physik
ändern sich erst mit dem nächsten vorhandenen Telemetrietakt (normalerweise 1 s).
Die Anzeige unterscheidet die Vorgabe von den technischen Messwerten. Nach manueller
Vorgabe bleibt eine simulierte Trainer-Radgeschwindigkeit unbekannt; virtuelle
Geschwindigkeit, Distanz und Position berechnet weiterhin die Fahrphysik.

## Anfahren, ausrollen und vergleichen

Vorgaben sind bei **Bereit**, **Training läuft** und **Pausiert** änderbar. Sie starten
keine Fahrt. Nach einer Pause ausdrücklich **Fortsetzen** wählen. Bei Fehler/Ende oder
verlorener Steuerberechtigung sind die Eingaben gesperrt. Weitere LAN-Browser sehen die
Vorgaben; nur der aktuelle Controller darf ändern.

Zum Ausrollen während der laufenden Fahrt 0 W wählen. Das ist ein gültiger Messwert,
kein Messwertausfall: auf flacher Strecke bremst das Rad allmählich ab, bergab kann es
weiter beschleunigen. **Pause** hält dagegen Zeit und Distanz an. Kadenz 0 ist ebenfalls
ein bekannter Wert und testet den Schutz der gangabhängigen Mocklast bei geringer Kadenz.

Die Browseransicht neu laden: dieselbe laufende/pausierte Session behält ihre Vorgaben.
Eine neue vorbereitete Mock-Session startet wieder mit den Standardwerten 150 W/80 U/min.
Nach Serverneustart wird keine Fahrt wiederaufgenommen. Die Vorgaben sind nicht Teil
der dauerhaft gespeicherten persönlichen Einstellungen. Historie, CSV und FIT enthalten
die tatsächlich empfangenen simulierten Messwerte und bleiben als Mockquelle erkennbar.

Mit `fixtures/gpx/synthetic-mock-inputs.gpx` lässt sich der Vergleich gezielt erproben:
erst 0 W, starten, dann 300 W wählen und aufholen; danach ausrollen. Die künstliche
Originalfahrt ist langsam, sodass ein Überholen ohne Trainer möglich ist. Trendpfeile
und Marker verwenden weiterhin ungerundete Werte.

## Genauigkeit der Hauptanzeigen

| Feld | Anzeige in km |
|---|---|
| Gefahrene Distanz | 1 Nachkommastelle |
| Restdistanz | 1 Nachkommastelle |
| Gefahrene Distanz der Originalfahrt | 1 Nachkommastelle |
| Abstand zur Originalfahrt | 2 Nachkommastellen, Vorzeichen/Vorsprung/Rückstand erhalten |

Nur die Darstellung ist gerundet. Ein kleiner Abstand kann 0,00 km anzeigen und trotzdem
als Vor-/Rückstand gekennzeichnet sein. Physik, Originalvergleich, Abstandstrend und Exporte
verwenden die volle Genauigkeit. Die Segmentauswahl bleibt bei drei Nachkommastellen.

## API und Prüfung

`PUT /api/v1/sessions/{id}/mock-inputs` mit `power_w` und `cadence_rpm`; Antwort ist der
Session-Snapshot samt `mock_inputs` (Vorgaben und Revision). Nur tatsächlicher MockTrainer,
gültige Zahlen und erlaubter Zustand; kein BLE-/Bluetooth-Testtrainer. Alle bisherigen
Controller-/Origin-/CSRF-Regeln gelten. Die Mutation erzeugt weder Messwert noch Frische
oder Fortschritt und verwendet den bestehenden Engine-Lock. Fehler bleiben sichtbar.

Backendtests prüfen Grenzen, 0 W, nächsten Takt, Skripterhalt/Reset, Quellen-/Controller-
Sperren, serialisierte Pause, Datenalter und CSV/FIT. Frontendtests prüfen Rundung,
Entwürfe, Eingaben und gesperrte Zustände. Browserprüfung fährt mit 0/300 W, holt auf,
rollt aus und prüft Pause/Reload/Export. Bestehende Fortschrittsprüfungen lesen die
ungerundeten API-Werte. Keine neuen Abhängigkeiten oder Datenmigration.

[Start für Mac/Windows](START.md), [ADR 0012](adr/0012-manual-mock-inputs.md).
