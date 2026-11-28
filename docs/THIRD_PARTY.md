# Zusätzliche FIT-Abhängigkeiten

| Paket | Version | Verwendung | Lizenz / Primärquelle |
|---|---|---|---|
| fitdecode | 0.11.0 | Inkrementeller Import und unabhängige Exportprüfung | MIT, [Projekt und Lizenz](https://github.com/polyvertex/fitdecode) |
| garmin-fit-sdk | 21.222.0 | Unveränderter offizieller FIT-Encoder | FIT Protocol License Agreement, [Projekt](https://github.com/garmin/fit-python-sdk), [Lizenz](https://github.com/garmin/fit-python-sdk/blob/main/LICENSE.txt) |

Fixiert in `backend/pyproject.toml` und `backend/requirements.lock`. Python 3.12 und Node 22
bleiben die Baseline. Installation bezieht unveränderte Originalpakete einschließlich
Lizenzdateien; SDK-Quellcode wird nicht ins Repository kopiert. Die SDK-Lizenz ist eine
eigene Garmin-Lizenz, keine MIT-Lizenz. Es gelten die jeweiligen Paketbedingungen.
Kein Konto oder externer Konvertierungsdienst für die lokale Dateiverarbeitung.

Die FIT-Referenzen stammen aus einem eigenen Generator mit fiktiven Punkten.
[Reproduktion](../fixtures/fit/README.md), [Einbindung](adr/0011-fit-import-export.md).
