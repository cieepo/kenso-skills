@echo off
setlocal
cd /d "%~dp0"
title __ENGINE_NAME__
if not exist ".venv\Scripts\python.exe" call "%~dp0setup.bat" nopause
".venv\Scripts\python.exe" main.py %*
set "CODE=%ERRORLEVEL%"
if "%~1"=="" (
  echo.
  if "%CODE%"=="2" echo   The engine needs you ^(login / verification^). See the message above.
  pause
)
exit /b %CODE%
