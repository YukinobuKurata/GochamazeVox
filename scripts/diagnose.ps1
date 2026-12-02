#Requires -Version 5.1
param(
    [int]$Port = 8765
)
$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$UserDataDir = Join-Path (Split-Path -Parent $RepoRoot) "user-data"
$BackendVenvPy = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"
$DbPath = Join-Path $UserDataDir "database\irodori_studio.db"
$LocalDefaultsPath = Join-Path $UserDataDir "config\local_defaults.json"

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

# 1. Core tools
$uvCmd = Get-Command uv -ErrorAction SilentlyContinue
Show-Status "uv" ([bool]$uvCmd) ($(if ($uvCmd) { (& uv --version 2>&1) -join " " } else { "未検出" }))

$nodeCmd = Get-Command node -ErrorAction SilentlyContinue
Show-Status "Node.js" ([bool]$nodeCmd) ($(if ($nodeCmd) { (& node -v 2>&1) -join " " } else { "未検出" }))

$pnpmOk = [bool](Get-Command corepack -ErrorAction SilentlyContinue)
Show-Status "corepack / pnpm" $pnpmOk ($(if ($pnpmOk) { "利用可能" } else { "未検出" }))

$ffCmd = Get-Command ffmpeg -ErrorAction SilentlyContinue
$ffVer = if ($ffCmd) { ((& ffmpeg -version 2>&1) | Select-Object -First 1) } else { "未検出" }
Show-Status "FFmpeg" ([bool]$ffCmd) $ffVer

Show-Status "Backend .venv" (Test-Path $BackendVenvPy) ($(if (Test-Path $BackendVenvPy) { (& $BackendVenvPy --version 2>&1) -join " " } else { "未構築（scripts\setup.bat を実行）" }))
Show-Status "Frontend dist" (Test-Path (Join-Path $RepoRoot "frontend\dist\index.html")) ($(if (Test-Path (Join-Path $RepoRoot "frontend\dist\index.html")) { "ビルド済み" } else { "未ビルド" }))

# 2. GPU / VRAM
$nvsmi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if ($nvsmi) {
    $gpuInfo = (& nvidia-smi --query-gpu=name,memory.used,memory.total,driver_version --format=csv,noheader 2>&1) -join "; "
    Show-Status "NVIDIA GPU" $true $gpuInfo
} else {
    Show-Status "NVIDIA GPU" $false "nvidia-smi 未検出"
}

# 3. Existing Irodori-TTS (read-only check via local_defaults.json)
if (Test-Path $LocalDefaultsPath) {
    try {
        $cfg = Get-Content $LocalDefaultsPath -Raw -Encoding UTF8 | ConvertFrom-Json
        $ttsDir = [string]$cfg.irodori_tts_dir
        $ttsPy = [string]$cfg.irodori_python_path
        Show-Status "Irodori-TTS フォルダ" ([bool]($ttsDir -and (Test-Path $ttsDir))) ($ttsDir)
        Show-Status "Irodori-TTS Python" ([bool]($ttsPy -and (Test-Path $ttsPy))) ($ttsPy)
    } catch {
        Show-Status "local_defaults.json" $false "JSON 読み込み失敗: $_"
    }
} else {
    Show-Status "local_defaults.json" $false "未設定（設定画面からパス指定可）"
}

# 4. Port status
$listener = Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($listener) {
    $healthOk = $false
    $appVer = ""
    try {
        $resp = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/v1/system/health" -TimeoutSec 2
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

if ((Test-Path $DbPath) -and (Test-Path $BackendVenvPy)) {
    $dbCheck = & $BackendVenvPy -c "import sqlite3, sys; c=sqlite3.connect(sys.argv[1]); r=c.execute('PRAGMA integrity_check;').fetchall(); fk=c.execute('PRAGMA foreign_key_check;').fetchall(); ver=c.execute('SELECT MAX(version) FROM schema_migrations').fetchone()[0]; print(f'{r[0][0]}|fk={len(fk)}|schema=v{ver}')" $DbPath 2>&1
    $dbOk = ($dbCheck -match "^ok\|fk=0\|")
    $dbMb = [math]::Round((Get-Item $DbPath).Length / 1MB, 2)
    Show-Status "SQLite DB 整合性" $dbOk "$dbCheck ($dbMb MB)"
} else {
    Show-Status "SQLite DB" $false "DB または Backend .venv が未作成"
}

Write-Host ""
Write-Host "診断完了（既存ファイルや Irodori-TTS 環境は一切変更していません）。" -ForegroundColor Cyan
