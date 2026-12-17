# ADR 0018: Fester Leistungsvergleich über den bestehenden FTMS-Pfad

Status: **abgelöst durch [ADR 0021](0021-echte-streckenfahrt.md)** (RR-RIDE-1, Dezember 2026). Die Funktion ist entfernt; der folgende Text ist historisch.

Status: umgesetzt, **ergänzt durch [ADR 0019](0019-power-steps-duration-and-evaluation.md)**. Die Stufen, Grenzen und Zeiten im Absatz „Ein endlicher Stufenplan …“ sind historisch (Stand #130). Seit #133/#134 gelten 100/150/200/150 W, höchstens 200 W / 30 Nm Sollvorgabe, Haltezeiten 3/3/1/2 min und ein 720-s-Watchdog; maßgeblich sind ADR 0019 und `backend/routeride/domain/fixed_power_test.py`.

Nutzerauftrag #130, ergänzt um die ausdrücklich gewünschte 300-W-Grenze. Eine bestätigte Wahoo-ERG-Fahrt liefert die Referenz. Die alte GPX-Vorgabe von maximal 52 W und die 10-Nm-Grenze reichen dafür nicht.

Die bestehende TrainingEngine bleibt einziger Leser und Schreiber. Ein explizites `start_100w` auf einer vorbereiteten ble_gear-Session nutzt den bestehenden FTMSTrainer, 0x05, Request Control, Start, Stop und dessen ACK-/Timeoutregeln. Der vorhandene Trainer-Ersttest/API-/Controllerpfad wird ergänzt. Der alte 20-W-Ersttest bleibt unverändert. Kein zweiter BLE-Verbraucher oder Physikpfad. Normaler Trainingsstart, Gänge und Getriebekonfiguration sind während des festen Tests gesperrt.

Ein endlicher Stufenplan erzeugt 50/100/50 W mit maximal 5 W pro Sekunde, höchstens 100 W / 15 Nm, 90-s-Wallclock-Watchdog und eigenem Kadenzfenster. Frische Daten werden vor jeder Stufe geprüft. Zustimmung und Recorderbereitschaft sind Voraussetzung. Der bestehende Stop-Prioritätspfad unterbricht einen wartenden Lastbefehl. Die Abschlusswerte behaupten keinen bestätigten 0-W-Sollwert allein aus einem Stop-ACK. Automatische lokale Belege erfolgen über den bisherigen TestGuideRecorder, einschließlich eigener Testspalten/leistungstest.json; keine Trainingshistorie bei stationärem Test und keine automatische Hardwareabnahme.

Die normale Streckenlast darf aufgrund des ergänzenden Nutzerauftrags 300 W / 45 Nm erreichen. Dies ersetzt nur deren alte 100-W-/10-Nm-Grenzen, nicht die getrennten Grenzen des festen Tests, Mockdefaults oder SIM. Rampen, Gerätegrenzen, Raster und Stop bleiben wirksam. Kein Schema- oder Abhängigkeitswechsel.
