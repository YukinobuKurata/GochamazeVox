
#Requires -Version 5.1
param(
    [ValidateRange(1, 65535)][int]$Port = 8766,
    [switch]$NoBrowser,
    [switch]$Background,
    [switch]$Browser,
    [switch]$NoAutoSetup
)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
. (Join-Path $PSScriptRoot "runtime_tools.ps1")

$RepoRoot = Split-Path -Parent $PSScriptRoot
Assert-ExtractedInstall $RepoRoot
$UserDataDir = Get-GochamazeVoxDataDir $RepoRoot
$PidFile = Join-Path $UserDataDir "run\server.pid"
$Url = "http://127.0.0.1:$Port"
$BackendDir = Join-Path $RepoRoot "backend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"

function Open-Studio {
    if ($NoBrowser) { return }
    if (-not $Browser) {
        # P-12: open with the user's own browser profile. A separate profile made Edge sign in
        # to the Windows account and turn on sync, so instead we size the window ourselves.
        $windowSize = Get-StudioWindowSettings (Join-Path $UserDataDir "config\app_window.json")
        $browserInstalls = [ordered]@{
            "msedge.exe" = "Microsoft\Edge\Application\msedge.exe"
            "chrome.exe" = "Google\Chrome\Application\chrome.exe"
        }
        foreach ($name in $browserInstalls.Keys) {
            $command = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
            $paths = @(
                if ($command) { $command.Source }
                foreach ($base in @(${env:ProgramFiles(x86)}, $env:ProgramFiles, $env:LOCALAPPDATA)) {
                    if ($base) { Join-Path $base $browserInstalls[$name] }
                }
            )
            foreach ($path in $paths) {
                if (Test-Path -LiteralPath $path -PathType Leaf) {
                    try {
                        $browserArgs = @("--app=$Url")
                        # If this browser is not running yet, it takes the size hint and opens at the
                        # right size from the start; if it is running, Set-StudioWindowSize fixes it.
                        if (-not (Get-Process -Name ([IO.Path]::GetFileNameWithoutExtension($name)) -ErrorAction SilentlyContinue)) {
                            if ($windowSize.Maximized) { $browserArgs += "--start-maximized" }
                            else { $browserArgs += "--window-size=$($windowSize.Width),$($windowSize.Height)" }
                        }
                        Start-Process -FilePath $path -ArgumentList $browserArgs
                        Set-StudioWindowSize "GochamazeVox" ($Url -replace '^https?://', '') $windowSize | Out-Null
                        return
                    } catch {
                        Write-Warning "$name でアプリウィンドウを開けませんでした。"
                    }
                }
            }
        }
    }
    try { Start-Process $Url } catch { Write-Warning "ブラウザーで $Url を開いてください。" }
}

function Test-StudioHealth {
    try {
        $resp = Invoke-RestMethod -Uri "$Url/api/v1/health" -TimeoutSec 2
        return ($resp.status -eq "ok" -and [bool]$resp.app_name)
    } catch {
        return $false
    }
}

