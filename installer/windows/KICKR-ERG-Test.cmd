@echo off
title FreiRad ERG-Test
chcp 65001 >nul
"%~dp0runtime\python.exe" -X utf8 "%~dp0scripts\kickr_lab\erg_test.py" %*
pause
