# ADR 0016 – Vorrang für FTMS-Stop (#108)

Status: Entwurf zum Review. Hardwareabnahme separat in #9 und #23.

## Entscheidung

Ein ausdrücklicher Stop der aktuellen Session oder des aktuellen Trainer-Ersttests meldet die Stopabsicht vor der Engine-Sperre an. Die Engine beendet ihre laufende normale FTMS-Operation kontrolliert und wartet deren lokales Aufräumen ab. Der Adapter schreibt anschließend genau einen Stop-Befehl. Die Engine bleibt der einzige Schreiber, und die Sperre am Control Point serialisiert alle lokalen Schreibvorgänge. Während der Stop ansteht, startet keine weitere Lastoperation. Mehrere Stop-Anforderungen für dieselbe Session teilen den laufenden Stop.

Abbruch eines lokalen Wartevorgangs kann eine vom Gerät bereits angenommene Prozedur nicht widerrufen. Der Trainer kann den Stop ablehnen, wenn er noch eine Prozedur bearbeitet. Eine verspätete Antwort auf den zuvor abgebrochenen Opcode gilt niemals als Antwort auf Stop. Nur der passende erfolgreiche Stop-Opcode belegt die Gerätebestätigung. Ablehnung, Timeout und Verbindungsverlust führen zu einem sichtbaren Fehler und kontrolliertem Trennen. Es erfolgt keine automatische Wiederaufnahme.

## Zeit und Abnahme

Im Fake-Transport soll der Stop-Write spätestens 500 ms nach Eingang der gültigen Stop-Anforderung begonnen haben, wenn der Transport an einem cancellierbaren Await hängt. Eine laufende GATT-Schreiboperation muss lokal beendet sein, bevor Stop geschrieben wird. Die 500 ms sind ein überprüfbares Softwareziel und keine Zusage für Windows, Funk oder Mechanik. Für die Antwort auf den Stop gelten weiterhin die vorhandenen Befehls-Timeouts. Prüfungen decken hängende Vorgaben und den Ersttest-Start, späte Antworten, parallele Stop-Anfragen, Ablehnung und Verbindungsverlust ab.

## Autorisierung

Anmeldung, Herkunft und CSRF bleiben Pflicht im LAN. Pause und Stop der aktuellen Trainingssession benötigen gemäß #106 keine Steuerberechtigung. Der spezialisierte Stop des Ersttests prüft zusätzlich die gültige Steuerberechtigung und die aktuelle Test-ID, ohne auf den I/O-Block seines eigenen Startaufrufs zu warten. Start, Fortsetzen und andere Änderungen behalten die bisherige Sperre durch den Controller.

Quelle: [Bluetooth SIG FTMS 1.0.1, Control Point und Procedure Complete](https://www.bluetooth.com/specifications/specs/fitness-machine-service-1-0-1/) und [FTMP Test Suite, Procedure Already In Progress](https://files.bluetooth.com/wp-content/uploads/dlm_uploads/2024/10/FTMP.TS_.p7.pdf#page=79).
