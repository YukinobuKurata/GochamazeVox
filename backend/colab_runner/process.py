"""Keep each local CLI call and its launcher children in a separate Windows job."""
from __future__ import annotations

import os
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager

if os.name == "nt":
    import ctypes as ct
    from ctypes.wintypes import BOOL, DWORD, HANDLE, LONG

    CREATE_SUSPENDED = 0x00000004
    TH32CS_SNAPTHREAD = 0x00000004
    THREAD_SUSPEND_RESUME = 0x0002
    PROCESS_SET_QUOTA = 0x0100
    PROCESS_TERMINATE = 0x0001

    class ThreadEntry(ct.Structure):
        _fields_ = [("size", DWORD), ("usage", DWORD), ("tid", DWORD), ("pid", DWORD),
                    ("priority", LONG), ("delta", LONG), ("flags", DWORD)]

    kernel = ct.WinDLL("kernel32", use_last_error=True)
    for name, result, args in (
        ("CreateJobObjectW", HANDLE, [ct.c_void_p, ct.c_wchar_p]),
        ("AssignProcessToJobObject", BOOL, [HANDLE, HANDLE]),
        ("TerminateJobObject", BOOL, [HANDLE, DWORD]),
        ("CreateToolhelp32Snapshot", HANDLE, [DWORD, DWORD]),
        ("Thread32First", BOOL, [HANDLE, ct.POINTER(ThreadEntry)]),
        ("Thread32Next", BOOL, [HANDLE, ct.POINTER(ThreadEntry)]),
        ("OpenProcess", HANDLE, [DWORD, BOOL, DWORD]),
        ("OpenThread", HANDLE, [DWORD, BOOL, DWORD]),
        ("ResumeThread", DWORD, [HANDLE]),
        ("CloseHandle", BOOL, [HANDLE]),
    ):
        fn = getattr(kernel, name)
        fn.restype, fn.argtypes = result, args

    @contextmanager
    def _handle(value: int | None) -> Iterator[int]:
        if not value or value == HANDLE(-1).value:
            raise ct.WinError(ct.get_last_error())
        try:
            yield value
        finally:
            kernel.CloseHandle(value)

    def _attach_and_start(job: int, pid: int) -> None:
        # Assign before the launcher can spawn Python. Popen closes the primary
        # thread handle, so locate that thread while the new process is suspended.
        with _handle(kernel.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, pid)) as process:
            if not kernel.AssignProcessToJobObject(job, process):
                raise ct.WinError(ct.get_last_error())
        with _handle(kernel.CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)) as snapshot:
            entry = ThreadEntry(ct.sizeof(ThreadEntry))
            found = kernel.Thread32First(snapshot, ct.byref(entry))
            while found:
                if entry.pid == pid:
                    with _handle(kernel.OpenThread(THREAD_SUSPEND_RESUME, False, entry.tid)) as thread:
                        if kernel.ResumeThread(thread) == 0xFFFFFFFF:
                            raise ct.WinError(ct.get_last_error())
                    return
                found = kernel.Thread32Next(snapshot, ct.byref(entry))
        raise OSError("Could not start the Colab CLI thread")


@contextmanager
def cli_process(argv: list[str], env: dict[str, str], *, stream: bool = False) -> Iterator[subprocess.Popen[str]]:
    """On timeout, abort or early stream close, stop only this call's process tree."""
    with subprocess.Popen(
        argv, env=env, shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT if stream else subprocess.PIPE, text=True, encoding="utf-8",
        errors="replace", creationflags=CREATE_SUSPENDED if os.name == "nt" else 0,
    ) as proc:
        try:
            if os.name == "nt":
                with _handle(kernel.CreateJobObjectW(None, None)) as job:
                    _attach_and_start(job, proc.pid)
                    try:
                        yield proc
                    except BaseException:
                        if not kernel.TerminateJobObject(job, 1):
                            raise ct.WinError(ct.get_last_error()) from None
                        raise
            else:
                yield proc
        finally:
            # Also reap a suspended process on a setup failure.
            if proc.poll() is None:
                proc.kill()
            proc.wait()
