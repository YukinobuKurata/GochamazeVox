"""The Colab runner (D-46): runs many generation tasks on one rented Colab GPU.

Flow of one batch (docs/ARCHITECTURE.md 3-8):
1. Get a session: GPUs in the user's order (default A100 -> L4 -> T4), each tried twice, waiting
   between tries, until the total waiting limit (default 20 min). Cancelable while waiting.
2. Prepare it once per session (remote/setup_env.py): watchdog, Irodori-TTS at the verified
   commit, packages, model. Later batches in the same session skip this.
3. Upload one task package (the same ZIP as the manual export) and start run_tasks.py in the
   background on Colab (remote/start_run.py).
4. Poll every few seconds (remote/poll.py): touches the heartbeat, returns new progress lines,
   passes a cancel. Each finished take is downloaded, checked like an import (task, index, seed,
   SHA-256, WAV header) and recorded at once.
5. After the batch, the session is stopped when idle for the set minutes; on app exit at once.
   If this PC stops polling, the watchdog on Colab unassigns the runtime by itself.
"""
from __future__ import annotations

import json
import logging
import secrets
import shutil
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from app.core.config import AppPaths
from app.domain.task import TaskError
from app.engine.engine import VERIFIED_V5_COMMIT
from app.services.task_exchange import (
    TaskExchange,
    attach_archive_files,
    check_take,
    new_package,
    write_package,
)
from colab_runner.cli import SENTINEL, SESSION_PREFIX, ColabCli, ColabError, find_cli

log = logging.getLogger(__name__)

REMOTE_ROOT = "/content/gv"
REPO_URL = "https://github.com/Aratako/Irodori-TTS.git"
# Packages v5 needs that Colab does not have (pinned like v5's uv.lock; R-4).
PACKAGES = (
    "'dacvae @ git+https://github.com/facebookresearch/dacvae@414c20785fc3a28373073ea8ef7a1316eeeaca6e'",
    "'silentcipher @ git+https://github.com/SesameAILabs/silentcipher.git@d46d7d0893a583d8968ab3a6626e2289faec9152'",
    "'peft>=0.18.0'", "'sentencepiece>=0.2.0'", "'safetensors>=0.7.0'", "'soundfile>=0.12.0'",
    "'huggingface-hub>=0.34.0'", "pyyaml", "tqdm",
)
MODELS = {
    "normal": ("Aratako/Irodori-TTS-v5-Small", "model.safetensors"),
    "int8": ("Aratako/Irodori-TTS-v5-Small-Quantized", "int8-weight-only/model.safetensors"),
}
TRIES_PER_GPU = 2
SETUP_TRIES = 2
POLL_SEC = 3.0
USAGE_EVERY_SEC = 60.0
WATCHDOG_SEC = 900
CHUNK = 4
# Units per hour when the CLI reports no rate (R-7: it said 0 while a GPU was rented). Rough and
# on the high side on purpose: it only feeds the per-run safety limit and the shown estimate.
FALLBACK_UNITS_PER_HOUR = {"T4": 2.0, "L4": 5.0, "G4": 8.0, "A100": 13.0, "H100": 20.0}
REMOTE_DIR = Path(__file__).with_name("remote")


def render(script: str, conf: dict[str, Any], folder: Path) -> Path:
    """A remote script with its CONF filled in (ASCII only, for the CLI)."""
    text = (REMOTE_DIR / script).read_text(encoding="ascii")
    # A Python literal (not JSON: true/false/null are not Python), ASCII only (R-7).
    text = text.replace("CONF = {}  # replaced", "CONF = " + ascii({**conf, "sentinel": SENTINEL}), 1)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{Path(script).stem}-{secrets.token_hex(4)}.py"
    path.write_text(text, encoding="ascii")
    return path


def _events(lines: list[str]) -> list[dict[str, Any]]:
    out = []
    for line in lines:
        if line.startswith("@@ "):
            try:
                out.append(json.loads(line[3:]))
            except ValueError:
                continue
    return out


