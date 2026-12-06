
#Requires -Version 5.1
param(
    [switch]$Dev,
    [switch]$Mcp,
    [switch]$RebuildFrontend,
    [switch]$SkipFfmpeg,
    [switch]$NonInteractive,
    [switch]$NoShortcutPrompt,
    [switch]$CheckOnly,
    [switch]$BackendOnly
)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
. (Join-Path $PSScriptRoot "runtime_tools.ps1")

$RepoRoot = Split-Path -Parent $PSScriptRoot
$UserDataDir = Get-GochamazeVoxDataDir $RepoRoot
$LogFile = Join-Path $UserDataDir "logs\setup.log"

function Invoke-SetupCommand([string]$Executable, [string[]]$Arguments) {
    # Windows PowerShell treats native stderr as error records when redirected.
    $ErrorActionPreference = "Continue"
    $PSNativeCommandUseErrorActionPreference = $false
    & $Executable @Arguments 2>&1 | ForEach-Object { Write-Host $_ }
}

function Install-WinGetPackage([string]$PackageId) {
    $winget = Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $winget) { return $false }
    try {
        $options = @()
        if ($NonInteractive) { $options += "--disable-interactivity" }
        Invoke-SetupCommand $winget.Source (@("install", "--id", $PackageId, "--exact", "--source", "winget", "--accept-source-agreements", "--accept-package-agreements") + $options)
        if ($LASTEXITCODE -eq 0) { return $true }
        Write-Warning "WinGet: $PackageId の導入に失敗しました（終了コード $LASTEXITCODE）。"
    } catch {
        Write-Warning "WinGet: $($_.Exception.Message)"
    }
    return $false
}

