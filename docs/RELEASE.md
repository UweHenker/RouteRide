# Veröffentlichung

Releases erstellt der Workflow [Release](../.github/workflows/release.yml), sobald ein Tag `vX.Y.Z` auf GitHub ankommt. Er baut die MSI mit genau dieser Version, prüft Installation, Reparatur und Deinstallation und legt ein GitHub-Release mit MSI, `SHA256SUMS.txt` und dem passenden Abschnitt aus [CHANGELOG.md](../CHANGELOG.md) an.

## Ablauf

1. Alle Änderungen für das Release sind auf `main` gemergt, die Checks auf `main` sind grün.
2. Versions-PR: Version in `backend/pyproject.toml`, `backend/routeride/main.py`, `frontend/package.json` und `frontend/package-lock.json` setzen, Abschnitt `## [X.Y.Z] – JJJJ-MM-TT` in `CHANGELOG.md` ergänzen. PR mergen.
3. Tag auf den Merge-Commit setzen und pushen:

   ```bash
   git switch main && git pull
   git tag -a v1.0.0 -m "RouteRide 1.0.0"
   git push origin v1.0.0
   ```

   Ohne Git geht es auch im Browser: unter **Releases → Draft a new release** das neue Tag `vX.Y.Z` mit Ziel `main` anlegen und veröffentlichen (oder als Entwurf speichern). Der Workflow übernimmt dieses Release, hängt MSI und `SHA256SUMS.txt` an, setzt Titel und Text aus dem Änderungsprotokoll und veröffentlicht einen Entwurf (#240). Löschen ist nicht nötig.

4. Workflow **Release** abwarten. Er bricht ab, wenn Tag, `pyproject.toml`, `package.json` und Änderungsprotokoll nicht zusammenpassen.
5. Release unter **Releases** prüfen und die MSI herunterladen.

## Versionsnummern

- Releases: `X.Y.0` für neue Funktionen, `X.Y.Z` für reine Fehlerbehebungen, `X+1.0.0` bei inkompatiblen Datenänderungen.
- Testbuilds aus Pull Requests (Workflow **Windows MSI**) heißen `X.Y.<Laufnummer×100+Versuch>`, mit `X.Y` aus `backend/pyproject.toml`. Sie liegen damit über dem Release `X.Y.0`. Wer eine Testbuild-MSI installiert hat, deinstalliert sie vor dem Release derselben Nebenversion, sonst meldet Windows „Eine neuere Version von RouteRide ist bereits installiert“. Nach einem Release `X.Y.0` erhält das nächste Release mindestens `X.Y+1.0`.
- Bis 0.2.x hießen die Testbuilds `0.2.<Laufnummer×100+Versuch>`. Version 1.0.0 ersetzt jede solche Installation beim Update.
