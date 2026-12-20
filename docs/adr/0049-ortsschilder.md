# ADR 0049 – Ortsschild beim Hineinfahren in einen Ort

Status: angenommen am 20. Dezember 2026 (#194, Nutzerwunsch: „Immer wenn ich auf dem Track durch einen Ort fahre, möchte ich ein nationales Ortsschild … Prüfe das anhand der Geokoordinaten. Das Ortsschild soll beim Hineinfahren in den Ort für 10 s links neben dem Track zu sehen sein … Erstelle ein Issue und setze es dann um. Die Anzeige soll bei jedem Ort erscheinen, egal wie groß.“).

Hinweis: Den Datenweg aus Punkt 1, 2 und 6 ersetzt [ADR 0050](0050-ortsdaten-ueber-backend.md) (Abfrage über das Backend mit Ausweichservern und Zwischenspeicher).

## Kontext

Die GPX-Strecke kennt nur Koordinaten, keine Ortsnamen. Die Kartenkacheln zeigen Ortsnamen zwar als Bild, aber ohne Ortsgrenzen. Der Nutzer möchte beim Hineinfahren in jeden Ort, auch in einen Weiler, das nationale Ortsschild sehen: in Deutschland Zeichen 310, gelb mit schwarzem Rand und schwarzer Schrift, ohne Pfosten, für 10 s links neben dem Track.

## Entscheidung

1. **Ortsdaten aus OpenStreetMap (Overpass).** Beim Öffnen einer Fahrt fragt die Oberfläche den öffentlichen Overpass-Dienst nach allen benannten Orten `place=city|town|village|hamlet` entlang der Strecke. Stadtteile (`suburb`, `quarter`) und Einzelgehöfte (`isolated_dwelling`) tragen in der Regel kein Ortsschild und bleiben außen vor. Dazu kommt das Land (ISO 3166-1) an der Startzelle für die nationale Gestaltung.
2. **Nur ein grobes Raster wird übertragen.** Abgefragt werden Rechtecke aus 0,1°-Zellen (etwa 11 × 7 km), die die Strecke berührt, plus deren Nachbarzellen, zusammengefasst zu wenigen Rechtecken. Die GPX-Datei und die genauen Streckenpunkte verlassen den Rechner nicht; das Land wird an der Mitte der Startzelle bestimmt. Das ist gröber als die Kartenkacheln, die schon heute den aktuellen Ausschnitt bei 500 m Maßstab übertragen (#59). Ein Hinweis unter dem Höhenprofil nennt das, wie bei den Kacheln. Die Antwort wird für die Programmlaufzeit zwischengespeichert; eine erneut vorbereitete Strecke fragt nicht noch einmal.
3. **Erkennung anhand der Geokoordinaten** (`features/placeSigns.ts`, rein, ohne React und Netz). Die Strecke wird mindestens alle 25 m geprüft. Ist ein Ort als Fläche (geschlossener Weg) erfasst, gilt der Punkt in der Fläche als im Ort. Sonst gilt ein Umkreis um den Ortsmittelpunkt je Ortsgröße: Weiler 250 m, Dorf 600 m, Kleinstadt 1,5 km, Stadt 3,5 km. Liegen mehrere Orte nah, gewinnt der relativ nächste. Ein Wechsel zu einem anderen Ort ist eine Ortseinfahrt. Wer denselben Ort weniger als 300 m verlässt (Ortsrand), sieht kein zweites Schild; ein Rundkurs, der später wieder hineinführt, zeigt es erneut.
4. **Anzeige.** Überschreitet die Live-Position zwischen zwei frischen Messungen eine Ortseinfahrt, erscheint das Schild 10 s lang auf der Livekarte links neben dem Trainingspunkt (rechts bündig 22 px links vom Punkt, auf dessen Höhe). Es dreht nicht mit der Karte, steht also immer aufrecht. Ein Sprung von mehr als 300 m (Laden mitten in der Fahrt, Fortsetzen, veraltete Daten) gilt als neuer Ausgangspunkt und zeigt keine Schilder für übersprungene Orte. Bei veralteten Daten und in der Pause erscheint kein Schild.
5. **Nationale Gestaltung.** Deutschland: Verkehrsgelb mit schwarzem Rand und schwarzer Schrift (gelber Außenrand, schwarze Randlinie). Schweiz und Niederlande: blau mit weißem Rand und weißer Schrift, Frankreich: weiß mit rotem Rand. Länder ohne eigene Gestaltung zeigen das deutsche Schild.
6. **Ohne Internet** bleibt das Training unverändert. Statt still keine Schilder zu zeigen, nennt ein Hinweis das Fehlen der Ortsdaten und bietet „Ortsdaten erneut laden“ an.

## Alternativen

- **Ortsschild-Knoten (`traffic_sign=DE:310`) aus OSM:** wären am genauesten, sind aber nur lückenhaft erfasst. Verworfen.
- **Gemeindegrenzen (admin_level 8):** Eine Gemeinde umfasst oft mehrere Ortsteile mit eigenem Schild; das Schild nennt den Ortsteil. Verworfen.
- **Nominatim-Rückwärtssuche je Streckenpunkt:** viele Anfragen und die genauen Streckenpunkte würden übertragen. Verworfen.
- **Abfrage im Backend:** bräuchte keinen anderen Datenweg, aber einen ausgehenden HTTP-Client im Server. Die Oberfläche lädt bereits die Kartenkacheln direkt; die Schilder sind reine Anzeige. Verworfen.
- **Eigene Ortsdatenbank im Installer:** groß und veraltet. Verworfen.

## Folgen

- Orte, die nur als Punkt erfasst sind, beginnen am Umkreis, nicht genau am echten Ortsschild. Ein Dorf direkt neben einer Umgehungsstraße kann ein Schild zeigen, obwohl die Strecke nur vorbeiführt (innerhalb von 600 m).
- Grenzüberschreitende Fahrten zeigen die Gestaltung des Startlandes.
- Kein Schemawechsel, kein Eingriff in Engine, Last, Physik, Automatik oder Recorder; keine neue Abhängigkeit.
- Prüfung mit Vitest (Erkennung, Abfrage, Antwortprüfung, 10-s-Anzeige) und Playwright mit gemockter Ortsabfrage; keine Hardwareversuche. Alle Tests ersetzen den öffentlichen Overpass-Dienst.
