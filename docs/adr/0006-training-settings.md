# ADR 0006 – gespeicherte Einstellungen und fester Sessionsnapshot

Status: Umsetzung von RR-CONFIG #45 zur Abnahme, keine Hardwarefreigabe.

## Kontext

F11 verlangt Fahrer-/Fahrradmasse, Rollwiderstand und Steigungsfaktor. Das bisherige Training verwendet feste Beispielparameter. Änderungen während einer Fahrt dürfen weder unbemerkt die Physik ändern noch einen Lastsprung verursachen. Die künftige Laststrategie benötigt dieselben nachvollziehbaren Eingaben.

## Entscheidung

Eine reine unveränderliche Settings-Domäne validiert vier Eingaben und erzeugt daraus die Physikparameter. Defaults 75+10 kg, Crr 0,004 und Faktor 1 reproduzieren das bestehende Verhalten. Softwarebereiche sind dokumentiert; sie sind keine Hardware-/medizinischen Grenzen. Der Faktor beeinflusst ausschließlich die Lastanforderung, die vorhandene Steigungs-/Rampenbegrenzung bleibt erhalten. Gesamtmasse und Crr verändern die virtuelle Fahrphysik; geografische Topografie wird nie umgeschrieben.

SQLite-Schema 3 ergänzt in derselben lokalen Datei eine Settings-Singleton-Tabelle mit Revision. Eine gemeinsame Verbindungs-/Transaktionsbasis wird von getrennten Routen-/Settings-Repositories verwendet. Speicherung erfordert eine erwartete Revision und verhindert verlorene parallele Änderungen. Migration ist atomar und erhält Original-GPX/IDs. Fehler erzeugen keine automatische Datenbank-Neuanlage oder Defaults als behaupteten gespeicherten Stand.

Bei Vorbereitung lädt die Anwendung genau einen geprüften Settings-Snapshot und konfiguriert die Engine vor `prepare`. Diese Konfiguration ist danach unveränderlich. Ein später gespeicherter Stand gilt erst für die nächste Session. Snapshot und Revision werden über REST/Live-Stream angezeigt, nicht als Trainingshistorie gespeichert. Im LAN gelten die bestehenden Controller-/CSRF-Regeln für alle Schreibaufrufe. Keine SQLite-Verbindung während Trainer-I/O; kein neuer externer Dienst und keine Abhängigkeit.

## Konsequenzen

Persönliche Werte überleben Neustarts, laufende Einheiten bleiben reproduzierbar. Die UI zeigt gespeicherten Stand und verwendeten Sessionsnapshot getrennt. Schema-2-Versionen verweigern das Öffnen einer aktualisierten Datenbank; Backup bzw. separates Testdatenverzeichnis ist für Featureversuche dokumentiert. #23 kann denselben Snapshot für seine Mock-Laststrategie nutzen; reale Fähigkeiten bleiben unbestätigt.

[Bedienung, API, Migration und Prüfungen](../TRAINING_SETTINGS.md).
