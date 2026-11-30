# RouteRide per Doppelklick (#66)

Einmalig nach [START.md](START.md) Python **3.12**, Projekt-`.venv`, Backendpakete
und mit Node **22 ab 22.22.2 oder 26 ab 26.8.1** die Frontendpakete (`npm ci`) einrichten.
Danach im **Projektordner** öffnen:

- Mac: **RouteRide.command** (im Finder; falls macOS nachfragt, über Kontextmenü
  „Öffnen“ starten). Die Datei ist im Repository ausführbar markiert.
- Windows: **RouteRide.cmd** im Explorer.

Das Startfenster offen lassen. Bei geändertem Programmstand wird die Oberfläche
gebaut. Danach startet ein gemeinsamer Server auf `http://127.0.0.1:8000`; erst
wenn die eigene Instanz antwortet, wird der Standardbrowser geöffnet.
Bei unverändertem Stand entfällt der Build. Kein automatischer Download oder
Update. Nach Dependencyänderungen zuerst die Installationsschritte wiederholen.

**Beenden → Anwendung beenden** im Browser beendet auch diesen Server. Danach
Enter (Mac) bzw. eine Taste (Windows) zum Schließen des Startfensters drücken.
Ctrl+C im Startfenster beendet ausschließlich den selbst gestarteten Server.
Das Startfenster nicht einfach während einer Fahrt schließen; zuerst kontrolliert
in der Oberfläche beenden und Speicherbestätigung abwarten.

Bei belegtem Port zuerst deine bereits laufende RouteRide-Instanz kontrolliert
beenden. Der Launcher beendet keine fremden Prozesse und öffnet nicht versehentlich
eine bereits laufende Anwendung. Fehler zu Python/Node/Paketen bleiben im Fenster
lesbar. Kann kein Browser geöffnet werden, die angezeigte Adresse manuell öffnen.

Der Datenordner entspricht dem normalen lokalen Serverstart. Ein bewusst gesetztes
`ROUTERIDE_DATA_DIR` bleibt erhalten; bestehende Daten werden nicht verschoben oder
zurückgesetzt. LAN und reale Bluetooth-Suche werden nicht automatisch aktiviert.
Für diese Modi weiterhin die ausdrücklich gewählten Optionen in [LAN.md](LAN.md)
und [BLUETOOTH_TELEMETRY.md](BLUETOOTH_TELEMETRY.md) verwenden.

Technische Prüfung ohne Browser: mit Projekt-Python `scripts/check_desktop_start.py`
ausführen. Der Smoke-Test verwendet einen freien Port und einen temporären
Datenordner; er prüft echte Serverbereitschaft, Oberflächenauslieferung und
kontrolliertes Serverende. Keine Hardwarezugriffe.

## Trainerquelle wählen (#79)
Die Doppelklickwrapper starten mit --choose-trainer. Im Terminal 1 oder Enter für Mock/Testtrainer, 2 für Bluetooth. Die Auswahl gilt nur für diesen Start und verbindet noch kein Gerät. Ohne interaktive Auswahl weiterhin python scripts/start.py; zusätzlich --bluetooth erlaubt explizite Suche. Fehlendes optionales Bleak wird gemeldet, nicht installiert. [Ersttest](FIRST_TRAINER_RIDE.md).

## Node.js 26 (#81)
Eine vorhandene Node-26-Installation muss nicht durch Node 22 ersetzt werden.
Nach dem Update dieses Programmstands im frontend-Ordner `npm.cmd ci` ausführen,
danach im Projektordner `RouteRide.cmd` starten.
[Unterstützte Versionen und Prüfungen](NODE_SUPPORT.md).
