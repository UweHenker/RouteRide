# ADR 0050 – Ortsdaten über das Backend laden

Status: angenommen am 20. Dezember 2026 (Rückmeldung zu 1.1.0: „Open Street Map kann die Ortsschilder nicht laden. Kannst Du den Ortsnamen nicht aus den Geodaten ermitteln und dann das Ortschild selbst erstellen und darstellen?“). Ergänzt [ADR 0049](0049-ortsschilder.md).

## Kontext

In 1.1.0 fragte die Oberfläche den öffentlichen Overpass-Server `overpass-api.de` direkt aus dem Browser ab: ein einziger Server, kein Ausweichen, keine Zwischenspeicherung und ein Hinweis ohne Grund. Beim Nutzer erschien „Ortsschilder nicht verfügbar“. Der genaue Grund ließ sich nicht nachstellen. Wahrscheinlich ist eine Überlastung des Hauptservers (HTTP 429/504, Laufzeitfehler); der öffentliche Server ist häufig ausgelastet.

Die GPX-Datei enthält keine Ortsnamen; „aus den Geodaten ermitteln“ heißt, die Koordinaten mit einem Ortsverzeichnis abzugleichen. Das Schild zeichnet RouteRide bereits selbst (ADR 0049).

## Entscheidung

1. **Das Backend lädt die Ortsdaten** (`GET /api/v1/places?boxes=…&centre=…`). Die Oberfläche schickt nur die groben 0,1°-Rechtecke und die Mitte der Startzelle; das Backend prüft sie streng (Raster, Anzahl, Fläche) und baut daraus die Overpass-Abfrage. Ein frei formulierter Abfragetext wird nicht angenommen.
2. **Ausweichserver.** Das Backend versucht nacheinander `overpass-api.de`, `overpass.private.coffee` und `maps.mail.ru` (öffentliche Overpass-Server laut OSM-Wiki; `maps.mail.ru` mit #210 entfernt, siehe Nachtrag), je höchstens 45 s. Eine Antwort mit Laufzeitfehler gilt als Fehlschlag.
3. **Kennung.** Anfragen tragen `User-Agent: RouteRide/<Version> (+https://github.com/UweHenker/RouteRide)`, wie es die Nutzungsregeln der Server erbitten.
4. **Zwischenspeicher auf der Platte.** Jede erfolgreiche Antwort liegt im Datenordner unter `places/` (höchstens 300 Dateien). Eine einmal geladene Strecke zeigt ihre Schilder später auch ohne Internet. Kein Schemawechsel.
5. **Grund sichtbar.** Scheitern alle Server, nennt der Hinweis unter dem Höhenprofil jeden Server mit seinem Ergebnis, z. B. „overpass-api.de: HTTP 504; overpass.private.coffee: Zeitüberschreitung“. Das Log (`place_lookup`) führt Server, Ergebnis und Dauer, nie Koordinaten.
6. **Nur GET.** Schreibende Anfragen teilen sich eine Sperre mit Stop, Pause und Trainerbefehlen; eine langsame Ortsabfrage darf diese nie aufhalten.

## Alternativen

- **Ortsverzeichnis im Installer (z. B. GeoNames Deutschland):** offline, aber nur Punkte ohne Ortsflächen, mehrere Megabyte, Pflege bei jeder Version, Lizenzhinweis nötig. Zurückgestellt; bleibt die Option, falls die Server weiter ausfallen.
- **Weiter direkt aus dem Browser mit Ausweichservern:** keine Kennung und kein Zwischenspeicher auf der Platte. Verworfen.

## Folgen

- Das Backend baut erstmals eine ausgehende Verbindung auf, ausschließlich für diese lesende Abfrage und nur, wenn eine Fahrt angezeigt wird. Keine neue Abhängigkeit (Standardbibliothek `urllib`).
- Tests (pytest, Vitest, Playwright) erreichen keinen öffentlichen Server: `ROUTERIDE_OVERPASS_URLS` ist in den Tests leer.
- Keine Hardwareversuche.

## Nachtrag 21. Dezember 2026 – Sperre je Abfrage (#210)

Das Review vom 21. Dezember 2026 (Befund 2) zeigte: `lookup` hielt eine gemeinsame Sperre über alle Server, also bis zu 3 × 45 s. Eine zweite Abfrage wartete so lange, auch wenn ihre Antwort im Zwischenspeicher lag. Jetzt liest `lookup` den Zwischenspeicher zuerst ohne Sperre. Nur bei einem Fehltreffer gilt eine Sperre **je Abfrage** (Hash der Abfrage): Dieselbe Strecke fragt nur einmal gleichzeitig, andere Strecken und Treffer warten nicht. Ein Treffer erneuert die Änderungszeit der Datei, das Aufräumen behält so die zuletzt genutzten Antworten. 
**Ausweichserver (Nutzerentscheidung 21. Dezember 2026, #210):** `maps.mail.ru` (VK, Russland) entfällt aus der Standardliste, weil er die groben Rechtecke und die Startzelle (etwa 1 km, oft der Wohnort) erhalten hätte. Es bleiben `overpass-api.de` (Deutschland) und `overpass.private.coffee` (Österreich), also höchstens 2 × 45 s. Über `ROUTERIDE_OVERPASS_URLS` lässt sich jede Liste weiter ausdrücklich einstellen.
