# ADR 0057 – Zwift Click entfernt

Status: angenommen am 28. Dezember 2026 (Nutzerauftrag #257). Ersetzt [ADR 0022](0022-zwift-click-gangwechsel.md), [0034](0034-click-zweiten-teil-nachverbinden.md), [0036](0036-click-linker-teil-neustart.md), [0043](0043-click-funklast-senken.md) und [0047](0047-click-neustart-abschaltbar.md) sowie die Click-Teile von 0032, 0033 und 0035; diese ADRs bleiben als Verlauf stehen.

## Kontext

Der Zwift Click wird nicht mehr benutzt. Seine Suche und die Neustarts des linken Teils belasteten den Bluetooth-Adapter, den auch der Trainer braucht.

## Entscheidung

1. Suche, Verbindung, Protokoll, API (`/api/v1/click/*`), Statusanzeige, Hinweise, Laborwerkzeug `scripts/click_lab` und zugehörige Tests sind entfernt.
2. Zwift Cog, 30 virtuelle Gänge, Automatik, gangabhängige Last und Ganganzeige bleiben unverändert. Es schaltet nur die Automatik; `POST /api/v1/sessions/{id}/gear` und der manuelle Modus bleiben als Testschnittstelle mit Quelle `ui`.
3. Das gemeinsame Bluetooth (bleak) für den KICKR bleibt.
4. Es gibt keine Datenmigration: Der Click hatte nichts in der Datenbank. Eine alte Browsereinstellung (`routeride.click.minusRefresh`) wird ignoriert.

## Folgen

- Selbst schalten ist während der Fahrt nicht mehr möglich ([ADR 0041](0041-nur-lokale-bedienung.md) hatte die Bildschirmtasten entfernt).
- Beim Start sucht RouteRide nur noch den Trainer.
