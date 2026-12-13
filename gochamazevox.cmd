@echo off
setlocal
if not exist "%~dp0backend\.venv\Scripts\python.exe" (
  echo GochamazeVox is not set up. Check the separate data folder instructions in docs/CLI.md. 1>&2
  echo {"error":"setup_required","hint":"See docs/CLI.md before running start.bat."}
  exit /b 2
)
pushd "%~dp0backend" || exit /b 2
".venv\Scripts\python.exe" -B -X utf8 -m app.cli %*
set "gv_exit=%errorlevel%"
popd
exit /b %gv_exit%
