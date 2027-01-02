@echo off
title FreiRad
chcp 65001 >nul
"%~dp0runtime\python.exe" -X utf8 "%~dp0scripts\start.py" --installed --preferred-trainer "KICKR CORE 809F"
pause
