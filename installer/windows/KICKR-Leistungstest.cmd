@echo off
chcp 65001 >nul
title RouteRide KICKR-Leistungstest
"%~dp0runtime\python.exe" -X utf8 -B -m routeride.kickr_power_test %*
set "test_result=%errorlevel%"
pause
exit /b %test_result%
