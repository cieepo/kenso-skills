@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" call "%~dp0setup.bat" nopause
".venv\Scripts\python.exe" main.py status
pause
