# ADR 0039: Livekarte in Fahrtrichtung

Status: **angenommen** (Nutzerauftrag #167 vom 19. Dezember 2026: „Richte die Karte immer in Fahrtrichtung aus“; Vorschläge im Issue am selben Tag freigegeben).
Ergänzt ADR 0028 (Kartenpunkt im unteren Drittel) und #59 (automatische OSM-Karte, 500-m-Startmaßstab).

## Kontext

Die Livekarte war immer genordet. Leaflet 1.9.4 kann Karten nicht selbst drehen. Das verbreitete Plugin `leaflet-rotate` steht unter GPL-3.0 und ändert viele Leaflet-Interna; für RouteRide kommt es deshalb nicht in Frage (AGENTS.md: keine fremden Abhängigkeiten ohne Lizenzprüfung und Freigabe).

## Entscheidung

1. **Nur die Kartenebene dreht sich.** RouteMap legt in der Livekarte die Leaflet-Ebene `mapPane` in eine eigene Hülle (`.route-map-rotor`). Diese Hülle wird per CSS um den Trainingspunkt gedreht (50 % Breite, 70 % Höhe, ADR 0028). Zoom-Schaltflächen, Maßstab, Attribution und der neue Nordpfeil bleiben aufrecht. Leaflet rechnet weiter ungedreht; Verschieben, Zoom und Punktlage bleiben unverändert.
2. **Richtung aus der Strecke.** Die Fahrtrichtung ist die Peilung vom aktuellen Streckenpunkt (Sitzungsdistanz) zum Punkt **40 m** weiter auf dem GPX. Am Ziel gilt die Richtung der letzten 40 m. GPS-Rauschen spielt keine Rolle; ohne Position oder Richtung bleibt die letzte Ausrichtung.
3. **Ruhige Drehung.** Höchstens **9° je Sekunde** (zunächst 30°/s; nach der Probefahrt vom 19. Dezember 2026 auf 30 % gesenkt, weil die Drehung zu hastig wirkte), immer auf dem kürzeren Weg, mit 0,9 s CSS-Übergang zwischen den Messwerten. Die erste Richtung wird sofort gezeigt.
4. **Kacheln und Linien für den ganzen Kreis.** Eine gedrehte Ansicht braucht Kacheln im Kreis um den Trainingspunkt bis zur entferntesten Kartenecke. Die Kachelebene erweitert dafür in `_getTiledPixelBounds` (Leaflet 1.9.4, im Lockfile fixiert) den Ladebereich auf dieses Quadrat. Das sind bei quadratischer Karte etwa dreimal so viele Kacheln wie ungedreht, wie bei einem Navi. Die Streckenlinie wird mit `padding: 1` über den sichtbaren Bereich hinaus gezeichnet. Kacheln überlappen um 1 px, damit keine Haarlinien entstehen.
5. **Nordpfeil als Umschalter.** Oben rechts zeigt ein Pfeil nach Norden. Ein Klick schaltet zwischen „Fahrtrichtung oben“ (Standard bei jeder Fahrt) und „Norden oben“. Die Wahl gilt nur für die laufende Ansicht und wird nicht gespeichert.
6. **Ausnahmen.** Die Streckenvorschau vor dem Start und der Polbereich (Offline-Darstellung ohne OSM) bleiben genordet.

## Folgen

- Neue reine Logik `frontend/src/features/mapBearing.ts` (Peilung, Vorausschau, Drehbegrenzung) mit Tests in `tests/MapBearing.test.tsx`; Kartentests für Drehebene, Umschalter, Kachelbereich und Aufräumen in `tests/RouteMap.test.tsx`.
- Tooltips auf der Karte drehen sich mit (sie erscheinen nur beim Zeigen mit der Maus).
- Ein Wechsel auf Leaflet 2 muss `_getTiledPixelBounds` und die Hülle um `mapPane` erneut prüfen.
- Keine neue Abhängigkeit.
