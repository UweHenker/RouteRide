# ADR 0002 – Gemeinsame Live-Ansicht und Originalfahrtvergleich

Datum: 27.11.2026. Status: im Feature-Branch implementiert, fachliche Prüfung im PR. Nutzerauftrag: Issue #37; setzt RR-11 um und zieht RR-15 vor.

## Kontext und Entscheidung

Die manuelle Importkarte und das getrennte RR-09-Liveprofil wurden als gemeinsam mitlaufende Ansicht erwartet. Karte und Höhenprofil der vorbereiteten Session stehen künftig gemeinsam im Trainingsbereich. Die Importansicht ist ausdrücklich eine manuelle, während einer aktiven Session standardmäßig eingeklappte Vorschau. Ein gemeinsamer Workspace hält einen Live-Datenstrom; Session-ID und serverseitig gespeichertes Segment bestimmen die Live-Geometrie, auch nach Reload oder anderem Import.

Gold markiert das Training, Blau die historische Originalfahrt bei gleicher **aktiver Trainingszeit**. Zeit 0 entspricht dem ersten Punkt des gewählten GPX-Segments. Originale Stopps aus wiederholten Positionen mit späteren Zeitstempeln zählen zur Originaldauer. Eine Trainingspause hält auch den Vergleich an; ihre Wanduhrdauer wird nicht nachgeholt. Bei Trainingsende bleiben beide Positionen stehen. Erreicht die Originalfahrt früher ihr Ziel, bleibt Blau dort.

Die Referenz wird vor Sessionvorbereitung vollständig aus Originalpunkten gebaut und danach unveränderlich verwendet. Zeit-/Distanzinterpolation ist reine Domäne ohne Framework, zusätzliche Uhr oder Trainerzugriff. Original-Stopps bleiben zeitlich erhalten, auch wenn RR-04 deckungsgleiche Profilpunkte zusammenfasst. Der Snapshot liefert beide exakten Positionen; die begrenzte UI-Vorschau bestimmt ihre Position nicht.

Jeder Originalpunkt benötigt einen gültigen, streng steigenden Zeitstempel. Bei fehlenden oder unbrauchbaren Zeiten bleibt Training möglich, der Vergleich ist explizit nicht verfügbar. Es gibt keine Ersatzgeschwindigkeit oder erfundene Originalfahrt. Eine lineare Strecke zwischen zwei zeitlich entfernten Aufzeichnungspunkten ist nur eine Näherung; es gibt keinen vorgeschriebenen zusätzlichen Zeitlücken-Schwellwert.

## Konsequenzen und Abgrenzung

- Ein vorhandenes Trainingssegment, ein Zustand und eine aktive Zeit; keine Segmentbrücken oder neue Steuerquelle.
- Zusatzspeicher O(n) für Zeit-/Distanzreferenz des begrenzten Imports; Abfrage O(log n). Keine Referenzpunkte oder absoluten GPX-Zeitstempel im Live-Payload.
- Karte bleibt pro Session aufgebaut; Marker-Updates erhalten Zoom/Schwenken und OSM-Einwilligung. Vor erneutem Import/Sessionwechsel ist die separate Kachelfreigabe wieder erforderlich.
- Stale-Stream verbirgt aktuelle Marker. Erneute Verbindung stellt nur Anzeige her und startet kein Training.
- Keine neue Bibliothek, Hardware-/GPS-Ortung oder Persistenz. Weiterhin jeweils ein Segment und Verlust der Session beim Serverneustart.

## Nachweis

Analytische Referenzpunkte, Originalstopps, Zeitzonen/fehlende/gleiche/rückläufige Zeiten, Datumsgrenze, Segmentwahl, Pause/Resume/Ende, API/WS-Gleichheit, Clientvertrag, Marker-/Kachel-Lifecycle und Browser-Reload werden automatisiert geprüft. Tatsächliche Ergebnisse im Issue/PR. Offline-/Attributionsvertrag bleibt unverändert.


## Ergänzung #59 – automatischer Kartenstart
Der ausdrückliche Nutzerauftrag ersetzt frühere OSM-Opt-in-Aussagen dieser Entscheidung: geeignete Straßenkacheln laden automatisch. Attribution, Übertragungshinweis und normaler Browsercache bleiben erhalten; Polbereiche bleiben offline, Kachelfehler verdecken die lokale Geometrie nicht. Neue Karten starten mit 500 m in der Maßstabsleiste am Streckenbeginn bzw. aktuellen Training, Folgedaten/Resize erhalten den gewählten Zoom. Die gefüllten SVG-Abstandspfeile ersetzen die dünnen Schriftzeichen für Verbesserung/Verschlechterung, Semantik und zugängliche Beschriftung bleiben erhalten.
