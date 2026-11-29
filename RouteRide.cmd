@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Die Python-Projektumgebung fehlt. Bitte zuerst docs\START.md befolgen.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" "scripts\start.py" --choose-trainer
set "ROUTERIDE_EXIT=%ERRORLEVEL%"
pause
exit /b %ROUTERIDE_EXIT%
