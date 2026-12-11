"""Windows file and folder pickers (docs/ARCHITECTURE.md chapter 6: POST /files/choose).

Runs a short PowerShell script with the Windows Forms dialogs. The script is fixed text; the
choices arrive as environment variables, never spliced into the script.
"""
from __future__ import annotations

import base64
import os
import re
import subprocess

FILTERS = {
    "script": "台本 (*.xlsx;*.ods;*.csv)|*.xlsx;*.xlsm;*.ods;*.csv|すべてのファイル (*.*)|*.*",
    "json": "JSON (*.json)|*.json|すべてのファイル (*.*)|*.*",
    "csv": "CSV (*.csv)|*.csv|すべてのファイル (*.*)|*.*",
    "xlsx": "Excel (*.xlsx)|*.xlsx|すべてのファイル (*.*)|*.*",
    "zip": "ZIP (*.zip)|*.zip",
    "any": "すべてのファイル (*.*)|*.*",
}
_BAD_DEFAULT_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_SCRIPT = r"""
# Do NOT switch the console to UTF-8 here: then Windows shows the dialog's toolbar, buttons and side
# pane in English (Q-12b, R-22). The chosen path comes back as Base64 of its UTF-8 bytes instead.
function Out-Path([string]$p) { Write-Output ('B64:' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($p))) }
Add-Type -AssemblyName System.Windows.Forms
# Show the dialogs in the app's language (Q-12b): the shell dialogs follow the thread's UI language.
Add-Type -Namespace GvLang -Name Native -MemberDefinition @"
[DllImport("kernel32.dll")] public static extern ushort SetThreadUILanguage(ushort lang);
[DllImport("kernel32.dll", CharSet = CharSet.Unicode)] public static extern bool SetProcessPreferredUILanguages(uint flags, string langs, out uint count);
"@
if ($env:GV_LANG -eq 'en') { $tag = 'en-US'; $lcid = 0x0409 } else { $tag = 'ja-JP'; $lcid = 0x0411 }
$n = [uint32]0
[void][GvLang.Native]::SetProcessPreferredUILanguages(0x8, "$tag`0`0", [ref]$n)
[void][GvLang.Native]::SetThreadUILanguage($lcid)
[System.Threading.Thread]::CurrentThread.CurrentUICulture = [System.Globalization.CultureInfo]::new($tag)
$owner = New-Object System.Windows.Forms.Form
$owner.TopMost = $true
$owner.ShowInTaskbar = $false
if ($env:GV_KIND -eq 'folder') {
  # The Explorer-style folder picker (IFileOpenDialog with FOS_PICKFOLDERS): it has an address bar,
  # so a path can be pasted. The old FolderBrowserDialog is only a tree (Q-12 R-11).
  Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
[ComImport, Guid("DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7")] class GvFileOpenDialog {}
[ComImport, Guid("42f85136-db7e-439c-85f1-e4075d135fc8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IGvFileDialog {
  [PreserveSig] int Show(IntPtr parent);
  void SetFileTypes(uint c, IntPtr f); void SetFileTypeIndex(uint i); void GetFileTypeIndex(out uint i);
  void Advise(IntPtr e, out uint c); void Unadvise(uint c);
  void SetOptions(uint o); void GetOptions(out uint o);
  void SetDefaultFolder(IGvShellItem i); void SetFolder(IGvShellItem i); void GetFolder(out IGvShellItem i);
  void GetCurrentSelection(out IGvShellItem i);
  void SetFileName([MarshalAs(UnmanagedType.LPWStr)] string n); void GetFileName([MarshalAs(UnmanagedType.LPWStr)] out string n);
  void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string t); void SetOkButtonLabel([MarshalAs(UnmanagedType.LPWStr)] string t);
  void SetFileNameLabel([MarshalAs(UnmanagedType.LPWStr)] string l); void GetResult(out IGvShellItem i);
}
[ComImport, Guid("43826D1E-E718-42EE-BC55-A1E261C37BFE"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IGvShellItem {
  void BindToHandler(IntPtr p, ref Guid b, ref Guid r, out IntPtr v); void GetParent(out IGvShellItem i);
  void GetDisplayName(uint s, [MarshalAs(UnmanagedType.LPWStr)] out string n);
}
public static class GvFolderPicker {
  [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
  static extern void SHCreateItemFromParsingName(string path, IntPtr pbc, ref Guid riid, out IGvShellItem item);
  public static string Pick(IntPtr owner, string start, string title, string ok) {
    var d = (IGvFileDialog)new GvFileOpenDialog();
    uint o; d.GetOptions(out o); d.SetOptions(o | 0x20u | 0x40u);
    if (!String.IsNullOrEmpty(title)) d.SetTitle(title);
    if (!String.IsNullOrEmpty(ok)) d.SetOkButtonLabel(ok);
    if (!String.IsNullOrEmpty(start)) {
      try { var g = typeof(IGvShellItem).GUID; IGvShellItem s; SHCreateItemFromParsingName(start, IntPtr.Zero, ref g, out s); d.SetFolder(s); } catch {}
    }
    if (d.Show(owner) != 0) return null;
    IGvShellItem r; d.GetResult(out r); string p; r.GetDisplayName(0x80058000u, out p); return p;
  }
}
"@
  if ($env:GV_DRY_RUN) { Write-Output 'compiled'; exit 0 }
  $picked = [GvFolderPicker]::Pick($owner.Handle, $env:GV_START, $env:GV_TITLE, $env:GV_OK)
  if ($picked) { Out-Path $picked }
} elseif ($env:GV_KIND -eq 'save') {
  $d = New-Object System.Windows.Forms.SaveFileDialog
  $d.Filter = $env:GV_FILTER
  $d.OverwritePrompt = $false
  $d.AddExtension = $true
  if ($env:GV_START) { $d.InitialDirectory = $env:GV_START }
  if ($env:GV_DEFAULT_NAME) { $d.FileName = $env:GV_DEFAULT_NAME }
  if ($d.ShowDialog($owner) -eq 'OK') { Out-Path $d.FileName }
} else {
  $d = New-Object System.Windows.Forms.OpenFileDialog
  $d.Filter = $env:GV_FILTER
  if ($env:GV_START) { $d.InitialDirectory = $env:GV_START }
  if ($d.ShowDialog($owner) -eq 'OK') { Out-Path $d.FileName }
}
"""


