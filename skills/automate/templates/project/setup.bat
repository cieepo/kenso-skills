@echo off
setlocal
cd /d "%~dp0"
title __ENGINE_NAME__ - setup
echo.
echo   Setting up __ENGINE_NAME__ (one time, takes 1-3 minutes)...
echo.
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY ( where python >nul 2>nul && set "PY=python" )
if not defined PY (
  echo   Python is not installed.
  echo   Install it with:  winget install Python.Python.3.12
  echo   or from https://www.python.org/downloads/  ^(tick "Add python.exe to PATH"^)
  echo   Then double-click setup.bat again.
  pause
  exit /b 3
)
if not exist ".venv\Scripts\python.exe" (
  %PY% -m venv .venv || ( echo   Could not create the virtual environment. & pause & exit /b 3 )
)
".venv\Scripts\python.exe" -m pip install --upgrade pip -q
".venv\Scripts\python.exe" -m pip install -r requirements.txt -q || ( echo   Installing packages failed - check your internet connection. & pause & exit /b 3 )
findstr /i "playwright" requirements.txt >nul && ".venv\Scripts\python.exe" -m playwright install chromium
if not exist ".env" if exist ".env.example" copy ".env.example" ".env" >nul
".venv\Scripts\python.exe" main.py doctor
echo.
echo   Setup finished.
if "%~1"=="" pause
exit /b 0
