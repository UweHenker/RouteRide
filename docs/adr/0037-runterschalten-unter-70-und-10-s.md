# ADR 0037: Leichter schalten erst unter 70 U/min, Selbst-Schalten hat 10 s Vorrang

Status: **angenommen** (Nutzer nach der sechsten Fahrt am 18. Dezember 2026: „Änderung
Runterschalten bei unter 70U/min. Automatik unterbricht nur für 10s.“). Ändert Werte aus
ADR 0023 und ADR 0029.

## Entscheidung

- `downshift_below_rpm` 78 → **70**. Zwischen 70 und 92 U/min hält die Automatik den Gang.
- Kein vorgezogenes Leichterschalten mehr durch den Trend (fallende Trittfrequenz bei steigender
  Leistung): `anticipate_downshift = False`. Sonst würde schon zwischen 70 und 80 U/min
  leichter geschaltet. Das vorgezogene Hochschalten bleibt.
- `manual_hold_s` 15 → **10 s**. Jeder Gangwechsel von Hand startet die 10 s neu. Die frühere
  Übernahme nach 2 s über 92 U/min bleibt.
- Unverändert: Ziel etwa 85 U/min, schwerer über 92 U/min, Leistungsregeln (unter 100 W
  zurückhaltender, über 250 W vorsichtig), Leistungsuntergrenze (ADR 0033).
- Anzeige: „Automatik hält ca. 85 U/min: leichter unter 70, schwerer über 92 U/min. Selbst
  schalten übernimmt für 10 s.“

## Folgen

- Bergan bleibt ein schwererer Gang länger drin; erst unter 70 U/min wird es leichter.
- Tests in `test_auto_shift.py`, `test_auto_shift_ride.py` und im Frontend auf die neuen Werte
  umgestellt; neu: 70–78 U/min halten den Gang, kein Leichterschalten über 70 U/min trotz Trend.

> Teilweise geändert durch [ADR 0045](0045-automatik-anstieg-vorrang.md) (#182).