def _start_dir(start: str) -> str:
    """The folder the dialog opens in. A file path opens the folder that holds it (Q-12b)."""
    if not start:
        return ""
    if os.path.isdir(start):
        return start
    parent = os.path.dirname(start)
    return parent if parent and os.path.isdir(parent) else ""


def choose(
    kind: str, filter_name: str = "any", timeout: float = 300.0, *, default_name: str = "", start: str = "",
    lang: str = "ja",
) -> str | None:
    if os.name != "nt":
        raise OSError("unsupported platform")
    safe_default = _BAD_DEFAULT_CHARS.sub("_", default_name.strip()).strip(" .")[:120] if default_name else ""
    gv_kind = kind if kind in ("folder", "save") else "file"
    env = {
        **os.environ,
        "GV_KIND": gv_kind,
        "GV_FILTER": FILTERS.get(filter_name, FILTERS["any"]),
        "GV_DEFAULT_NAME": safe_default,
        "GV_START": _start_dir(start),
        "GV_LANG": "en" if lang == "en" else "ja",
        "GV_TITLE": "Choose a folder" if lang == "en" else "フォルダーを選択",
        "GV_OK": "Select folder" if lang == "en" else "このフォルダーを選択",
    }
    result = subprocess.run(  # noqa: S603 - fixed program and arguments, shell=False
        ["powershell.exe", "-NoProfile", "-STA", "-NonInteractive", "-Command", _SCRIPT],  # noqa: S607
        capture_output=True, text=True, encoding="ascii", errors="replace", env=env, timeout=timeout, shell=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    for line in reversed(result.stdout.splitlines()):
        if line.startswith("B64:"):
            return base64.b64decode(line[4:].strip()).decode("utf-8") or None
    return None
