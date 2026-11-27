# VS-04 – gangabhängige Mocklast (#23 Phase A)

Dieser Softwarestand ergänzt #45 um einen ausdrücklich wählbaren experimentellen Lastmodus. Reale Trainer, Cog und Click werden nicht angesprochen. Hardwarephase und Gesamtabnahme von #23 bleiben offen.

## Ausprobieren

1. Nach der [Startanleitung](START.md) starten, persönliche Einstellungen speichern und eine GPX-Session vorbereiten.
2. Unter **Laststrategie → Lastmodus dieser Einheit** vor Start **Gangabhängige Mocklast (experimentell)** wählen. Standard jeder neuen Session ist Streckensimulation. Nach Start ist der Modus fest.
3. Starten und mit −/+ schalten. **Berechnetes Kurbelmoment**, **Bestätigtes Mockmoment** und **Mock-Sollwert** beobachten. Der letzte bestätigte Gang kann bis zum nächsten gültigen Messwerttakt vom neu gewählten Gang abweichen. Begrenzungsgründe werden angezeigt.
4. Pause bestätigt null Mockmoment und hält Fortschritt/Originalpunkt an. Fortsetzen beginnt bei null und behält den Gang. Reload zeigt dieselbe Session; es startet nichts automatisch. Stop beendet die Einheit.

Konstante Mock-Sensorwerte (z. B. 150 W/80 U/min) reagieren **nicht** auf den Sollwert. Gangwechsel ändern die Mockanforderung; die virtuelle Geschwindigkeit wird weiter aus der geskripteten Leistung berechnet. Karte/Profil erhalten keine künstlichen Steigungen. Tatsächliche Gerätewirkung ist nicht bestätigt.

## Modell und Grenzen

[ADR 0007](adr/0007-mock-gear-load.md) definiert Kraftsumme einschließlich Trägheit, Radius 0,35 m, Übersetzung/Wirkungsgrad und Kurbelmoment. Limits: **25 Nm, 300 W, 5 Nm/s**; unter 20 U/min lineare Dämpfung, bei null Kadenz kein Moment. Harte Schutzreduzierungen/Stop dürfen sofort absenken. Rohwerte können die Limits überschreiten; bestätigt wird der begrenzte Wert. Softwarewerte sind keine gemessenen Gerätegrenzen.

Fehlende Kadenz/Leistung blockiert Start/Fortsetzen; Kadenzverlust pausiert mit Stop. Stale-/Verbindungs-/Befehlsfehler verwenden bestehende Schutzregeln. Frische Daten/Browser-Reconnect setzen nichts fort. Nur der Controller darf Modus/Gang ändern.

## API und Prüfung

PUT `/api/v1/sessions/{id}/load-mode` mit `{"mode":"mock_gear"}` bzw. `simulation` liefert den vollständigen Session-Snapshot; 409 bei gesperrter Moduswahl, 404 bei ersetzter Session. REST/WebSocket enthalten `load`: Modus, nullable Roh-/Bestätigungsmoment, Sollleistung, `command_gear`, Begrenzungsflags, Softwarelimits und `hardware_validated=false`. `gear.load_strategy` stimmt damit überein; `gear.load_effective=false` bezeichnet die ausstehende reale Lastwirkung. Kein neuer realer Trainer-Port/FTMS-Befehl.

Tests prüfen analytische Kraft-/Trägheitswerte, Gangrichtung, Kadenz, Moment-/Leistungs-/Rampenlimits, ungültige Eingaben, Modusfreigabe, Mock-Ausgang, unveränderte Physik/Topografie, Bestätigungsfehler/Timeout, Pause/Resume/Stop, Leser-Sperre und Sessionstandard. Browser prüfen Schalten, Grenzen, Reload, Pause/Resume und HTTPS-Mehrbrowserbetrieb. Ergebnisse im PR und [Issue #23](https://github.com/UweHenker/RouteRide/issues/23).
