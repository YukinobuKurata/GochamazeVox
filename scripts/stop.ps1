#Requires -Version 5.1
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$UserDataDir = Join-Path (Split-Path -Parent $RepoRoot) "user-data"
$PidFile = Join-Path $UserDataDir "config\studio_server.pid"

if (-not (Test-Path $PidFile)) {
    Write-Host "起動中の GochamazeVox プロセス記録が見つかりませんでした。" -ForegroundColor Yellow
    exit 0
}

$ServerPid = [int](Get-Content $PidFile -Raw).Trim()
$proc = Get-Process -Id $ServerPid -ErrorAction SilentlyContinue
if ($proc) {
    Write-Host "GochamazeVox サーバー (PID=$ServerPid) を安全に終了しています..." -ForegroundColor Cyan
    Stop-Process -Id $ServerPid -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 1
    Write-Host "停止しました。（ユーザー別途起動の外部サーバーは停止しません）" -ForegroundColor Green
} else {
    Write-Host "PID=$ServerPid のプロセスはすでに終了しています。" -ForegroundColor Yellow
}
Remove-Item -Force -ErrorAction SilentlyContinue $PidFile
