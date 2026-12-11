"""The worker process and its JSON Lines protocol (docs/ARCHITECTURE.md 3-1, 3-2)."""
from __future__ import annotations

import itertools
import json
import logging
import subprocess
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

log = logging.getLogger("worker")


@dataclass(frozen=True)
class WorkerCommand:
    argv: list[str]
    cwd: Path
    env: dict[str, str]


class WorkerReplyError(Exception):
    def __init__(self, code: str, detail: str = "", params: dict[str, Any] | None = None) -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail
        self.params = params or {}


class WorkerCrashed(WorkerReplyError):
    def __init__(self, detail: str = "") -> None:
        super().__init__("WORKER_CRASHED", detail)


class _Pending:
    def __init__(self) -> None:
        self.done = threading.Event()
        self.reply: dict[str, Any] | None = None


class WorkerClient:
    """One worker process. Thread-safe: replies are matched to requests by id."""

    def __init__(self, command: WorkerCommand, on_event: Callable[[dict[str, Any]], None]) -> None:
        self.command = command
        self.on_event = on_event
        self._ids = itertools.count(1)
        self._pending: dict[str, _Pending] = {}
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None

    @property
    def alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def start(self) -> None:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
        self._proc = subprocess.Popen(  # noqa: S603 - argument list, shell=False
            self.command.argv,
            cwd=str(self.command.cwd),
            env=self.command.env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            shell=False,
            creationflags=flags,
        )
        threading.Thread(target=self._read_stdout, daemon=True, name="worker-stdout").start()
        threading.Thread(target=self._read_stderr, daemon=True, name="worker-stderr").start()

    def request(self, cmd: str, timeout: float | None = None, **params: Any) -> dict[str, Any]:
        if not self.alive:
            raise WorkerCrashed("not running")
        request_id = str(next(self._ids))
        pending = _Pending()
        with self._lock:
            self._pending[request_id] = pending
        try:
            self._write({"id": request_id, "cmd": cmd, **params})
            if not pending.done.wait(timeout):
                raise WorkerReplyError("TIMEOUT", cmd)
        finally:
            with self._lock:
                self._pending.pop(request_id, None)
        reply = pending.reply
        if reply is None:
            raise WorkerCrashed(self._exit_detail())
        if not reply.get("ok"):
            error = reply.get("error") or {}
            raise WorkerReplyError(
                str(error.get("code") or "WORKER_ERROR"), str(error.get("detail") or ""), error.get("params")
            )
        return reply

    def cancel(self, job_id: str) -> None:
        try:
            self._write({"id": f"c{next(self._ids)}", "cmd": "cancel", "job_id": job_id})
        except OSError:
            pass

    def stop(self, timeout: float = 10.0) -> None:
        proc = self._proc
        if proc is None:
            return
        if proc.poll() is None:
            try:
                self._write({"id": "shutdown", "cmd": "shutdown"})
                proc.wait(timeout=timeout)
            except (OSError, subprocess.TimeoutExpired):
                proc.kill()
                proc.wait(timeout=5)
        self._proc = None

    # ------------------------------------------------------------------------------ io
    def _write(self, message: dict[str, Any]) -> None:
        proc = self._proc
        if proc is None or proc.stdin is None:
            raise OSError("worker is not running")
        with self._write_lock:
            proc.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
            proc.stdin.flush()

    def _read_stdout(self) -> None:
        proc = self._proc
        assert proc is not None and proc.stdout is not None
        for line in proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except ValueError:
                log.warning("worker wrote a non-JSON line: %s", line[:200])
                continue
            if message.get("event") == "reply":
                with self._lock:
                    pending = self._pending.get(str(message.get("id")))
                if pending is not None:
                    pending.reply = message
                    pending.done.set()
                continue
            try:
                self.on_event(message)
            except Exception:  # noqa: BLE001 - an event handler must not stop the reader
                log.exception("event handler failed")
        # The process ended: wake everyone who is waiting.
        with self._lock:
            waiting = list(self._pending.values())
        for pending in waiting:
            pending.done.set()

    def _read_stderr(self) -> None:
        proc = self._proc
        assert proc is not None and proc.stderr is not None
        for line in proc.stderr:
            line = line.rstrip()
            if line:
                log.info("%s", line)

    def _exit_detail(self) -> str:
        proc = self._proc
        code = proc.poll() if proc is not None else None
        return f"exit code {code}" if code is not None else "no reply"
