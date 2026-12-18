# ADR 0014: Getrennter begrenzter Trainer-Ersttest

Status: **abgelöst durch [ADR 0021](0021-echte-streckenfahrt.md)** (RR-RIDE-1, Dezember 2026). Die Funktion ist entfernt; der folgende Text ist historisch.
Status: umgesetzt zur Softwareprüfung; Hardwareabnahme offen. Nutzerfreigabe #79.

Die bisherige read-only Bluetooth-Session bleibt Standard. Vor realer Strecken-/Cog-Freigabe
wird ein eigener, einmalig bestätigter Leistungstest eingeführt. Er verwendet dieselbe Session,
denselben Transport und die TrainingEngine als einzigen Schreiber; kein zweiter Telemetrieverbraucher.
Die Engine serialisiert Teststart/Stop gegen Training, wacht serverseitig über Zeit/Messwerte
und beendet/trennt nach Abschluss. Ein neues Fenster liest einen separaten aktuellen Teststatus.
Session-ID und Test-ID verhindern Stop/Auswertung eines ersetzten Versuchs.

Ein ausschließlich entwaffnet gestarteter Testtransport erweitert lesbare FTMS-Daten um den
Supported Power Range sowie Indications am Control Point. Erst eine bestätigte POST-Testaktion
bewaffnet eine enge Befehlsliste. Fixed 5–20 W, gemeldete Grenzen/Raster, keine dynamische Laststeigerung.
Kleine Kadenz benötigt kein geratenes Kraft-/Momentmodell; unter 30 U/min wird beendet.
Protokollfehler führen zum Versuch eines begrenzten Stops und anschließend zum Trennen;
unbestätigter Stop bleibt sichtbar. ACK bedeutet keine nachgewiesene mechanische Stopwirkung.

Bestehende Controller-/CSRF-/Mutations-/Auswahlsperren, Datenbank und Trainingshistorie bleiben.
Kein automatisches Scannen, Verbinden, Wiederaufnehmen oder dauerhafte Hardwarefreigabe.
Der Desktopstarter stellt eine explizite Auswahl vor den bisherigen Serverstart.
Das ist eine Erweiterung vorhandener Adapter-/Engine-/Dialogpfade ohne neue Architekturplattform.

Dynamische GPX-/Cog-Steuerung, reale Gerätegrenzen und Click werden durch diese Softwareprüfung
nicht abgenommen. Sie bleiben #9/#23 Phase B/#20/#21.
Details: [Ersttest](../FIRST_TRAINER_RIDE.md).
