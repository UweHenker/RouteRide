# ADR 0041 – Nur lokale Bedienung ohne Fernsteuerung und Bildschirm-Gangtasten

Status: angenommen am 19. Dezember 2026 („Ja, beide umsetzen“, #172, #173). Löst [ADR 0004](0004-lan-controller.md) ab, ebenso den Teil von [ADR 0016](0016-priority-ftms-stop.md) über lesende LAN-Browser.

## Kontext

ADR 0004 hat einen ausdrücklichen HTTPS-LAN-Modus eingeführt: Zugangscode, Browser-Sitzungen mit Cookie und CSRF-Nonce, genau ein steuernder Browser mit 60-s-Lease, dazu eine eigene iPhone-Seite (`remote.html`). Im lokalen Betrieb hatte der einzige Browser immer die Steuerung; der ganze Mechanismus wirkte nur im LAN-Modus.

Der Nutzer braucht die iPhone-/App-Steuerung nicht mehr (#172). Ebenso entfallen die Gangtasten „−“/„+“ auf dem Bildschirm (#173): Selbst geschaltet wird nur noch mit dem Zwift Click, sonst schaltet die Automatik. Das gilt auch im Mockmodus.

## Entscheidung

1. **Kein LAN-Modus.** `routeride.serve` bindet fest an `127.0.0.1`. Die Optionen `--lan`, `--host`, `--certfile`, `--keyfile` und `--access-code-file` entfallen. HTTPS, Zugangscode, Anmeldung, Sitzungscookies, CSRF-Nonce und Controller-Lease entfallen ersatzlos, ebenso `/api/v1/access/*` und die Seite `/remote.html`.
2. **Lokaler Schutz bleibt.** Ein schlanker ASGI-Guard (`api/local_guard.py`) weist wie bisher alles ab, was nicht von einer Loopback-Adresse mit lokalem `Host` kommt. Er weist fremde Browserherkünfte und Live-Anfragen mit Query ab und setzt `nosniff`, `no-referrer` und `no-store`. Ein versehentlich an eine Netzwerkadresse gebundener Server gibt damit weiterhin nichts preis.
3. **Steuerberechtigung entfällt.** Der lokale Browser darf alles bedienen. Die Abfragen `canControl` in der Oberfläche entfallen. Es gibt nur noch einen Schreiber: Die TrainingEngine bleibt alleiniger Schreiber zum Trainer, der Engine-Lock serialisiert alle Traineraktionen. Pause/Stop, keine automatische Wiederaufnahme und alle Last- und Gerätegrenzen bleiben unverändert.
4. **Keine Statuszeile.** „Backend erreichbar“ und „Erneut prüfen“ entfallen im Normalbetrieb. Ist das Backend beim Start oder während der Nutzung länger als einige Sekunden nicht erreichbar, erscheint ein Dialog mit Anleitung zum Neustart über das Startmenü, „Erneut verbinden“ und „Schließen“. Der Browser kann den Server nicht selbst starten; eine laufende Fahrt wird nicht fortgesetzt.
5. **Keine Bildschirm-Gangtasten.** Die Ganganzeige bleibt; der Automatik-Countdown steht in derselben Zeile wie der Gang. Die REST-Schnittstelle `POST /sessions/{id}/gear` bleibt für den Zwift Click und für Tests. Die Vorgabe „UI-Gangwahl unabhängig vom Click“ aus AGENTS.md (v0.2) ist aufgehoben.

## Konsequenzen

- Ohne Zwift Click kann während der Fahrt nicht selbst geschaltet werden; ist der Click getrennt, schaltet nur die Automatik.
- Es gibt keinen Weg mehr, RouteRide im Hausnetz freizugeben. Wer das wieder will, braucht ein neues ADR.
- Weniger Code: Zugriffsverwaltung, Login, Fernsteuerung, ihre Tests, der HTTPS-Testserver und der WebKit-Schritt der CI entfallen.
- Bestehende Daten, Einstellungen und das Datenbankschema bleiben unverändert.