class ColabRunner:
    location = "colab"
    batch = True

    def __init__(
        self, paths: AppPaths, exchange: TaskExchange, *,
        cli_factory: Callable[[dict[str, Any]], ColabCli] | None = None, sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.paths = paths
        self.exchange = exchange
        self.cli_factory = cli_factory or self._default_cli
        self.sleep = sleep
        self.clock = time.monotonic  # replaced in tests
        self.chunk_size = CHUNK
        self._lock = threading.RLock()
        self.session: str | None = None
        self.gpu: str | None = None
        self.ready: dict[str, Any] | None = None
        self.state = "stopped"  # stopped / provisioning / setup / ready / running / stopping
        self.last_error: str | None = None
        self.last_used = 0.0
        self.units_est = 0.0
        self.session_started: float | None = None
        self._cancel = threading.Event()
        self._idle_thread: threading.Thread | None = None
        self._closing = threading.Event()
        self.balance: float | None = None  # the last balance the CLI reported (G-3)
        self.notify: Callable[[], None] | None = None  # tells the screen that the state changed

    # ---------------------------------------------------------------------------- basics
    @staticmethod
    def _default_cli(settings: dict[str, Any]) -> ColabCli:
        binary = find_cli(settings.get("colab_cli_path") or "")
        if binary is None:
            raise ColabError("colab_cli_missing")
        return ColabCli(binary)

    @property
    def work_dir(self) -> Path:
        return self.paths.cache_dir / "colab"

    def snapshot(self) -> dict[str, Any]:
        return {"location": self.location, "state": self.state, "session": self.session, "gpu": self.gpu,
                "units_est": round(self.units_est, 2), "last_error": self.last_error,
                "balance": None if self.balance is None else round(self.balance, 2)}

    def _changed(self) -> None:
        if self.notify:
            try:
                self.notify()
            except Exception:  # noqa: BLE001 - only a screen refresh
                log.debug("Could not publish the Colab state", exc_info=True)

    def run(self, task: dict[str, Any], settings: dict[str, Any], dest_dir: Path, canceled: Callable[[], bool]) -> dict[str, Any]:
        raise TaskError("batch_only", "the Colab runner takes whole batches")

    def cancel(self, job_id: str) -> None:
        self._cancel.set()

    def release(self, settings: dict[str, Any] | None = None) -> dict[str, Any]:
        """Stop the rented GPU. Stopping takes several seconds, so it runs in the background and the
        state turns to ``stopping`` at once (G-2)."""
        with self._lock:
            if self.session is None:
                return {"released": False, "state": self.state}
            self.state = "stopping"
        self._changed()
        threading.Thread(target=self.stop_session, args=("released", settings), daemon=True, name="colab-release").start()
        return {"released": True, "state": "stopping"}

    def _stop_in_background(self, name: str, settings: dict[str, Any], why: str) -> None:
        """Stop a session made while the user canceled (the CLI was ended before it answered)."""
        def run() -> None:
            try:
                self.cli_factory(settings).stop(name)
                log.info("Stopped the Colab session (%s)", why)
            except ColabError as exc:
                log.warning("Could not stop the Colab session (%s): %s", why, exc)
            self.sweep(settings)
        threading.Thread(target=run, daemon=True, name="colab-stop-canceled").start()

    def stop(self) -> None:
        self._closing.set()
        self.stop_session("app_exit")

    def stop_session(self, why: str, settings: dict[str, Any] | None = None) -> None:
        with self._lock:
            name, self.session, self.ready, self.gpu = self.session, None, None, None
            if name is None:
                return
            self.state = "stopping"
        try:
            self.cli_factory(settings or {}).stop(name)
            log.info("Stopped the Colab session (%s)", why)
        except ColabError as exc:
            log.warning("Could not stop the Colab session %s: %s", name, exc)
        finally:
            self.state = "stopped"
            self._changed()

    def sweep(self, settings: dict[str, Any]) -> list[str]:
        """Stop sessions of this app left from an earlier run (the app or the PC stopped)."""
        try:
            cli = self.cli_factory(settings)
            names = [n for n in cli.sessions() if n.startswith(SESSION_PREFIX) and n != self.session]
        except ColabError:
            return []
        for name in names:
            try:
                cli.stop(name)
                log.info("Stopped a leftover Colab session")
            except ColabError as exc:
                log.warning("Could not stop a leftover Colab session: %s", exc)
        return names

    # ----------------------------------------------------------------------------- batch
    def run_batch(
        self, tasks: list[dict[str, Any]], settings: dict[str, Any], *,
        on_status: Callable[[dict[str, Any]], None],
        on_take: Callable[[dict[str, Any], list[str]], None],
        canceled: Callable[[], bool],
    ) -> dict[str, Any]:
        """Run ``tasks`` (each with ``job_id``). Takes are recorded as they arrive and reported to
        ``on_take(task, take_ids)``. Returns ``{"error": code|None, "canceled": bool,
        "tasks": {task_id: {"done": n, "error": ...}}}``."""
        self._cancel.clear()
        outcome: dict[str, Any] = {"error": None, "canceled": False, "tasks": {t["task_id"]: {"done": 0, "error": None} for t in tasks}}
        stop_check = lambda: canceled() or self._cancel.is_set() or self._closing.is_set()  # noqa: E731
        try:
            cli = self.cli_factory(settings)
            cli.abort = stop_check  # waiting for a GPU or the setup ends at once on cancel (G-1)
            try:
                ready = self._ensure_session(cli, settings, on_status, stop_check)
            finally:
                cli.abort = None  # from here a cancel is sent to the run on Colab instead
            if not ready or stop_check():
                outcome["canceled"] = True
                return outcome
            self.state = "running"
            self._run_package(cli, tasks, settings, on_status, on_take, stop_check, outcome)
        except ColabError as exc:
            self.last_error = exc.code
            outcome["error"] = exc.code
            log.warning("Colab generation stopped: %s", exc)
            if exc.code in ("colab_setup_failed", "colab_session_lost"):
                self.stop_session(exc.code, settings)
        finally:
            self.last_used = time.monotonic()
            if self.session:
                self.state = "ready"
                self._arm_idle_stop(settings)
            elif self.state != "stopped":
                self.state = "stopped"
        return outcome

    def _ensure_session(self, cli: ColabCli, settings: dict[str, Any], on_status: Callable[[dict[str, Any]], None],
                        stop: Callable[[], bool]) -> bool:
        with self._lock:
            if self.session and self.ready:
                return True
        if not self.session:
            self.state = "provisioning"
            order = list(settings.get("colab_gpu_order") or ["A100", "L4", "T4"])
            wait = float(settings.get("colab_retry_wait_sec", 60))
            deadline = self.clock() + 60.0 * float(settings.get("colab_wait_limit_min", 20))
            started = self.clock()
            got = None
            while got is None:
                for gpu in order:
                    for attempt in range(1, TRIES_PER_GPU + 1):
                        if stop():
                            return False
                        on_status({"stage": "colab_provisioning", "gpu": gpu, "attempt": attempt,
                                   "waited_sec": round(self.clock() - started)})
                        name = SESSION_PREFIX + secrets.token_hex(3)
                        try:
                            cli.new(name, gpu)
                            got = (name, gpu)
                            break
                        except ColabError as exc:
                            if exc.code == "colab_aborted":
                                # Colab may still have made the session: stop it (G-1).
                                self._stop_in_background(name, settings, "canceled while waiting for a GPU")
                                self.state = "stopped"
                                return False
                            if not exc.transient:
                                raise
                            log.info("Colab %s not available (try %d)", gpu, attempt)
                        if self.clock() >= deadline:
                            raise ColabError("colab_gpu_unavailable", "waiting limit reached")
                        if attempt < TRIES_PER_GPU and not self._wait(wait, stop):
                            return False
                    if got:
                        break
                if got is None and not self._wait(wait, stop):
                    return False
            with self._lock:
                self.session, self.gpu = got
                self.units_est = 0.0
                self.session_started = time.monotonic()
        self.state = "setup"
        on_status({"stage": "colab_setup", "gpu": self.gpu})
        repo_id, model_file = MODELS[settings.get("model_kind", "normal")]
        script = render("setup_env.py", {
            "root": REMOTE_ROOT, "commit": VERIFIED_V5_COMMIT, "repo_url": REPO_URL, "packages": list(PACKAGES),
            "model_kind": settings.get("model_kind", "normal"), "model_repo": repo_id, "model_file": model_file,
            "watchdog_sec": WATCHDOG_SEC,
        }, self.work_dir)
        ready = None
        try:
            for attempt in range(1, SETUP_TRIES + 1):  # the setup is safe to run again
                if stop():
                    return False
                try:
                    for line in self._stream(cli, script):
                        for event in _events([line]):
                            if event.get("event") == "setup_step":
                                on_status({"stage": "colab_setup", "gpu": self.gpu, "setup_step": event.get("step")})
                            elif event.get("event") == "setup_failed":
                                raise ColabError("colab_setup_failed", json.dumps(event)[:1500])
                            elif event.get("event") == "ready":
                                ready = event
                    break
                except ColabError as exc:
                    if exc.code == "colab_aborted":
                        # Nothing was made on this GPU yet: give it back now rather than in 10 minutes.
                        with self._lock:
                            name, self.session, self.gpu = self.session, None, None
                        if name:
                            self._stop_in_background(name, settings, "canceled during the setup")
                        self.state = "stopped"
                        return False
                    if exc.code == "colab_setup_failed" or not exc.transient or attempt == SETUP_TRIES:
                        raise ColabError("colab_setup_failed", exc.detail) from None
                    log.warning("Colab setup did not answer (try %d); trying again", attempt)
        finally:
            script.unlink(missing_ok=True)
        if not ready:
            raise ColabError("colab_setup_failed", "no ready line")
        with self._lock:
            self.ready = ready
        return True

    def _stream(self, cli: ColabCli, script: Path) -> Iterator[str]:
        yield from cli.exec_stream(self.session or "", script)

    def _wait(self, seconds: float, stop: Callable[[], bool]) -> bool:
        for _ in range(max(1, int(round(seconds)))):  # one-second steps, so a cancel is quick
            if stop():
                return False
            self.sleep(1.0)
        return not stop()

    def _run_package(
        self, cli: ColabCli, tasks: list[dict[str, Any]], settings: dict[str, Any],
        on_status: Callable[[dict[str, Any]], None], on_take: Callable[[dict[str, Any], list[str]], None],
        stop: Callable[[], bool], outcome: dict[str, Any],
    ) -> None:
        run_id = "r" + secrets.token_hex(6)
        staging = self.work_dir / run_id
        staging.mkdir(parents=True, exist_ok=True)
        try:
            files: dict[str, Path] = {}
            runnable = []
            for task in tasks:
                problem = attach_archive_files(task, self.paths.data_dir, files)
                if problem:
                    outcome["tasks"][task["task_id"]]["error"] = problem
                else:
                    runnable.append(task)
            if not runnable:
                return
            by_id = {t["task_id"]: t for t in runnable}
            package = new_package(runnable, settings.get("model_kind", "normal"))
            zip_path = staging / "package.zip"
            write_package(zip_path, package, files)
            on_status({"stage": "colab_upload", "gpu": self.gpu})
            if stop():
                outcome["canceled"] = True
                return
            remote_zip = f"{REMOTE_ROOT}/runs/{run_id}.zip"
            cli.upload(self.session or "", zip_path, remote_zip)
            start = render("start_run.py", {"root": REMOTE_ROOT, "run_id": run_id, "package": remote_zip,
                                            "repo": self.ready["repo"], "checkpoint": self.ready["checkpoint"],
                                            "chunk": self.chunk_size}, staging)
            if stop():
                outcome["canceled"] = True
                return
            cli.exec_file(self.session or "", start, timeout=300)
            self._poll(cli, run_id, by_id, staging, settings, on_status, on_take, stop, outcome)
        finally:
            shutil.rmtree(staging, ignore_errors=True)

    def _poll(
        self, cli: ColabCli, run_id: str, by_id: dict[str, dict[str, Any]], staging: Path, settings: dict[str, Any],
        on_status: Callable[[dict[str, Any]], None], on_take: Callable[[dict[str, Any], list[str]], None],
        stop: Callable[[], bool], outcome: dict[str, Any],
    ) -> None:
        offset, cancel_sent, failures = 0, False, 0
        limit = float(settings.get("colab_max_units_per_run", 0) or 0)
        self._count_units(cli)
        units_at_start = self.units_est
        last_usage = time.monotonic()
        current_task = None
        while True:
            want_cancel = stop() and not cancel_sent
            script = render("poll.py", {"root": REMOTE_ROOT, "run_id": run_id, "offset": offset, "cancel": want_cancel}, staging)
            try:
                out = cli.exec_file(self.session or "", script, timeout=120, call_timeout=300)
            except ColabError as exc:
                failures += 1
                if exc.code == "colab_login_required" or failures >= 5:
                    raise ColabError("colab_session_lost", exc.detail) from None
                self.sleep(POLL_SEC)
                continue
            finally:
                script.unlink(missing_ok=True)
            if want_cancel:
                cancel_sent = True
                outcome["canceled"] = True
            lines = out.splitlines()
            state: dict[str, Any] = {}
            for line in lines:
                if line.startswith("__GV_STATE__ "):
                    state = json.loads(line[len("__GV_STATE__ "):])
            if not state:  # the poll did not run to its end: count it as a failed poll
                failures += 1
                if failures >= 5:
                    raise ColabError("colab_session_lost", out[-1500:])
                self.sleep(POLL_SEC)
                continue
            failures = 0
            offset = int(state.get("offset", offset))
            for event in _events(lines):
                kind = event.get("event")
                if kind == "task":
                    current_task = by_id.get(event.get("task_id"))
                elif kind == "step" and current_task:
                    on_status({"stage": "generating", "gpu": self.gpu, "line_id": current_task["line_id"],
                               "job_id": current_task.get("job_id"),
                               "step": {"done": event.get("done"), "total": event.get("total")}})
                elif kind == "take":
                    self._take(cli, run_id, by_id, event, staging, settings, on_take, outcome)
                elif kind == "task_failed":
                    tid = event.get("task_id")
                    if tid in outcome["tasks"]:
                        outcome["tasks"][tid]["error"] = (event.get("error") or {}).get("code", "worker_error")
                elif kind == "fatal":
                    raise ColabError("colab_run_failed", json.dumps(event)[:1000])
            if state.get("known") is False:
                raise ColabError("colab_session_lost", "the run is not known on Colab")
            if not state.get("alive", True):
                rc = state.get("returncode")
                if rc not in (0, 2, 3):
                    raise ColabError("colab_run_failed", f"run_tasks exit {rc}")
                return
            if time.monotonic() - last_usage >= USAGE_EVERY_SEC:
                self._count_units(cli)
                last_usage = time.monotonic()
                on_status({"stage": "generating", "gpu": self.gpu, "units_est": round(self.units_est, 2)})
                if limit and self.units_est - units_at_start >= limit and not cancel_sent:
                    outcome["error"] = "colab_unit_limit"
                    self._cancel.set()
            self.sleep(POLL_SEC)

    def _count_units(self, cli: ColabCli) -> None:
        """Estimated units since the GPU was rented: the CLI's hourly rate (or the rough table) x time."""
        if self.session_started is None:
            return
        try:
            usage = cli.usage()
            rate = usage.rate_per_hour
            if usage.balance is not None:
                self.balance = usage.balance
        except ColabError:
            rate = None
        rate = rate or FALLBACK_UNITS_PER_HOUR.get(self.gpu or "", 13.0)
        self.units_est = rate * (time.monotonic() - self.session_started) / 3600.0

    def _take(
        self, cli: ColabCli, run_id: str, by_id: dict[str, dict[str, Any]], event: dict[str, Any], staging: Path,
        settings: dict[str, Any], on_take: Callable[[dict[str, Any], list[str]], None], outcome: dict[str, Any],
    ) -> None:
        task = by_id.get(event.get("task_id"))
        entry = event.get("entry") or {}
        name = str(entry.get("file", ""))
        if task is None or not name:
            return
        local = staging / Path(name).name
        try:
            cli.download(self.session or "", f"{REMOTE_ROOT}/runs/{run_id}/out/{Path(name).name}", local)
        except ColabError as exc:
            outcome["tasks"][task["task_id"]]["error"] = "colab_download_failed"
            log.warning("Could not download a take from Colab: %s", exc)
            return
        code, rate, seconds = check_take(task, entry, staging)
        if code:
            outcome["tasks"][task["task_id"]]["error"] = code
            local.unlink(missing_ok=True)
            return
        try:
            ids = self.exchange.register(
                task, [(entry, local, rate, seconds)], location="colab", gpu_name=(self.ready or {}).get("gpu") or self.gpu,
                versions={**((self.ready or {}).get("versions") or {}), "irodori_commit": VERIFIED_V5_COMMIT},
                messages=[], settings=settings, job_id=task.get("job_id"),
            )
        finally:
            local.unlink(missing_ok=True)
        if ids:
            outcome["tasks"][task["task_id"]]["done"] += len(ids)
            on_take(task, ids)

    def _arm_idle_stop(self, settings: dict[str, Any]) -> None:
        minutes = float(settings.get("colab_idle_stop_min", 10))
        if self._idle_thread and self._idle_thread.is_alive():
            return

        def watch() -> None:
            while not self._closing.is_set():
                if self.session is None:
                    return
                if self.state == "ready" and time.monotonic() - self.last_used >= minutes * 60:
                    self.stop_session("idle", settings)
                    return
                self._closing.wait(5.0)

        self._idle_thread = threading.Thread(target=watch, daemon=True, name="colab-idle")
        self._idle_thread.start()
