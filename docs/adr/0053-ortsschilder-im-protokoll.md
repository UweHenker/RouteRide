# ADR 0053 – Ortsschilder im Protokoll

Status: angenommen am 22. Dezember 2026 (Nutzerauftrag: „Das Ortseingangsschild wurde wieder nicht gezeigt. Protokollierst du das? Falls nicht, kannst du das bitte für eine mögliche Fehlersuche mit ins Protokoll aufnehmen.“, #219). Ergänzt [ADR 0049](0049-ortsschilder.md) und [ADR 0050](0050-ortsdaten-ueber-backend.md).

## Kontext

Bei der Fahrt am 22. Dezember 2026 erschien erneut kein Ortsschild. Die Logdatei (`logs/routeride-*.jsonl`, ADR 0031) enthält bisher nur den Abruf beim Ortsdienst (`place_lookup`: Server, Ergebnis, Dauer). Ob die Oberfläche die Daten bekommen hat, wie viele Ortseinfahrten sie erkannt hat und ob ein Schild angezeigt oder unterdrückt wurde, entscheidet allein das Frontend und steht nirgends. Die Fehlersuche kann so nicht unterscheiden zwischen fehlenden Ortsdaten, einer nicht erkannten Einfahrt und einem bewusst unterdrückten Schild.

## Entscheidung

1. **Neuer lokaler Pfad `POST /api/v1/places/events`.** Die Oberfläche meldet vier feste Ereignisse, das Backend schreibt sie mit `DiagnosticTrace.record` in die Logdatei:
   - `place_sign_data`: Ortsdaten geladen, mit Anzahl Orte (`places`), Anzahl Ortseinfahrten (`entries`), Streckenmetern der Einfahrten (`entries_m`, höchstens 200) und Land (`country`).
   - `place_sign_data_failed`: Abruf in der Oberfläche gescheitert, mit Meldung (`message`, höchstens 300 Zeichen). Das deckt auch Zeitüberschreitung im Browser und ungültige Antworten ab, die das Backend nicht sieht.
   - `place_sign_shown`: Schild angezeigt, mit Einfahrt (`entry_m`) und Fahrtposition (`position_m`).
   - `place_sign_missed`: Einfahrt passiert, aber kein Schild, mit Grund (`reason`): `jump` (Positionssprung über 300 m zwischen zwei frischen Werten), `stale` (Einfahrt fiel in eine Zeit mit veralteten Livedaten) oder `data_late` (Ortsdaten kamen erst nach der Einfahrt), dazu `from_m`, `entry_m` und `position_m`.
2. **Streng geprüft.** Pydantic-Modell mit fester Ereignisliste, Pflichtfeldern je Ereignis, Grenzwerten und ohne Zusatzfelder (422 sonst). Die Meldung ist unsicherer Eingang und wird nur als Text in die Datei geschrieben.
3. **Keine Ortsnamen, keine Koordinaten.** Positionen sind Meter entlang der Strecke; sie lassen sich mit `distance_m` der Fahrt-Ticks abgleichen. Wie bei `place_lookup` verrät das Log nicht, wo gefahren wurde.
4. **Ohne Wirkung auf die Fahrt.** Der Pfad berührt weder Session noch Engine noch Trainer und nimmt nicht die Sperre der Steuerbefehle. Die Oberfläche sendet ohne zu warten; geht eine Meldung verloren, erscheint eine Warnung in der Browserkonsole, die Fahrt läuft weiter.
5. **Nur lokal.** Der Pfad gilt wie alle anderen nur über Loopback (ADR 0041).

## Alternativen

- **Ortseinfahrten im Backend berechnen und dort protokollieren:** das Backend kennt das Trainingsprofil, aber die Anzeigeentscheidung (frische Positionen, Sprünge, Datenstand) fällt in der Oberfläche. Ein doppelter Rechenweg könnte von der tatsächlichen Anzeige abweichen. Verworfen.
- **Allgemeiner Protokollpfad für beliebige Oberflächenereignisse:** breiter als nötig und schwerer zu begrenzen. Zurückgestellt, bis ein zweiter Bedarf besteht.

## Folgen

- Nach der nächsten Fahrt zeigt die Logdatei, an welcher Stelle der Kette das Schild fehlte.
- Kein Schemawechsel, keine neue Abhängigkeit, Engine bleibt einziger Schreiber, keine Hardwareversuche.
- Tests: pytest für Pfad, Pflichtfelder und Grenzen; Vitest für angezeigte und verpasste Schilder (alle drei Gründe) sowie Fehler beim Abruf.
