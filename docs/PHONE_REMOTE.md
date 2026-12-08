# iPhone-Fernsteuerung im Hausnetz (#85)

Die Fernsteuerung ist eine installierbare Web-App unter **`/remote.html`**.
Drei große Tasten untereinander: Start/Fortsetzen (grün), Pause (gelb),
Training beenden (rot). Sie verwenden dieselbe SVG-Komponente wie die PC-Steuerleiste.
Deaktivierte Symbole sind grau. Der Stop-Dialog bestätigt das Ende der ausgewählten
Fahrt; PC und RouteRide-Server bleiben dabei an. Unter den Fahrtasten stehen Minus/Plus, Gang und virtuelle Übersetzung. Die Gangwahl verwendet denselben Serverzustand wie der PC. Sie folgt der Steuerberechtigung und ist in Pause oder bei veralteten Daten gesperrt. Im Bluetooth-Messmodus liest RouteRide nur Messwerte. Für gangabhängige Trainerlast am PC ausdrücklich [Virtuelle Schaltung mit Trainerlast](FTMS_GEAR_LOAD.md) wählen. Die Telefon-Gangwahl wirkt dann auf denselben bestätigten FTMS-Leistungsmodus.

## Windows und iPhone einmalig einrichten

1. Das aktuelle [Windows-MSI](WINDOWS_MSI.md) installieren. Bei Nutzung des Repository-Checkouts die Oberfläche mit `npm.cmd ci` und
   `npm.cmd run build` im frontend-Ordner bauen.
2. Auf dem Windows-PC den vorhandenen [HTTPS-LAN-Modus](LAN.md) einrichten:
   konkrete private IP, passendes Zertifikat und Zugangscode. Eine DHCP-Reservierung
   im Router hält die PC-Adresse stabil. Nur das private Hausnetz freigeben;
   PC muss eingeschaltet bleiben und darf während der Fahrt nicht schlafen.
