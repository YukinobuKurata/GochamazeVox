"""Graceful local server restart helper for GochamazeVox.

Spawns a short-lived detached helper subprocess that waits for the current Uvicorn
process to stop and release its TCP port, then launches a fresh Uvicorn server on
the same port and updates ``user-data/config/studio_server.pid`` so ``stop.ps1``
continues to manage the restarted server cleanly.
"""
from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path


def _is_port_available(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
            return True
        except OSError:
            return False


def _wait_for_port_release(host: str, port: int, timeout_sec: float = 15.0) -> bool:
    deadline = time.monotonic() + max(0.5, timeout_sec)
    while time.monotonic() < deadline:
        if _is_port_available(host, port):
            return True
        time.sleep(0.25)
    return _is_port_available(host, port)


def _detached_creationflags() -> int:
    if os.name != "nt":
        return 0
    return (
        getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        | getattr(subprocess, "DETACHED_PROCESS", 0)
        | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    )


def schedule_server_restart(
    *,
    port: int,
    backend_dir: Path,
    pid_file: Path,
    on_before_exit: Callable[[], None] | None = None,
    exit_delay_sec: float = 0.35,
    exit_fn: Callable[[int], None] | None = None,
) -> dict[str, int | str]:
    """Launch detached restart helper and schedule clean shutdown of the current process."""
    resolved_backend = backend_dir.expanduser().resolve()
    resolved_pid_file = pid_file.expanduser().resolve()
    helper_cmd = [
        sys.executable,
        "-X",
        "utf8",
        "-m",
        "app.services.restart_service",
        "--old-pid",
        str(os.getpid()),
        "--port",
        str(int(port)),
        "--backend-dir",
        str(resolved_backend),
        "--pid-file",
        str(resolved_pid_file),
    ]
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    subprocess.Popen(
        helper_cmd,
        cwd=str(resolved_backend),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        creationflags=_detached_creationflags(),
        shell=False,
    )

    def _delayed_shutdown() -> None:
        time.sleep(max(0.05, exit_delay_sec))
        if on_before_exit is not None:
            try:
                on_before_exit()
            except Exception:
                pass
        do_exit = exit_fn or os._exit
        do_exit(0)

    t = threading.Thread(target=_delayed_shutdown, name="studio-restart-exit", daemon=True)
    t.start()
    return {"status": "restarting", "port": int(port)}


def _run_helper(old_pid: int, port: int, backend_dir: Path, pid_file: Path) -> int:
    _ = old_pid
    # Give the old server a moment to flush its HTTP response and start shutting down
    time.sleep(0.5)
    _wait_for_port_release("127.0.0.1", port, timeout_sec=15.0)

    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "app.asgi:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(int(port)),
    ]
    proc = subprocess.Popen(
        cmd,
        cwd=str(backend_dir),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        creationflags=_detached_creationflags(),
        shell=False,
    )
    try:
        pid_file.parent.mkdir(parents=True, exist_ok=True)
        pid_file.write_text(f"{proc.pid}\n", encoding="ascii")
    except Exception:
        pass
    return 0


def _cli_main() -> int:
    parser = argparse.ArgumentParser(description="Restart GochamazeVox local server")
    parser.add_argument("--old-pid", type=int, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--backend-dir", required=True)
    parser.add_argument("--pid-file", required=True)
    args = parser.parse_args()
    return _run_helper(
        old_pid=args.old_pid,
        port=args.port,
        backend_dir=Path(args.backend_dir),
        pid_file=Path(args.pid_file),
    )


if __name__ == "__main__":
    raise SystemExit(_cli_main())
