# ADR 0031: Automatik nach der ersten echten Fahrt, Logdatei je Programmstart

Status: **angenommen** (Nutzermeldung am 18. Dezember 2026: „Die Schaltung hat nach erster Fahrt
bergan nicht mehr funktioniert und blieb im 1. Gang. Manuelles Schalten war auch nicht möglich.
Ich schlage vor, dass du bei allen Fahrten ein Logfile mitschreibst.“). Ergänzt ADR 0029.

## Befund aus der Trainingshistorie

Die beiden Fahrten vom 18. Dezember 2026 um 20:56 und 20:59 Uhr sind sekundengenau in der
Trainingshistorie gespeichert:

- **Anfahren:** 44 U/min bei etwa 25 W in Gang 10. Nach 2 s sprang die Automatik in **einem**
  Schritt auf Gang 1. Sie hatte vorhergesagt, dass die Trittfrequenz im leichteren Gang auf
  85 U/min steigt. Am Trainer folgt die Trittfrequenz dem Gang aber nicht wie auf der Straße.
- **Anstieg (bis 8,5 %):** In Gang 1 bei 61–71 U/min verlangte die Automatik weiter leichter. Einen
  leichteren Gang gibt es nicht. 130 W bei 8,5 % ergeben physikalisch etwa 6 km/h.
- **Ebene:** In Gang 1 bei 91 U/min und nur 35 W hielt die Automatik den Gang, weil 91 U/min im
  Bereich ohne Schaltung liegt (78–92 U/min). Sie blieb so im 1. Gang.
- **Manuelles Schalten:** Die Historie speichert nur den Gang, nicht die Schaltbefehle.
  Ein Schaltbefehl nach „leichter“ in Gang 1 ändert nichts. Das passt zur Beobachtung, ist aber nicht
  belegbar. Ein Schaltbefehl nach „schwerer“ wäre als Gang 2 sichtbar gewesen.
- Die Fahrt um 20:56 endete mit `command_failed`. Die Ursache wurde nicht protokolliert.

## Entscheidung

1. **Ein Gang pro Schaltung** (`max_step = 1`): kein Sprung über mehrere Gänge mehr.
2. **Unter 100 W** schaltet die Automatik wegen niedriger Trittfrequenz erst **unter 70 U/min**
   leichter (statt unter 78 U/min). Ein leichterer Gang würde die Leistung nur weiter senken.
3. **Leistungsuntergrenze:** Bei mindestens 85 U/min, aber unter 100 W, schaltet sie nach **5 s**
   einen Gang schwerer. Das ist die „gewünschte Leistung über 100 W“ aus ADR 0029. Diese Regel
   gilt auch im Komfortbereich ab 85 U/min. Sie endet, sobald die Trittfrequenz unter 85 U/min fällt
   oder die Leistung 100 W erreicht; so entsteht kein Pendeln mit der unteren Schwelle.
4. **Logdatei:** Jeder Start der Desktop-App schreibt eine Datei
   `%LOCALAPPDATA%\RouteRide\logs\routeride-<UTC-Zeit>.jsonl` (JSON-Zeilen). Die neuesten 30 Dateien
   bleiben erhalten. Sie enthält:
   - jede Sekunde einer Fahrt (`ride_tick`): Zeit, Strecke, Geschwindigkeit, Trittfrequenz,
     Leistung, Steigung, Gang, Schaltmodus, Restzeit bis zur Automatik, Soll- und Modellleistung,
     Lastgrenzen;
   - jeden Schaltbefehl (`manual_shift` mit Quelle, Gang vorher/nachher und ob sich etwas änderte),
     jede automatische Schaltung (`auto_shift`), die Rückkehr der Automatik (`auto_resumed`) und
     Zwift-Click-Ereignisse;
   - API-Aktionen und Antworten sowie FTMS-Ereignisse aus dem bisherigen Ablaufprotokoll;
   - Fehler (`ride_error`) mit Fehlertyp und Ursprung (Datei:Zeile in RouteRide).

   Wie bisher nichts Personenbezogenes: keine Streckennamen oder GPS-Punkte, keine Geräteadressen,
   keine Zugangsdaten. Fehlermeldungen von Übertragungsfehlern werden nicht gespeichert, nur ihr Typ.
   Kann die Datei nicht geschrieben werden, nennt die Trainerdiagnose den Grund. Die Diagnose zeigt
   auch den Dateinamen der aktuellen Sitzung.

## Folgen

- Tests: `tests/test_auto_shift.py` mit den Fällen der echten Fahrt und `tests/test_ride_log.py`.
- Für die Fehlersuche genügt künftig die Logdatei der betroffenen Sitzung.
