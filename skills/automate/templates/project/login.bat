@echo off
cd /d "%~dp0"
title __ENGINE_NAME__ - login
if not exist ".venv\Scripts\python.exe" call "%~dp0setup.bat" nopause
".venv\Scripts\python.exe" main.py login
pause
