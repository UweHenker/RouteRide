# Live-Karte, Höhenprofil und Originalfahrt

[Issue #37](https://github.com/UweHenker/RouteRide/issues/37) verbindet die Trainingskarte mit dem Live-Höhenprofil und ergänzt den Originalfahrtvergleich aus RR-15. Im Trainingsbereich stehen beide Ansichten gemeinsam direkt bei der Steuerung.

## Was die Punkte bedeuten

- **Grün/Rot:** Dein aktuelles Mock-Training. Position, Distanz und geglättete Höhe stammen aus der vollständigen serverseitigen Berechnung.
- **Gelb:** die aufgezeichnete Originalfahrt in der GPX-Datei, verglichen bei derselben aktiven Trainingszeit. Die Originalfahrt beginnt am ersten Zeitstempel des gewählten Segments bei 0 s.
- Training ist ein Kreis: grün bei Vorsprung, rot bei Rückstand zur Originalfahrt bei gleicher aktiver Trainingszeit; grau bei Gleichstand/fehlendem Vergleich. Die Originalfahrt ist eine gelbe umrandete Raute. Start/Ziel bleiben neutral grau, Legende/Tooltip benennen den Vergleich zusätzlich.

Beispiel: Nach 30 s aktiver Trainingszeit zeigt Gelb, wo die Originalfahrt 30 s nach dem ersten Zeitstempel dieses Segments war. Es ist keine aktuelle GPS-Ortung und kein Vergleich zur heutigen Uhrzeit. Die aufgezeichnete Fahrt ist eine Referenz aus GPX-Punkten, keine exakte Rekonstruktion jeder Bewegung zwischen zwei Messpunkten.

## Aktuellen Stand starten

Die gemeinsame [Startanleitung für Mac und Windows](START.md) verwendet `feat/rr-map-defaults` für #59 und den Ein-Server-Start. [Aktuelle Oberfläche und Farblogik](USER_INTERFACE.md).

## Bedienung und Randfälle

1. [RouteRide öffnen](http://127.0.0.1:8000). `fixtures/gpx/synthetic-original-ride.gpx` importieren. Die künstliche ca. 100-m-Strecke enthält 10 s Originalzeit und einen zweisekündigen Originalstopp, keine persönliche Fahrtroute.
2. Im GPX-Trainingsbereich vorbereiten, auf frische Werte warten und starten. Die manuelle Importvorschau oben klappt ein. Karte und Höhenprofil im Trainingsbereich aktualisieren Training und Originalfahrt gemeinsam.
3. Die Live-Karte folgt dem Trainingspunkt in der Mitte, unabhängig von seiner Farbe. Zoom bleibt bei neuen Daten und Resize erhalten; Verschieben und Boxzoom sind dort gesperrt. „Training zentrieren“ ändert den Zoom nicht. Die manuelle Importvorschau erlaubt weiterhin Schwenken und „Gesamte Strecke“. OpenStreetMap lädt automatisch mit sichtbarer Attribution. Neue Karten starten bei 500 m in der Maßstabsleiste; danach bleibt der gewählte Zoom erhalten. Ohne verfügbare Kartenkacheln bleiben Route und Profil sichtbar.
4. „Pause“ hält beide Punkte an, auch wenn Zeit in der Realität vergeht. „Fortsetzen“ setzt die aktive Trainingszeit fort. Originalstopps aus GPX-Zeitstempeln bleiben Bestandteil der Referenzfahrt. Nach Original-Ziel bleibt Gelb am Ende; nach Trainingsende bleibt der letzte Vergleich stehen.
5. Browserneuladen stellt dieselbe Session und beide Punkte wieder her. Ein anderer GPX-Import ändert keine aktive Session. Er kann in der ausdrücklich manuellen Importvorschau separat betrachtet werden.

Jeder Punkt des gewählten Segments benötigt einen Zeitstempel mit Zeitzone und eine streng spätere Zeit als der Vorgänger. Fehlen Zeiten oder sind sie gleich/rückläufig, erscheint ein verständlicher Hinweis; kein Originalpunkt wird erfunden. Training funktioniert weiter, soweit das Höhenprofil trainierbar ist. Beispiel ohne Zeitdaten: `synthetic-training.gpx`. Syntaktisch ungültige Zeitstempel werden weiterhin bereits vom GPX-Parser abgewiesen. Große Zeitabstände werden linear interpoliert; die Genauigkeit hängt von der Aufnahme ab.

Bei veralteten Live-Daten werden beide aktuellen Marker verborgen. Wiederverbindung löst keine Trainingsaktion aus. Ein Browserausfall beendet die Backendfahrt nicht automatisch; Pause/Stop bleiben versuchbar. Weiterhin ein ausdrücklich gewähltes Segment pro Session, keine Segmentbrücken oder Persistenz. Serverneustart verwirft die Session. Keine Hardwarezugriffe oder bestätigte reale Trainerkompatibilität.

## Architektur und Prüfung

Snapshots ergänzen `latitude_deg`, `longitude_deg` und `original` (Status, Distanz, Höhe, Koordinaten, Dauer, Ziel erreicht). Relative Zeit-/Distanzreferenz bleibt im Server, absolute Aufnahmezeitpunkte werden nicht im Live-Stream übertragen. TrainingEngine bleibt einziger Besitzer von Steuerung und Zeit. Referenz wird vor `prepare` festgelegt; die vollständige Route statt der reduzierten Vorschau bestimmt beide Punkte.

Backendtests prüfen analytische Interpolation, Originalstopps, Zeitfehler/Zeitzonen, Datumsgrenze/Duplikate, Segmentwahl, Pause/Resume/Ende und API/WS-Identität. UI-Tests prüfen Positionsverträge, beide SVG-/Leaflet-Marker, Stale-Zustand, Kartenidentität/automatische Kacheln und die manuelle Vorschau. Browsertests prüfen tatsächliche Bewegung, Pause/Reload, anderen Import und fehlende Zeitdaten/Kachelfehler. In automatisierten Tests werden alle Kachelanfragen abgefangen. Standardprüfungen stehen im README; vollständiger Windows-CI-Nachweis im PR.

## Quellen

- [Architektur §20](ARCHITECTURE.md), [ADR 0002](adr/0002-live-original-comparison.md)
- [Backlog](BACKLOG.md), [Live-Dashboard](LIVE_DASHBOARD.md), [Kartenbedingungen/Bedienung](MAP.md)
- [RR-11](https://github.com/UweHenker/RouteRide/issues/12), [RR-15](https://github.com/UweHenker/RouteRide/issues/16)
