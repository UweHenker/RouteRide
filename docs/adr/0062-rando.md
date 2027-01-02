# ADR 0062 – RouteRide heißt Rando

Status: angenommen am 2. Januar 2027 (Nutzerauftrag #274, zusammen mit #275).

## Entscheidung

1. **Alles Sichtbare heißt Rando:** App, Browser- und Fenstertitel, Meldungen, Installer, Startmenü, MSI- und Release-Name, Namen heruntergeladener Dateien, Gerätename in FIT-Dateien, aktuelle Anwenderdokumente.
2. **Gespeichertes behält seinen Namen**, damit ein Update nichts verliert:
   - Datenordner `%LOCALAPPDATA%\RouteRide` (macOS `Application Support/RouteRide`, Linux `routeride`) mit Bibliothek, Historie, Einstellungen und Logdateien,
   - Einstellungen im Browser (`routeride.*`),
   - Registry-Schlüssel `Software\RouteRide` mit dem Installationsordner und der `UpgradeCode` der MSI,
   - Format der Sicherungen und des Diagnoseberichts.
3. **Technisches bleibt:** Repository, Python-Paket `routeride`, Umgebungsvariablen `ROUTERIDE_*`, Name der OSM-Datei. Eine Umbenennung brächte dem Nutzer nichts.
4. **Logo:** ein „R“ als Straße mit Mittelstreifen, am Ende der gelbe Punkt der Karte; eigene Zeichnung, als SVG in App, Infofenster und Browser-Tab.
5. **Info** im Hauptmenü mit Logo, Name, Build-Version, App-Idee und Namensherkunft im Wortlaut des Issues.
6. ADRs, Reviews, frühere Abschnitte des Änderungsprotokolls und Dokumente zu entfernten Funktionen behalten den damaligen Namen.

## Alternativen

- **Datenordner umziehen:** Ein abgebrochener Umzug oder ein Rückschritt auf eine ältere Version könnte Fahrten verbergen. Verworfen.
- **Neuer `UpgradeCode`:** Beide Programme stünden nebeneinander und griffen auf dieselben Daten zu. Verworfen.

## Prüfung

Der Installationstest installiert zusätzlich RouteRide 2.2.2, fährt damit, aktualisiert auf Rando und prüft Installationsordner, Startmenü, genau einen Programmeintrag und jede gespeicherte Datenzeile (`scripts/check_kept_data.py`).

## Folgen

- Wer RouteRide in einen eigenen Ordner oder nach `C:\Program Files\RouteRide` installiert hat, behält diesen Ordner.
- An die Taskleiste geheftete Verknüpfungen zeigen nach dem Update ins Leere und müssen neu angeheftet werden.