$logging = $false
try {
    Assert-ExtractedInstall $RepoRoot
    if (-not $CheckOnly) {
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $LogFile) | Out-Null
        Start-Transcript -LiteralPath $LogFile -Append | Out-Null
        $logging = $true
    }

    Write-Host "=== GochamazeVox セットアップ ===" -ForegroundColor Cyan
    Show-InstallPathWarnings $RepoRoot
    $buildFrontend = -not $BackendOnly -and ($Dev -or $RebuildFrontend -or
        -not (Test-Path -LiteralPath (Join-Path $RepoRoot "frontend\dist\index.html") -PathType Leaf))
    if ($buildFrontend) {
        $node = Get-Command node.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        $corepack = Get-Command corepack -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $node -or -not $corepack) {
            throw "フロントエンドのビルドに Node.js と Corepack が必要です。配布版を使う場合は公式 Releases から Windows 用 ZIP をダウンロードして、すべて展開してください。"
        }
        Write-Host "Node.js / Corepack を使用してフロントエンドをビルドします。"
    } elseif (-not $BackendOnly) {
        Write-Host "ビルド済み frontend/dist を使用（Node.js / Corepack 不要）"
    }

    $uv = Find-Uv
    $ffmpeg = Find-Ffmpeg $UserDataDir
    if ($CheckOnly) {
        Write-Host "uv: $(if ($uv) { $uv } else { '未検出（セットアップ時に WinGet で導入を試みます）' })"
        Write-Host "FFmpeg: $(if ($ffmpeg) { $ffmpeg } else { '未検出（音声加工用・任意）' })"
        Write-Host "WinGet: $(if (Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue) { '利用可能' } else { '未検出' })"
        return
    }

    if (-not $uv) {
        Write-Host "WinGet で uv をインストールしています..."
        $null = Install-WinGetPackage "astral-sh.uv"
        $uv = Find-Uv
    }
    if (-not $uv) {
        throw "uv が見つかりません。https://docs.astral.sh/uv/getting-started/installation/ の Windows 向け手順で uv を入れ、start.bat を開き直してください。"
    }

    $backendDir = Join-Path $RepoRoot "backend"
    foreach ($directory in @($backendDir, (Join-Path $backendDir ".venv"))) {
        $item = Get-Item -LiteralPath $directory -Force -ErrorAction SilentlyContinue
        if ($item -and ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "別の Python 環境の変更を防ぐため、リンクされた backend または .venv にはセットアップできません。"
        }
    }
    $installMcp = [bool]$Mcp -or (-not $Dev -and (Test-BackendMcpInstalled $backendDir))
    $venvDir = Join-Path $backendDir ".venv"
    $venvPython = Join-Path $venvDir "Scripts\python.exe"
    $venvHealth = Test-VenvPythonHealth $venvPython
    $rebuildVenv = (Test-Path -LiteralPath $venvDir -PathType Container) -and -not $venvHealth.Ok

    Push-Location $backendDir
    $previousVenv = $env:UV_PROJECT_ENVIRONMENT
    try {
        $env:UV_PROJECT_ENVIRONMENT = $venvDir
        $lockHash = (Get-FileHash -LiteralPath "uv.lock" -Algorithm SHA256).Hash
        $options = if ($Dev) { @("--extra", "dev") }
        elseif ($installMcp) { @("--no-dev", "--extra", "mcp") }
        else { @("--no-dev") }
        Write-Host "Python 3.12 とバックエンドの依存関係を準備しています..."
        if (Test-Path -LiteralPath ".venv\.uv_lock.sha256") {
            Remove-Item -LiteralPath ".venv\.uv_lock.sha256"
        }
        if ($rebuildVenv) {
            Write-Host "Python 仮想環境を再構築しています..."
            Invoke-SetupCommand $uv @("venv", "--python", "3.12", "--clear", $venvDir)
            if ($LASTEXITCODE -ne 0) { throw "Python 仮想環境の再構築に失敗しました（uv の終了コード $LASTEXITCODE）。" }
        }
        Invoke-SetupCommand $uv (@("sync", "--python", "3.12", "--locked") + $options)
        if ($LASTEXITCODE -ne 0) { throw "Python 環境の準備に失敗しました（uv の終了コード $LASTEXITCODE）。" }
        if ($Dev) {
            Set-Content -LiteralPath ".venv\.dev_mode" -Value "dev" -Encoding Ascii
        } elseif (Test-Path -LiteralPath ".venv\.dev_mode") {
            Remove-Item -LiteralPath ".venv\.dev_mode"
        }
        if (-not $Dev -and $installMcp) {
            Set-Content -LiteralPath ".venv\.mcp_mode" -Value "mcp" -Encoding Ascii
        } elseif (Test-Path -LiteralPath ".venv\.mcp_mode") {
            Remove-Item -LiteralPath ".venv\.mcp_mode"
        }
        Set-Content -LiteralPath ".venv\.uv_lock.sha256" -Value $lockHash -Encoding Ascii
    } catch {
        # The old markers may have been cleared. Keep the requested extra for the next attempt.
        if ($rebuildVenv -and (Test-Path -LiteralPath $venvDir -PathType Container)) {
            if ($Dev) {
                Set-Content -LiteralPath ".venv\.dev_mode" -Value "dev" -Encoding Ascii -ErrorAction SilentlyContinue
            } elseif ($installMcp) {
                Set-Content -LiteralPath ".venv\.mcp_mode" -Value "mcp" -Encoding Ascii -ErrorAction SilentlyContinue
            }
        }
        throw
    } finally {
        $env:UV_PROJECT_ENVIRONMENT = $previousVenv
        Pop-Location
    }

    if ($buildFrontend) {
        Push-Location $RepoRoot
        try {
            Invoke-SetupCommand $corepack.Source @("pnpm", "install", "--frozen-lockfile")
            if ($LASTEXITCODE -ne 0) { throw "フロントエンドの依存関係を準備できませんでした。" }
            Invoke-SetupCommand $corepack.Source @("pnpm", "build:frontend")
            if ($LASTEXITCODE -ne 0) { throw "フロントエンドのビルドに失敗しました。" }
        } finally {
            Pop-Location
        }
    }

    if (-not $ffmpeg -and -not $SkipFfmpeg) {
        Write-Host "WinGet で FFmpeg をインストールしています..."
        $null = Install-WinGetPackage "Gyan.FFmpeg.Essentials"
        if (-not (Find-Ffmpeg $UserDataDir)) {
            Write-Warning "FFmpeg がなくても音声生成は利用できます。話速や音量の加工には、https://www.gyan.dev/ffmpeg/builds/ から release essentials ZIP を取得して展開し、bin フォルダーを PATH に追加してください。詳しくは docs\ja\TROUBLESHOOTING.md を参照してください。"
        }
    }

    if (-not ($NonInteractive -or $NoShortcutPrompt)) {
        try {
            $reply = Read-Host "デスクトップに GochamazeVox の起動ショートカットを作成しますか？ [Y/n]"
            if ($reply -match '^\s*(y(es)?|はい)?\s*$') {
                $desktop = [Environment]::GetFolderPath("DesktopDirectory")
                $shortcutPath = Join-Path $desktop "GochamazeVox.lnk"
                if (Test-Path -LiteralPath $shortcutPath) {
                    Write-Host "既存の GochamazeVox ショートカットを保持しました。"
                } else {
                    $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($shortcutPath)
                    $shortcut.TargetPath = Join-Path $RepoRoot "start.bat"
                    $shortcut.WorkingDirectory = $RepoRoot
                    $shortcut.Save()
                }
            }
        } catch {
            Write-Warning "ショートカットを作成できませんでした。フォルダーの start.bat から起動できます。"
        }
    }
    Write-Host "セットアップが完了しました。フォルダーの start.bat から起動できます。" -ForegroundColor Green
} catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    if ($logging) {
        Write-Host "ログ: $LogFile"
        Write-Host "エラーの内容とインターネット接続を確認してから、start.bat を開き直してください。"
    }
    throw
} finally {
    if ($logging) { Stop-Transcript | Out-Null }
}
