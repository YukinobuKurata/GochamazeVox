@echo off
setlocal
title GochamazeVox
set "PSModulePath="
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
set "EC=%ERRORLEVEL%"
if not "%EC%"=="0" (
  echo.
  echo [ERROR] Failed to start GochamazeVox. Exit code: %EC%
  pause
  exit /b %EC%
)
endlocal
