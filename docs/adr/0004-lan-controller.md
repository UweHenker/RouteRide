# ADR 0004 – Explizites HTTPS-LAN und ein Steuerbrowser

Status: **abgelöst** durch [ADR 0041](0041-nur-lokale-bedienung.md) am 19. Dezember 2026 (#172). Ursprünglich: Umsetzung von RR-12 (#13) zur Abnahme; keine Hardwarefreigabe.

## Kontext

Architektur §5/9 und Lastenheft Q02/Q08 verlangen authentisierten Tablet-Zugriff und genau einen steuernden Client. Der bestehende asyncio-Engine-Lock serialisiert Befehle, er bestimmt aber keinen berechtigten Browser. Live-Daten, GPX-Bibliothek und Demo-/Rechenendpunkte müssen denselben Zugriffsschutz verwenden. Die Standardeinstellung muss lokal bleiben.

## Entscheidung

Ein expliziter Launcher liefert die gebaute React-Oberfläche und API unter derselben Origin. LAN verlangt eine konkrete private IP-Adresse, HTTPS-Zertifikat/-Schlüssel und lokal gewählten Zugangscode. Ein Prozess bleibt Eigentümer aller Zustände. Kein neuer Dienst, kein CORS-Wildcard, keine Weiterleitung zum Vite-Entwicklungsserver und kein Vertrauen in Proxy-Header. Der Standard bleibt Loopback; ein ASGI-Guard verweigert externe Peers auch bei versehentlicher Netzwerkschnittstellenbindung ohne LAN-Konfiguration.

Eine app-eigene AccessManager-Instanz hält höchstens 32 zufällige Browser-Sitzungen, ausschließlich im RAM. Der eingegebene Code wird nicht gespeichert/protokolliert; die konfigurierte Vergleichssumme liegt im RAM. Browser erhalten ein Secure-/HttpOnly-/SameSite-Strict-Cookie, der Server hält nur die Token-Prüfsumme. Sitzungen enden nach acht Stunden oder Logout/Neustart. Eine separate CSRF-Nonce und die exakte Origin schützen schreibende Aufrufe. Anmeldung ist größen-/zeit-/versuchsbegrenzt. Cookies und Codes stehen nie in URLs. Der Live-Stream prüft Authentisierung zusätzlich während der Verbindung, nicht nur beim Handshake.

Jede Anmeldung beginnt lesend. Ausdrückliche Steuerungsübernahme setzt eine 60-s-Lease, die der aktive Browser alle 15 s erneuert. Ablauf bewirkt keine automatische Neuübernahme. Ein gemeinsamer asyncio-Lock serialisiert Übernahme, Freigabe und die Ausführung der Controller-Befehle. Der Engine-Lock und alleinige Engine-Adapterbesitz serialisieren die Traineraktionen.

Mit #106 dürfen alle angemeldeten Browser die laufende Fahrt pausieren und die aktuelle Fahrt beenden. Origin und CSRF werden vor dem Lesen des Befehls geprüft. Erst danach legt der validierte Aktionstyp fest, ob zusätzlich eine Steuerberechtigung notwendig ist. Pause und Stop benötigen keine Controller-Sperre und übertragen die Berechtigung nicht. Die übrigen Änderungen bleiben der Steuerung vorbehalten. Der spezialisierte Stop des Trainer-Ersttests benötigt eine gültige Lease und Test-ID. Die Priorisierung des Stops beschreibt [ADR 0016](0016-priority-ftms-stop.md).

## Konsequenzen

Der Nutzer richtet ein für seine Adresse vertrauenswürdiges lokales HTTPS-Zertifikat ein; der Server öffnet keine Firewall und keinen Router. Es gibt keine Cloud-Anmeldung. Geschlossene/unerreichbare Browser starten oder pausieren nichts automatisch: Die bereits etablierte Backend-Lebensdauer bleibt erhalten; Übernahme und Resume sind getrennte explizite Aktionen. Der lokale Entwicklungsmodus behält seine einfache Bedienung, der Mehrbrowser-Controller gilt im authentisierten LAN-Modus. Sitzungs-/Steuerungszustände sind keine Trainingshistorie und werden nicht in SQLite geschrieben.

Browsertests verwenden eigenes Loopback-HTTPS, temporäre Zertifikate/Datenbanken und synthetische Zugangsdaten. Physische Tablet-/Netzwerk-/Zertifikatsabnahme ist separat beim Nutzer durchzuführen. Vertrag, Start und Prüfung standen in `docs/LAN.md` (mit ADR 0041 entfernt).
