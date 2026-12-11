"""Thin wrapper around the official Google Colab CLI (``google-colab-cli``, tested 0.8.0).

The CLI is not officially supported on Windows; it worked in the trials (docs/RESEARCH.md R-4,
R-6). Known habits handled here (the same as the author's earlier relay tool):
- without a login it waits for an authorization code on stdin -> stdin is closed, so it fails
  fast instead of hanging; the user logs in once in a console window (``open_login_console``);
- ``colab exec`` gives up after 30 s without output -> always ``--timeout 0`` (or a given one);
- a failure on the remote side can still exit 0 -> scripts end with a sentinel line;
- remote scripts are ASCII only (the CLI reads them with the OS locale).
"""
from __future__ import annotations

import os
import queue
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SENTINEL = "__GV_EXEC_OK__"
SESSION_PREFIX = "gochamazevox-"
TESTED_CLI_VERSION = "0.8.0"
_NOISE = ("new version of Colab CLI", "colab update", "To silence this check", "pip install --upgrade google-colab-cli")
_TRANSIENT = ("Service Unavailable", "503", "412", "Precondition", "429", "Too Many Requests", "timed out", "Temporarily")
_LOGIN = ("authorization code", "Enter the", "Please visit this URL", "auth_uri", "Not authenticated")


class ColabError(Exception):
    """A CLI call failed. ``code``: colab_cli_missing / colab_login_required / colab_gpu_unavailable /
    colab_failed. ``transient``: worth trying again later (GPU busy, network)."""

    def __init__(self, code: str, detail: str = "", *, transient: bool = False) -> None:
        super().__init__(f"{code}: {detail[-300:]}")
        self.code = code
        self.detail = detail[-2000:]
        self.transient = transient


@dataclass
class Usage:
    balance: float | None
    rate_per_hour: float | None
    assignments: int | None


def find_cli(configured: str = "") -> Path | None:
    """The ``colab`` executable: the setting, then PATH, then uv's tool folder."""
    candidates: list[str | Path] = []
    if configured.strip():
        candidates.append(Path(configured.strip().strip('"')))
    found = shutil.which("colab")
    if found:
        candidates.append(Path(found))
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    candidates += [home / ".local" / "bin" / "colab.exe", home / ".local" / "bin" / "colab"]
    for c in candidates:
        path = Path(c)
        if path.is_file():
            return path
    return None


def has_sentinel(text: str) -> bool:
    """The script printed the end marker as a line of its own. (An error traceback can quote the
    script's source, which contains the marker inside the settings, so a substring is not enough.)"""
    return any(line.strip() == SENTINEL for line in text.splitlines())


def _clean(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if not any(n in line for n in _NOISE)).strip()


def _kill_tree(proc: subprocess.Popen[str]) -> None:
    """End the CLI and anything it started (on Windows the ``colab.exe`` launcher starts Python)."""
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, shell=False, check=False)  # noqa: S603, S607
    if proc.poll() is None:
        proc.kill()


