# MockTrainer im Browser

## Start und Aktualisierung
Vor dem Merge dieses PR im bestehenden RouteRide-Ordner:

```powershell
git fetch origin
git switch feat/mock-demo-ui
cd backend
..\.venv\Scripts\python.exe -m pip install -r requirements.lock
```

Backend (PowerShell im backend-Verzeichnis):
```powershell
..\.venv\Scripts\python.exe -m uvicorn routeride.main:app --host 127.0.0.1 --port 8000
```

Frontend in einem zweiten PowerShell-Fenster:
```powershell
cd C:\Users\indamed\src\RouteRide\frontend
npm.cmd ci
npm.cmd run dev
```

Öffne http://127.0.0.1:5173. Falls noch eine alte Backend-Instanz läuft, diese vorher mit Strg+C beenden und neu starten. Nach dem Merge genügt main zu aktualisieren. Vorhandene lokale Änderungen nicht überschreiben.

## Ausprobieren
1. „Mock verbinden“ klicken. Nach etwa einer Sekunde erscheinen die ersten Werte.
2. Leistung, Geschwindigkeit in km/h, Kadenz und Datenalter beobachten. Vier feste Skriptwerte wiederholen sich; jede vierte Messung hat unbekannte Leistung/Kadenz. „Unbekannt“ ist nicht 0.
3. Steigung zwischen −10 und +10 % eingeben und „Steigung übernehmen“ klicken. Die bestätigte Mock-Vorgabe erscheint.
4. „Mock-Last stoppen“ löscht diese Vorgabe. Skriptmesswerte laufen weiter: Stop ist kein simulierter physikalischer Stillstand.
5. „Verbindungsabbruch simulieren“ löst den Fehlerzustand aus. Lastvorgabe wird verworfen, Kommandos gesperrt, Messwerte ausgeblendet.
6. Nur „Mock verbinden“ verbindet erneut; eine alte Last wird nicht wiederhergestellt. „Trennen“ beendet den Datenstrom.

Bei Backend-Ausfall zeigt die Oberfläche veraltete/unverfügbare Daten und sperrt Lastbefehle. Das Polling versucht den Lesezugriff erneut; es stellt niemals die Trainerverbindung selbst wieder her.

## Technische Grenzen
Diese Seite ist ausschließlich eine lokale Mock-Demo, noch keine Trainingssession, GPX-Fahrt, virtuelle Schaltung oder reale FTMS-Anbindung. Steigung verändert nur die bestätigte Vorgabe, nicht die Skriptmesswerte. Keine BLE-Bibliothek/Hardwarefabrik wird eingebunden. LAN-/Mehrbenutzersteuerung und Controller-Lock bleiben RR-12; mehrere lokale Browser sehen denselben Demo-Zustand und können seriell Kommandos auslösen. Ein einzelner Uvicorn-Prozess ist vorgesehen; mehrere Worker besitzen getrennte Demos.

Die FastAPI-App besitzt genau einen DemoSession-Manager. Erst der explizite Connect startet einen einzelnen Messwertleser; dieser verwendet einen Echtzeittakt von etwa 1 s. Ein Lesen des API-Zustands erzeugt keinen Messwert. Nach 5 s ohne neues Sample wird die Session fehlerhaft und getrennt. App-Shutdown beendet Task und Adapter. Der deterministische RR-02-Adapter bleibt unverändert.

API: GET /api/v1/demo, POST /api/v1/demo/actions mit action = connect / disconnect / simulation / stop / fault. Nur simulation erwartet grade_pct. Ungültige Nutzdaten ergeben 422, unzulässige Zustände 409. Es gibt keine Möglichkeit, ein reales Gerät auszuwählen. Das Browserpolling liest etwa einmal pro Sekunde; REST-Polling ist hier auf die Demo begrenzt.

## Prüfungen
Backend: pytest (API-/Lifecycle-/Fehlertests und RR-02-Regression), Ruff.
Frontend: Typecheck, ESLint, Vitest, Build.
Playwright: echter Browser → Vite-Proxy → FastAPI → MockTrainer mit Connect, Messwerten, Steigung, Stop, Fault und explizitem Reconnect. Alle Prüfungen laufen auch in Windows-CI.
