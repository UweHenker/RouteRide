# RR-12 – Browserzugriff auf PC und Tablet

## Lokal auf dem Mac

Die gebaute Oberfläche und API lassen sich jetzt aus einem einzigen lokalen Server starten. Python 3.12 und Node 22 bleiben die Projektbaseline. Vor einem Neustart alte Server mit Ctrl+C beenden.

```sh
eval "$(/opt/homebrew/bin/brew shellenv)"
export PATH="$(brew --prefix node@22)/bin:$PATH"
cd ~/src/RouteRide
git fetch origin
git switch feat/rr-12-lan-access
git pull --ff-only
test -x .venv/bin/python || python3.12 -m venv .venv
cd backend
../.venv/bin/python -m pip install -r requirements.lock
cd ../frontend
npm ci
npm run build
cd ../backend
../.venv/bin/python -m routeride.serve
```

[RouteRide lokal öffnen](http://127.0.0.1:8000). Das Terminal offen lassen. Lokal ist keine Anmeldung nötig. Ein abweichender Projektpfad muss angepasst werden. Nach Merge den freigegebenen `main`-Stand verwenden. Für alle drei Änderungen RR-12/VS-03/VS-05 siehe die [gemeinsame Startanleitung](START.md) und den Branch `feat/vs-05-ui-gears`.

## LAN ausdrücklich aktivieren

Der LAN-Modus wird ausschließlich über `python -m routeride.serve --lan` gestartet. Er benötigt eine konkrete private IP-Adresse des Hostrechners, ein dafür gültiges Zertifikat mit privatem Schlüssel und einen Zugangscode mit 20–256 Zeichen. Öffentliche/unspezifische Bindeadressen werden abgewiesen. Die Entwicklung startet keinen LAN-Server auf Deinem Rechner und verändert keine Firewall.

Beispiel auf dem Mac mit bereits installiertem Homebrew, einmalig für das lokale HTTPS-Zertifikat:

```sh
brew install mkcert
mkcert -install
mkdir -p "$HOME/.routeride/tls"
```

Die aktuelle IPv4-Adresse des Macs unter **Systemeinstellungen → Netzwerk** ablesen. Nachfolgend die Beispieladresse durch diese tatsächliche Adresse ersetzen:

```sh
RR_LAN_IP="192.168.178.50"
mkcert -cert-file "$HOME/.routeride/tls/routeride.pem" \
  -key-file "$HOME/.routeride/tls/routeride-key.pem" \
  "$RR_LAN_IP" localhost 127.0.0.1 ::1
```

Das Tablet muss dem lokalen Aussteller ebenfalls vertrauen: `mkcert -CAROOT` zeigt dessen Verzeichnis. Nur `rootCA.pem` auf dem eigenen Tablet installieren und das Vertrauen nach den Betriebssystemvorgaben aktivieren. **`rootCA-key.pem` und `routeride-key.pem` bleiben auf dem Host.** Ohne vertrauenswürdiges, zur Adresse passendes Zertifikat ist das kein freigegebener Tablet-Betrieb. Bei geänderter IP ein neues Zertifikat erzeugen; eine DHCP-Reservierung vereinfacht spätere Starts. [mkcert-Anleitung einschließlich Mobilgeräten](https://github.com/FiloSottile/mkcert).

Im Repository-Ordner `backend` starten:

```sh
../.venv/bin/python -m routeride.serve --lan --host "$RR_LAN_IP" \
  --certfile "$HOME/.routeride/tls/routeride.pem" \
  --keyfile "$HOME/.routeride/tls/routeride-key.pem"
```

Der Zugangscode wird verdeckt im Terminal abgefragt. Einen langen zufälligen Code oder eine entsprechend lange eigene Passphrase verwenden und auf PC/Tablet beim Anmelden eingeben. Für wiederholte Starts ist alternativ `--access-code-file /privater/pfad/code.txt` möglich; diese persönliche Datei außerhalb des Repository aufbewahren und nur dem Benutzer zugänglich machen. Der Code gehört nicht in Kommandozeilenargumente, URLs, Screenshots oder GitHub.

Auf PC und Tablet dieselbe Adresse **`https://<tatsächliche-private-IP>:8443`** öffnen. Den Zugriff nur im eigenen vertrauenswürdigen LAN erlauben. Falls die Betriebssystem-Firewall fragt, den Zugriff auf dieses private Netz beschränken. Es gibt keine automatische Router-/Firewall-Konfiguration und keine Internet-Portweiterleitung. Vite bleibt ein lokaler Entwicklungsserver; für Tablet-Zugriff die gebaute Oberfläche über `routeride.serve` verwenden.

## Eine Steuerung, weitere Leser

1. Jeder Browser meldet sich mit dem Zugangscode an und beginnt im **Lesemodus**.
2. Ein Browser klickt **Steuerung übernehmen**. Nur dieser darf eine Fahrt vorbereiten, starten oder fortsetzen, Gänge wechseln, Einstellungen ändern oder Strecken verwalten.
3. Weitere angemeldete Browser sehen dieselbe Live-Session einschließlich Karte und Höhenprofil. Auf PC und iPhone steht **Pause** bei einer laufenden Fahrt und **Training beenden** für die aktuelle Fahrt zur Verfügung. Dafür bleiben Anmeldung, exakte Origin und CSRF nötig. Die Steuerberechtigung bleibt beim bisherigen Browser.
4. **Steuerung freigeben** gibt die Berechtigung ausdrücklich ab. Ein anderer Browser kann sie danach übernehmen. Die Übernahme allein startet kein Training.
5. Der steuernde Browser erneuert die Berechtigung alle 15 s; ohne Erneuerung läuft sie nach 60 s ab. Danach ist eine ausdrückliche neue Übernahme nötig. Gleichzeitige Ansprüche erhalten höchstens eine Berechtigung; eine bereits laufende Anfrage wird vor einer Übergabe abgeschlossen.
6. **Abmelden** widerruft Browser-Sitzung und gegebenenfalls Steuerberechtigung. Die Browser-Sitzung endet spätestens nach acht Stunden. Serverneustart widerruft alle Anmeldungen, erhält aber die Streckenbibliothek.

Training läuft weiterhin im Backend, auch wenn ein Browser geschlossen wird oder seine Steuerberechtigung abläuft. Zum Anhalten Pause/Beenden verwenden; bei beendeter Backendinstanz greift der bestehende Session-Shutdown. Eine neue Anmeldung, Verbindung oder Steuerungsübernahme setzt eine Fahrt niemals automatisch fort.

## Windows lokal

Im bestehenden Repository Python-3.12-venv/Node 22 verwenden. Im Ordner `backend`: `..\.venv\Scripts\python.exe -m pip install -r requirements.lock`. Im Ordner `frontend`: `npm.cmd ci`, `npm.cmd run build`. Danach im Ordner `backend`: `..\.venv\Scripts\python.exe -m routeride.serve`. Lokal öffnen: http://127.0.0.1:8000. Für LAN gelten dieselben Anforderungen an private IP, vertrauenswürdiges Zertifikat und Zugangscode; die [mkcert-Installationsanleitung für Windows](https://github.com/FiloSottile/mkcert#installation) verwenden.

## Vertrag und Grenzen

| Aufruf | Verhalten im LAN |
|---|---|
| GET `/api/v1/access` | öffentlicher Zugriffsstatus, keine Routen-/Trainingsdaten |
| POST `/api/v1/access/login` | Code als JSON, exakte Origin, begrenzte Größe/Lesedauer/Versuche; sichere Cookie-Sitzung |
| POST `/api/v1/access/control` | authentisiert + CSRF; ausdrücklich übernehmen, 409 bei anderem Controller |
| POST `/api/v1/access/control/renew` | bestehende Berechtigung erneuern; nach Ablauf 409 statt Neuübernahme |
| POST `/api/v1/access/control/release` | eigene Steuerung freigeben |
| POST `/api/v1/access/logout` | Sitzung widerrufen, Cookie löschen |
| Daten-GET / Live-WebSocket | angemeldete Leser erlaubt; unbekannte/abgelaufene Sitzung abgewiesen |
| POST `/api/v1/sessions/{id}/actions` mit `pause` oder `stop` | Anmeldung + exakte Origin + CSRF; gültige aktuelle Session und passender Zustand |
| sonstige API-Schreibzugriffe | Anmeldung + exakte Origin + CSRF + aktueller Controller |

Die Authentisierung verwendet zufällige Server-Sitzungstokens und nicht lesbare Secure-/HttpOnly-/SameSite-Strict-Cookies. Der CSRF-Nonce wird separat im Browser-Arbeitsspeicher gehalten. Keine Zugangsdaten in Querystrings, kein LocalStorage. Host/Origin sind fest konfiguriert, Proxy-Header werden vom Launcher nicht vertraut. Die Anmeldeprüfung ist auf 20 Versuche je Minute und 32 aktive Sitzungen begrenzt; Anmeldung max. 2 KiB und 5 s. Fehler geben keine Codes oder Dateiinhalte zurück. Auch ein offener Live-Stream wird nach Widerruf/Ablauf geschlossen.

Die lokalen Entwickler-APIs bleiben ohne Login erreichbar, jedoch nur von Loopback und mit lokalem Host; fremde Browser-Origins werden abgewiesen. Ein versehentliches `uvicorn --host 0.0.0.0` aktiviert keinen LAN-Zugriff. Ein Prozess/eine aktive Mock-Trainingssession bleiben die Betriebsgrenze. Kein Nutzerkonto, externer Dienst, Bleak-/Trainer- oder GPS-Zugriff.

## Tests

Backendtests verwenden temporäre Datenbanken und künstliche Peer-Adressen und Zeit. Sie prüfen unter anderem Leser-Pause und Stop bei gehaltener Controller-Sperre, die Ablehnung ohne Anmeldung oder CSRF sowie die fortbestehende Controllerpflicht für Start und Fortsetzen. Die Oberflächentests prüfen Pause und Stop auf PC und iPhone.

Playwright startet zusätzlich einen **Loopback-HTTPS-Testserver** auf 8443 mit jeweils frisch erzeugtem Testzertifikat und synthetischem Zugangscode. Dafür benötigt der Testrechner OpenSSL (unter Windows wird auch das mit Git installierte OpenSSL gefunden). Zwei isolierte Browserkontexte prüfen Anmeldung, Leser-Abweisung, Live-Training, Pause, Reload, Übernahme ohne Resume und Logout; Tablet-Viewport ist eingeschlossen. Physische Tablet-/Firewall-/Zertifikatsinstallation beim Nutzer ist keine hier behauptete Hardwareabnahme.

Quellen: [Issue #13](https://github.com/UweHenker/RouteRide/issues/13), [Architektur](ARCHITECTURE.md), [ADR 0004](adr/0004-lan-controller.md), [Uvicorn HTTPS/Proxy-Einstellungen](https://uvicorn.dev/settings/), [Starlette Cookies](https://starlette.dev/responses/), [mkcert](https://github.com/FiloSottile/mkcert).
