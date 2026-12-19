# Streckenkarte und OpenStreetMap (#59)

[Aktuellen Stand auf Mac oder Windows starten](START.md). Branch `feat/rr-map-defaults`, auf Basis des BLE-/Testtrainer-Stands #58. Karte und Höhenprofil erscheinen nach dem GPX-Import bzw. der Trainingsvorbereitung gemeinsam.

## Automatische Straßenkarte

OpenStreetMap lädt Straßen und Ortsnamen automatisch, sobald eine geeignete Karte erstellt wird. Das gilt auch nach einem neuen Import, einer neuen Session und Browserneuladen. Die frühere Schaltfläche „OpenStreetMap laden“ entfällt. Sichtbare Attribution „© OpenStreetMap contributors“ bleibt erhalten; die Kacheln werden weiterhin in Graustufen dargestellt.

Dabei werden IP-Adresse, angefragter Kartenausschnitt und übliche Browserinformationen an OpenStreetMap übertragen. Die GPX-Datei wird nicht an den Kartenanbieter hochgeladen. Diese automatische Nutzung ist der ausdrückliche Nutzerauftrag #59 und ersetzt die frühere separate Klickfreigabe.

Die lokale Streckenlinie und das Höhenprofil funktionieren auch ohne verfügbare Straßenkacheln. Bei Kachelfehlern erscheint ein Hinweis, die Geometrie bleibt sichtbar und bedienbar. Der Browser verwendet normale Server-/Cachevorgaben; kein Massendownload, keine Vorratsabfrage oder Offline-Kachelarchive. Die Bildanfragen senden eine geeignete Referrer-Policy. Es gibt keine GPS-Ortung und keine installierbare Offline-Web-App.

## Startmaßstab 500 m

Neue Karten starten mit **500 m in der Maßstabsleiste unten links**. Dies bezeichnet den Maßstabsbalken, nicht die Breite des gesamten Fensters. Die anfängliche Zoomstufe wird aus der geografischen Position ermittelt, unabhängig von der Streckenlänge. Die Vorschau beginnt am ersten Streckenpunkt; die Live-Karte an der aktuellen Trainingsposition, auch nach Browserneuladen.

Danach bleibt eine manuell gewählte Zoomstufe bei Fortschritt, Größenänderung, Dialogwechsel, Trainingsstart und Pause/Fortsetzen erhalten. Zoomtasten verändern den Maßstab ausdrücklich. In der manuellen Vorschau sind Ziehen und Pfeiltasten zum Schwenken sowie **Gesamte Strecke** verfügbar. Diese Gesamtansicht ist eine ausdrückliche Änderung des Zooms. Die Live-Karte hält Training automatisch mittig und benötigt keinen Zentrierbutton. Mausrad-Zoom bleibt aus, damit die Seite normal scrollt.

## Markierungen und Darstellung

Segmentstarts und -ziele sind markiert, getrennte GPX-Segmente werden nicht verbunden. Der Profilregler der Vorschau wählt denselben Punkt in Karte und Höhenprofil; GPS-Punkte ohne Höhe bleiben auf der Karte. In der Liveansicht zeigt der Kreis Training (Grün bei Vorsprung, Rot bei Rückstand, neutral bei Gleichstand/fehlendem Vergleich) und die gelbe Raute die Originalfahrt. [Vergleichsdefinition](LIVE_ROUTE_COMPARISON.md).

Im Abstandsfeld bedeuten kräftige ausgefüllte SVG-Pfeile: Grün ↑ beim Aufholen/Vorsprungsausbau, Rot ↓ beim Zurückfallen/Vorsprungsverlust. Grau → bleibt unverändert, — bedeutet noch keinen verfügbaren Trend. Tooltip und zugänglicher Name ergänzen die Farbe/Form.

## Grenzen und Prüfung

Die Vorschau enthält maximal 2.000 Punkte und 100 Segmente; Kennzahlen und Training verwenden die vollständige Strecke. Datumsgrenzen werden je Segment über den kürzeren Längengradweg entfaltet. Außerhalb ±85,0511287798° bleibt die geografische Offline-Ansicht ohne ungeeignete OSM-Mercator-Kacheln und ohne den regulären 500-m-Startmaßstab. Koordinaten werden nicht auf die Projektionsgrenze gesetzt.

Tests prüfen automatische Kacheln/Attribution, 500-m-Start an unterschiedlichen Breiten und der Datumsgrenze, gewählten Zoom bei Nachführung/Resize, Kachelfehler, Polbereich und Cleanup. Ein anfangs verstecktes Kartenfenster erhält nach dem Einblenden ebenfalls den korrekten Startmaßstab. Browsertests ersetzen sämtliche öffentlichen OSM-Anfragen durch lokale Bildantworten oder absichtliche Fehler und prüfen Full-HD-/Tablet-Geometrie, Maßstab/Referrer und die kräftigen Pfeile. Keine neue Abhängigkeit oder Backend-/Hardwareänderung.

## Nachladen fehlgeschlagener Kacheln (#164)

Befund aus der Probefahrt vom 19. Dezember 2026: Ein Streifen der Straßenkarte in Fahrtrichtung blieb leer, dazu kam die Meldung „Straßenkarte konnte nicht vollständig geladen werden“. Leaflet 1.9.4 fordert eine einmal fehlgeschlagene Kachel nie erneut an. Ein kurzer Netz- oder Serverfehler an der Kante in Fahrtrichtung blieb deshalb bis zum Ende der Fahrt sichtbar, und die Meldung verschwand nicht mehr. Kacheln, die beim Verschieben verworfen werden, lösen dagegen keinen Fehler aus (Leaflet leert ihre Quelle, bevor die Meldung entstehen könnte).

Seit #164 gilt:

- Eine fehlgeschlagene Kachel wird nach 2 s, 5 s und 15 s erneut angefordert, also höchstens dreimal. Danach erscheint die Meldung. Das sind wenige zusätzliche Anfragen im Rahmen der OSM-Nutzungsregeln.
- Die Meldung verschwindet, sobald alle gemeldeten Kacheln geladen sind oder die Karte über sie hinweggefahren ist.
- Leaflet hält zwei Kachelreihen um den sichtbaren Bereich (`keepBuffer`), damit beim Weiterfahren weniger neu geladen wird.
- Ohne Internet bleiben Streckenlinie und Höhenprofil verfügbar (Q01).

## Livekarte in Fahrtrichtung (#167, ADR 0039)

Während der Fahrt zeigt die Karte die Fahrtrichtung nach oben. Die Richtung kommt aus der Strecke: vom aktuellen Punkt zum Punkt 40 m weiter. Die Karte dreht sich höchstens 9° je Sekunde, also auch in Serpentinen ruhig; eine rechtwinklige Kurve dauert etwa 10 s. Der Trainingspunkt bleibt im unteren Drittel. Oben rechts zeigt ein Pfeil nach Norden; ein Klick darauf schaltet auf „Norden oben“ und zurück. Die Streckenvorschau vor dem Start bleibt genordet. Details: [ADR 0039](adr/0039-karte-in-fahrtrichtung.md).

## Quellen

- [Leaflet 1.9.4](https://leafletjs.com/reference-1.9.4.html)
- [OSM Tile Usage Policy](https://operations.osmfoundation.org/policies/tiles/)
- [OSM Copyright und Attribution](https://www.openstreetmap.org/copyright)
- [Architektur](ARCHITECTURE.md), [Backlog](BACKLOG.md), [Issue #59](https://github.com/UweHenker/RouteRide/issues/59)
