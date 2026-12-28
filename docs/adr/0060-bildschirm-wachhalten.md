# ADR 0060 – Bildschirm und PC während der Fahrt wachhalten

Status: angenommen am 28. Dezember 2026 (Nutzerauftrag #261).

## Entscheidung

1. Das Backend hält Bildschirm und PC wach, solange eine Fahrt **läuft oder pausiert**. Es richtet sich nach dem Zustand der Engine (`application/keep_awake.py`) und gibt bei Beenden, Ziel, Fehler, Trennen und Programmende frei.
2. **Windows:** `PowerCreateRequest`/`PowerSetRequest` für Bildschirm und System. **macOS:** `caffeinate -d -i -w <Prozess>`. Beides endet mit dem Prozess, auch nach einem Absturz. Es gibt keine neue Abhängigkeit und keine geänderten Energieeinstellungen.
3. Zusätzlich fordert der Browser einen Screen Wake Lock an, sofern vorhanden.
4. Manuelles Sperren, Zuklappen und Richtlinien der Organisation bleiben wirksam.
5. Erfolg und Fehler stehen im Protokoll. Scheitern beide Wege, zeigt die Oberfläche einen Hinweis; die Fahrt läuft weiter.

## Grenzen

Microsoft beschreibt für die Bildschirmanforderung, dass der Bildschirm nicht wegen Untätigkeit abschaltet. Dass auch ein eingestellter **Bildschirmschoner** ausbleibt, sagt die Dokumentation nicht; für die ältere Funktion `SetThreadExecutionState` schließt sie es aus. Das ist auf dem Trainings-PC zu prüfen. Quellen: [PowerSetRequest](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-powersetrequest), [SetThreadExecutionState](https://learn.microsoft.com/windows/win32/api/winbase/nf-winbase-setthreadexecutionstate).

## Offen

Test auf Windows 11 mit kurzer Abschaltzeit und Bildschirmschoner sowie auf macOS. Prüfen lässt sich die Anforderung unter Windows als Administrator mit `powercfg /requests`.
