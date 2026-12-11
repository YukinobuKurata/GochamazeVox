
# Shared setup, launcher, and diagnostic paths and tool discovery.
# 0.8 系（0.5.1〜0.8.5）のアプリのフォルダには必ずあり、0.9 には無いファイル（backend の V08_APP_MARKERS と同じ）。
$V08AppMarkers = @("backend\worker\irodori_worker.py", "backend\app\api\routers\dialogues.py")

function Test-V08AppFolder([string]$Folder) {
    foreach ($marker in $V08AppMarkers) {
        if (Test-Path -LiteralPath (Join-Path $Folder $marker) -PathType Leaf) { return $true }
    }
    return $false
}

function Assert-NotWithV08App([string]$RepoRoot) {
    # 0.8 のアプリのフォルダに上書きされた、または 0.8 のアプリのフォルダの中に置かれた 0.9 は、何も書く前に止まる
    # （backend の check_app_folder と同じ）。
    if (Test-V08AppFolder $RepoRoot) {
        throw "$RepoRoot には、GochamazeVox バージョン 0.8 のファイルが混ざっています（0.8 のアプリのフォルダに、0.9 を上書きで展開した時に起きます）。0.9 は、空の新しいフォルダに展開し直してください。0.8 のデータはそのまま残っています。 / $RepoRoot contains GochamazeVox 0.8 files (0.9 was extracted over a 0.8 app folder). Extract 0.9 again into a new, empty folder. Your 0.8 data is untouched."
    }
    $parent = Split-Path -Parent $RepoRoot
    if ($parent -and (Test-V08AppFolder $parent)) {
        throw "$RepoRoot は、GochamazeVox バージョン 0.8 のアプリのフォルダ（$parent）の中にあります。このままでは、0.8 のフォルダを消した時に、0.9 とそのデータも一緒に消えてしまいます。0.9 は、0.8 のフォルダの外（例：C:\Apps\GochamazeVox\app）に展開し直してください。 / $RepoRoot is inside a GochamazeVox 0.8 app folder ($parent). Deleting the 0.8 folder would also delete 0.9 and its data. Extract 0.9 outside the 0.8 folder (for example C:\Apps\GochamazeVox\app)."
    }
}