# Serialize launch attempts for this installation, including first-time setup.
$sha = [Security.Cryptography.SHA256]::Create()
try {
    $key = [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($RepoRoot.ToUpperInvariant())))
} finally {
    $sha.Dispose()
}
$launchLock = [Threading.Mutex]::new($false, "Local\GochamazeVox-$key")
$ownsLock = $false
try {
    try { $ownsLock = $launchLock.WaitOne(0) }
    catch [Threading.AbandonedMutexException] { $ownsLock = $true }
    if (-not $ownsLock) {
        Write-Host "GochamazeVox のセットアップまたは起動が進行中です。"
        return
    }

    if (Test-StudioHealth) {
        Write-Host "GochamazeVox はすでに起動しています（$Url）。"
        Open-Studio
        return
    }
    $listener = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() |
        Where-Object { $_.Port -eq $Port -and $_.Address.ToString() -in @("127.0.0.1", "0.0.0.0", "::") } |
        Select-Object -First 1
    if ($listener) {
        throw "ポート $Port は別のアプリケーションが使用中です。start.bat -Port 8767 のように別ポートを指定してください。"
    }


    $venvHealth = Test-VenvPythonHealth $VenvPython
    $firstRun = -not $venvHealth.Exists
    $venvBroken = $venvHealth.Exists -and -not $venvHealth.Ok
    $distMissing = -not (Test-Path -LiteralPath (Join-Path $RepoRoot "frontend\dist\index.html") -PathType Leaf)
    $currentHash = (Get-FileHash -LiteralPath (Join-Path $BackendDir "uv.lock") -Algorithm SHA256).Hash
    $hashPath = Join-Path $BackendDir ".venv\.uv_lock.sha256"
    $savedHash = if (Test-Path -LiteralPath $hashPath -PathType Leaf) {
        [IO.File]::ReadAllText($hashPath).Trim()
    }
    if ($firstRun -or $venvBroken -or $distMissing -or $savedHash -ne $currentHash) {
        if ($NoAutoSetup) {
            if ($venvBroken) {
                throw "Python 仮想環境が起動できません。setup.bat で再構築するか、diagnose.bat で状態を確認してください。"
            }
            throw "セットアップが必要です。setup.bat を実行してください。"
        }
        if ($firstRun) {
            Write-Host "初回セットアップを自動実行します。"
        } elseif ($venvBroken) {
            Write-Host "Python 仮想環境が起動できないため再構築します。"
        } else {
            Write-Host "更新されたファイルに合わせてセットアップを実行します。"
        }
        $devMode = Test-Path -LiteralPath (Join-Path $BackendDir ".venv\.dev_mode") -PathType Leaf
        # Before the marker existed, setup installed the dev extra by default.
        if (-not $savedHash -and (Test-Path -LiteralPath (Join-Path $BackendDir ".venv\Scripts\pytest.exe") -PathType Leaf)) {
            $devMode = $true
        }
        $setupOptions = @{
            Dev = $devMode
            BackendOnly = (-not $firstRun -and -not $distMissing)
            NonInteractive = [bool]$Background
            NoShortcutPrompt = (-not $firstRun -or [bool]$NoBrowser)
        }
        & (Join-Path $PSScriptRoot "setup.ps1") @setupOptions
    }

    Write-Host "=== GochamazeVox を起動しています ($Url) ===" -ForegroundColor Cyan
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $PidFile) | Out-Null
    $processOptions = @{
        FilePath = $VenvPython
        ArgumentList = @("-m", "uvicorn", "app.asgi:app", "--host", "127.0.0.1", "--port", "$Port")
        WorkingDirectory = $BackendDir
        PassThru = $true
    }
    if ($Background) { $processOptions.WindowStyle = "Hidden" }
    else { $processOptions.NoNewWindow = $true }
    $proc = Start-Process @processOptions
    try {
        Set-Content -LiteralPath $PidFile -Value $proc.Id -Encoding Ascii
        $ready = $false
        for ($i = 0; $i -lt 40 -and -not $proc.HasExited; $i++) {
            Start-Sleep -Milliseconds 500
            if (Test-StudioHealth) { $ready = -not $proc.HasExited; break }
        }
        if (-not $ready) {
            throw "サーバーを起動できませんでした。$UserDataDir\logs\backend.log を確認してください。"
        }
    } catch {
        if (-not $proc.HasExited) {
            Stop-StudioProcessTree $proc.Id
        }
        Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue
        throw
    }
} finally {
    if ($ownsLock) { $launchLock.ReleaseMutex() }
    $launchLock.Dispose()
}

Write-Host "URL: $Url" -ForegroundColor Green
Open-Studio
if (-not $Background) {
    Write-Host "このウィンドウを閉じるか Ctrl+C でサーバーを終了します。" -ForegroundColor Yellow
    try {
        $proc.WaitForExit()
        if ($proc.ExitCode -ne 0) {
            throw "サーバーが異常終了しました（終了コード $($proc.ExitCode)）。$UserDataDir\logs\backend.log を確認してください。"
        }
    } finally {
        if ((Get-Content -LiteralPath $PidFile -ErrorAction SilentlyContinue) -eq $proc.Id) {
            Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue
        }
    }
}
