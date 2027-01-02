# Schlichte FreiRad-Oberfläche (#49)

> **Seit #202–#208 gilt das [Performance Cockpit](COCKPIT.md) ([ADR 0051](adr/0051-performance-cockpit.md)):** helles und dunkles Design, Karte und Höhenprofil links, Vergleich, Live-Kacheln und Getriebe rechts, Steuerleiste unten. Die folgenden Abschnitte beschreiben Menü, Dialoge und Regeln, die unverändert gelten; Angaben zur Anordnung der Werte sind durch das Cockpit ersetzt.

Die Oberfläche ist für **1920 × 1080** optimiert. Auf Nutzerwunsch #51 erhalten Buttons und Fenster dezente Rundungen, weiße Darstellungsflächen und einen hellgrauen Hintergrund. Die Trainingsansicht verwendet links eine quadratische Karte mit flachem, gleich breitem Höhenprofil darunter. Rechts stehen die Messwerte dicht beieinander, darunter die Fahrtbedienung und die Gangwahl. Bei voller Kartenbreite kann das Höhenprofil unterhalb des sichtbaren Bereichs liegen. Auf schmalen Fenstern stehen Werte und Bedienung über der Karte. Browserleisten/Windows-Skalierung können die verfügbare Fläche verkleinern; für die volle Trainingsfläche kann der Vollbildmodus des Browsers verwendet werden. Der Produktname ist vorläufig.

## Hauptmenü

