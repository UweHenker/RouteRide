# ADR 0007 – Gangabhängige Mocklast vor Gerätevalidierung

Status: umgesetzt für #23 Phase A. Reale Strategie offen. Baut auf RR-CONFIG #45 und ADR 0005/0006 auf.

## Entscheidung

Ein reines Domänenmodell berechnet ein Kurbelmoment aus Hang-, Roll-, Luft- und Trägheitskraft. Mit `r` als Radhalbmesser und `i` als Modellübersetzung Rad-/Kurbelumdrehungen gilt:

`F = F_hang + F_roll + F_luft + m_eff * a`

`M_roh = max(0, F * r * i / eta)`; `P_soll = M_begrenzt * (Kadenz / 60) * 2*pi`.

Die Kräfte verwenden das bestehende Physikmodell und den festen Settings-Snapshot. `a` ist die mittlere virtuelle Beschleunigung des abgeschlossenen Integrationstakts. Der Steigungsfaktor wirkt ausschließlich auf die Laststeigung (weiterhin ±10 % begrenzt). Virtuelle Bewegung, GPX-Topografie und Originalfahrt bleiben unverändert. Experimenteller Radius: 0,35 m; Wirkungsgrad standardmäßig 0,97, äquivalente Rotationsmasse 2 kg. Höhere Übersetzung erhöht bei gleichen übrigen Eingaben das rohe Kurbelmoment. Dies ist kein kalibriertes Cog-/Trainer-Modell; Kadenz und virtuelle Geschwindigkeit sind nicht kinematisch gekoppelt.

Der Zielwert wird unter 20 U/min linear gedämpft, auf 25 Nm und 300 W begrenzt und mit höchstens 5 Nm/s geändert. Anfahren/Fortsetzen beginnt mit null; keine nachgeholte Pause. Bei Kadenz null oder nicht positiver Gesamtkraft folgt null. Schutzabsenkungen für harte Grenzen sowie Stop dürfen die Abwärtsrampe überschreiben; Flags zeigen dies. Negative Last/aktiver Antrieb werden nie angefordert. Softwarewerte sind keine Gerätegrenzen.

## Steuerung

`simulation` bleibt Standard jeder neuen Session. `mock_gear` muss in ready ausdrücklich ausgewählt werden und bleibt nach Start unveränderlich. TrainingEngine serialisiert Telemetrie, Modus, Gangwahl und Kommandos unter demselben Lock und bleibt alleiniger Schreiber. Gangwahl schreibt nicht sofort Last; der nächste gültige Datentakt übernimmt den Gang. Zielwert und Befehls-Gang werden erst nach Bestätigung übernommen. SIM und Mockmoment werden gegenseitig gelöscht; keine parallelen SIM-/ERG-/Widerstandsausgänge.

Der neue Ausgang existiert ausschließlich am tatsächlichen MockTrainer. Andere Trainer-Ports werden vor der Moduswahl abgewiesen. Reale Trainer-Schnittstelle und FTMS-Codec bleiben unverändert. Weder ein FTMS-Drehmomentbefehl noch ein geeigneter realer Modus werden unterstellt. `load_effective=false` und `hardware_validated=false` bleiben erhalten.

Fehlende Kadenz blockiert Start/Resume und pausiert laufende Einheiten nach bestätigtem Stop. Fehlende Leistung, veraltete Telemetrie, Befehlsfehler/-timeout und Verbindungsverlust verwenden bestehende Pause-/Fault-/Cleanup-Regeln. Kadenz null ist ein bekannter Nullwert. Keine automatische Wiederaufnahme/Gangänderung; ohne bestätigten Stop keine behauptete Nullwirkung.

## Grenzen und Nachweise

Mock bestätigt lediglich Speicherung im Speicher; seine Sensorwerte reagieren nicht darauf. UI zeigt Rohmoment, bestätigtes Mockmoment, Sollleistung, letzten Befehls-Gang und Grenzen getrennt von Sensorleistung. Phase A prüft Berechnung/Steuerung, keine spürbare Schaltwirkung. Fähigkeitsermittlung, Firmware-/Moduswahl und stufenweise Hardwareversuche mit niedriger Last und tatsächlichem Stop bleiben #9/#23 Phase B vorbehalten.

Analytische Modelltests, Engine-/API-/UI-Tests und Windows-Playwright prüfen Grenzen, Fehler, Controller, Pausen und unveränderte virtuelle Fahrt. Keine neuen Abhängigkeiten, keine echten Hardwarezugriffe.
