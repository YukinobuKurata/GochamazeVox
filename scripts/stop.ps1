#Requires -Version 5.1
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "runtime_tools.ps1")
$UserDataDir = Get-GochamazeVoxDataDir $RepoRoot
$PidFile = Join-Path $UserDataDir "config\studio_server.pid"

if (-not (Test-Path $PidFile)) {
    Write-Host "起動中の GochamazeVox プロセス記録が見つかりませんでした。" -ForegroundColor Yellow
    exit 0
}

$ServerPid = 0
if (-not [int]::TryParse([IO.File]::ReadAllText($PidFile).Trim(), [ref]$ServerPid) -or $ServerPid -le 0) {
    throw "GochamazeVox の起動記録が正しくありません。"
}
$proc = Get-Process -Id $ServerPid -ErrorAction SilentlyContinue
if ($proc) {
    $expectedPython = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"
    if ($proc.Path -ne $expectedPython) {
        throw "PID=$ServerPid はこのフォルダーの GochamazeVox プロセスと一致しません。起動に使用したフォルダーから stop.bat を実行してください。"
    }
    Write-Host "GochamazeVox サーバー (PID=$ServerPid) を終了しています..." -ForegroundColor Cyan
    Stop-StudioProcessTree $ServerPid
    Write-Host "停止しました。（ユーザー別途起動の外部サーバーは停止しません）" -ForegroundColor Green
} else {
    Write-Host "PID=$ServerPid のプロセスはすでに終了しています。" -ForegroundColor Yellow
}
Remove-Item -Force -ErrorAction SilentlyContinue $PidFile
