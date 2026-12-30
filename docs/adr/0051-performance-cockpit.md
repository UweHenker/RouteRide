# ADR 0051 – Performance Cockpit: Design-Tokens, Hell/Dunkel und Cockpit-Layout

Status: angenommen am 21. Dezember 2026 („Bitte setze die Issues #202 bis #212 um“, Epic #202 mit #203–#208).

## Kontext

Der Product Owner hat die alternative Oberfläche **RouteRide Performance Cockpit** bestätigt (#202). Die Designreferenz ist ein privater HTML-Prototyp; aus der Entwicklungsumgebung war er nur als Anmeldeseite erreichbar. Maßgeblich waren deshalb die Issuetexte und ein vom Nutzer geschickter Screenshot der Referenz (dunkles Schema). Der Prototyp ist ausdrücklich nur Darstellungsvorbild, keine Spezifikation für Trainerverhalten.

## Entscheidung

1. **Design-Tokens (#203).** Alle Farben der Oberfläche kommen aus semantischen CSS-Variablen in `style.css` (`--bg`, `--surface`, `--text`, `--accent`, `--original`, `--danger`, `--warn` …). `:root[data-theme="dark"]` überschreibt sie. Training grün, Originalfahrt gelb, Warnungen und Rückstand rot; jede Bedeutung steht zusätzlich als Text (Vorsprung/Rückstand/Gleichauf, Status in Worten).
2. **Hell/Dunkel.** Umschalter in der Kopfzeile (`aria-pressed`), ohne Neustart. Die Wahl liegt im `localStorage` (`routeride.theme`); ohne gespeicherte Wahl folgt RouteRide der Systemeinstellung, sonst hell. Das Schema wird vor dem ersten Rendern gesetzt. Kann der Browser nicht speichern, sagt ein Hinweis, dass die Wahl nur bis zum Neustart gilt. Im dunklen Schema werden OSM-Kacheln per CSS-Filter abgedunkelt; die Attribution bleibt.
3. **Layout.** Kopfzeile mit Logo, kompaktem Menü, Trainerstatus, Kartenfokus und Schema. Darunter eine Streckenkarte mit Name, Gesamtlänge, gefahrener und verbleibender Distanz, Trainingszeit, erwarteter Ankunft und Fortschrittsbalken. Links Karte und Höhenprofil, rechts Vergleich, sechs Live-Kacheln und Getriebe; die Steuerleiste klebt am unteren Fensterrand. Das ersetzt die Anordnung aus #163 (Profil über die volle Breite): Das Profil steht jetzt unter der Karte in der linken Spalte. Unter 1100 px eine Spalte, unter 760 px stehen Werte vor der Karte.
4. **Kartenfokus.** Ein Umschalter vergrößert die Karte; Höhenprofil, Getriebedetails und Trainersuche treten zurück. Sie bleiben gemountet (die Zwift-Click-Verbindung hängt daran), Vergleich, Kernwerte und Steuerleiste bleiben sichtbar. Derselbe Knopf verlässt den Fokus.
5. **Vergleich (#204).** Großer signierter Abstand: unter 1 km in ganzen Metern, ab 1 km in km mit zwei Nachkommastellen (#63). Trend als Pfeil und Text, Durchschnittstempo der Originalfahrt bis zur gleichen aktiven Zeit (berechnet) und schematische Linie mit grünem „Du“ und gelbem „Original“. Ohne gültige Zeitstempel erscheint kein Gegner („Kein Gegner“).
6. **Herkunft der Werte.** Jede Kachel trägt `data-source` (gemessen, berechnet, Strecke, geschätzt). Die Herkunft wird per CSS neben der Beschriftung angezeigt und ändert den Textinhalt der Werte nicht. Fehlende oder veraltete Werte bleiben „Unbekannt“, nie 0.
7. **Karte und Profil (#205).** Bestehende OSM-Karte (#59) unverändert wiederverwendet; neu ist eine Linie für den gefahrenen Teil (`riddenCoordinates`) und eine Legende „Gefahren/Reststrecke“. Das Höhenprofil schaltet zwischen „Gesamt“ und „Nächste 1 km“; im Ausschnitt sind Anstiege ab 3 % gelb und ab 6 % rot markiert, der gefahrene Teil ist hinterlegt. Unter dem Profil stehen Höhe, Anstieg gesamt bzw. Höhenmeter des nächsten Kilometers und die mittlere Steigung der nächsten 250 m. Alles wird aus dem vorhandenen geglätteten Trainingsprofil gelesen (`features/profileWindow.ts`); kein Wert geht in die Trainerlast.
8. **Getriebe (#206).** Große Gangnummer, tatsächliche Gangzahl, Stufenleiste, Übersetzung aus der Session, Modus Automatik/Manuell, Click-Status. **Keine −/+-Tasten:** Nutzerentscheidung vom 21. Dezember 2026, ADR 0041 Punkt 5 bleibt gültig.
9. **Steuerung und Status (#207).** Große beschriftete Knöpfe Starten/Fortsetzen, Pause, Beenden, Speichern mit den bisherigen Freigaberegeln (`startPermission`, Stop-Bestätigung). Statuschips für Fahrt, Zwift Click und Aufzeichnung, Trainerpille in der Kopfzeile. „Verbunden“ erscheint nur, solange eine Session den Trainer hält; MockTrainer heißt „MockTrainer, keine Hardware“, der Testtrainer „simuliert“. Bei veralteten Daten steht „Zustand unbekannt“.

## Bewusst nicht umgesetzt

- −/+-Schalttasten und Tastaturkürzel der Referenz („Leertaste: Start/Pause“): ADR 0041 bzw. AGENTS.md (Tastatursteuerung zurückgestellt).
- Simulationsgeschwindigkeit „5×“, „GPX öffnen“ als Demo-Speicher, schematische Demokarte und Demowerte der Referenz.
- Controller-Lock und iPhone-Fernsteuerung aus #202/#207: seit ADR 0041 entfallen.
- Werte mit ganzen Watt und Distanzen mit zwei Nachkommastellen wie in der Referenz: Die Rundungsregeln aus #63 bleiben.

## Folgen

- Nur Frontend: keine Änderung an Backend, API, Schema, Fahrphysik, Lastpfad, Automatik oder Recorder. Die TrainingEngine bleibt einziger Schreiber.
- Die Vergleichsfarben sind auf beide Schemata abgestimmt: `#16a34a` (Vorsprung), `#dc2626` (Rückstand), `#64748b` (neutral).
- Prüfung mit Vitest und Playwright (MockTrainer), Screenshots in `docs/COCKPIT.md`. Hardwareabnahme bleibt separat (#9/#139).

## Nachtrag 22. Dezember 2026 – Schlankere Typografie mit Inter (#229)

Die großen Werte und die Ganganzeige wirkten zu schwer. Inter ist jetzt die bevorzugte Schrift (`--font`), ausgeliefert mit der Anwendung über das npm-Paket `@fontsource-variable/inter` 5.3.2 (SIL Open Font License 1.1, exakt im Lockfile fixiert). Eingebunden ist nur die Gewichtsachse (`wght.css`): eine variable WOFF2-Datei je Schriftsystem, der Browser lädt nur die benötigte (Latein etwa 48 KB, erweitertes Latein etwa 85 KB). Die Dateien liegen in `frontend/dist` und damit im MSI; ohne Internet wird nichts nachgeladen.

Schriftgewichte als Tokens: `--weight-value: 600` für große Messwerte, Abstand zur Originalfahrt, Gangzahl und Countdown; `--weight-label: 500` für Kachelüberschriften und Trendtext; `--weight-detail: 400` für Einheiten, Durchschnitte, Herkunftshinweise und „Vorsprung/Rückstand“. Schriftgrößen und `tabular-nums` bleiben unverändert. Geprüft mit Playwright in hellem und dunklem Design (geladene Schrift nur vom eigenen Server, berechnete Gewichte, „Unbekannt“ mindestens 34 px).

## Nachtrag 30. Dezember 2026 – hellere Karte im dunklen Design

Nutzerauftrag: Die dunkle Karte war zu dunkel und soll sich der hellen um etwa 50 % annähern. Ein Mittelwert beider Karten ist nicht möglich: Die dunkle war umgekehrt gefärbt, in der Mitte hätten Wald und Felder fast denselben Grauton. Deshalb zeigt das dunkle Design jetzt die helle Karte mit etwa halber Helligkeit (`grayscale(1) brightness(.6) contrast(1.2)`), gemessen an den Bildern des Nutzers 133 zwischen 54 (bisher dunkel) und 220 (hell) von 255. Die Reststrecke ist im dunklen Design fast weiß, damit sie sich abhebt. Das helle Design ist unverändert.
