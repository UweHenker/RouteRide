# Dritte Wertespalte und geschätzte Originalleistung (#68)

Ab 1000 Pixel Breite stehen rechts neben den bisherigen acht Werten vier weitere:
**Trittfrequenz (U/min)**, **Leistung (W)**, **Herzfrequenz (bpm)** und
**Originalleistung (geschätzt)**. Die ersten beiden Spalten behalten ihre Reihenfolge.
Auf schmaleren Geräten ordnen sich die Werte in zwei Spalten an; kein horizontaler
Scrollbereich. Karte, Höhenprofil und Bedienleiste bleiben erhalten.

Kadenz/Leistung stammen aus den vorhandenen Messwerten. Herzfrequenz wird aus dem
optionalen FTMS-Indoor-Bike-Data-Feld übernommen, wenn der Trainer sie tatsächlich
liefert. Hierdurch wird kein separater Brustgurt-/Uhr-Scan eingerichtet. Ob der echte
Trainer Puls durchreicht, muss nach Lieferung geprüft werden. Fehlende/ungültige oder
veraltete Werte erscheinen **Unbekannt**, gültige 0 W bleiben 0 W. FTMS-Puls 0/255 wird
als nicht verfügbar behandelt; 1–254 bpm wird übernommen, ohne medizinische Bewertung.
Der ausdrücklich simulierte Bluetooth-Testtrainer liefert zum Ausprobieren 120 bpm;
der normale MockTrainer erfindet keinen Puls.

Die Originalleistung ist eine **Modellschätzung**, kein ausgelesener Leistungsmesser.
Sie gehört zum Originalpunkt bei **derselben aktiven Trainingszeit** wie der gelbe
Vergleichspunkt. Sie steht mit `≈` vor der Wattzahl; Pausen frieren auch diesen Wert ein.
Das Modell verwendet die aufgezeichnete Zeit-/Distanzkurve und geglättete Höhen:

- bis zu 10 s zentriertes Zeitfenster, an Start/Ende entsprechend kürzer;
- Arbeit für Höhenänderung und Rollwiderstand, Luftwiderstand bei mittlerer
  Geschwindigkeit und Änderung der kinetischen Energie;
- feste Fahrer-/Radmasse und Rollwiderstand dieser Session, angenommene Aerodynamik
  (`CdA = 0,4 m²`), Luftdichte `1,225 kg/m³`, Wirkungsgrad `0,97`, windstill;
- Start-/Endgeschwindigkeit für kinetische Energie über je bis zu 4 s gemittelt.

Der Steigungsfaktor für die Mocklast verändert diese Schätzung nicht. Tatsächlicher
Wind, Bremsen, Fahrhaltung, Untergrund und damalige Masse sind unbekannt; besonders
bei wechselndem Tempo ist die Schätzung nur eine grobe Orientierung. Ein Vergleich
mit gemessenen Trainingswatt ist deshalb nicht als exakte Leistungsdifferenz geeignet.
Negativer Leistungsbedarf bergab wird auf 0 W begrenzt; ein aufgezeichneter Stillstand
und das Ende der Originalfahrt ergeben ebenfalls 0 W.

Ohne gültige Zeit-/Höhendaten bleibt der Wert unbekannt. Das gilt auch bei Zeitlücken
über 30 s im betrachteten Fenster, Sprüngen über 30 m/s, unplausiblen Höhenänderungen
oder einem Modellbedarf über 5000 W. Es wird nichts in die GPX-/FIT-Quelldatei
hineingeschrieben. Fahrphysik, Vergleichsposition und Originalzeiten bleiben unverändert.

Neue Historien/CSV/FIT enthalten tatsächlichen Puls, soweit empfangen. Alte Historien
bleiben ohne Schemaänderung lesbar und exportierbar; ohne Puls wird kein FIT-Pulsfeld
erfunden. Die Originalleistungsschätzung bleibt eine abgeleitete Anzeige und wird
nicht als gemessene Trainingsleistung exportiert. Trainerdiagnose ergänzt den Puls
als technischen Momentwert. [Bluetooth](BLUETOOTH_TELEMETRY.md), [FIT](FIT.md).