3. Ein lokal vertrauenswürdiges Zertifikat kann mit
   [mkcert für Windows](https://github.com/FiloSottile/mkcert#windows) erzeugt werden.
   Nach der Installation von mkcert in PowerShell `mkcert -install` ausführen.
   Im privaten Zertifikatsordner mit `mkcert -cert-file routeride.pem -key-file routeride-key.pem <PC-IP>`
   ein Zertifikat für die tatsächliche PC-IP erzeugen. `<PC-IP>` ist ein Platzhalter.
4. Auf dem iPhone nur die Ausstellerdatei **rootCA.pem** installieren
   (`mkcert -CAROOT` zeigt ihren Ordner), anschließend das Vertrauen aktivieren.
   Private Schlüssel, insbesondere rootCA-key.pem, nicht auf das iPhone kopieren.
   [Herstelleranleitung für iOS](https://github.com/FiloSottile/mkcert#mobile-devices).
   Das WLAN darf nicht als isoliertes Gastnetz laufen.
5. Bei MSI-Installation den [HTTPS-Start aus der MSI-Anleitung](WINDOWS_MSI.md) verwenden. Beim Checkout im RouteRide-Ordner `backend` mit den tatsächlichen Pfaden starten:

```powershell
..\.venv\Scripts\python.exe -m routeride.serve --lan --host <PC-IP> --certfile C:\privater-ordner\routeride.pem --keyfile C:\privater-ordner\routeride-key.pem
```

Die Platzhalter vor dem Ausführen ersetzen. Der Server fragt den Zugangscode
verdeckt ab (20–256 Zeichen). Falls Bluetooth gebraucht wird, zusätzlich die
optionalen Pakete gemäß [Trainer-Ersttest](FIRST_TRAINER_RIDE.md) installieren
und den Server ausdrücklich mit `--bluetooth` starten. Dies verbindet kein Gerät.

6. Am PC **`https://<PC-IP>:8443/`**, auf dem iPhone in Safari
   **`https://<PC-IP>:8443/remote.html`** öffnen. Beide verwenden dieselbe
   HTTPS-Adresse. Der normale lokale Doppelklickstart unter 127.0.0.1 gibt den
   PC nicht fürs WLAN frei. Keine Internet-Portweiterleitung einrichten.
7. In Safari **Teilen → Zum Home-Bildschirm** wählen. Falls angeboten,
   **Als Web-App öffnen** einschalten. Name RouteRide bestätigen und hinzufügen.
   Das neue Symbol öffnen und dort gegebenenfalls erneut anmelden.
   [Apple-Anleitung](https://support.apple.com/guide/iphone/iphea86e5236/ios).

## Bei einer Fahrt

1. Im PC-Browser anmelden und Steuerung übernehmen. Strecke/Trainer wählen und
   Training vorbereiten. Alle Einstellungen weiterhin am PC vornehmen.
2. Am PC **Steuerung freigeben**. In der iPhone-App anmelden und ausdrücklich
   **Steuerung übernehmen**. Status kann durch die regelmäßige Zugriffsprüfung
   bis zu 15 Sekunden verzögert sein; bei Bedarf die Web-App neu öffnen.
3. Start, Pause, Fortsetzen, Training beenden und die virtuelle Gangwahl am Fahrrad bedienen. Die Anzeige
   am PC läuft weiter; der PC-Browser ist währenddessen lesend.
4. Für neue Strecke/Einstellungen die Steuerung am iPhone freigeben und am PC
   übernehmen. Start, Fortsetzen und Gangwechsel bleiben an die Steuerberechtigung
   gebunden. **Pause** und **Training beenden** sind auch im angemeldeten Lesemodus
   für die aktuelle Fahrt verfügbar.

## Verbindung und Bildschirmsperre

Bei Verlust aktueller Daten werden die Fernsteuerbuttons gesperrt. Die Fahrt
kann auf dem PC weiterlaufen. Die Web-App führt keine Offline-Kommandos aus und
hat keinen Service Worker, der Befehle oder private Trainingsdaten zwischenspeichert.
Beim Wechsel in den Hintergrund wird ihr Live-Abonnement unterbrochen;
bei Rückkehr werden frische Daten und der bestehende Zugriffsstatus abgefragt.
Bei abgelaufener Steuerberechtigung ausdrücklich erneut übernehmen.
Eine Bildschirmsperre ist keine Trainingspause und ein Verbindungsabbruch kein
bestätigter Stop. Für die Bedienung muss das iPhone entsperrt sein.

Die Anmeldung bleibt wie im LAN-Modus in sicheren HttpOnly-Cookies;
Code oder Controllerdaten werden weder in die URL noch ins Manifest geschrieben.
Home-Bildschirm und Safari können eine erneute Anmeldung verlangen.

## Prüfung und Grenzen

Unit-Tests prüfen die bestehenden Start/Pause/Resume/Stop-API-Aufrufe, Leser,
fehlende/veraltete Daten, Offline/Rückkehr ohne Wiedergabe alter Kommandos und
Sessionwechsel während einer Stopbestätigung. Der HTTPS-Browsertest verwendet
getrennte PC-/Telefon-Kontexte, reale API und Mock-Trainer: vorbereiten, Übergabe,
Start/Pause, Reload ohne Resume, Verbindungsabbruch, bestätigter Stop und Rückgabe
an den PC. Er lädt die produktiv gebaute remote.html sowie Manifest/Icon und prüft
390-Pixel-Touchlayout und 320-Pixel-Breite.

Ein echter iPhone-/Safari-/Home-Bildschirm-Test, lokales Zertifikatsvertrauen und
Windows-Firewall im konkreten Hausnetz bleiben die physische Abnahme beim Nutzer.
Keine neue Hardwarefreigabe, keine Änderungen an Laststrategie, Auth oder Datenbank.
