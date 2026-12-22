# ADR 0055 – Wegweiser aus OpenStreetMap

Status: angenommen am 22. Dezember 2026 (Nutzerwunsch: „kannst du auch Verkehrszeichen, also Wegweiser anzeigen? Falls das auch aus OpenStreetMap möglich ist, bitte analog zu den Ortseingangsschildern implementieren.“, #223). Ergänzt [ADR 0049](0049-ortsschilder.md), [ADR 0050](0050-ortsdaten-ueber-backend.md) und [ADR 0053](0053-ortsschilder-im-protokoll.md).

## Kontext

OpenStreetMap erfasst Wegweiser auf drei Arten: Ziele als `destination=*` an der Straße nach der Kreuzung (am häufigsten), Rad- und Wanderwegweiser als `information=guidepost` und ganze Schilder als `destination_sign`-Relation (selten). Der Nutzer hat entschieden: Straßenwegweiser, nur das Ziel in Fahrtrichtung, 100 m vor der Kreuzung für 10 s, national gestaltet.

## Entscheidung

1. **Daten über das Backend:** `GET /api/v1/signposts?boxes=…&centre=…` nutzt dieselben geprüften 0,1°-Rechtecke wie die Ortsdaten. Die Abfrage `PlaceArea.signpost_query()` holt Straßen (`highway`) mit `destination`, `destination:forward` oder `destination:backward` samt Geometrie. Ausweichserver, Kennung, 45-s-Grenze und Zwischenspeicher sind dieselben wie bei `PlaceLookup` (ADR 0050). Jede Abfrage hat ihre eigene Cache-Datei, im Log steht `place_lookup` mit `kind=signposts`.
2. **Richtung:** `destination` und `destination:forward` gelten ab dem ersten Punkt der Straße in ihrer Richtung, `destination:backward` ab dem letzten Punkt gegen die Richtung. Der Wegweiser steht also an diesem Anfangspunkt (Kreuzung).
3. **Nur wenn die Strecke abbiegt** (`signpostEntries`): Die Strecke passiert die Kreuzung (nächster Punkt ≤ 20 m) und folgt danach der beschilderten Straße. 30 m und 60 m hinter der Kreuzung (bei kurzen Straßen weniger) liegt sie höchstens 15 m neben ihr, und die Richtung weicht höchstens 45° ab. Der Pfeil folgt aus der Richtungsänderung 40 m vor und nach der Kreuzung (geradeaus unter 30°, halb links/rechts bis 60°, sonst links/rechts). Gleiche Ziele erscheinen innerhalb von 2 km nicht erneut, weil lange Straßen in OSM in Teilen erfasst sind.
4. **Anzeige:** 100 m vor der Kreuzung (`SIGNPOST_LEAD_M`) für 10 s, mit Pfeil, bis zu drei Zielen und der Straßennummer (`destination:ref`). Das Schild steht links neben dem Fahrpunkt über dem Ortsschild, beide in einem gemeinsamen Stapel. Deutschland: schwarz auf gelb, Autobahn (`motorway`, `motorway_link` oder Symbol `motorway`) weiß auf blau; andere Länder neutral weiß. Das Land kommt aus den Ortsdaten.
5. **Fehler sichtbar:** Ohne Daten erscheint der Hinweis „Wegweiser nicht verfügbar“ mit Grund und „Wegweiser erneut laden“. Das Training läuft unverändert.
6. **Protokoll wie #219:** `POST /api/v1/places/events` mit `kind: "signpost"` schreibt `signpost_data`, `signpost_data_failed`, `signpost_shown` und `signpost_missed` (Gründe `jump`, `stale`, `data_late`). Ziele und Koordinaten werden nicht protokolliert.
7. **Gemeinsamer Ablauf:** `usePlaceSigns.ts` lädt und zeigt Ortsschilder und Wegweiser über dieselben Hooks (`useRouteEntries`, `useEntrySign`). Laden, Frische, Sprungregel und Protokoll sind damit für beide gleich.

## Alternativen

- **Rad- und Wanderwegweiser (`information=guidepost`):** vom Nutzer nicht gewählt; bleibt eine Erweiterung.
- **`destination_sign`-Relationen:** genauer, aber selten erfasst. Zurückgestellt.
- **Alle Ziele des Schilds:** vom Nutzer nicht gewählt.

## Folgen

- Wegweiser erscheinen nur, wo OSM Ziele erfasst hat. Das ist vor allem an großen Straßen und Ausfahrten der Fall; an vielen Landstraßenkreuzungen fehlen sie.
- Eine zweite Abfrage je Strecke an die öffentlichen Overpass-Server, ebenfalls zwischengespeichert. Keine neue Abhängigkeit, kein Schemawechsel, Engine bleibt einziger Schreiber, keine Hardwareversuche.
- Tests (pytest, Vitest, Playwright) erreichen keinen öffentlichen Server.
