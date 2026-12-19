# Trainingsbilanz (#73)

Nach dem Beenden einer gestarteten Fahrt öffnet sich das Fenster **Zusammenfassung**
automatisch (#176), danach über den gleichnamigen Button. Es wartet kurz auf die Speicherung.
Oben stehen Trainingszeit, Distanz, Ø Geschwindigkeit (Distanz durch aktive Zeit),
Höhenmeter (Summe der Anstiege der aufgezeichneten Höhen) und Ø Trittfrequenz mit
**Als PDF speichern**. Darunter steht die Bilanz:

- Durchschnittsleistung in W;
- mittlere Trittfrequenz in U/min;
- Durchschnitts- und Maximalpuls in bpm;
- erfasste mechanische Arbeit in kJ.

Später findest du dieselbe Bilanz unter **Trainingshistorie →
Details**. Dort ergänzt ein vierter Verlauf die Herzfrequenz. Nach Serverneustart
stehen die gespeicherten Fahrten weiterhin in der Historie, ohne neue Fahrt oder
Wiederaufnahme. Vorbereitete, aber nie gestartete Fahrten haben keine Bilanz.
Aktuelle Fahrt, Karte, Höhenprofil und zwölf Hauptwerte bleiben erhalten.

## Bedeutung der Werte

Durchschnittswerte sind **zeitgewichtet**: 100 W während 1 s und 300 W während 3 s
entsprechen 250 W während der vier erfassten Sekunden. Einfache Mittelwerte über
Datensätze wären bei verschiedenen Messabständen oder zusätzlichen Speichercheckpoints
verzerrt. Die Berechnung verwendet sämtliche gespeicherten Rohdatensätze bis zur
angegebenen letzten Sequenz; die reduzierte Diagrammvorschau bestimmt keine Kennzahl.

Es zählt ausschließlich aktive Trainingszeit. Pausen verändern die Mittelwerte und
Arbeit nicht; Null Watt beim Ausrollen und 0 U/min sind gültige Werte und zählen mit.
Der Maximalpuls stammt aus gültigen aktiven Messwerten einschließlich der Start-/
Intervallendpunkte, nicht aus Messungen während einer Pause. Alte Fahrten ohne
Pulsdaten zeigen unbekannte Pulswerte; es wird kein Puls ergänzt.

Unter jeder mittleren Messgröße stehen **erfasste Sekunden und Anteil der aktiven
Zeit**. Fehlende Messwerte, Sequenzlücken oder Intervalle über 5 s werden nicht
überbrückt. Ein Durchschnitt bezieht sich auf die erfasste Zeit dieser Messgröße.
Wenn keine auswertbare Zeit vorliegt, bleiben Durchschnitt und Arbeit unbekannt;
ein tatsächlich gemessener Maximalpuls kann bei 0 s trotzdem vorhanden sein.

Mechanische Arbeit ist die Summe der erfassten Leistung × Zeit, geteilt durch 1000.
Beispiel: 150 W während 10 s ergeben **1,5 kJ**. Sie beschreibt mechanische Energie,
keinen errechneten Stoffwechselverbrauch. Bei lückenhaften Leistungsdaten ist es nur
die **erfasste Arbeit**, keine Schätzung der fehlenden Energie. Simulierte Quellen
bleiben ausdrücklich als solche erkennbar.

## Datenqualität und technische Definition

Für ein Intervall zählt der rechte Messwert, passend zur bestehenden Engine, die mit
dem neu empfangenen Leistungswert die verstrichene Zeit integriert. Der vorherige
Zustand muss laufen; gleiche aktive Zeit (Pause, Resume, Speichercheckpoint) trägt
keine Dauer bei. Fehlende/ungültige Werte und Lücken werden nicht als Null behandelt.
Die letzte Zeile nach Ziel/Stop kann bereits unbekannte Sensorfelder haben. Auch diese
werden nicht aus dem vorherigen Messwert aufgefüllt; die Zeitabdeckung zeigt das an.

Unterbrochene oder fehlerhafte Archive und unvollständige Sequenzen werden sichtbar
gekennzeichnet. Bei fehlender Speicherung oder Lesefehlern erscheint eine Fehlermeldung
mit **Bilanz erneut laden**. Die UI wartet bis zu 20 s auf das terminal gespeicherte
Archiv. Ein neues Training oder geschlossener Dialog verwirft ausstehende Anzeigen;
es wird kein alter Bericht einer neuen Session zugeordnet.

Die Analyse benötigt keine neue Tabelle oder Migration. Sie liest höchstens 500
Datensätze je Seite im vorhandenen I/O-Worker und verwendet den terminalen Snapshot
mit `last_sequence`. CSV/FIT und Rohdaten bleiben unverändert. Der Pulsverlauf behält
Lücken/Pausen auch bei reduzierten Vorschau-Buckets und älteren Pulsfeldern bei.

API: `GET /api/v1/history/{session_id}/analysis`, Antwortversion 1 mit Identität,
Quelltyp/Status, aktiver Zeit, Durchschnitt/erfasster Zeit/Abdeckung je Messgröße,
Maximalpuls, Arbeit und Unvollständig-Kennzeichen. Laufende Archive liefern 409
`analysis_pending`, noch nicht vorhandene 404. Angemeldete LAN-Leser dürfen die rein
lesende Bilanz öffnen. Keine zusätzliche Trainer- oder Pulsgurtverbindung.

Prüfungen: `python -m pytest -q tests/test_training_analysis.py` im Backend;
`npm test` und `npm run test:e2e` im Frontend. Der neue Browserlauf verwendet den
Bluetooth-Testtrainer, eine echte lokale API/SQLite-Aufzeichnung und synthetische GPX-
Daten: Fahrt, Pause, Ende, Bilanz, Browserreload, Historie/Pulsverlauf sowie CSV/FIT.
Windows-CI stellt `training-analysis.png` und den Browserbericht als Artefakte bereit.
