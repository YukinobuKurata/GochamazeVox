@echo off
setlocal
title GochamazeVox - Diagnose
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0diagnose.ps1" %*
echo.
pause
endlocal
