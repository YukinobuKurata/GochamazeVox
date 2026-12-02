#Requires -Version 5.1
param(
    [int]$Port = 8765,
    [switch]$NoBrowser,
    [switch]$Background
)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$UserDataDir = Join-Path (Split-Path -Parent $RepoRoot) "user-data"
$PidFile = Join-Path $UserDataDir "config\studio_server.pid"
$Url = "http://127.0.0.1:$Port"

# 二重起動・ポート競合チェック
$existing = Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($existing) {
    $isStudio = $false
    try {
        $resp = Invoke-RestMethod -Uri "$Url/api/v1/system/health" -TimeoutSec 2
        if ($resp.status -eq "ok" -and $resp.app_name) {
            $isStudio = $true
        }
    } catch {}
    if ($isStudio) {
        Write-Host "GochamazeVox はすでにポート $Port で起動中です（PID=$($existing.OwningProcess)）。ブラウザで $Url を開きます。" -ForegroundColor Yellow
        if (-not $NoBrowser) { Start-Process $Url }
        exit 0
    } else {
        $procInfo = Get-Process -Id $existing.OwningProcess -ErrorAction SilentlyContinue
        $procName = if ($procInfo) { $procInfo.ProcessName } else { "不明なプロセス" }
        Write-Error "ポート $Port は別のアプリケーション（$procName / PID=$($existing.OwningProcess)）が使用中です。該当アプリを終了するか、.\scripts\start.ps1 -Port 8766 のように別ポートを指定して起動してください。"
        exit 1
    }
}

$DistIndex = Join-Path $RepoRoot "frontend\dist\index.html"
if (-not (Test-Path $DistIndex)) {
    Write-Host "フロントエンドのビルドが見つかりません。初回ビルドを実行します..." -ForegroundColor Yellow
    Push-Location $RepoRoot
    try { corepack pnpm build:frontend } finally { Pop-Location }
}

New-Item -ItemType Directory -Force -Path (Split-Path -Parent $PidFile) | Out-Null

$BackendDir = Join-Path $RepoRoot "backend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Error "バックエンド環境が見つかりません。先に scripts\setup.bat を実行してください。"
}

Write-Host "=== GochamazeVox を起動しています ($Url) ===" -ForegroundColor Cyan

if ($Background) {
    $proc = Start-Process -FilePath $VenvPython `
        -ArgumentList @("-m", "uvicorn", "app.asgi:app", "--host", "127.0.0.1", "--port", "$Port") `
        -WorkingDirectory $BackendDir `
        -PassThru
    Set-Content -Path $PidFile -Value $proc.Id -Encoding ascii
    $ready = $false
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Milliseconds 500
        try {
            $resp = Invoke-RestMethod -Uri "$Url/api/v1/system/health" -TimeoutSec 2
            if ($resp.status -eq "ok") { $ready = $true; break }
        } catch {}
    }
    if (-not $ready) {
        Write-Error "サーバーの起動確認がタイムアウトしました。$UserDataDir\logs\backend.log を確認してください。"
    }
    Write-Host "バックグラウンド起動しました (PID=$($proc.Id)): $Url" -ForegroundColor Green
    if (-not $NoBrowser) { Start-Process $Url }
    exit 0
}

# フォアグラウンド起動（コンソールウィンドウを開いたまま稼働・閉じると安全終了）
if (-not $NoBrowser) {
    Start-Job -ScriptBlock {
        param($TargetUrl)
        for ($i = 0; $i -lt 40; $i++) {
            Start-Sleep -Milliseconds 500
            try {
                $r = Invoke-RestMethod -Uri "$TargetUrl/api/v1/system/health" -TimeoutSec 2
                if ($r.status -eq "ok") {
                    Start-Process $TargetUrl
                    break
                }
            } catch {}
        }
    } -ArgumentList $Url | Out-Null
}

Write-Host "URL: $Url" -ForegroundColor Green
Write-Host "このウィンドウを閉じるか Ctrl+C でサーバーを終了します。" -ForegroundColor Yellow
Write-Host ""

Push-Location $BackendDir
try {
    $proc = Start-Process -FilePath $VenvPython `
        -ArgumentList @("-m", "uvicorn", "app.asgi:app", "--host", "127.0.0.1", "--port", "$Port") `
        -WorkingDirectory $BackendDir `
        -NoNewWindow `
        -PassThru
    Set-Content -Path $PidFile -Value $proc.Id -Encoding ascii
    $proc.WaitForExit()
    if ($proc.ExitCode -ne 0) {
        Write-Error "サーバーが異常終了しました (ExitCode=$($proc.ExitCode))。$UserDataDir\logs\backend.log を確認してください。"
    }
} finally {
    Pop-Location
    Remove-Item -Force -ErrorAction SilentlyContinue $PidFile
}