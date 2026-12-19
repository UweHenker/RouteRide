# ADR 0040: Vorausschau auf das GPX-Profil, früher hochschalten

Status: **angenommen**; Vorausschau geändert durch [ADR 0044](0044-vorausschau-anstieg.md). Der Nutzer schrieb am 19. Dezember 2026 nach einer Probefahrt: „Versuche eher runter zu Schalten. Vielleicht kannst du auf dem GPX vorrausschauen und so die Schaltverzögerung versuchen auszugleichen.“ und „Versuche etwas eher hochzuschalten, wenn die Trittfrequenz rasch steigt und die Leistung abnimmt.“ Er hat dazu entschieden: Vorausschau **40 m Strecke**, Schwelle **+2 Prozentpunkte**. Die übrigen Vorschläge aus #165/#166 hat er angenommen. Ändert ADR 0029/0032 (Trend) und ergänzt ADR 0037 (70 U/min bleiben ohne Anstieg voraus) sowie ADR 0038.

## Kontext

Bis ein leichterer Gang am Trainer spürbar ist, vergehen Wartezeit (1–3 s), Schaltvorgang und Lastrampe (20 W/s). Am Anstieg ist die Trittfrequenz bis dahin schon deutlich gefallen. Seit ADR 0037 schaltet die Automatik erst unter 70 U/min leichter. Das vorausschauende Herunterschalten nach Trend ist abgeschaltet, und die Strecke vor dem Fahrer kannte die Automatik nicht (ADR 0023 hatte das zurückgestellt). Beim Hochschalten erkannte sie einen Trend erst ab 3 U/min/s und 8 W/s über 3 s und schaltete dann ab 90 U/min nach 1 s.

## Entscheidung

### 1. Vorausschau auf das Streckenprofil (#165)

`domain/grade_ahead.py` berechnet in jedem Messtakt die **mittlere Steigung der nächsten 40 m** abzüglich der Steigung am aktuellen Punkt (geglättetes Profil, begrenzt auf ±10 % wie die Last). Ein Anstieg zählt nur, wenn

- die Änderung mindestens **2 Prozentpunkte** beträgt und
- die Steigung ab ihrem Beginn auf **mindestens 50 m** durchgehend um mindestens 2 Prozentpunkte über der aktuellen liegt. Kürzere Rampen werden ignoriert.

Nahe dem Ziel (weniger als 40 m Vorausschau oder Rampe bis zum Ziel unter 50 m), bei fehlenden Höhen oder ungültiger Position gibt es keine Vorausschau. Dann schaltet die Automatik wie bisher.

### 2. Früher leichter vor einem Anstieg

| Lage | leichter unter | Wartezeit | Gänge |
|---|---|---|---|
| ohne Anstieg voraus | 70 U/min (ADR 0037/0038 unverändert) | 1–3 s | 1 |
| Anstieg voraus, +2 bis unter +4 Prozentpunkte | **80 U/min** | **keine** | 1 |
| Anstieg voraus, ab +4 Prozentpunkten | **80 U/min** | **keine** | 2 |

Der Mindestabstand von 1,5 s zwischen automatischen Schaltungen bleibt. Mit Anstieg voraus schaltet die Automatik nicht nach der Leistungsuntergrenze und nicht vorausschauend schwerer: Ein schwererer Gang müsste am Anstieg gleich wieder herunter. Über 92 U/min wird weiter hochgeschaltet. Ab 80 U/min bleibt der Gang auch vor einem Anstieg. Auf dem Anstieg selbst ist die Steigung voraus gleich der aktuellen; dann gelten wieder die normalen Regeln.

### 3. Früher schwerer bei steigender Trittfrequenz und fallender Leistung (#166)

| Parameter | bisher | neu |
|---|---|---|
| Trendfenster | 3 s (mindestens 1,5 s Daten) | **2 s (mindestens 1 s)** |
| Anstieg der Trittfrequenz | 3 U/min/s | **2 U/min/s** |
| Abfall der Leistung | 8 W/s | **5 W/s** |
| vorausschauend schwerer ab | 90 U/min | **88 U/min** |
| Wartezeit | 1 s (mit Leistungsfaktoren) | **0,5 s** (über 250 W × 1,5) |

Ist auf der Strecke eine Kuppe oder ein Gefälle voraus (Steigung voraus mindestens 2 Prozentpunkte flacher, ebenfalls mindestens 50 m), genügt der Anstieg der Trittfrequenz; der Leistungsabfall muss dann nicht abgewartet werden. Unter 88 U/min wird ohne Trend weiterhin nicht geschaltet.

## Folgen

- Neue Parameter in `AutoShiftConfig`: `anticipate_upshift_above_rpm`, `anticipate_upshift_dwell_s`, `grade_change_ahead_pct`, `climb_downshift_below_rpm`, `strong_grade_change_pct`, `climb_max_step`; geänderte Trendwerte. `AutoShift.update`, `observe` und `take_over` erhalten `grade_change_ahead_pct` (Standard 0 = ohne Vorausschau).
- `TrainingEngine` berechnet die Vorausschau im Messtakt und gibt sie auch bei manuellem Vorrang (`observe`) und bei der Rückkehr der Automatik (`take_over`) weiter. Das Diagnoseprotokoll nennt bei `auto_shift` die `grade_change_ahead_pct`.
- Tests: `tests/test_grade_ahead.py` (Vorausschau, Schwelle, kurze Rampen, Ziel, Fehlwerte), `tests/test_auto_shift.py` (Schaltregeln, Vergleich mit den bisherigen Trendwerten), `tests/test_auto_shift_ride.py` (Engine schaltet 20 m vor einem 6-%-Anstieg, nicht 200 m davor).
- Hardwaretest durch den Nutzer (nicht durch den Agenten): Anstieg aus der Ebene, Kuppe, kurze Rampe. Im Diagnoseprotokoll prüfen, ob vor dem Anstieg geschaltet wurde.

> Teilweise geändert durch [ADR 0045](0045-automatik-anstieg-vorrang.md) (#182).
