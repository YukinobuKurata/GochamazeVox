"""Windows native File Explorer / Folder picker helper.

Invoked as an isolated subprocess (`python -m app.services.native_dialog ...`)
so tkinter/COM runs cleanly on its own main thread without blocking or conflicting
with FastAPI/Uvicorn worker threads.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

VALID_KINDS = frozenset(
    {
        "audio",
        "audio_multi",
        "speaker_inversion",
        "lora",
        "image",
        "model",
        "any",
        "directory",
        "open_json",
        "save_json",
        "open_csv",
        "save_csv",
        "open_zip",
    }
)

FILETYPES_BY_KIND: dict[str, list[tuple[str, str]]] = {
    "audio": [
        ("音声ファイル", "*.wav *.flac *.mp3 *.m4a *.ogg *.opus"),
        ("WAV ファイル", "*.wav"),
        ("すべてのファイル", "*.*"),
    ],
    "audio_multi": [
        ("音声ファイル", "*.wav *.flac *.mp3 *.m4a *.ogg *.opus"),
        ("WAV ファイル", "*.wav"),
        ("すべてのファイル", "*.*"),
    ],
    "speaker_inversion": [
        ("Speaker Inversion (*.speaker.safetensors)", "*.speaker.safetensors"),
        ("Safetensors (*.safetensors)", "*.safetensors"),
        ("すべてのファイル", "*.*"),
    ],
    "image": [
        ("画像ファイル", "*.png *.jpg *.jpeg *.webp"),
        ("すべてのファイル", "*.*"),
    ],
    "model": [
        ("モデルファイル", "*.safetensors *.pt *.pth"),
        ("すべてのファイル", "*.*"),
    ],
    "open_json": [
        ("Irodori JSON ファイル (*.json)", "*.json"),
        ("すべてのファイル", "*.*"),
    ],
    "save_json": [
        ("Irodori JSON ファイル (*.json)", "*.json"),
        ("すべてのファイル", "*.*"),
    ],
    "open_csv": [
        ("CSV / TSV ファイル (*.csv *.tsv *.txt)", "*.csv *.tsv *.txt"),
        ("CSV ファイル (*.csv)", "*.csv"),
        ("TSV ファイル (*.tsv)", "*.tsv"),
        ("すべてのファイル", "*.*"),
    ],
    "save_csv": [
        ("CSV ファイル (*.csv)", "*.csv"),
        ("すべてのファイル", "*.*"),
    ],
    "open_zip": [
        ("バックアップ ZIP ファイル (*.zip)", "*.zip"),
        ("すべてのファイル", "*.*"),
    ],
    "any": [("すべてのファイル", "*.*")],
}


def _run_dialog_in_process(
    kind: str,
    title: str,
    initial_dir: str | None,
    initial_file: str | None = None,
) -> dict[str, Any]:
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        root.lift()
        root.focus_force()
    except Exception:
        pass

    init_dir = None
    if initial_dir:
        p = Path(initial_dir).expanduser()
        if p.is_file():
            init_dir = str(p.parent)
        elif p.is_dir():
            init_dir = str(p)

    paths: list[str] = []
    try:
        if kind in {"lora", "directory"}:
            chosen = filedialog.askdirectory(
                parent=root,
                title=title or "フォルダを選択",
                initialdir=init_dir,
                mustexist=True,
            )
            if chosen:
                paths = [str(Path(chosen).resolve())]
        elif kind == "audio_multi":
            chosen_tuple = filedialog.askopenfilenames(
                parent=root,
                title=title or "音声ファイルを選択（複数可）",
                initialdir=init_dir,
                filetypes=FILETYPES_BY_KIND["audio_multi"],
            )
            if chosen_tuple:
                paths = [str(Path(c).resolve()) for c in chosen_tuple]
        elif kind == "save_json":
            chosen = filedialog.asksaveasfilename(
                parent=root,
                title=title or "JSON ファイルを保存",
                initialdir=init_dir,
                initialfile=initial_file or "export.json",
                defaultextension=".json",
                filetypes=FILETYPES_BY_KIND["save_json"],
            )
            if chosen:
                paths = [str(Path(chosen).resolve())]
        elif kind == "save_csv":
            chosen = filedialog.asksaveasfilename(
                parent=root,
                title=title or "CSV ファイルを保存",
                initialdir=init_dir,
                initialfile=initial_file or "script_export.csv",
                defaultextension=".csv",
                filetypes=FILETYPES_BY_KIND["save_csv"],
            )
            if chosen:
                paths = [str(Path(chosen).resolve())]
        else:
            chosen = filedialog.askopenfilename(
                parent=root,
                title=title or "ファイルを選択",
                initialdir=init_dir,
                filetypes=FILETYPES_BY_KIND.get(kind, FILETYPES_BY_KIND["any"]),
            )
            if chosen:
                paths = [str(Path(chosen).resolve())]
    finally:
        root.destroy()

    return {"cancelled": len(paths) == 0, "paths": paths}


def _select_file_via_win32_shell(target: Path) -> bool:
    """Open Windows Explorer and highlight *target* using SHOpenFolderAndSelectItems.

    Passes ``(parent_pidl, 1, [child_pidl], 0)`` rather than ``cidl=0`` so Windows 11's
    tabbed Explorer reliably selects and focuses the target file even for long Japanese
    file names or already-open folders.
    """
    ole32 = ctypes.windll.ole32
    shell32 = ctypes.windll.shell32

    coinit_apartmentthreaded = 0x2
    ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    ole32.CoInitializeEx.restype = ctypes.c_long
    ole32.CoUninitialize.argtypes = []
    ole32.CoUninitialize.restype = None

    shell32.ILCreateFromPathW.argtypes = [ctypes.c_wchar_p]
    shell32.ILCreateFromPathW.restype = ctypes.c_void_p
    shell32.ILFindLastID.argtypes = [ctypes.c_void_p]
    shell32.ILFindLastID.restype = ctypes.c_void_p
    shell32.SHOpenFolderAndSelectItems.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_ulong,
    ]
    shell32.SHOpenFolderAndSelectItems.restype = ctypes.c_long
    shell32.ILFree.argtypes = [ctypes.c_void_p]
    shell32.ILFree.restype = None

    hr_init = int(ole32.CoInitializeEx(None, coinit_apartmentthreaded))
    # S_OK (0) or S_FALSE (1) means we must balance with CoUninitialize().
    # RPC_E_CHANGED_MODE (-2147417850) means COM is already initialized on this thread.
    should_uninit = hr_init in (0, 1)
    parent_pidl = None
    full_pidl = None
    try:
        parent_pidl = shell32.ILCreateFromPathW(str(target.parent))
        full_pidl = shell32.ILCreateFromPathW(str(target))
        if not parent_pidl or not full_pidl:
            return False
        child_pidl = shell32.ILFindLastID(full_pidl)
        if not child_pidl:
            return False
        apidl = (ctypes.c_void_p * 1)(child_pidl)
        hr = int(shell32.SHOpenFolderAndSelectItems(parent_pidl, 1, apidl, 0))
        return hr >= 0
    finally:
        if full_pidl:
            shell32.ILFree(full_pidl)
        if parent_pidl:
            shell32.ILFree(parent_pidl)
        if should_uninit:
            ole32.CoUninitialize()


def _list_explorer_hwnds() -> set[int]:
    """Return currently visible Windows File Explorer (``CabinetWClass``) window handles."""
    if os.name != "nt":
        return set()
    user32 = ctypes.windll.user32
    user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
    user32.IsWindowVisible.restype = ctypes.c_int
    user32.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    enum_proc_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    found: set[int] = set()

    def _callback(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        cls_buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls_buf, 64)
        if cls_buf.value == "CabinetWClass":
            found.add(int(hwnd))
        return True

    user32.EnumWindows(enum_proc_type(_callback), 0)
    return found


def _title_matches_folder_name(title: str, folder_name: str) -> bool:
    """Strict folder-name match against an Explorer window title (no loose substring hits)."""
    t = title.strip().lower()
    n = folder_name.strip().lower()
    if not t or not n:
        return False
    return (
        t == n
        or t.startswith(f"{n} - ")
        or t.startswith(f"{n} 他")
        or t.startswith(f"{n} and ")
    )


def _find_explorer_hwnd_by_exact_path(target_dir: Path) -> int | None:
    """Query Shell.Application COM windows to find the Explorer HWND showing *target_dir*."""
    if os.name != "nt":
        return None
    normalized_target = os.path.normcase(str(target_dir.expanduser().resolve())).rstrip("\\/")
    ps_script = (
        "$shell = New-Object -ComObject Shell.Application; "
        "$out = @(); "
        "foreach ($w in $shell.Windows()) { "
        "  try { "
        "    $p = $w.Document.Folder.Self.Path; "
        "    if ($p) { $out += [PSCustomObject]@{ hwnd = [int64]$w.HWND; path = [string]$p } } "
        "  } catch {} "
        "}; "
        "$out | ConvertTo-Json -Compress"
    )
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=2.5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            shell=False,
            check=False,
        )
    except Exception:
        return None
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    try:
        parsed = json.loads(proc.stdout.strip())
    except Exception:
        return None
    items = parsed if isinstance(parsed, list) else [parsed]
    for item in items:
        if not isinstance(item, dict):
            continue
        raw_path = str(item.get("path") or "").strip()
        hwnd = item.get("hwnd")
        if not raw_path or not isinstance(hwnd, int):
            continue
        try:
            cand = os.path.normcase(str(Path(raw_path).resolve())).rstrip("\\/")
        except Exception:
            cand = os.path.normcase(raw_path).rstrip("\\/")
        if cand == normalized_target:
            return hwnd
    return None


def _raise_hwnd_to_front(hwnd: int) -> None:
    """Restore if minimized and toggle TOPMOST -> NOTOPMOST to raise above the browser."""
    user32 = ctypes.windll.user32
    hwnd_topmost = ctypes.c_void_p(-1)
    hwnd_notopmost = ctypes.c_void_p(-2)
    swp_flags = 0x0001 | 0x0002 | 0x0040  # SWP_NOSIZE | SWP_NOMOVE | SWP_SHOWWINDOW
    sw_restore = 9

    user32.IsIconic.argtypes = [ctypes.c_void_p]
    user32.IsIconic.restype = ctypes.c_int
    user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
    user32.ShowWindow.restype = ctypes.c_int
    user32.SetWindowPos.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
    ]
    user32.SetWindowPos.restype = ctypes.c_int
    user32.BringWindowToTop.argtypes = [ctypes.c_void_p]
    user32.BringWindowToTop.restype = ctypes.c_int
    user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
    user32.SetForegroundWindow.restype = ctypes.c_int

    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, sw_restore)
    user32.SetWindowPos(hwnd, hwnd_topmost, 0, 0, 0, 0, swp_flags)
    user32.SetWindowPos(hwnd, hwnd_notopmost, 0, 0, 0, 0, swp_flags)
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)


def _find_explorer_hwnd_by_strict_title(folder_name: str) -> int | None:
    """Fallback: find a visible CabinetWClass window whose title strictly matches *folder_name*."""
    if os.name != "nt" or not folder_name:
        return None
    user32 = ctypes.windll.user32
    user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
    user32.IsWindowVisible.restype = ctypes.c_int
    user32.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    user32.GetWindowTextLengthW.argtypes = [ctypes.c_void_p]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    enum_proc_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    matched: list[int] = []

    def _callback(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        cls_buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls_buf, 64)
        if cls_buf.value != "CabinetWClass":
            return True
        title_len = user32.GetWindowTextLengthW(hwnd)
        if title_len <= 0:
            return True
        title_buf = ctypes.create_unicode_buffer(title_len + 1)
        user32.GetWindowTextW(hwnd, title_buf, title_len + 1)
        if _title_matches_folder_name(title_buf.value, folder_name):
            matched.append(int(hwnd))
            return False
        return True

    user32.EnumWindows(enum_proc_type(_callback), 0)
    return matched[0] if matched else None


def _bring_explorer_window_to_front(
    target_dir: Path,
    *,
    before_hwnds: set[int] | None = None,
    retries: int = 8,
    delay_sec: float = 0.06,
) -> bool:
    """Bring the Explorer window showing *target_dir* above the browser.

    1. Prefer any newly created ``CabinetWClass`` window not present in *before_hwnds*.
    2. Otherwise match by exact folder path via ``Shell.Application`` so identically
       named folders (e.g. ``user-data/projects`` vs ``user-data/exports/projects``)
       never collide.
    3. Fall back to strict folder-name title matching if COM inspection returns nothing.
    """
    if os.name != "nt":
        return False

    known_before = set(before_hwnds or ())
    for attempt in range(max(1, retries)):
        if attempt > 0:
            time.sleep(delay_sec)
        current_hwnds = _list_explorer_hwnds()
        new_hwnds = current_hwnds - known_before
        if new_hwnds:
            _raise_hwnd_to_front(next(iter(new_hwnds)))
            return True
        exact_hwnd = _find_explorer_hwnd_by_exact_path(target_dir)
        if exact_hwnd:
            _raise_hwnd_to_front(exact_hwnd)
            return True
        if attempt >= 2:
            strict_hwnd = _find_explorer_hwnd_by_strict_title(target_dir.name)
            if strict_hwnd:
                _raise_hwnd_to_front(strict_hwnd)
                return True
    return False


def reveal_in_explorer(target: Path) -> None:
    """Open *target* in Windows File Explorer, focusing the file when *target* is a file."""
    if os.name != "nt":
        return
    resolved = target.expanduser().resolve()
    target_dir = resolved.parent if resolved.is_file() else resolved
    before_hwnds = _list_explorer_hwnds()
    try:
        ctypes.windll.user32.AllowSetForegroundWindow(0xFFFFFFFF)
    except Exception:
        pass
    if resolved.is_file():
        opened_via_shell = False
        try:
            opened_via_shell = _select_file_via_win32_shell(resolved)
        except Exception:
            opened_via_shell = False
        if not opened_via_shell:
            # Fallback: pass raw command line so CreateProcess preserves /select,"<path>"
            subprocess.Popen(f'explorer.exe /select,"{resolved}"', shell=False)
    else:
        subprocess.Popen(["explorer.exe", str(resolved)], shell=False)
    try:
        _bring_explorer_window_to_front(target_dir, before_hwnds=before_hwnds)
    except Exception:
        pass


def open_native_picker(
    *,
    kind: str,
    title: str = "",
    initial_dir: str | None = None,
    initial_file: str | None = None,
    timeout_sec: float = 300.0,
) -> dict[str, Any]:
    """Launch native OS file/folder picker in a short-lived isolated subprocess."""
    if kind not in VALID_KINDS:
        raise ValueError(f"Unsupported picker kind: {kind}")
    cmd = [
        sys.executable,
        "-X",
        "utf8",
        "-m",
        "app.services.native_dialog",
        "--kind",
        kind,
        "--title",
        title,
    ]
    if initial_dir:
        cmd.extend(["--initial-dir", initial_dir])
    if initial_file:
        cmd.extend(["--initial-file", initial_file])

    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_sec,
        shell=False,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.strip() or f"exit code {proc.returncode}"
        raise RuntimeError(f"Windows ファイル選択ダイアログの起動に失敗しました: {err}")
    stdout = proc.stdout.strip()
    if not stdout:
        return {"cancelled": True, "paths": []}
    return json.loads(stdout.splitlines()[-1])


def _cli_main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kind", required=True)
    parser.add_argument("--title", default="")
    parser.add_argument("--initial-dir", default=None)
    parser.add_argument("--initial-file", default=None)
    args = parser.parse_args()
    result = _run_dialog_in_process(args.kind, args.title, args.initial_dir, args.initial_file)
    sys.stdout.write(json.dumps(result, ensure_ascii=True) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli_main())