function Get-GochamazeVoxDataDir([string]$RepoRoot) {
    Assert-NotWithV08App $RepoRoot
    # 0.9 の環境変数。0.8 系の GOCHAMAZEVOX_DATA_DIR は読まない（データを混ぜないため）。
    # 既定は、アプリのフォルダの隣の user-data（GochamazeVox\app と GochamazeVox\user-data の形）。
    $configured = $env:GOCHAMAZEVOX_ITTS_V5_DATA_DIR
    if ($configured) {
        $dataDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($configured)
    } else {
        $dataDir = Join-Path (Split-Path -Parent $RepoRoot) "user-data"
    }
    # 0.8 も user-data を使っていた。0.8 のデータのフォルダなら、使わずに止まる（backend の check_not_v08_data と同じ）。
    if (Test-Path -LiteralPath (Join-Path $dataDir "database\irodori_studio.db") -PathType Leaf) {
        throw "$dataDir は GochamazeVox バージョン 0.8 のデータのフォルダです。0.9 はこのフォルダを使いません。アプリのフォルダを別の場所に置くか、0.8 のデータのフォルダの名前を変えてください。 / $dataDir is a GochamazeVox 0.8 data folder; 0.9 does not use it. Put the app folder somewhere else, or rename the 0.8 data folder."
    }
    return $dataDir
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
    $candidate = $matches | Sort-Object FullName | Select-Object -First 1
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

function Stop-StudioProcessTree([int]$ServerPid) {
    # The Windows venv launcher starts the real Python interpreter as a child.
    $taskkill = Join-Path $env:SystemRoot "System32\taskkill.exe"
    & $taskkill /PID $ServerPid /T /F
    if ($LASTEXITCODE -ne 0 -and (Get-Process -Id $ServerPid -ErrorAction SilentlyContinue)) {
        throw "GochamazeVox サーバー (PID=$ServerPid) を停止できませんでした。"
    }
}

# The app window's saved size (P-12): config\app_window.json written by the page
# (PUT /api/v1/system/app-window), or 1440x900 the first time. Sizes are CSS pixels.
function Get-StudioWindowSettings([string]$SettingsPath) {
    $result = @{ Width = 1440; Height = 900; Maximized = $false }
    try {
        if (Test-Path -LiteralPath $SettingsPath -PathType Leaf) {
            $saved = [IO.File]::ReadAllText($SettingsPath) | ConvertFrom-Json
            if ([int]$saved.width -ge 480 -and [int]$saved.height -ge 360) {
                $result.Width = [int]$saved.width
                $result.Height = [int]$saved.height
            }
            $result.Maximized = [bool]$saved.maximized
        }
    } catch {
        # A broken file falls back to the first-launch size.
    }
    return $result
}

# Size the app window at every launch (P-12). When Edge or Chrome is already running in the
# background, --window-size is ignored, so we find the new --app window and size it ourselves.
# To keep the moment it shows the old size short, we look for it every 50 ms and also accept
# the bare address title it has before the page sets "GochamazeVox" (Q-10b).
function Set-StudioWindowSize([string]$Title, [string]$AddressTitle, [hashtable]$Size, [int]$TimeoutSec = 15) {
    try {
        if (-not ("GochamazeVox.AppWindow2" -as [type])) {
            Add-Type -TypeDefinition @'
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
namespace GochamazeVox {
  public static class AppWindow2 {
    delegate bool EnumProc(IntPtr hwnd, IntPtr lParam);
    [StructLayout(LayoutKind.Sequential)] struct RECT { public int Left, Top, Right, Bottom; }
    [StructLayout(LayoutKind.Sequential)] struct MONITORINFO { public int cbSize; public RECT rcMonitor; public RECT rcWork; public uint dwFlags; }
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb, IntPtr lParam);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr hwnd, StringBuilder text, int max);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool IsZoomed(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr hwnd, int command);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint pid);
    [DllImport("user32.dll")] static extern IntPtr MonitorFromWindow(IntPtr hwnd, uint flags);
    [DllImport("user32.dll")] static extern bool GetMonitorInfo(IntPtr monitor, ref MONITORINFO info);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr hwnd, out RECT rect);
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr hwnd);
    [DllImport("user32.dll")] static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr hwnd, IntPtr after, int x, int y, int w, int h, uint flags);

    // A visible Edge or Chrome window whose title is exactly `title` or the bare address (before the page loads).
    public static IntPtr Find(string title, string address) {
      IntPtr found = IntPtr.Zero;
      EnumWindows((hwnd, lParam) => {
        if (!IsWindowVisible(hwnd)) return true;
        StringBuilder text = new StringBuilder(512);
        GetWindowText(hwnd, text, text.Capacity);
        string name = text.ToString();
        bool isAddress = address.Length > 0 && (name == address || name == address + "/" || name == "http://" + address + "/");
        if (name != title && !isAddress) return true;
        uint pid;
        GetWindowThreadProcessId(hwnd, out pid);
        try {
          string process = Process.GetProcessById((int)pid).ProcessName.ToLowerInvariant();
          if (process == "msedge" || process == "chrome") { found = hwnd; return false; }
        } catch (ArgumentException) { }
        return true;
      }, IntPtr.Zero);
      return found;
    }

    // width and height are CSS pixels; they are scaled for the window's monitor.
    public static string Apply(IntPtr hwnd, int width, int height, bool maximized) {
      if (maximized) { if (!IsZoomed(hwnd)) ShowWindow(hwnd, 3); return "maximized"; }  // SW_MAXIMIZE
      if (IsZoomed(hwnd)) ShowWindow(hwnd, 9);  // SW_RESTORE
      IntPtr previous = SetThreadDpiAwarenessContext(new IntPtr(-4));  // per-monitor aware v2
      try {
        MONITORINFO info = new MONITORINFO();
        info.cbSize = Marshal.SizeOf(typeof(MONITORINFO));
        if (!GetMonitorInfo(MonitorFromWindow(hwnd, 2), ref info)) return "failed";
        double scale = Math.Max(1u, GetDpiForWindow(hwnd)) / 96.0;
        int areaW = info.rcWork.Right - info.rcWork.Left, areaH = info.rcWork.Bottom - info.rcWork.Top;
        int w = Math.Min((int)Math.Round(width * scale), areaW), h = Math.Min((int)Math.Round(height * scale), areaH);
        RECT now;
        if (GetWindowRect(hwnd, out now) && Math.Abs((now.Right - now.Left) - w) <= 2 && Math.Abs((now.Bottom - now.Top) - h) <= 2) return "unchanged";
        int x = info.rcWork.Left + (areaW - w) / 2, y = info.rcWork.Top + (areaH - h) / 2;
        return SetWindowPos(hwnd, IntPtr.Zero, x, y, w, h, 0x0014) ? "resized" : "failed";  // NOZORDER | NOACTIVATE
      } finally {
        if (previous != IntPtr.Zero) SetThreadDpiAwarenessContext(previous);
      }
    }
  }
}
'@
        }
        $deadline = (Get-Date).AddSeconds($TimeoutSec)
        $hwnd = [IntPtr]::Zero
        while ((Get-Date) -lt $deadline) {
            $hwnd = [GochamazeVox.AppWindow2]::Find($Title, $AddressTitle)
            if ($hwnd -ne [IntPtr]::Zero) { break }
            Start-Sleep -Milliseconds 50
        }
        if ($hwnd -eq [IntPtr]::Zero) { return "not-found" }
        return [GochamazeVox.AppWindow2]::Apply($hwnd, $Size.Width, $Size.Height, $Size.Maximized)
    } catch {
        Write-Warning "アプリの窓の大きさを変えられませんでした：$($_.Exception.Message)"
    }
}
