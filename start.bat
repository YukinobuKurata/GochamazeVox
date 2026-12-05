@echo off
setlocal
if not exist "%~dp0scripts\start.ps1" goto extract_zip
set "PSModulePath="
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1" %*
set "EC=%ERRORLEVEL%"
if not "%EC%"=="0" pause
exit /b %EC%

:extract_zip
chcp 65001 >nul
echo ZIP を右クリック → すべて展開してから実行してください。
pause
exit /b 1
