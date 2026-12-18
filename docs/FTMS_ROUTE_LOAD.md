# Experimentelle Streckenlast über Bluetooth FTMS

> **Abgelöst durch [ADR 0021](adr/0021-echte-streckenfahrt.md) (RR-RIDE-2, Dezember 2026).** Die SIM-Streckenlast ist entfernt. Echte Strecken laufen über die [virtuelle Schaltung mit Trainerlast](FTMS_GEAR_LOAD.md). Das Dokument bleibt nur als Verlauf erhalten.

Rechts unten auf dem Hauptscreen **Trainereinstellungen → Trainereinstellung → Experimentelle Streckenlast** wählen. Die Suche läuft automatisch. Nach dem Streckenimport **Training vorbereiten** anklicken. Die Vorbereitung prüft FTMS-Fähigkeiten und Messwertempfang. Bei verzögerter Fähigkeitenabfrage wird ein vorübergehender Lesefehler einmal wiederholt. Ein fehlgeschlagener Leseversuch bleibt im Diagnoseprotokoll sichtbar. Eine ungültige Fähigkeitenmeldung wird ausdrücklich als solche gemeldet. Die Vorbereitung sendet keine Lastbefehle.

Erst beim ausdrücklichen Start mit frischen Watt- und Kadenzwerten (auch 0 W/0 U/min gültig) fordert RouteRide die Steuerung an, startet FTMS und setzt die erste simulierte Steigung auf 0 %. Danach folgt die bestätigte Trainersteigung der Route. Sie bleibt zwischen −3 % und +3 % und ändert sich mit höchstens 0,5 Prozentpunkten pro Sekunde. Die Anzeige nennt den vom Trainer bestätigten Sollwert. Bestätigte Befehle belegen die Antwort des Trainers, keine gemessene Kraft am Pedal.

Pause und Stop senden einen FTMS-Stop, wenn Steuerung angefordert wurde. Bei fehlender gültiger Telemetrie, fehlender Kadenz, Ablehnung oder Funkverlust hält RouteRide die Lastregelung an. Nach einem Fehler oder unbestätigtem Stop die Fahrt am Trainer beenden. RouteRide verbindet sich nicht automatisch neu und nimmt die Fahrt nicht automatisch wieder auf.

Die virtuelle Gangwahl (VS-03, #22) umfasst das 24-Gang-Modell, Grenzen, Startgang und serialisierte Eingaben. Die experimentelle Last wird aus der Strecke abgeleitet. Für reale gangabhängige Last gibt es den getrennten Modus [Virtuelle Schaltung mit Trainerlast](FTMS_GEAR_LOAD.md) (#23). Seine physische Abnahme und Zwift Click (#20/#21) bleiben offen.

[Bluetooth SIG FTMP, Test Suite, Set Indoor Bike Simulation Parameters](https://files.bluetooth.com/wp-content/uploads/dlm_uploads/2024/10/FTMP.TS_.p7.pdf#page=60). Die physischen Tests am Wahoo KICKR CORE 2 sind Teil von [#9](https://github.com/UweHenker/RouteRide/issues/9).

Frische 0 U/min führen zum Ausrollen statt zu einer Sensorfehlerpause. Die SIM-Steigung bleibt dabei aktiv; bergab kann die virtuelle Fahrt ohne Antriebsleistung weiterrollen. [Testanleitung](ROUTE_LOAD_TEST.md).