class ColabCli:
    def __init__(self, binary: Path, *, runner: Callable[..., subprocess.CompletedProcess[str]] | None = None) -> None:
        self.binary = binary
        self._custom_run = runner
        # Checked about twice a second while a call runs: when it says so, the call is ended at
        # once and ``colab_aborted`` is raised (the user canceled or switched to this PC, G-1).
        self.abort: Callable[[], bool] | None = None

    def _env(self) -> dict[str, str]:
        env = dict(os.environ)
        env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "NO_COLOR": "1"})
        return env

    def _aborted(self) -> bool:
        return bool(self.abort and self.abort())

    def _run(self, argv: list[str], timeout: float) -> tuple[int, str]:
        if self._custom_run is not None:  # tests
            done = self._custom_run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                    timeout=timeout, stdin=subprocess.DEVNULL, env=self._env(), shell=False)
            return done.returncode, (done.stdout or "") + "\n" + (done.stderr or "")
        proc = subprocess.Popen(  # noqa: S603
            argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True,
            encoding="utf-8", errors="replace", env=self._env(), shell=False,
        )
        deadline = time.monotonic() + timeout
        while True:
            try:
                out, err = proc.communicate(timeout=0.5)
                return proc.returncode, (out or "") + "\n" + (err or "")
            except subprocess.TimeoutExpired:
                if self._aborted() or time.monotonic() >= deadline:
                    aborted = self._aborted()
                    _kill_tree(proc)
                    proc.communicate()
                    if aborted:
                        raise ColabError("colab_aborted", f"stopped: {argv[1:2]}") from None
                    raise

    def call(self, *args: str, timeout: float = 600) -> str:
        if self._aborted():
            raise ColabError("colab_aborted", f"stopped before: {args[:1]}")
        try:
            returncode, raw = self._run([str(self.binary), *args], timeout)
        except FileNotFoundError as exc:
            raise ColabError("colab_cli_missing", str(exc)) from None
        except subprocess.TimeoutExpired as exc:
            raise ColabError("colab_failed", f"timeout: {args[:1]}", transient=True) from exc
        out = _clean(raw)
        if any(k in out for k in _LOGIN):
            raise ColabError("colab_login_required", out)
        if returncode != 0:
            transient = any(k in out for k in _TRANSIENT)
            raise ColabError("colab_gpu_unavailable" if transient and args[:1] == ("new",) else "colab_failed",
                             out, transient=transient)
        return out

    # ------------------------------------------------------------------------------ calls
    def version(self) -> str | None:
        m = re.search(r"Version:\s*([\w.]+)", self.call("version", timeout=60))
        return m.group(1) if m else None

    def usage(self) -> Usage:
        out = self.call("usage", timeout=60)
        def num(pattern: str) -> float | None:
            m = re.search(pattern, out)
            return float(m.group(1)) if m else None
        assignments = num(r"Active assignments:\s*(\d+)")
        return Usage(num(r"Current balance:\s*([\d.]+)"), num(r"Usage rate:\s*([\d.]+)"),
                     int(assignments) if assignments is not None else None)

    def sessions(self) -> list[str]:
        out = self.call("sessions", timeout=60)
        return re.findall(r"^\[([^\]]+)\]", out, flags=re.MULTILINE)

    def new(self, name: str, gpu: str | None) -> None:
        args = ["new", "-s", name] + (["--gpu", gpu] if gpu else [])
        self.call(*args, timeout=900)

    def stop(self, name: str) -> None:
        try:
            self.call("stop", "-s", name, timeout=180)
        except ColabError as exc:
            if "not found" not in exc.detail:
                raise

    def upload(self, name: str, local: Path, remote: str, retries: int = 3) -> None:
        self._retry(lambda: self.call("upload", "-s", name, str(local), remote, timeout=900), retries)

    def download(self, name: str, remote: str, local: Path, retries: int = 3) -> None:
        self._retry(lambda: self.call("download", "-s", name, remote, str(local), timeout=900), retries)

    def exec_file(self, name: str, script: Path, *, timeout: float = 0, call_timeout: float = 3600) -> str:
        out = self.call("exec", "-s", name, "--timeout", str(timeout), "-f", str(script), timeout=call_timeout)
        if not has_sentinel(out):
            raise ColabError("colab_failed", out)
        return out

    def exec_stream(self, name: str, script: Path, *, idle_sec: float = 300, first_line_sec: float = 180) -> Iterator[str]:
        """Run a script and yield its output lines as they arrive (verified to stream, R-6).
        Ends at once with ``colab_aborted`` when ``abort`` says so.

        Never waits forever (R-7: on a fresh GPU session the first exec once never started and
        ``--timeout 0`` waited 21 minutes): the CLI gets an idle limit, and this side also ends the
        call when no line arrives within ``first_line_sec`` or ``idle_sec`` (transient error)."""
        proc = subprocess.Popen(
            [str(self.binary), "exec", "-s", name, "--timeout", str(int(idle_sec)), "-f", str(script)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
            errors="replace", env=self._env(), shell=False,
        )
        assert proc.stdout is not None
        lines: queue.Queue[str | None] = queue.Queue()

        def read() -> None:
            for raw in proc.stdout:  # type: ignore[union-attr]
                lines.put(raw)
            lines.put(None)

        threading.Thread(target=read, daemon=True).start()
        ok = got_output = False
        while True:
            wait_until = time.monotonic() + (idle_sec + 60 if got_output else first_line_sec)
            line = None
            while True:
                if self._aborted():
                    _kill_tree(proc)
                    raise ColabError("colab_aborted", "stopped: exec")
                try:
                    line = lines.get(timeout=min(0.5, max(0.01, wait_until - time.monotonic())))
                    break
                except queue.Empty:
                    if time.monotonic() >= wait_until:
                        _kill_tree(proc)
                        raise ColabError("colab_exec_stalled", "no output from Colab", transient=True) from None
            if line is None:
                break
            if any(n in line for n in _NOISE):
                continue
            if line.startswith("@@ ") or has_sentinel(line):
                got_output = True
            if has_sentinel(line):
                ok = True
            yield line.rstrip("\n")
        proc.wait()
        if proc.returncode != 0 or not ok:
            raise ColabError("colab_failed", f"exec stream ended (rc {proc.returncode})")

    @staticmethod
    def _retry(fn: Callable[[], Any], retries: int) -> None:
        for attempt in range(1, retries + 1):
            try:
                fn()
                return
            except ColabError as exc:
                if attempt == retries or exc.code in ("colab_login_required", "colab_aborted"):
                    raise
                time.sleep(2.0 * attempt)


def open_login_console(binary: Path) -> None:
    """Open a console window that runs ``colab usage``; the CLI asks for the Google login there."""
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    subprocess.Popen([str(binary), "usage"], creationflags=flags, shell=False)  # noqa: S603
