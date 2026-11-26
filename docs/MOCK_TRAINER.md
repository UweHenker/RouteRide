# RR-02 – Trainervertrag und MockTrainer

Der Mock ist ein reiner In-Memory-Adapter. Kein BLE, kein Netzwerk, keine Geräteerkennung außerhalb der festen Mock-Gerätekennung. Die API und die Oberfläche binden ihn in dieser Story noch nicht ein.

## Vertrag
`routeride.domain.trainer.Trainer` ist ein asynchrones Python-Protocol:
- `discover()`: Gerätebeschreibungen, ohne Verbindung aufzubauen.
- `connect(device_id)`: explizite Verbindung. Unbekannte IDs/Fehlschläge ergeben TrainerConnectionError.
- `capabilities()`: Simulationsfähigkeit und Steigungsgrenzen; benötigt Verbindung.
- `telemetry()`: asynchroner Generator; pro Adapter genau ein aktiver Verbraucher. Mit `aclose()` schließen.
- `set_simulation(parameters)`: erfolgreiches Await bestätigt die Anwendung des Befehls durch den Adapter.
- `stop()`: bestätigt das Zurücksetzen der simulierten Last; wiederholbar.
- `disconnect()`: idempotent, verwirft simulierte Last und invalidiert alte Streams.

Keine FastAPI-/BLE-Abhängigkeit im Vertrag. Datenklassen sind unveränderlich. Messwerte in W, m/s und rpm, Zeit als monotone Sekunden; None bedeutet unbekannt und unterscheidet sich von null. Simulationsparameter enthalten Steigung in %, Wind in m/s sowie Roll- und Windwiderstandskoeffizient. NaN/Inf und negative Widerstandskoeffizienten werden abgewiesen.

## Determinismus und Grenzen
MockTrainer wiederholt ein unveränderlich übernommenes Skript von TelemetryValues. Standard: 150 W, 5 m/s, 80 rpm; Intervall 1 virtuelle Sekunde. Der Standard-VirtualClock schreitet bei jeder Sample-Anforderung fort und gibt nur mit asyncio.sleep(0) die Kontrolle ab. Es gibt keine Echtzeitverzögerung und keinen Hintergrundtask. Ein ungebremster Verbraucher kann daher sehr schnell virtuelle Zeit erzeugen; reales Pacing ist Aufgabe der späteren TrainingEngine.

Eigene Uhren implementieren now_s()/async wait(interval_s). VirtualClock.advance() erlaubt zusätzliche Zeitsprünge vorwärts. Reconnect startet das Skript neu, setzt aber die monotone Uhr nicht zurück. Bei gleicher Uhr und Eingabefolge sind Werte und Zeitstempel identisch.

Die Telemetrie ist ein Skript, kein physikalisches Trainermodell: Steigungsbefehle und Stop verändern die Messwerte nicht. Ein bestätigter Stop ist kein gemessener Stillstand. `last_simulation` zeigt die zuletzt bestätigte simulierte Last; Stop/Disconnect löschen sie. Ein neuer expliziter set_simulation-Aufruf ist nach Stop zulässig. Nach Verbindungsverlust sind Kommandos bis zu explizitem connect gesperrt; alte Streams bleiben auch nach Reconnect ungültig.

Steigung wird gegen die Mock-Grenzen ±10 % geprüft; abgewiesene Kommandos verändern die Last nicht. Änderungsraten, Trainingszustandsmaschine und Controller-Lock werden von späteren Stories umgesetzt; dieser Adapter ist nicht für reale Laststeuerung freigegeben. Keine Aussage über FTMS-/Cog-/Click-Kompatibilität.

## Fehler injizieren
- `fail_next_connect()`: genau der nächste Verbindungsversuch schlägt fehl.
- `simulate_disconnect()`: Verbindung sofort unterbrechen, auch während ein Sample aussteht.
- `disconnect_after_samples=N`: bei der nächsten Sample-Anforderung nach N Werten Verbindungsverlust auslösen (0: vor dem ersten Wert).
- Skript mit `TelemetryValues(None, None, None)`: fehlende Messwerte simulieren.
- TrainerNotConnected: Operation vor Verbindung/nach Trennung.
- TrainerBusy: zweiter aktiver Telemetrieverbraucher.
- TrainerConnectionLost: aktiver Stream wurde getrennt/invalidiert.

Keine automatische Wiederverbindung oder Wiederherstellung einer alten Last. Verbraucher müssen Fehler behandeln und Streams in finally schließen; Cancellation gibt die Verbraucherbelegung frei.

## Beispiel ausführen
PowerShell im Projekt-Hauptordner, nach Installation gemäß README:

```powershell
cd backend
..\.venv\Scripts\python.exe -m routeride.mock_demo
```

Das Beispiel verwendet den Trainer-Port, verbindet den Mock, bestätigt 5 % Steigung, gibt drei Samples bei 1/2/3 virtuellen Sekunden aus und behandelt den absichtlich ausgelösten Verbindungsverlust. Es endet ohne Gerät oder Server.

## Tests
```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\python.exe -m ruff check .
```

Interface-, Lifecycle- und Fehlertests laufen mit asyncio.run ohne zusätzliche Testabhängigkeiten. Virtuelle Uhr/Event-Gates ersetzen reale Wartezeiten. Hardwarevalidierung bleibt getrennt.