- **Strecke importieren** öffnet Dateiimport und Streckenbibliothek. Beim KICKR-Schnellstart öffnet FreiRad diesen Dialog beim Start von selbst (nicht im Fehlerzustand einer Fahrt), während der Trainer gesucht wird. Datei auswählen oder Bibliotheksstrecke wählen; FreiRad liest sie ein, nimmt den **längsten fahrbaren Abschnitt** (keine Abschnittswahl) und bereitet die Fahrt automatisch vor, sobald der Trainer gefunden ist. Bei manueller Mock-/Testtrainerwahl steht **Training vorbereiten** rechts unten ([ADR 0025](adr/0025-einstellungen-und-startablauf.md)).
- **Trainingshistorie** zeigt aufgezeichnete Fahrten mit Details, Trainingsbilanz und CSV-/FIT-Export.
- **Einstellungen** öffnet ein eigenes Dialogfenster mit Datensicherung, **Fahrer- und Fahrradgewicht** und **Trainerdiagnose und Bericht**. Werte ausdrücklich speichern; sie gelten ab der nächsten Vorbereitung. Lastmodus, Getriebekonfiguration, Rollwiderstand, Steigungsfaktor und technische Anzeigen sind entfernt ([ADR 0025](adr/0025-einstellungen-und-startablauf.md)).
- **Gangsteuerung**: Jede Fahrt startet in der **Automatik**; FreiRad hält etwa **85 U/min** und schaltet nach 2 s unter 70 U/min leichter bzw. über 92 U/min schwerer ([ADR 0037](adr/0037-runterschalten-unter-70-und-10-s.md)); die Leistung macht die Automatik zurückhaltender oder schneller. Selbst schalten entfällt (#257) ([ADR 0023](adr/0023-automatikgetriebe.md), [ADR 0029](adr/0029-automatik-nach-trittfrequenz.md)).
- **Einstellungen → Trainer → Verbindung zum Trainer** wählt Bluetooth oder WLAN und nimmt bei Bedarf die IP-Adresse des KICKR auf ([KICKR über WLAN](KICKR_WLAN.md)).
- **Einstellungen → Karte** schaltet das Heranzoomen vor engen Kurven ein und aus.
- **Einstellungen → Trainerdiagnose und Bericht** zeigt den Trainerzustand und lädt den technischen Bericht herunter. Entwicklerwerkzeuge (Trainer prüfen, Mock-Trainer, Fahrphysik, Testwerkzeuge) sind entfernt ([ADR 0024](adr/0024-werkzeuge-entfernt.md)).
- **Info** zeigt Logo, Version und die Idee der App ([ADR 0062](adr/0062-freirad.md)). Schließen mit der Schaltfläche oder Escape.
- **Beenden** öffnet die Bestätigung für das Anwendungsende. Eine laufende Fahrt wird zuerst kontrolliert beendet und gesichert. Der gemeinsam genutzte Server wird beim normalen Start über `routeride.serve` anschließend beendet. Das betrifft alle Browser. Bei getrenntem Uvicorn-Entwicklungsstart bleibt der Server mit entsprechendem Hinweis bis Ctrl+C aktiv. Das Browserfenster anschließend selbst schließen.

Das Einstellungsfenster gehört zur Anwendung; es öffnet keinen zusätzlichen Browser-Tab und benötigt keine Popup-Freigabe. **Schließen** oder Escape kehrt zur Hauptansicht zurück. Nicht gespeicherte Formulareingaben werden beim Schließen verworfen; gespeicherte Werte bleiben erhalten. Während eines laufenden Befehls kann das Fenster kurz gegen Schließen gesperrt sein. Öffnen/Schließen selbst ändert den Trainingszustand nicht. LAN-Leser können Daten ansehen, aber keine Einstellungen/Steuerbefehle schreiben.

## Trainereinstellungen auf dem Hauptscreen

Rechts unter der Gangwahl steht **Trainereinstellungen** mit der Auswahl **Trainereinstellung**. Bei aktiviertem Desktop-Bluetooth und konfiguriertem KICKR ist **Virtuelle Schaltung mit Trainerlast** voreingestellt. FreiRad sucht den Trainer beim Öffnen automatisch. Die Auswahl eines anderen Bluetooth-Modus startet eine passende Suche. Der Suchstatus und gegebenenfalls mehrere Geräte erscheinen direkt darunter. Bei einem Fehler kann **Trainer erneut suchen** verwendet werden.

- **Virtuelle Schaltung mit Trainerlast** koppelt Gang und Strecke an die begrenzte Sollleistung.
- **Nur Trainerwerte lesen** verwendet die Wattwerte für die virtuelle Fahrt.
- **Bluetooth-Testtrainer (simuliert)** ist eine Hardware-freie Messfahrt.
- **Mock- und Testtrainer manuell wählen** öffnet die bisherigen Testwerkzeuge direkt im Hauptscreen.

Die Strecke wird unter **Strecke importieren** ausgewählt. **Zurück zum Training** führt zur Hauptansicht. Eine Abschnittsauswahl gibt es nicht mehr. Beim KICKR kann eine neue importierte Strecke mit dem gefundenen Trainer passiv vorbereitet werden. Suche und Vorbereitung senden keine Lastbefehle. Der Start benötigt frische Leistung und in Lastmodi einen vorhandenen Kadenzwert. Gemeldete 0 U/min sind gültig. Unter 20 U/min wird gangabhängige reale Last auf null gesetzt, die laufende Fahrt rollt weiter aus. Während einer aktiven Fahrt ist die Betriebsart gesperrt. Zum Wechseln die Fahrt zuerst beenden. Im Fehlerzustand bleiben Betriebsart und neue Suche erreichbar.


## Hauptbildschirm

Die Karte bleibt links in ihrer bisherigen Spaltenbreite. Ihr Kartenfeld ist quadratisch. Das Höhenprofil steht direkt darunter. Der ausgefüllte Kreis markiert das Training, die gelbe umrandete Raute die Originalfahrt. Training ist **grün bei Vorsprung**, **rot bei Rückstand** gegenüber der Originalfahrt bei gleicher aktiver Trainingszeit. Gleichstand und fehlender Vergleich bleiben neutral grau. Maßgeblich ist die gefahrene Distanz bei gleicher aktiver Zeit, keine momentane Sensor-Geschwindigkeit. Legende und Tooltip nennen den Zustand zusätzlich in Text. Die Farben gelten konsistent für Karte und Profil; beide Punkte halten bei Pause an. Karte/Profil funktionieren offline. OSM-Straßenkacheln werden auf Nutzerwunsch #59 automatisch geladen, in Graustufen und mit sichtbarer Attribution. Dabei werden IP/Kartenausschnitt an OSM übermittelt, keine GPX-Datei. Ohne verfügbare Kacheln bleiben Streckenlinie und Profil sichtbar.

Die **Live-Karte folgt immer dem Trainingspunkt** (#53), unabhängig von seiner Vergleichsfarbe. Der Punkt bleibt mittig; die gewählte Zoomstufe bleibt bei neuen Daten, Pause/Fortsetzen, Dialogen und Größenänderungen erhalten. Zoomtasten, Tastaturzoom, Doppelklick und Zwei-Fingerzoom arbeiten um diesen Mittelpunkt. Verschieben und Boxzoom sind in der Liveansicht gesperrt. Bei veralteten Daten verschwinden die Marker; die Ansicht bleibt am letzten Mittelpunkt bis zu frischen Daten. Die manuelle Importvorschau bleibt frei verschiebbar und bietet **Gesamte Strecke**. Neue Karten und Browserneuladen starten mit **500 m in der Maßstabsleiste** am Streckenbeginn bzw. der wiederhergestellten Trainingsposition. Der Zoom wird nach der geografischen Breite bestimmt, unabhängig von der Streckenlänge. Start/Fortsetzen und Dialogwechsel setzen eine danach manuell gewählte Zoomstufe nicht zurück. Polbereiche behalten die geografische Offline-Ansicht.

| Zeile | Erste Spalte | Zweite Spalte | Dritte Spalte |
|---|---|---|---|
| 1 | Gefahrene Distanz | Restdistanz | Trittfrequenz |
| 2 | Trainingszeit | Virtuelle Geschwindigkeit | Leistung |
| 3 | Geografische Steigung | Höhe | Herzfrequenz |
| 4 | Distanz der Originalfahrt | Abstand zur Originalfahrt | Geschätzte Originalleistung |

Abstand = Trainingsdistanz minus Originaldistanz: positiv = **Vorsprung**, negativ = **Rückstand**, null = **Gleichauf**. Ohne geeignete Original-Zeitstempel bleiben Vergleichswerte unbekannt. Datenverlust/Stale wird sichtbar gemeldet, Werte/Marker werden nicht weiter als aktuell behauptet. Die ersten drei Distanzen erscheinen mit einer Nachkommastelle und der Abstand mit zwei. Die zusätzlich gemessene Trainer-Geschwindigkeit ist unter Einstellungen → Technische Trainingsanzeigen abrufbar.

Der **Trendpfeil im Abstandsfeld** (#55) zeigt die Entwicklung gegenüber dem vorherigen Trainingsstand:

| Situation | Entwicklung | Pfeil |
|---|---|---|
| Rückstand | wird kleiner | Grün ↑ |
| Rückstand | wird größer | Rot ↓ |
| Vorsprung | wird größer | Grün ↑ |
| Vorsprung | wird kleiner | Rot ↓ |
| Abstand unverändert | weder Gewinn noch Verlust | Grau → |

Verbesserung/Verschlechterung werden mit kräftigen, ausgefüllten SVG-Pfeilen dargestellt. Die Pfeilrichtung bedeutet Gewinn/Verlust gegenüber der Originalfahrt. Tooltip und Screenreader beschreiben den Trend zusätzlich. Er wird aus Trainingsdistanz minus Originaldistanz zwischen zwei frischen Zuständen derselben laufenden Fahrt mit steigender aktiver Trainingszeit ermittelt. Überholen ist dadurch ebenfalls korrekt. Wiederholte Frames ohne Zeitfortschritt sowie das Öffnen von Dialogen ändern den Trend nicht. Vor dem zweiten Wert, bei Pause/Ende/Fehler und nach Browserneuladen steht ein neutraler Strich —; nach Fortsetzen beginnt der Vergleich neu. Bei veralteten oder fehlenden Originaldaten bleibt das Feld unbekannt und zeigt keinen Pfeil. Änderungen bis 0,000001 m gelten als numerische Rundungsreste. Der Punkt auf Karte/Profil behält seine bestehende Farbe für Vor-/Rückstand.

Unter den Messwerten stehen vier Symbolbuttons: **▶ Starten/Fortsetzen**, **Ⅱ Pause**, **■ Stop** und **Diskette Speichern**. Starten und Fortsetzen teilen sich denselben Play-Button; seine Aktion richtet sich nach dem Trainingszustand. Tooltip und Screenreader-Name benennen die Aktion eindeutig. Beenden an dieser Stelle beendet nur die Fahrt und lässt die Anwendung offen. Eine Bestätigung schützt vor versehentlichem Ende. Die virtuelle Gangwahl steht unter der Symbolleiste und folgt dem Trainingszustand und der Steuerberechtigung. Keine automatische Fortsetzung nach Browser-/Serverneustart.

Die Symbole der Trainingssteuerung sind farbig (#75): **Start/Fortsetzen grün, Pause gelb und Stop rot**. Alle drei Symbole haben dieselbe dünne graue Kontur (1 px). Deaktivierte Symbole erscheinen abgeschwächt; ihre Form und Beschriftung bleiben erkennbar. Speichern behält seine neutrale Darstellung.

## Was Speichern bedeutet

Automatische lokale Aufzeichnung bleibt eingeschaltet. **Speichern** bestätigt ausdrücklich, dass der zum Klick bekannte Aufzeichnungsstand auf diesem Rechner gespeichert ist. Die Fahrt läuft weiter, keine Duplikatfahrt entsteht. Während auf die Bestätigung gewartet wird, bleiben Pause und Beenden verfügbar. Vor Trainingsstart gibt es noch keine Aufzeichnung zu speichern. Bei Speicherfehler oder ausbleibender Bestätigung erscheint keine Erfolgsmeldung. Abgeschlossene Fahrten und ihre Exporte findest du unter **Trainingshistorie**.

## Start und Qualität

[Aktuelle Mac-/Windows-Startanleitung](START.md), Feature-Branch `feat/rr-map-defaults` für [#59](https://github.com/UweHenker/RouteRide/issues/59), auf Basis von #58. Bestehende Schema-4-Daten bleiben unverändert, keine erneute Datenmigration. Standard weiterhin MockTrainer; Lastwerte sind simuliert und keine bestätigte reale Gerätewirkung. Hardwareabnahme #9/#23 Phase B bleibt offen.

[Issue #49](https://github.com/UweHenker/RouteRide/issues/49), [ADR 0009](adr/0009-monochrome-shell.md), [Architektur](ARCHITECTURE.md). Prüfergebnisse und synthetische Full-HD-Screenshots stehen im Feature-PR/CI.


## Nutzerpräzisierung bei FIT-Import/Export (#17)
Das Höhenprofil zeichnet eine homogene monotone kubische Linie ohne einzelne Messpunktkreise. Kurven bleiben zwischen benachbarten Höhen; keine erfundenen Spitzen oder Verbindung über Höhenlücken/Segmentgrenzen. Training und Original behalten ihre Positionsmarker. Höhendaten, Steigung, Fahrphysik und Originalvergleich bleiben unverändert. Die Live-Karte zentriert automatisch ohne zusätzlichen Button. Menü **Strecke importieren** unterstützt GPX/FIT, die Historie ergänzt **FIT herunterladen**.


## Distanzgenauigkeit und Mock-Fenster (#63)
Gefahrene Distanz, Restdistanz und gefahrene Originaldistanz: eine Nachkommastelle in km. Abstand zur Originalfahrt: zwei, Vorzeichen/Text/Trend bleiben. Originalvergleich/Physik verwenden ungerundete Meter.

## Zusätzliche rechte Wertespalte (#68)
Die bisherigen acht Werte bleiben in Spalte 1/2; rechts folgen Kadenz, Leistung, Puls und geschätzte Originalleistung. Ab 1000 px drei Spalten, darunter zwei. Originalleistung ist mit ≈ und Tooltip ausdrücklich ein Modell, fehlende Mess-/Zeitdaten bleiben unbekannt. [Details](EXTRA_METRICS.md).

## Durchschnittswerte während der Fahrt (#175)
Die Kacheln **Geschwindigkeit** und **Leistung** zeigen neben dem aktuellen Wert kleiner den Durchschnitt seit Trainingsbeginn, z. B. „28,4 km/h · Ø 25,1 km/h“ und „180 W · Ø 165 W“. Pausen zählen nicht; 0 W beim Ausrollen zählt mit, fehlende Messwerte nicht. Fehlt die aktuelle Leistung kurz, bleibt der Durchschnitt sichtbar; bei veraltetem Stream zeigen beide Kacheln „Unbekannt“. [ADR 0042](adr/0042-durchschnitte-und-zusammenfassung.md).

## Zusammenfassung und PDF (#176)
Nach **Training endgültig beenden** oder beim Erreichen des Streckenziels öffnet sich einmal automatisch das Fenster **Zusammenfassung**. Es zeigt Trainingszeit, Distanz, Ø Geschwindigkeit, Höhenmeter und Ø Trittfrequenz. **Als PDF speichern** lädt `freirad-zusammenfassung-<Datum>.pdf` in den Download-Ordner. Darunter folgt die Trainingsbilanz. Nach dem Schließen öffnet der Button **Zusammenfassung** das Fenster wieder.

## Trainingsbilanz (#73)
Nach Beenden einer gestarteten Einheit öffnet **Trainingsbilanz** im Dashboard das Auswertungsfenster. Dieselbe Bilanz steht in den Historiendetails zusammen mit dem neuen Herzfrequenzverlauf. Mittelwerte, Maximalpuls und erfasste Arbeit ergänzen Zeitabdeckung und Quellkennzeichnung; die Hauptansicht mit zwölf Werten bleibt erhalten. [Details](TRAINING_ANALYSIS.md).

## Einheitliche Steuerbuttons (#83)
Start, Pause, Stop und Speichern verwenden denselben hellen Buttonstil. Aktive
Symbole bleiben grün/gelb/rot beziehungsweise dunkel; jedes deaktivierte Symbol
ist grau. Dünne graue Symbolkonturen und bestehende Bedienfreigaben bleiben erhalten.

## Nachvollziehbare Trainerlast (#116)

Die Hauptansicht zeigt Modellbedarf, quittierten Watt-Sollwert und Hinweise zu Lastaufbau, Ausrollen, Lastgrenzen und gekappter Steigung nicht mehr an (#198). Die Regeln selbst gelten unverändert (ADR 0021); der Sollwert wird weiter mit jeder Fahrt aufgezeichnet (Verlauf, CSV).

## Große Testführung (#119)

Seit ADR 0021 zeigt der Hauptscreen statt des Testassistenten eine kurze Startfreigabe: warum der Startpfeil gerade gesperrt ist und was zu tun ist.

## Positionsmeldungen im geführten Test (#122)

Die positionsabhängige Testführung (#122) ist mit ADR 0021 entfallen.

## Stationärer Leistungsstufentest

Der feste Leistungsvergleich (#130) ist mit ADR 0021 entfallen.

## Bereinigte Hauptansicht (ADR 0025)

Die frühere Hinweisbox über den Messwerten entfällt; warum der Start gesperrt ist, zeigt der Tooltip der Start-Taste. Die frühere Lastinfo („Streckenmodell …“) rechts unten entfällt auf Wunsch des Nutzers (#198).

## Trainerstatus (ADR 0026)

Rechts unter der Gangwahl steht nur noch eine Statuszeile für den Trainer. Bedienelemente erscheinen nur bei Problemen (Trainer erneut suchen, Gerät wählen). Die **Trainereinstellung** steht unter **Einstellungen → Trainer** ([ADR 0026](adr/0026-trainerstatus.md)). Die älteren Abschnitte zu „Trainereinstellungen auf dem Hauptscreen“ beschreiben die Modi weiterhin, die Auswahl liegt aber dort.

## 30 Gänge (ADR 0027)

Die Gangwahl zeigt „Gang 10 / 30“ beim Start. Die 30 Gänge entsprechen dem eigenen Rad; zwischen Gängen mit gleicher Übersetzung ändert sich der Widerstand nicht, die Automatik überspringt sie ([ADR 0027](adr/0027-schaltung-30-gaenge.md)).

## Kartenpunkt und Schriftgröße (ADR 0028)

Die Live-Karte hält den Trainingspunkt im **unteren Drittel** (70 % der Höhe) statt mittig. Die Hinweise rechts stehen in 18 px ([ADR 0028](adr/0028-kartenpunkt-und-schriftgroesse.md)).

## Bergab (ADR 0030)

Bergab gibt ein schwerer Gang spürbar Last; wer tritt, wird schneller als beim Ausrollen. Leichte Gänge laufen frei. Gang 30 reicht bei 85 U/min für etwa 49 km/h ([ADR 0030](adr/0030-last-bei-gang-geschwindigkeit.md)).

## Logdatei (ADR 0031)

Jede Sitzung schreibt `%LOCALAPPDATA%\RouteRide\logs\routeride-<Zeit>.jsonl`; die Trainerdiagnose nennt den Dateinamen. Für die Ortsschilder stehen dort `place_lookup` (Abruf beim Ortsdienst), `place_sign_data` (geladene Orte und erwartete Einfahrten in Streckenmetern), `place_sign_shown` und `place_sign_missed` mit Grund `jump`, `stale` oder `data_late` ([ADR 0053](adr/0053-ortsschilder-im-protokoll.md)). Für Wegweiser gelten dieselben Ereignisse als `signpost_data`, `signpost_shown` und `signpost_missed`; `place_lookup` nennt mit `kind` die Abfrage ([ADR 0055](adr/0055-wegweiser.md)). Die Automatik schaltet einen Gang pro Schritt und unter 100 W ab 85 U/min nach 5 s schwerer ([ADR 0031](adr/0031-erste-fahrt-automatik-und-logdatei.md)).

## Schaltkennlinie und Start beim Lostreten (ADR 0038)

Die Automatik schaltet nach Trittfrequenz und Last: schwerer über 92 U/min oder schon ab 80 U/min bei unter 100 W (78 U/min unter 60 W); leichter unter 70 U/min oder schon unter 75 U/min ab 180 W (78 U/min über 250 W). Bleibt die Trittfrequenz ab 100 W 8 s lang unter 78 U/min, schaltet sie ebenfalls einen Gang leichter. Die 100 W sind die Untergrenze zu Beginn; danach liegt sie bei 80 % der Leistung der letzten 2 Minuten, höchstens 250 W ([ADR 0045](adr/0045-automatik-anstieg-vorrang.md)). Ist die Fahrt mit dem KICKR bereit, genügt Lostreten: nach 2 s ab 40 U/min startet sie von selbst. Eine pausierte Fahrt wird nie von selbst fortgesetzt ([ADR 0038](adr/0038-schaltkennlinie-und-start-beim-lostreten.md)).

## Programmversion in der Kopfzeile (#162)

Direkt unter „FreiRad“ links oben steht die Programmversion des installierten MSI (z. B. „Version 0.2.4101“), im Entwicklungsbetrieb „Version Entwicklung“. Quelle ist dieselbe Build-Variable `VITE_ROUTERIDE_VERSION` wie in der Fußzeile.

## Höhenprofil über die volle Breite (#163)

Während einer Fahrt stehen oben Karte (links) und Messwerte/Steuerung (rechts) nebeneinander. Das Höhenprofil liegt darunter über die gesamte Breite der Anwendung, bündig mit der Linie unter der Kopfzeile. Das Diagramm wird dabei breiter statt höher gezeichnet, Schrift und Linienstärke bleiben gleich. Vor dem Start (Streckenvorschau) und in schmalen Fenstern bleibt das bisherige Layout.

## Vorausschau und früheres Hochschalten (ADR 0040)

Die Automatik schaut 8 s Fahrt auf der Strecke voraus, mindestens 40 m und höchstens 150 m. Ist es dort mindestens 2 Prozentpunkte steiler als hier, und zwar auf mindestens 50 m, schaltet sie schon unter 80 U/min ohne Wartezeit einen Gang leichter, ab 4 Prozentpunkten zwei Gänge. Ein angekündigter Anstieg bleibt gemerkt, bis man auf ihm fährt, und diese Regel hat Vorrang vor allen anderen außer dem Hochschalten über 92 U/min ([ADR 0045](adr/0045-automatik-anstieg-vorrang.md)). Steigt die Trittfrequenz rasch (ab 2 U/min/s), während die Leistung fällt (ab 5 W/s), schaltet sie schon ab 88 U/min nach einer halben Sekunde schwerer; vor einer Kuppe genügt dafür die steigende Trittfrequenz ([ADR 0040](adr/0040-schaltvorausschau-und-frueher-hochschalten.md)).

Tritt man unter 55 U/min mit mindestens 100 W, schaltet die Automatik nach 1 s bis zu drei Gänge auf einmal leichter. Rollt man am Berg (ab 3 %) aus, wählt sie schon einen leichten Gang passend zur Geschwindigkeit, damit das Wiederanfahren gelingt; die Fahrt selbst läuft dabei unverändert weiter ([ADR 0044](adr/0044-vorausschau-anstieg.md)).

## Nur lokale Bedienung, Gangzeile (#172, #173, ADR 0041)

- Unten im Hauptbildschirm stehen nur noch die Version und keine Zeile „Backend erreichbar“, kein „Erneut prüfen“ und kein Link zur iPhone-Fernsteuerung.
- Ist das Backend beim Start nicht erreichbar oder fällt es während der Nutzung länger als etwa 10 s aus, erscheint der Dialog **„FreiRad-Backend nicht erreichbar“**. Er erklärt den Neustart über das Startmenü. **Erneut verbinden** prüft noch einmal; **Schließen** lässt eine kleine Meldung oben stehen. Eine Fahrt wird nicht automatisch fortgesetzt.
- Die Gangtasten „−“/„+“ entfallen. Es schaltet nur die Automatik.

## Schlankere Fahransicht (19. Dezember 2026)

Auf Wunsch des Nutzers entfallen in der Fahransicht drei erklärende Texte: die Bildunterschrift unter dem Höhenprofil (Glättung, Höhengewinn), die Regelzeile der Automatik unter der Ganganzeige und beim KICKR die Zeile „Bluetooth · virtuelle Schaltung mit Trainerlast“ über der Karte. Die Regeln selbst stehen weiter in diesem Dokument und in ADR 0045. Die Durchschnittswerte (Ø) in den Kacheln Geschwindigkeit und Leistung stehen nicht mehr fett. In Verlauf, Auswertung und Diagnose bleibt die Trainerquelle sichtbar.


## Betonte Hauptwerte und erwartete Ankunft (#188, #189, ADR 0046)

- **Geschwindigkeit** und **Leistung** stehen fett. Der Durchschnitt seit Trainingsbeginn steht darunter in derselben Kachel („Ø 25,1 km/h“, „Ø 165 W“). Die Zeile darunter (Steigung, Höhe, Herzfrequenz) ist etwas nach unten gerückt.
- In der fünften Zeile der ersten Spalte, unter „Gefahrene Distanz der Originalfahrt“ und über den Steuertasten, steht **„Erwartete Ankunft“** als Uhrzeit, z. B. „14:35 Uhr“. Mit Zeitstempeln der Originalfahrt wird deren Restzeit mit dem eigenen Tempo skaliert, sodass kommende Anstiege eingehen; sonst gilt Restdistanz durch Ø Geschwindigkeit. Unter 100 m gefahrener Strecke steht „Unbekannt“, am Ziel „Ziel erreicht“. Pausen schieben die Ankunft nach hinten.

## Letzte Fahrt fortsetzen (ADR 0048)

Endete die letzte Fahrt vor dem Ziel, steht im Hauptmenü „Letzte Fahrt fortsetzen“. Der Knopf lädt deren Strecke und bereitet die Fahrt ab der Stelle vor, an der die letzte Fahrt endete („Fortsetzung der letzten Fahrt ab km 12,3 · noch 8,4 km“). Gefahrene Distanz, Trainingszeit, Ø Geschwindigkeit und Ø Leistung beginnen bei null; Karte und Höhenprofil zeigen während der Fahrt die Reststrecke. Gestartet wird wie immer durch Lostreten oder Start, nie von selbst. Strecken aus einer Datei landen dafür beim Vorbereiten automatisch in der Bibliothek. Nach erreichtem Ziel oder während einer Fahrt erscheint der Knopf nicht ([ADR 0048](adr/0048-letzte-fahrt-fortsetzen.md)).

## Ortsschilder (#194, ADR 0049)

Fährt die Strecke in einen Ort hinein, erscheint auf der Livekarte links neben dem Trainingspunkt 10 s lang das Ortsschild mit dem Ortsnamen, farbig und ohne Pfosten: in Deutschland gelb mit schwarzem Rand und schwarzer Schrift. Das gilt für jeden Ort, auch für Weiler. Die Ortsnamen kommen aus OpenStreetMap; dabei werden IP-Adresse und grobe Kartenbereiche (etwa 11 × 7 km) entlang der Strecke übermittelt, nicht die Streckendatei. Ohne Internet steht unter dem Höhenprofil „Ortsschilder nicht verfügbar“ mit „Ortsdaten erneut laden“; das Training läuft unverändert ([ADR 0049](adr/0049-ortsschilder.md)).

## Ortsschilder und Wegweiser offline (#225, ADR 0056)

Für Strecken in Deutschland und Frankreich liefert FreiRad die Ortsnamen und Straßenziele aus OpenStreetMap mit (Ordner `osm` im Installationsordner, mit Lizenzhinweis). Dann geht keine Anfrage an einen Ortsdienst; der Hinweis unter dem Höhenprofil nennt „mit FreiRad installiert“ und den Datenstand. Andere Strecken fragen wie bisher die Overpass-Server. Scheitert der Abruf, versucht FreiRad es selbst erneut (nach 30 s, 1 min, 2 min, danach alle 5 min); „Erneut laden“ bleibt. Im Protokoll steht `place_lookup` mit `outcome: "offline"` und beim Start `offline_osm` mit dem Datenstand ([ADR 0056](adr/0056-osm-daten-offline.md)).

## Wegweiser (#223, ADR 0055)

100 m vor einer Kreuzung erscheint 10 s lang über dem Ortsschild ein Wegweiser mit dem Ziel der Straße, auf die die Strecke abbiegt: Pfeil, bis zu drei Ziele und die Straßennummer. In Deutschland ist er gelb mit schwarzer Schrift, an Autobahnen blau mit weißer Schrift. Die Ziele kommen aus OpenStreetMap (`destination`-Angaben an Straßen) über dieselben groben Kartenbereiche wie die Ortsnamen. Sie sind vor allem an großen Straßen erfasst, an vielen kleineren Kreuzungen fehlen sie. Ohne Daten steht unter dem Höhenprofil „Wegweiser nicht verfügbar“ mit „Wegweiser erneut laden“; das Training läuft unverändert ([ADR 0055](adr/0055-wegweiser.md)).

Seit ADR 0050 lädt FreiRad die Ortsdaten über das eigene Backend, weicht bei einem überlasteten Server auf weitere OpenStreetMap-Server aus und speichert die Ortsdaten einer Strecke, sodass sie später auch ohne Internet verfügbar sind. Scheitert das Laden, nennt der Hinweis den Grund ([ADR 0050](adr/0050-ortsdaten-ueber-backend.md)).

## Eine Fahrttaste, große Kernwerte, Kurvenzoom, wacher Bildschirm (#258–#261)

- **Fahrttaste:** Eine Taste an fester Stelle zeigt je nach Zustand „Start“, „Pause“ oder „Fortsetzen“. Direkt nach einem Wechsel reagiert sie eine halbe Sekunde nicht, damit ein Doppelklick nicht gleich wieder pausiert ([ADR 0058](adr/0058-eine-fahrttaste-grosse-kernwerte.md)).
- **Kernwerte:** Die Zahlen der ersten Dashboard-Zeile sind größer, Einheiten kleiner. Die Größe folgt der verfügbaren Breite.
- **Kurvenzoom:** Etwa 100 m vor einer engen Kurve zoomt die Karte eine Stufe heran, etwa 30 m davor eine zweite, danach zurück. Wer selbst zoomt, behält seine Ansicht bis nach der Kurve ([ADR 0059](adr/0059-kurvenzoom.md)).
- **Wacher Bildschirm:** Während einer laufenden oder pausierten Fahrt schalten Bildschirm und PC nicht wegen Untätigkeit ab. Gelingt das nicht, erscheint ein Hinweis ([ADR 0060](adr/0060-bildschirm-wachhalten.md)).
