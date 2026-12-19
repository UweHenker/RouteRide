# ADR 0043 – Funklast des Zwift Click senken

Status: angenommen am 19. Dezember 2026 („Ja, umsetzen“, #178). Ergänzt [ADR 0034](0034-click-zweiten-teil-nachverbinden.md) und [ADR 0036](0036-click-linker-teil-neustart.md).

## Kontext

Zwei Probefahrten mit 0.2.6401 brachen nach knapp 2 und nach etwa 11 Minuten ab. Laut Log trennten sich KICKR und beide Click-Teile im selben Augenblick, obwohl die Verbindung kurz davor gesund war: FTMS-Bestätigungen im Mittel nach 0,24 s bzw. 0,30 s, Messwerte sekündlich. Gleichzeitig fielen Bluetooth-Tastatur und -Maus des PCs aus. Das spricht für einen Windows-Bluetooth-Adapter, der alle Verbindungen verliert.

RouteRide belastete den Funk dabei erheblich:

- **Neustart des linken Teils (ADR 0036):** alle 40 s Reset, danach eine **aktive Suche** bis 20 s und Neuverbinden. In Test 2 lief das 14-mal, die Lücken wuchsen von 4,7 s auf 11 s.
- **Hintergrundsuche (ADR 0034):** solange ein Teil fehlt, alle 5 s ein 8-s-Scan über bis zu 20 Minuten. Das sind etwa 60 % der Zeit mit aktivem Scan, der alle Geräte in Reichweite abfragt.

Dass die Click-Aktivität den Adapter umwirft, ist nicht bewiesen. Sie ist aber die einzige wiederkehrende Funkaktivität von RouteRide neben den laufenden Verbindungen.

## Entscheidung

1. **Nach dem Reset direkt neu verbinden.** Der Teil behält sein Gerät; RouteRide wartet 1 s (er wirbt nach 0,2–3,5 s wieder) und verbindet ihn direkt über das bekannte Gerät, höchstens 8 s lang. Windows wartet dabei selbst auf das Werbepaket, ein aktiver Scan entfällt. Die gezielte Suche aus ADR 0036 bleibt nur als Rückfall, falls das direkte Verbinden scheitert oder hängt (etwa bei geänderter Adresse).
2. **Hintergrundsuche drosseln.** Die Pause vor jedem Scan beginnt bei 10 s und verdoppelt sich bis höchstens 60 s, 22 Versuche (insgesamt etwa 23 Minuten wie bisher rund 20). Ist bekannt, welcher Teil fehlt (`0A` oder `0B`), endet der Scan beim ersten Werbepaket dieses Teils, höchstens nach 8 s. Der Anteil aktiver Scans sinkt von etwa 60 % auf unter 15 %.
3. **Der Neustart alle 40 s bleibt.** Die Tastensperre des linken Teils (45–65 s) lässt sich nicht vorher erkennen; ein Neustart erst nach einem verlorenen „−“ würde Gangwechsel verschlucken. Ohne neuen Hardwarebefund keine Änderung.
4. **Passiver Scan nicht eingeführt.** Ob der Click seine Service-UUID im Werbepaket oder erst in der Scan-Antwort sendet, ist ohne Hardwaretest nicht geklärt. Ein passiver Scan könnte den Click dann nicht mehr finden.
5. **Protokoll.** Jeder Scan des Click steht als `click_scan` im Log (Zweck `connect`/`seek`/`refresh`, Art `discover`/`find`, Dauer, Anzahl gefundener Teile). `click_part_refreshed` nennt die Art (`direct` oder `scan`), ein gescheitertes Direktverbinden steht als `click_direct_failed` im Log. Adressen und Nutzdaten werden weiterhin nicht protokolliert.

Grenzen, Gang- und Lastlogik, die TrainingEngine als einziger Schreiber und „keine automatische Wiederaufnahme“ bleiben unverändert.

## Folgen

- Je Neustart in der Regel keine aktive Suche mehr; die Lücke ohne „−“ sollte eher kürzer werden. Ob das Direktverbinden unter Windows mit dem Click funktioniert, zeigt erst eine Probefahrt; sonst greift der Rückfall wie bisher.
- Ein fehlender Teil wird später gefunden: erst nach 10 s, dann nach 20 s, 40 s und schließlich im Minutenabstand.
- Die Logdatei zeigt nun jede Funkaktivität des Click mit Zeit, sodass sich ein erneuter Abbruch zuordnen lässt.
- Tests mit Fake-Transport: direktes Neuverbinden ohne Scan, Rückfall bei Fehler und bei hängendem Verbinden, Pausenfolge, gezielte Suche nach dem fehlenden Teil, Logeinträge, Adapter verbindet dasselbe Gerät erneut. Keine Hardwaretests durch den Agenten.
