# ADR 0015 – Gangabhängige FTMS-Sollleistung (#23)

Status: implementierter Softwarepfad, reale Geräteabnahme offen. Autorisiert durch Uwes Auftrag vom 6. Dezember 2026 „#23 komplett umsetzen“. Ergänzt ADR 0007.

## Entscheidung

Der ausdrücklich wählbare Modus `ble_gear` überträgt das bestehende reine Lastmodell aus ADR 0007 auf FTMS Set Target Power (0x05, SINT16 Watt). Ein größerer virtueller Gang erhöht bei sonst gleichen Eingaben das rohe Kurbelmoment. Das Ziel wird aus den Straßenkräften, Modellradius 0,35 m, Übersetzung und Kadenz berechnet. Trägheit wird in der virtuellen Bewegungsintegration berücksichtigt. Die vorhandene virtuelle Fahrphysik und GPX-Topografie bleiben unverändert. Der Steigungsfaktor wirkt nur auf die Last. Für diesen Leistungsmodus wird die Laststeigung nicht an der ±3-%-Grenze des getrennten Simulationsmodus abgeschnitten.

FTMS hat keinen standardisierten Gang-/Kurbelmomentbefehl. Die Sollleistung ist daher eine Annäherung an die virtuelle Last, keine proprietäre Cog-Steuerung und kein kalibrierter Drehmomentsteller. Kurbelmoment wird geschätzt. Die aktuelle Kadenz bestimmt P = M × omega, der Trainer regelt diese Leistung intern. Seine Reaktion zwischen zwei Messwerten, mechanische Mindestlast und Funklatenz sind am Gerät zu prüfen. Negative Leistung/aktiver Antrieb sind ausgeschlossen.

## Fähigkeiten und Begrenzung

Vorbereitung liest Feature-Bit 3 der Target Setting Features, Supported Power Range (0x2AD8) und prüft Control Point/Telemetrie. Erforderlich sind Minimum 0 W, positives Maximum und ein positives Leistungsraster bis 20 W. Unbekannte oder nicht unterstützte Fähigkeiten verhindern den Start; kein ungeprüfter Fallback.

Softwaregrenzen für den Einstieg: 100 W, geschätzte 10 Nm und 1 Nm/s. Nach oben zusätzlich höchstens 20 W/s; Gerätemaximum und gemeldetes Raster begrenzen weiter. Raster wird nach unten gerundet, niemals über Grenzen hinaus. Der kontinuierliche Rampenzustand wird getrennt vom gerundeten, bestätigten Drahtwert geführt. Dadurch läuft die Last auch bei kurzen Messtakten und grobem Raster an; die Ausgabe bleibt rasterbedingt abgestuft. Schutzabsenkungen, bergab bei nicht positiver Gesamtkraft und Stop dürfen sofort absenken. Diese Grenzen sind keine behaupteten gemessenen Trainergrenzen und bleiben bis zum dokumentierten Hardwaretest fest.

## Ein Schreiber, ein Modus

TrainingEngine serialisiert Telemetrie, Gangwahl und Steuerbefehle. Modus wird durch explizite Trainerauswahl festgelegt und bleibt je Verbindung unveränderlich. SIM (0x11) und Leistungssteuerung werden nie gemischt. Der Transport erlaubt nur Request Control, bounded Set Target Power, Start/Resume und Stop.

App-Start, Scan, GET, Vorbereitung und Gangwahl in ready senden keine Steuerbefehle. Expliziter Start/Fortsetzen verlangt frische Leistung und mindestens 20 U/min. Reihenfolge mit Einzelbestätigung: Request Control → 0 W → Start. Der nächste gültige Messtakt übernimmt den aktuellen Gang. Rückmeldung nennt den letzten erfolgreich bestätigten Sollwert und Befehls-Gang, nicht gemessenen Pedalwiderstand.

Pause/Stop, zu geringe Kadenz, fehlende Leistung, veraltete Daten, Ablehnung, Timeout und Funkverlust verwenden die vorhandenen Stop-/Fault-Regeln. Ohne bestätigten Stop wird keine erfolgreiche Entlastung behauptet. Keine automatische Wiederverbindung, Wiederaufnahme oder Gangänderung. Controller-Lease und CSRF gelten unverändert auch für die Telefon-Gangwahl.

## Nachweise und noch erforderliche Abnahme

Korrektur vom 11. Dezember 2026 nach der CSV-Auswertung: Die reale Trainerlast verwendet die Straßenkräfte ohne den aus der virtuellen Fahrt abgeleiteten Beschleunigungsterm. Dieser Term hatte beim virtuellen Verzögern die Steigungskraft weitgehend kompensiert und nur 10–16 W am Anstieg angefordert. Trägheit bleibt Teil der virtuellen Bewegungsintegration. Der Mockpfad behält sein bisheriges Verhalten. Grenzen, Nullanlauf und Fehlerbehandlung bleiben Teil derselben Laststrategie.

Fake-/Modelltests prüfen Gangwirkung bei identischer Straße und Sensorleistung, unveränderte virtuelle Fahrt, Grenzen/Raster/Rampen, passives Vorbereiten, Nullanlauf, Pause/Fortsetzen, Kadenzverlust, fehlende Leistung, Zeitlücken, Ablehnung, Timeout und Disconnect. API-Rundlauf prüft Historie/CSV und Controllerrechte. UI-Tests prüfen die explizite Auswahl, Zielwertanzeige und Verbergen veralteter Werte. Bestehende Mock-/Browserprüfungen bleiben verpflichtend.

Physische Tests wurden hier nicht ausgeführt. #23 bleibt bis zum dokumentierten niedrigen Lasttest am KICKR einschließlich Firmware, gemeldeter Fähigkeiten, fühlbarer Gangwirkung und Stop/Funkverlust offen. Anleitung: [FTMS_GEAR_LOAD.md](../FTMS_GEAR_LOAD.md).

Quelle: [Bluetooth SIG, FTMS Test Suite p6, S. 53 und 64](https://files.bluetooth.com/wp-content/uploads/dlm_uploads/2024/10/FTMS.TS_.p6.pdf). Kein fremder Quellcode, keine zusätzlichen Abhängigkeiten oder proprietären Befehle.
