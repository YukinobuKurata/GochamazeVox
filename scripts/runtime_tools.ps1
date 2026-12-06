
# Shared setup, launcher, and diagnostic paths and tool discovery.
function Get-GochamazeVoxDataDir([string]$RepoRoot) {
    $configured = $env:GOCHAMAZEVOX_DATA_DIR
    if (-not $configured) { $configured = $env:IRODORI_STUDIO_DATA_DIR }
    if ($configured) {
        return $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($configured)
    }
    return Join-Path (Split-Path -Parent $RepoRoot) "user-data"
}

function Assert-ExtractedInstall([string]$RepoRoot) {
    $tempRoot = [IO.Path]::GetTempPath().TrimEnd('\', '/') + '\'
    if ($RepoRoot.StartsWith($tempRoot, [StringComparison]::OrdinalIgnoreCase) -and
        $RepoRoot.Substring($tempRoot.Length) -match '^(Temp|7z|Rar|wz|Compressed)') {
        throw "ZIP を右クリック → すべて展開してから実行してください。"
    }
}

function Show-InstallPathWarnings([string]$RepoRoot) {
    if ($RepoRoot -match 'OneDrive') {
        Write-Warning "OneDrive の同期中は仮想環境やデータベース（SQLite）で問題が起きることがあります。C:\Tools\GochamazeVox など、同期対象外のフォルダーをおすすめします。"
    }
    if ($RepoRoot.Length -gt 150) {
        Write-Warning "展開先のパスが長いため、セットアップに失敗する場合は C:\Tools\GochamazeVox など短いパスに展開してください。"
    }
}

function Find-WinGetExecutable([string]$FileName, [string]$PackagePattern) {
    if (-not $env:LOCALAPPDATA) { return }
    $wingetRoot = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet"
    $link = Join-Path $wingetRoot "Links\$FileName"
    if (Test-Path -LiteralPath $link -PathType Leaf) { return $link }
    $packages = Join-Path $wingetRoot "Packages"
    if (-not (Test-Path -LiteralPath $packages -PathType Container)) { return }
    $matches = Get-ChildItem -LiteralPath $packages -Directory -Filter $PackagePattern |
        ForEach-Object { Get-ChildItem -LiteralPath $_.FullName -File -Filter $FileName -Recurse }
    $candidate = $matches | Where-Object { $FileName -ne "ffmpeg.exe" -or $_.Directory.Name -eq "bin" } |
        Sort-Object FullName | Select-Object -First 1
    if ($candidate) { return $candidate.FullName }
}

function Find-Uv {
    $command = Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command) { return $command.Source }
    if ($env:USERPROFILE) {
        $localUv = Join-Path $env:USERPROFILE ".local\bin\uv.exe"
        if (Test-Path -LiteralPath $localUv -PathType Leaf) { return $localUv }
    }
    Find-WinGetExecutable "uv.exe" "astral-sh.uv*"
}

function Test-VenvPythonHealth([string]$VenvPython) {
    $result = [pscustomobject]@{
        Exists = (Test-Path -LiteralPath $VenvPython -PathType Leaf)
        Ok = $false
        Version = ""
        Detail = ""
    }
    if (-not $result.Exists) { return $result }

    # Keep stderr available without treating it as a terminating error in PowerShell 5.1.
    $ErrorActionPreference = "Continue"
    $PSNativeCommandUseErrorActionPreference = $false
    try {
        $output = & $VenvPython -c "import sys; print('.'.join(map(str, sys.version_info[:3])))" 2>&1
        $version = $output | Where-Object { $_ -is [string] -and $_ -match '^\d+\.\d+\.\d+$' } |
            Select-Object -First 1
        if ($LASTEXITCODE -eq 0 -and $version) {
            $result.Ok = $true
            $result.Version = $version
        } else {
            $result.Detail = ($output -join " ").Trim()
            if (-not $result.Detail) { $result.Detail = "終了コード: $LASTEXITCODE" }
        }
    } catch {
        $result.Detail = $_.Exception.Message
    }
    return $result
}

function Test-BackendMcpInstalled([string]$BackendDir) {
    $venvDir = Join-Path $BackendDir ".venv"
    $sitePackages = Join-Path $venvDir "Lib\site-packages"
    if ((Test-Path -LiteralPath (Join-Path $venvDir ".mcp_mode") -PathType Leaf) -or
        (Test-Path -LiteralPath (Join-Path $sitePackages "mcp\__init__.py") -PathType Leaf)) {
        return $true
    }
    if (-not (Test-Path -LiteralPath $sitePackages -PathType Container)) { return $false }
    # The gochamazevox-mcp launcher exists even when the optional package is absent.
    $metadata = Get-ChildItem -LiteralPath $sitePackages -Directory -Filter "mcp-*.dist-info" |
        Select-Object -First 1
    return ($null -ne $metadata)
}

function Find-Ffmpeg([string]$UserDataDir) {
    $candidates = @(
        $env:GOCHAMAZEVOX_FFMPEG_PATH
        (Join-Path $UserDataDir "tools\ffmpeg\bin\ffmpeg.exe")
        (Join-Path $UserDataDir "tools\ffmpeg\ffmpeg.exe")
    )
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf)) {
            return (Get-Item -LiteralPath $candidate).FullName
        }
    }
    $command = Get-Command ffmpeg.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command) { return $command.Source }
    Find-WinGetExecutable "ffmpeg.exe" "Gyan.FFmpeg*"
}

function Stop-StudioProcessTree([int]$ServerPid) {
    # The Windows venv launcher starts the real Python interpreter as a child.
    $taskkill = Join-Path $env:SystemRoot "System32\taskkill.exe"
    & $taskkill /PID $ServerPid /T /F
    if ($LASTEXITCODE -ne 0 -and (Get-Process -Id $ServerPid -ErrorAction SilentlyContinue)) {
        throw "GochamazeVox サーバー (PID=$ServerPid) を停止できませんでした。"
    }
}
