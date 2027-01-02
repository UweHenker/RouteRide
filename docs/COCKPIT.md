# Performance Cockpit – Bedienung, Prüfplan und Abnahme (#202–#208)

Das Cockpit ist die Trainingsoberfläche von FreiRad ([ADR 0051](adr/0051-performance-cockpit.md)). Es zeigt nur vorhandene Zustände der TrainingEngine; Trainerlast, Fahrphysik, GPX-Auswertung und Aufzeichnung bleiben unverändert.

## Bedienung

- **Hell/Dunkel:** Mond- bzw. Sonnensymbol oben rechts. Die Wahl bleibt nach einem Neustart erhalten; ohne Wahl gilt die Systemeinstellung. Im dunklen Design ist die Karte seit 2.2.2 die helle Karte mit etwa halber Helligkeit statt einer umgekehrt gefärbten.
- **Kartenfokus:** Symbol links daneben. Die Karte wird groß, Vergleich, Kernwerte und Steuerleiste bleiben sichtbar. Erneut klicken kehrt zum Cockpit zurück.
- **Höhenprofil:** „Gesamt“ oder „Nächste 1 km“. Im Ausschnitt sind Anstiege ab 3 % gelb, ab 6 % rot markiert. Darunter: Höhe, Anstieg gesamt bzw. Höhenmeter des nächsten Kilometers, mittlere Steigung der nächsten 250 m.
- **Vergleich:** Abstand zur Originalfahrt in m (ab 1 km in km), Trend, Ø Tempo der Originalfahrt, geschätzte Originalleistung und eine schematische Linie „Du“/„Original“. Ohne gültige Zeitstempel: „Kein Gegner“.
- **Herkunft:** Neben den Beschriftungen – außer in der ersten Zeile (Distanz, Restdistanz, Zeit, Ankunft) – steht klein *gemessen*, *berechnet*, *Strecke* oder *geschätzt*.
- **Getriebe:** Gang, Gangzahl, Stufenleiste, Übersetzung, Automatik. Geschaltet wird nur von der Automatik (ADR 0041, ADR 0057).
- **Simulation ohne Trainer (#216, [ADR 0052](adr/0052-simulation-ohne-trainer.md)):** Strecke laden, Checkbox „Simulation ohne Trainer“ markieren, Zeitraffer wählen (1×, 2×, 5×, 10×) und „Simulation starten“ drücken. Ein virtueller Fahrer fährt die Strecke ab; der Zeitraffer lässt sich während der Fahrt ändern. Es wird nichts gespeichert. Ist eine echte Fahrt vorbereitet, zuerst „Beenden“.
- **Live-Kacheln:** Geschwindigkeit steht oben links, Leistung rechts daneben; auf schmalen Ansichten folgt Leistung nach Geschwindigkeit (#275).
- **Steuerleiste:** eine Taste für Starten/Pause/Fortsetzen ([ADR 0058](adr/0058-eine-fahrttaste-grosse-kernwerte.md)), Beenden, Speichern; rechts Status der Fahrt und der Aufzeichnung.

## Automatisierte Prüfungen

```bash
cd frontend
npm run typecheck
npm run lint
npm test
npm run test:e2e
```

- `tests/CockpitHelpers.test.tsx`: Profilfenster am Anfang, Ende und bei kurzen Strecken, Steigung/Höhenmeter voraus, fehlende Höhen, gefahrene Kartenlinie, Originaltempo, schematische Linie, Fortschritt, Statuschips (Mock, Testtrainer, Fehler, veraltet), Theme-Speicherung und Speicherfehler.
- `tests/Cockpit.test.tsx`: Schema ohne Neustart, Kartenfokus mit erreichbarer Steuerung, Abstand in m mit Vor-/Rückstand/Gleichstand und Überholen, kein Gegner ohne Zeitstempel, Herkunft der Werte, Status bei veralteten Daten, Start/Pause/Stop-Regeln, Profilumschaltung, Ziel, fehlende Höhen.
- `tests/e2e/cockpit.spec.ts`: MockTrainer-Fahrt mit GPX, Start, Fortschritt, Vergleich, Profilvorschau ohne Zustandsänderung, beide Schemata, Cockpit und Kartenfokus bei 1920 × 1080 und 1366 × 768 ohne horizontales Scrollen und mit Pause/Beenden im Fenster, Schema nach Reload erhalten, Pause/Fortsetzen, Tablet (1024 × 768, 768 × 1024) und Telefon (390 × 844), Stop.
- Bestehende Suiten (Shell, Vergleich, Zusatzwerte, Dashboard, Karte, Historie, MVP-Abnahme u. a.) sind an das neue Layout angepasst und laufen weiter.

## Screenshots (MockTrainer, synthetische Strecke)

| | Hell | Dunkel |
|---|---|---|
| 1920 × 1080 | ![](screenshots/cockpit/cockpit-light-1920x1080.png) | ![](screenshots/cockpit/cockpit-dark-1920x1080.png) |
| 1366 × 768 | ![](screenshots/cockpit/cockpit-light-1366x768.png) | ![](screenshots/cockpit/cockpit-dark-1366x768.png) |
| Kartenfokus | ![](screenshots/cockpit/cockpit-map-focus-light-1366x768.png) | ![](screenshots/cockpit/cockpit-map-focus-dark-1920x1080.png) |
| Tablet / Telefon | – | ![](screenshots/cockpit/cockpit-dark-768x1024.png) ![](screenshots/cockpit/cockpit-dark-390x844.png) |

Die Testumgebung liefert leere Kartenkacheln; mit Internet zeigt die Karte OpenStreetMap.

## Bekannte Abweichungen zur Designreferenz

- Keine −/+-Tasten und keine Tastaturkürzel (ADR 0041, Tastatursteuerung zurückgestellt).
- Kein „GPX öffnen“ in der Streckenkarte; der Import bleibt im Menü „Strecke importieren“. Keine Simulationsgeschwindigkeit.
- Rundungen nach #63 (eine Nachkommastelle bei Distanzen und Leistung), nicht wie in der Referenz.
- Bei 1366 × 768 und 1920 × 1080 stehen Getriebe und Trainerkarte unterhalb des ersten Bildschirms; die Steuerleiste bleibt immer sichtbar.
- Die Referenz selbst war aus der Entwicklungsumgebung nicht abrufbar (Anmeldung nötig); Grundlage waren die Issues und ein Screenshot.

## Offen

- Abnahme durch den Product Owner anhand einer Demofahrt mit MockTrainer (#202, #208).
- Hardwareabnahme separat nach #9/#139; die UI-Tests mit MockTrainer weisen keine reale Trainerlast nach.
