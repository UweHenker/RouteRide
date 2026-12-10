@echo off
chcp 65001 >nul
"%~dp0runtime\python.exe" -X utf8 -B -m routeride.wahoo_probe %*
set "probe_result=%errorlevel%"
if defined LOCALAPPDATA if exist "%LOCALAPPDATA%\RouteRide\Diagnose" explorer.exe "%LOCALAPPDATA%\RouteRide\Diagnose"
pause
exit /b %probe_result%
