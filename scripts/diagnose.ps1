#Requires -Version 5.1
param(
    [int]$Port = 8766
)
$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

$RepoRoot = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "runtime_tools.ps1")
$UserDataDir = Get-GochamazeVoxDataDir $RepoRoot
$BackendVenvPy = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"
$DbPath = Join-Path $UserDataDir "gochamazevox.sqlite3"
if (-not (Test-Path -LiteralPath $DbPath)) {
    # 0.9 の開発中の名前（起動すると新しい名前に変わる）
    $legacyDb = Join-Path $UserDataDir "gochamazevox-itts-v5.sqlite3"
    if (Test-Path -LiteralPath $legacyDb) { $DbPath = $legacyDb }
}

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " GochamazeVox 環境・データ整合性診断（読み取り専用）" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "リポジトリ    : $RepoRoot"
Write-Host "ユーザーデータ: $UserDataDir"
Write-Host ""

function Show-Status([string]$Label, [bool]$Ok, [string]$Detail) {
    if ($Ok) {
        Write-Host ("[OK]   {0,-24} : {1}" -f $Label, $Detail) -ForegroundColor Green
    } else {
        Write-Host ("[WARN] {0,-24} : {1}" -f $Label, $Detail) -ForegroundColor Yellow
    }
}

Show-InstallPathWarnings $RepoRoot
$setupLog = Join-Path $UserDataDir "logs\setup.log"
Show-Status "セットアップログ" (Test-Path -LiteralPath $setupLog -PathType Leaf) $setupLog

# 1. Core tools
$uv = Find-Uv
Show-Status "uv" ([bool]$uv) ($(if ($uv) { (& $uv --version 2>&1) -join " " } else { "未検出" }))

$distReady = Test-Path -LiteralPath (Join-Path $RepoRoot "frontend\dist\index.html") -PathType Leaf
if ($distReady) {
    Show-Status "Node.js" $true "不要（ビルド済み frontend/dist を利用中）"
    Show-Status "Corepack / pnpm" $true "不要（ビルド済み frontend/dist を利用中）"
} else {
    $node = Get-Command node.exe -CommandType Application -ErrorAction SilentlyContinue
    Show-Status "Node.js" ([bool]$node) ($(if ($node) { (& $node.Source -v 2>&1) -join " " } else { "未検出" }))
    $pnpmOk = [bool](Get-Command corepack -CommandType Application -ErrorAction SilentlyContinue)
    Show-Status "Corepack / pnpm" $pnpmOk ($(if ($pnpmOk) { "利用可能" } else { "未検出" }))
}

$venvHealth = Test-VenvPythonHealth $BackendVenvPy
$venvDetail = if ($venvHealth.Ok) {
    "Python $($venvHealth.Version)"
} elseif ($venvHealth.Exists) {
    "実行失敗（$($venvHealth.Detail)）。setup.bat で再構築してください"
} else {
    "未構築（start.bat で自動セットアップ）"
}
Show-Status "Backend .venv" $venvHealth.Ok $venvDetail
Show-Status "Frontend dist" $distReady ($(if ($distReady) { "ビルド済み" } else { "未ビルド" }))


# 2. GPU / VRAM
$nvsmi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if ($nvsmi) {
    $gpuInfo = (& nvidia-smi --query-gpu=name,memory.used,memory.total,driver_version --format=csv,noheader 2>&1) -join "; "
    Show-Status "NVIDIA GPU" $true $gpuInfo
} else {
    Show-Status "NVIDIA GPU" $false "nvidia-smi 未検出"
}

# 3. Irodori-TTS v5（フォルダ・環境の確認は段階2で、このアプリの「環境の確認」に作る。ここでは確認しない）

# 4. Port status
$listener = Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($listener) {
    $healthOk = $false
    $appVer = ""
    try {
        $resp = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/v1/health" -TimeoutSec 2
        if ($resp.status -eq "ok") {
            $healthOk = $true
            $appVer = "v$($resp.version)"
        }
    } catch {}
    if ($healthOk) {
        Show-Status "ポート $Port" $true "GochamazeVox 稼働中 ($appVer, PID=$($listener.OwningProcess))"
    } else {
        Show-Status "ポート $Port" $false "別プロセスが使用中 (PID=$($listener.OwningProcess))。-Port で別ポートを指定してください。"
    }
} else {
    Show-Status "ポート $Port" $true "空き（起動可能）"
}

# 5. Disk space & SQLite integrity
if (Test-Path $UserDataDir) {
    $driveRoot = [System.IO.Path]::GetPathRoot((Resolve-Path $UserDataDir).Path)
    $driveName = $driveRoot.TrimEnd(":\")
    $psDrive = Get-PSDrive -Name $driveName -ErrorAction SilentlyContinue
    if ($psDrive) {
        $freeGB = [math]::Round($psDrive.Free / 1GB, 2)
        Show-Status "空きディスク容量" ($freeGB -ge 1.0) "$freeGB GB 空き ($driveRoot)"
    }
}

if ((Get-Item -LiteralPath "$DbPath-wal" -ErrorAction SilentlyContinue).Length -gt 0) {
    Show-Status "SQLite DB" $false "使用中の更新ログがあります。stop.bat で停止してから再確認してください。"
} elseif ((Test-Path -LiteralPath $DbPath) -and $venvHealth.Ok) {
    $dbCheck = & $BackendVenvPy -c "import sqlite3, sys; from pathlib import Path; c=sqlite3.connect(Path(sys.argv[1]).resolve().as_uri() + '?mode=ro&immutable=1', uri=True); r=c.execute('PRAGMA integrity_check;').fetchall(); fk=c.execute('PRAGMA foreign_key_check;').fetchall(); ver=c.execute('PRAGMA user_version').fetchone()[0]; print(f'{r[0][0]}|fk={len(fk)}|schema=v{ver}')" $DbPath 2>&1
    $dbOk = ($dbCheck -match "^ok\|fk=0\|")
    $dbMb = [math]::Round((Get-Item $DbPath).Length / 1MB, 2)
    Show-Status "SQLite DB 整合性" $dbOk "$dbCheck ($dbMb MB)"
} else {
    Show-Status "SQLite DB" $false "DB が未作成、または Backend .venv が実行できないため確認を省略"
}

Write-Host ""
Write-Host "診断完了（データや Irodori-TTS の環境は一切変更していません）。" -ForegroundColor Cyan
