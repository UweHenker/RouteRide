@echo off
chcp 65001 >nul
"%~dp0runtime\python.exe" -X utf8 "%~dp0scripts\start.py" --installed --choose-trainer
pause
