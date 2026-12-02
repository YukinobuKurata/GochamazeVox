@echo off
setlocal
title GochamazeVox Setup
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" %*
set "EC=%ERRORLEVEL%"
if not "%EC%"=="0" (
  echo.
  echo [ERROR] Setup failed. Exit code: %EC%
)
pause
exit /b %EC%
