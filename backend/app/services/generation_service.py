"""The single generation queue (docs/ARCHITECTURE.md chapters 3-4, decisions chapter 7).

One thread takes jobs in queue order (script order; trials get smaller numbers in stage 5) and
asks the engine for takes in chunks. Jobs are stored in the database, so they survive a restart;
jobs found running at startup become paused and the queue waits for the user (D-8).
"""
from __future__ import annotations

import logging
import threading
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.core.config import AppPaths
from app.core.errors import AppError
from app.db.database import Database, dumps_json, loads_json, new_id, utc_now_iso
from app.domain.audio_io import (
    AudioCodecError,
    audio_ext,
    encode_wav_to_mp3,
    ensure_ffmpeg,
    probe_ffmpeg,
)
from app.domain.batching import MAX_TAKES_PER_REQUEST, halve, next_chunk
from app.domain.fingerprint import combine, fingerprint_parts
from app.domain.retry import NON_RETRYABLE_ERRORS, can_retry_job
from app.domain.seeds import candidate_seed, job_base_seed
from app.domain.task import TaskError, build_task
from app.domain.voice import resolve_voice, sampling_fields
from app.engine.client import WorkerCommand, WorkerCrashed, WorkerReplyError
from app.engine.engine import Engine, EngineNotConfigured
from app.engine.runner import LocalRunner, Runner
from app.services import generation_preview, repo
from app.services.events import EventBus
from app.services.line_service import model_fingerprint
from app.services.settings_service import SettingsService
from app.services.take_files import insert_take, take_file_names, takes_dir
from app.services.trial_service import TrialContext, record_trials, trial_context, trial_file_names

log = logging.getLogger(__name__)

HARD_LIMIT = 200  # with the over-50 confirmation (decision 7-5)
ACTIVE = ("queued", "running", "paused")
STATUS_INTERVAL = 0.25  # seconds between progress events
ETA_MIN_TAKES = 3


def _audio_conditions(settings: dict[str, Any]) -> dict[str, Any]:
    fmt = settings.get("take_audio_format", "wav")
    out: dict[str, Any] = {"audio_format": fmt}
    if fmt == "mp3":
        out["mp3_bitrate_kbps"] = int(settings.get("take_mp3_bitrate_kbps", 192))
    return out


class GenerationService:
    def __init__(
        self,
        db: Database,
        paths: AppPaths,
        settings: SettingsService,
        bus: EventBus,
        command_factory: Callable[[dict[str, Any]], WorkerCommand],
    ) -> None:
        self.db = db
        self.paths = paths
        self.settings = settings
        self.bus = bus
        self.engine = Engine(command_factory, self._on_worker_event)
        # Where tasks run (D-42). The Colab runner joins in stage C2.
        self.runners: dict[str, Runner] = {"local": LocalRunner(self.engine, paths.data_dir)}
        self._current_runner: Runner | None = None
        self._batch_jobs: set[str] = set()
        self._stop_current = threading.Event()
        self._cond = threading.Condition()
        self._thread: threading.Thread | None = None
        self._stopping = False
        self._paused = False
        self.interrupted = False
        self._current: dict[str, Any] | None = None
        self._recent: deque[tuple[int, float]] = deque(maxlen=8)
        self._session_started: str | None = None
        self._last_status = 0.0

    # --------------------------------------------------------------------------- lifecycle
    def start(self) -> None:
        with self.db.transaction() as conn:
            conn.execute("UPDATE generation_jobs SET status = 'paused' WHERE status = 'running'")
            active = conn.execute(
                "SELECT MIN(created_at) FROM generation_jobs WHERE status IN ('queued', 'paused')"
            ).fetchone()[0]
        if active:
            # Interrupted work waits until the user chooses to continue or clear it.
            self._paused = True
            self.interrupted = True
            self._session_started = active
        self._thread = threading.Thread(target=self._run, daemon=True, name="generation")
        self._thread.start()

    def stop(self) -> None:
        with self._cond:
            self._stopping = True
            self._cancel_current()
            self._cond.notify_all()
        if self._thread:
            self._thread.join(timeout=15)
        for runner in self.runners.values():
            runner.stop()

    # ----------------------------------------------------------------------------- actions
    def enqueue(
        self,
        project_id: str,
        line_ids: list[str],
        count: int,
        *,
        no_lora: bool = False,
        base_seed: int | None = None,
        confirm_over_limit: bool = False,
        respect_generate_flag: bool = True,
        location: str | None = None,
        request_id: str | None = None,
        preview_token: str | None = None,
        preview: bool = False,
        mode: str = "add",
        selector: str | None = None,
        production: bool = False,
    ) -> dict[str, Any]:
        if not line_ids or len(set(line_ids)) != len(line_ids) or mode not in ("add", "total"):
            raise AppError("validation_error", status=422)
        signature = generation_preview.digest([project_id, sorted(line_ids), count, mode, no_lora,
                                               base_seed, respect_generate_flag, location, preview_token, selector])
        settings = self.settings.get_all()
        location = location or settings.get("generation_location", "local")
        if location not in self.runners:
            raise AppError("location_unavailable", status=409, params={"location": location})
        if location == "colab" and not settings.get("colab_consented"):
            raise AppError("colab_consent_required", status=409)
        if count < 1 or count > HARD_LIMIT:
            raise AppError("validation_error", status=422, params={"fields": ["count"]})
        if count > MAX_TAKES_PER_REQUEST and not confirm_over_limit:
            raise AppError("too_many_takes", status=409, params={"limit": MAX_TAKES_PER_REQUEST})
        if (
            not preview
            and settings.get("take_audio_format", "wav") == "mp3"
            and not probe_ffmpeg(settings.get("ffmpeg_path", ""))["available"]
        ):
            raise AppError("ffmpeg_not_found", status=409)
        options: dict[str, Any] = {"no_lora": bool(no_lora), "location": location}
        if base_seed is not None:
            options["base_seed"] = int(base_seed)
        now = utc_now_iso()
        created, skipped = [], []
        with self.db.transaction() as conn:
            if request_id and not preview:
                previous = conn.execute("SELECT * FROM generation_requests WHERE id=?", (request_id,)).fetchone()
                if previous:
                    if signature != previous["signature"]:
                        raise AppError("request_conflict", status=409)
                    return loads_json(previous["result_json"], {})
            project = conn.execute(
                "SELECT name FROM projects WHERE id = ? AND deleted_at IS NULL", (project_id,)
            ).fetchone()
            if project is None:
                raise AppError("not_found", status=404, params={"what": "project"})
            marks = ",".join("?" * len(line_ids)) or "''"
            rows = conn.execute(
                f"SELECT * FROM lines WHERE project_id = ? AND deleted_at IS NULL AND id IN ({marks}) "
                "ORDER BY order_value, created_at, rowid",
                (project_id, *line_ids),
            ).fetchall()
            found = {row["id"] for row in rows}
            missing = [line_id for line_id in line_ids if line_id not in found]
            if missing:
                raise AppError("not_found", status=404, params={"what": "line", "ids": missing})
            amounts = {}
            conditions = {}
            if preview or preview_token or request_id or mode == "total":
                # Read settings after acquiring the writer lock, before comparing the quote.
                settings = self.settings.get_all()
                quote, conditions = generation_preview.describe(
                    conn, project_id, rows, settings, options, self.paths.data_dir, count, mode, respect_generate_flag,
                    project_name=project["name"] if production else None)
                if preview:
                    return quote
                if (
                    settings.get("take_audio_format", "wav") == "mp3"
                    and not probe_ffmpeg(settings.get("ffmpeg_path", ""))["available"]
                ):
                    raise AppError("ffmpeg_not_found", status=409)
                if preview_token and preview_token != quote["preview_token"]:
                    raise AppError("preview_changed", status=409)
                if any(item["error"] and item["add"] for item in quote["lines"]):
                    raise AppError("generation_blocked", status=409)
                amounts = {item["line_id"]: item["add"] for item in quote["lines"]}
            if not conn.execute(f"SELECT 1 FROM generation_jobs WHERE status IN {ACTIVE}").fetchone():
                self._session_started = now
                self._recent.clear()
            order = conn.execute("SELECT COALESCE(MAX(queue_order), 0) FROM generation_jobs").fetchone()[0]
            for row in rows:  # script order (decision 7-1)
                amount = amounts.get(row["id"], count)
                if not amount or (respect_generate_flag and not row["generate"]):
                    skipped.append(row["id"])
                    continue
                order += 1
                job_id = new_id()
                row_options = dict(options)
                if request_id:
                    row_options["request_id"] = request_id
                if conditions:
                    row_options["conditions_digest"] = conditions[row["id"]]
                conn.execute(
                    "INSERT INTO generation_jobs (id, project_id, kind, line_id, requested_count, options_json, "
                    "status, queue_order, created_at) VALUES (?, ?, 'line', ?, ?, ?, 'queued', ?, ?)",
                    (job_id, project_id, row["id"], amount, dumps_json(row_options), order, now),
                )
                created.append(job_id)
            result = {"job_ids": created, "skipped_line_ids": skipped}
            if request_id:
                result.update(request_id=request_id, mode=mode, count=count, base_seed=base_seed,
                              selector=selector, preview_token=preview_token, line_ids=[row["id"] for row in rows])
                conn.execute("INSERT INTO generation_requests VALUES(?,?,?,?,?)",
                             (request_id, project_id, signature, dumps_json(result), now))
        self._notify()
        return result

    def enqueue_trial(self, request: dict[str, Any], count: int, *, location: str | None = None) -> str:
        """A trial voice or a dictionary try-read: put in front of every waiting script line (ARCHITECTURE 3)."""
        settings = self.settings.get_all()
        location = location or settings.get("generation_location", "local")
        if location not in self.runners:
            raise AppError("location_unavailable", status=409, params={"location": location})
        if location == "colab" and not settings.get("colab_consented"):
            raise AppError("colab_consent_required", status=409)
        if (
            settings.get("take_audio_format", "wav") == "mp3"
            and not probe_ffmpeg(settings.get("ffmpeg_path", ""))["available"]
        ):
            raise AppError("ffmpeg_not_found", status=409)
        kind = request.get("kind") or "trial"
        options = {"location": location, "trial": {k: v for k, v in request.items() if k != "kind"}}
        options["trial"]["kind"] = kind
        now = utc_now_iso()
        job_id = new_id()
        with self.db.transaction() as conn:
            if not conn.execute(f"SELECT 1 FROM generation_jobs WHERE status IN {ACTIVE}").fetchone():
                self._session_started = now
                self._recent.clear()
            first = conn.execute(
                "SELECT MIN(queue_order) FROM generation_jobs WHERE status IN ('queued', 'paused')"
            ).fetchone()[0]
            order = (first if first is not None else 0) - 1
            conn.execute(
                "INSERT INTO generation_jobs (id, project_id, kind, line_id, requested_count, options_json, status, "
                "queue_order, created_at) VALUES (?, ?, ?, NULL, ?, ?, 'queued', ?, ?)",
                (job_id, request.get("project_id"), kind, int(count), dumps_json(options), order, now),
            )
        self._notify()
        return job_id

    def pause(self) -> None:
        with self._cond:
            self._paused = True
            if self._batch_jobs:
                self._cancel_current()
        self._publish_status(force=True)

    def resume(self) -> None:
        with self._cond:
            with self.db.transaction() as conn:
                conn.execute("UPDATE generation_jobs SET status = 'queued' WHERE status = 'paused'")
            self._paused = False
            self.interrupted = False
            self._cond.notify_all()
        self._publish_status(force=True)

    def cancel_all(self) -> None:
        """Stop the current generation and clear the waiting jobs. Finished takes stay."""
        with self._cond:
            with self.db.transaction() as conn:
                canceled = {r[0] for r in conn.execute(
                    f"UPDATE generation_jobs SET status = 'canceled', finished_at = ? WHERE status IN {ACTIVE} "
                    "AND done_count < requested_count RETURNING id", (utc_now_iso(),),
                )}
            if canceled & self._batch_jobs or (self._current and self._current["job_id"] in canceled):
                self._cancel_current()
            self._paused = False
            self.interrupted = False
            self._cond.notify_all()
        self._publish_status(force=True)

    def switch_to_local(self) -> int:
        """"この PC で生成に切り替える": Colab jobs (waiting, or in the running batch) continue on this PC
        with the takes still to make. Takes already made on Colab stay."""
        with self._cond:
            with self.db.transaction() as conn:
                moved = {r[0] for r in conn.execute(
                    "UPDATE generation_jobs SET options_json = json_set(options_json, '$.location', 'local') "
                    f"WHERE status IN {ACTIVE} AND json_extract(options_json, '$.location') = 'colab' RETURNING id"
                )}
            if moved & self._batch_jobs:
                self._cancel_current()
        self._notify()
        return len(moved)

    def remove_job(self, job_id: str, *, project_id: str | None = None) -> None:
        """Cancel one waiting job (decision 22-2), or stop it if it is the current one."""
        with self._cond:
            with self.db.transaction() as conn:
                if project_id is not None:
                    generation_preview.verify_job(conn, job_id, project_id, retry=False)
                changed = conn.execute(
                    f"UPDATE generation_jobs SET status = 'canceled', finished_at = ? WHERE id = ? AND status IN {ACTIVE} "
                    "AND done_count < requested_count", (utc_now_iso(), job_id),
                ).rowcount
            if not changed:
                raise AppError("not_found", status=404, params={"what": "job"})
            # The Colab runner stops the package as a whole. Still-running jobs are requeued.
            if job_id in self._batch_jobs or (self._current and self._current["job_id"] == job_id):
                self._cancel_current()
        self._publish_status(force=True)

    def retry(self, job_id: str, *, project_id: str | None = None) -> None:
        with self.db.transaction() as conn:
            settings = self.settings.get_all()
            if project_id is not None:
                generation_preview.verify_job(
                    conn, job_id, project_id, retry=True, settings=settings, data_dir=self.paths.data_dir
                )
            else:
                job = conn.execute(
                    "SELECT id, project_id, kind, line_id, status, requested_count, done_count, error_code, options_json "
                    "FROM generation_jobs WHERE id = ?",
                    (job_id,),
                ).fetchone()
                if job is None or job["status"] not in ("failed", "canceled") or job["done_count"] >= job["requested_count"]:
                    raise AppError("not_found", status=404, params={"what": "job"})
                if job["error_code"] in NON_RETRYABLE_ERRORS:
                    raise AppError("preview_changed", status=409)
                if job["kind"] == "line" and not generation_preview.job_conditions_match(
                    conn, job, settings, self.paths.data_dir
                ):
                    raise AppError("preview_changed", status=409)
            changed = conn.execute(
                "UPDATE generation_jobs SET status = 'queued', error_code = NULL, error_detail = NULL, "
                "finished_at = NULL WHERE id = ? AND status IN ('failed', 'canceled') AND done_count < requested_count",
                (job_id,),
            ).rowcount
        if not changed:
            raise AppError("not_found", status=404, params={"what": "job"})
        self._notify()

    def release_vram(self) -> dict[str, Any]:
        if self._current:
            raise AppError("generation_running", status=409)
        return self.runners["local"].release()

    def _cancel_current(self) -> None:
        self._stop_current.set()
        current, runner = self._current, self._current_runner
        if current and runner is not None:
            runner.cancel(current["job_id"])

    # ------------------------------------------------------------------------------ status
    def jobs(self, *, active_only: bool = True) -> list[dict[str, Any]]:
        where = f"WHERE j.kind = 'line' AND (j.status IN {ACTIVE} OR j.status = 'failed')" if active_only else "WHERE j.kind = 'line'"
        with self.db.readonly() as conn:
            rows = conn.execute(
                "SELECT j.*, l.source_id_text, l.speaker, l.text FROM generation_jobs j "
                f"LEFT JOIN lines l ON l.id = j.line_id {where} ORDER BY j.queue_order"
            ).fetchall()
            settings = self.settings.get_all() if any(r["status"] == "failed" for r in rows) else None
            out = []
            for r in rows:
                options = loads_json(r["options_json"], {})
                remaining = int(r["requested_count"]) - int(r["done_count"])
                conditions_valid = True
                if (r["status"] == "failed" and remaining > 0
                        and r["error_code"] not in NON_RETRYABLE_ERRORS and settings is not None):
                    conditions_valid = generation_preview.job_conditions_match(
                        conn, r, settings, self.paths.data_dir
                    )
                out.append({
                    **dict(r),
                    "options": options,
                    "can_retry": can_retry_job(
                        status=r["status"], remaining=remaining, error_code=r["error_code"],
                        location=options.get("location", "local"), local_only=False,
                        conditions_valid=conditions_valid,
                    ),
                })
        return out

    def status(self) -> dict[str, Any]:
        since = self._session_started
        with self.db.readonly() as conn:
            rows = conn.execute(
                "SELECT status, line_id, requested_count, done_count FROM generation_jobs "
                f"WHERE kind = 'line' AND (status IN {ACTIVE} OR (? IS NOT NULL AND created_at >= ?))",
                (since, since),
            ).fetchall()
        takes_total = sum(r["done_count"] if r["status"] == "canceled" else r["requested_count"] for r in rows)
        takes_done = sum(r["done_count"] for r in rows)
        counted = [r for r in rows if r["status"] != "canceled" or r["done_count"]]
        lines_total = len({r["line_id"] for r in counted})
        lines_done = len({r["line_id"] for r in counted if r["status"] == "done"})
        counts = {s: sum(1 for r in rows if r["status"] == s) for s in ("queued", "running", "paused", "failed", "done", "canceled")}
        measured = sum(n for n, _ in self._recent)
        eta = None
        if measured >= ETA_MIN_TAKES and takes_total > takes_done:
            per_take = sum(sec for _, sec in self._recent) / measured
            eta = round(per_take * (takes_total - takes_done))
        current = self._current
        return {
            "paused": self._paused,
            "interrupted": self.interrupted,
            "current": dict(current) if current else None,
            "takes": {"done": takes_done, "total": takes_total},
            "lines": {"done": lines_done, "total": lines_total},
            "jobs": counts,
            "eta_sec": eta,
            "engine": self.engine.snapshot(),
            "colab": self.runners["colab"].snapshot() if "colab" in self.runners else None,
        }

    # ---------------------------------------------------------------------------- runner
    def _notify(self) -> None:
        with self._cond:
            self._cond.notify_all()
        self._publish_status(force=True)

    def _next_job(self) -> dict[str, Any] | None:
        with self.db.readonly() as conn:
            row = conn.execute(
                "SELECT * FROM generation_jobs WHERE status = 'queued' ORDER BY queue_order, created_at LIMIT 1"
            ).fetchone()
        return dict(row) if row else None

    def _run(self) -> None:
        while True:
            with self._cond:
                while not self._stopping and (self._paused or (job := self._next_job()) is None):
                    self._cond.wait(timeout=1.0)
                if self._stopping:
                    return
            location = loads_json(job["options_json"], {}).get("location", "local")
            runner = self.runners.get(location)
            try:
                if runner is not None and getattr(runner, "batch", False):
                    self._run_batch(location, runner)
                else:
                    self._run_job(job)
            except Exception:  # noqa: BLE001 - one broken job must not stop the queue
                log.exception("Generation job %s failed unexpectedly", job["id"])
                self._finish(job["id"], "failed", "internal_error")
                with self.db.transaction() as conn:  # the rest of a batch, if any
                    conn.execute(
                        "UPDATE generation_jobs SET status = 'failed', error_code = 'internal_error', finished_at = ? "
                        "WHERE status = 'running'", (utc_now_iso(),),
                    )
            finally:
                with self._cond:
                    self._current = None
                    self._current_runner = None
                    self._batch_jobs.clear()
                    self._stop_current.clear()
                self._publish_status(force=True)

    def _claim(self, job_id: str, location: str) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            row = conn.execute(
                "UPDATE generation_jobs SET status = 'running', started_at = COALESCE(started_at, ?) "
                "WHERE id = ? AND status = 'queued' AND COALESCE(json_extract(options_json, '$.location'), 'local') = ? "
                "RETURNING *", (utc_now_iso(), job_id, location),
            ).fetchone()
        return dict(row) if row else None

    def _finish(self, job_id: str, status: str, code: str | None = None, detail: Any = None) -> None:
        with self.db.transaction() as conn:
            changed = conn.execute(
                "UPDATE generation_jobs SET status = ?, error_code = ?, error_detail = ?, finished_at = ? "
                "WHERE id = ? AND status = 'running'",
                (status, code, dumps_json(detail) if detail is not None else None, utc_now_iso(), job_id),
            ).rowcount
        if not changed:
            return
        self.bus.publish({"type": "job", "job_id": job_id, "status": status, "error_code": code})
        if status == "failed":
            log.warning("Generation job %s failed: %s %s", job_id, code, detail or "")

    def _park(self, job_id: str, status: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE generation_jobs SET status = ? WHERE id = ? AND status = 'running'", (status, job_id),
            )

    def _can_run_local(self, job_id: str) -> bool:
        with self._cond:
            if self._stopping or self._paused:
                self._park(job_id, "paused")
                return False
            return not self._stop_current.is_set()

    def _run_job(self, selected: dict[str, Any]) -> None:
        job_id = selected["id"]
        location = loads_json(selected["options_json"], {}).get("location", "local")
        with self._cond:
            if self._paused or self._stopping:
                return
            job = self._claim(job_id, location)
            if job is None:
                return
            runner = self._current_runner = self.runners.get(location)
            self._current = {"job_id": job_id, "line_id": job["line_id"], "stage": "preparing", "step": None,
                             "location": location}
            if job["kind"] != "line":
                self._current["kind"] = job["kind"]
        self._publish_status(force=True)
        if runner is None:
            return self._finish(job_id, "failed", "location_unavailable", {"params": {"location": location}})
        settings = self.settings.get_all()
        try:
            if job["kind"] == "line":
                self._run_line_job(job, settings, runner)
            else:
                self._run_trial_job(job, settings, runner)
        except EngineNotConfigured as exc:
            self._finish(job_id, "failed", "engine_not_configured", {"params": {"what": exc.what}})
        except TaskError as exc:
            self._finish(job_id, "failed", exc.code, {"detail": exc.detail})
        except WorkerCrashed as exc:
            self._finish(job_id, "failed", "worker_crashed", {"detail": exc.detail})
        except WorkerReplyError as exc:
            if exc.code == "CANCELED":
                if self._stopping:
                    self._park(job_id, "paused")
                else:
                    self._finish(job_id, "canceled")
            elif exc.code == "OOM" and job["kind"] == "line":
                self._finish(job_id, "failed", "oom")
            else:
                self._finish(job_id, "failed", exc.code.lower(), {"detail": exc.detail, "params": exc.params})
        except OSError as exc:
            self._finish(job_id, "failed", "worker_start_failed", {"detail": str(exc)})

    def _run_line_job(self, job: dict[str, Any], settings: dict[str, Any], runner: Runner) -> None:
        job_id = job["id"]
        fmt = settings.get("take_audio_format", "wav")
        bitrate = int(settings.get("take_mp3_bitrate_kbps", 192))
        ffmpeg_path = settings.get("ffmpeg_path", "")
        if fmt == "mp3":
            try:
                ensure_ffmpeg(ffmpeg_path)
            except AudioCodecError as exc:
                self._finish(job_id, "failed", exc.code, {"detail": exc.detail})
                return None
        options = loads_json(job["options_json"], {})
        prepared = self._prepare(job, settings, options)
        if prepared is None:
            return None
        ctx, plan, fields, parts, fingerprint, base = prepared
        line = ctx.line

        folder = takes_dir(self.paths, ctx.project)
        done = int(job["done_count"])
        requested = int(job["requested_count"])
        while done < requested:
            if not self._can_run_local(job_id):
                return
            size = next_chunk(requested - done, runner.chunk_size)
            names = take_file_names(self.db, self.paths, ctx, plan, settings, folder, size)
            final_names = [n for _, n in names]
            if fmt == "mp3":
                out_names = [f".{Path(n).stem[:40]}.{job_id[:8]}.{done + i}.raw.wav" for i, n in enumerate(final_names)]
            else:
                out_names = final_names
            task = build_task(
                line_id=line["id"], project_id=ctx.project["id"], fields=fields, plan=plan, data_dir=self.paths.data_dir,
                fingerprint=fingerprint, fingerprint_parts=parts, model_kind=settings["model_kind"], base_seed=base,
                first_index=done, count=size, out_names=out_names, job_id=job_id,
            )
            self._current.update({"stage": "generating", "step": None, "chunk": size, "done_in_job": done, "requested_in_job": requested})
            self._publish_status(force=True)
            if not self._can_run_local(job_id):
                return
            raw_paths = [folder / n for n in out_names] if fmt == "mp3" else []
            for rp in raw_paths:
                rp.unlink(missing_ok=True)
            started = time.monotonic()
            try:
                try:
                    result = runner.run(task, settings, folder, canceled=self._stop_current.is_set)
                except WorkerReplyError as exc:
                    smaller = halve(runner.chunk_size) if exc.code == "OOM" else None
                    if smaller is None:
                        raise
                    log.info("Out of GPU memory with %d takes per call; trying %d", runner.chunk_size, smaller)
                    runner.chunk_size = smaller
                    continue
                if fmt == "mp3":
                    encoded_paths: list[Path] = []
                    try:
                        for take, final_name in zip(result.get("takes", []), final_names, strict=True):
                            target = folder / final_name
                            encode_wav_to_mp3(
                                Path(take["path"]), target, bitrate_kbps=bitrate, ffmpeg_path=ffmpeg_path,
                            )
                            encoded_paths.append(target)
                            take["path"] = str(target)
                    except AudioCodecError as exc:
                        for mp3 in encoded_paths:
                            mp3.unlink(missing_ok=True)
                        self._finish(job_id, "failed", exc.code, {"detail": exc.detail})
                        return None
                    except Exception:
                        for mp3 in encoded_paths:
                            mp3.unlink(missing_ok=True)
                        raise
            finally:
                for rp in raw_paths:
                    rp.unlink(missing_ok=True)
            self._recent.append((size, time.monotonic() - started))
            self._store_takes(job_id, ctx, plan, task, fields, names, result, settings)
            done += size
        self._finish(job_id, "done")
        return None

    def _prepare(self, job: dict[str, Any], settings: dict[str, Any], options: dict[str, Any]) -> tuple[Any, ...] | None:
        """Voice, text, fingerprint and base seed of a job. None when the job failed here."""
        job_id = job["id"]
        with self.db.readonly() as conn:
            ctx = repo.line_context(conn, job["line_id"], self.paths.data_dir)
            fixed_seed = repo.character_fixed_seed(conn, ctx.line["speaker"]) if ctx else None
        if ctx is None or ctx.line["deleted_at"]:
            self._finish(job_id, "failed", "line_not_found")
            return None
        line = ctx.line
        plan = resolve_voice(
            repo.line_input(line), ctx.character, model_kind=settings["model_kind"], use_lora=not options.get("no_lora")
        )
        if plan.error:
            self._finish(job_id, "failed", plan.error, {"params": plan.error_params})
            return None
        # Stage 5 applies the dictionaries here. Tags stay as written (decision 10-6).
        text = ctx.spoken.text
        if not text:
            self._finish(job_id, "failed", "empty_text")
            return None
        parts = fingerprint_parts(text, plan, model=model_fingerprint(settings), source_text=ctx.spoken.source)
        if options.get("conditions_digest") and (
            not generation_preview.assets_available(plan)
            or options["conditions_digest"] != generation_preview.condition_digest(parts, line, fixed_seed, settings)
        ):
            self._finish(job_id, "failed", "preview_changed")
            return None
        base = options.get("resolved_base_seed")
        if base is None:
            line_seed = line["seed"] if line["seed"] is not None else fixed_seed
            base = job_base_seed(explicit=options.get("base_seed"), line_seed=line_seed, first_generation=not ctx.has_takes)
            self._save_base_seed(job_id, base)
        return ctx, plan, sampling_fields(plan, text), parts, combine(parts), base

    # ------------------------------------------------------------------------- batches
    MAX_BATCH_JOBS = 500

    def _save_base_seed(self, job_id: str, base: int) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE generation_jobs SET options_json = json_set(options_json, '$.resolved_base_seed', ?) "
                "WHERE id = ? AND status = 'running'", (base, job_id),
            )

    # ---------------------------------------------------------------------------- trials
    def _prepare_trial(self, job: dict[str, Any], settings: dict[str, Any]) -> tuple[Any, ...] | None:
        """Voice, text, fingerprint and base seed of a trial job (K-1). None when the job failed here."""
        job_id = job["id"]
        try:
            with self.db.readonly() as conn:
                ctx = trial_context(conn, job, self.paths.data_dir)
                fixed_seed = repo.character_fixed_seed(conn, ctx.line["speaker"]) if ctx.line["speaker"] else None
        except AppError as exc:
            self._finish(job_id, "failed", exc.code, {"params": exc.params})
            return None
        plan = resolve_voice(repo.line_input(ctx.line), ctx.character, model_kind=settings["model_kind"])
        if plan.error:
            self._finish(job_id, "failed", plan.error, {"params": plan.error_params})
            return None
        text = ctx.spoken.text
        if not text:
            self._finish(job_id, "failed", "empty_text")
            return None
        parts = fingerprint_parts(text, plan, model=model_fingerprint(settings), source_text=ctx.spoken.source)
        options = loads_json(job["options_json"], {})
        base = options.get("resolved_base_seed")
        if base is None:
            seed = ctx.request.get("seed")
            base = job_base_seed(explicit=None, line_seed=seed if seed is not None else fixed_seed, first_generation=True)
            self._save_base_seed(job_id, base)
        return ctx, plan, sampling_fields(plan, text), parts, combine(parts), base

    def _trial_task(self, job: dict[str, Any], prepared: tuple[Any, ...], settings: dict[str, Any], *,
                    first_index: int, count: int, out_names: list[str] | None = None) -> dict[str, Any]:
        ctx, plan, fields, parts, fingerprint, base = prepared
        task = build_task(
            line_id=job["id"], project_id=ctx.request.get("project_id") or "", fields=fields, plan=plan,
            data_dir=self.paths.data_dir, fingerprint=fingerprint, fingerprint_parts=parts,
            model_kind=settings["model_kind"], base_seed=base, first_index=first_index, count=count,
            out_names=out_names, job_id=job["id"],
        )
        task["trial"] = {"job_id": job["id"], "kind": job["kind"]}
        return task

    def trial_conditions(self, ctx: TrialContext, plan: Any, fields: dict[str, Any], runtime: dict[str, Any],
                         settings: dict[str, Any]) -> dict[str, Any]:
        return {
            "model": {"kind": settings["model_kind"], **(runtime.get("model") or {})},
            "request": dict(fields),
            "voice": {"mode": plan.mode, "character": plan.character_slug, "ref_set": plan.ref_set_name},
            "speed": plan.speed, "warnings": plan.warnings,
            "location": runtime.get("location", "local"), "gpu": runtime.get("gpu_name"),
            "dictionary_entries": sorted(ctx.spoken.applied), "source_text": ctx.spoken.source,
            **_audio_conditions(settings),
        }

    def _run_trial_job(self, job: dict[str, Any], settings: dict[str, Any], runner: Runner) -> None:
        job_id = job["id"]
        fmt = settings.get("take_audio_format", "wav")
        bitrate = int(settings.get("take_mp3_bitrate_kbps", 192))
        ffmpeg_path = settings.get("ffmpeg_path", "")
        if fmt == "mp3":
            try:
                ensure_ffmpeg(ffmpeg_path)
            except AudioCodecError as exc:
                self._finish(job_id, "failed", exc.code, {"detail": exc.detail})
                return None
        prepared = self._prepare_trial(job, settings)
        if prepared is None:
            return None
        ctx, plan, fields = prepared[0], prepared[1], prepared[2]
        folder = self.paths.trials_dir
        folder.mkdir(parents=True, exist_ok=True)
        done, requested = int(job["done_count"]), int(job["requested_count"])
        final_names = trial_file_names(job_id, done, requested - done, folder, ext=audio_ext(fmt))
        if fmt == "mp3":
            out_names = [f".{Path(n).stem[:40]}.{job_id[:8]}.{done + i}.raw.wav" for i, n in enumerate(final_names)]
        else:
            out_names = final_names
        task = self._trial_task(job, prepared, settings, first_index=done, count=requested - done, out_names=out_names)
        self._current.update({"stage": "generating", "chunk": requested - done})
        self._publish_status(force=True)
        if not self._can_run_local(job_id):
            return
        raw_paths = [folder / n for n in out_names] if fmt == "mp3" else []
        for rp in raw_paths:
            rp.unlink(missing_ok=True)
        try:
            result = runner.run(task, settings, folder, canceled=self._stop_current.is_set)
            if fmt == "mp3":
                encoded_paths: list[Path] = []
                try:
                    for take, final_name in zip(result.get("takes", []), final_names, strict=True):
                        target = folder / final_name
                        encode_wav_to_mp3(
                            Path(take["path"]), target, bitrate_kbps=bitrate, ffmpeg_path=ffmpeg_path,
                        )
                        encoded_paths.append(target)
                        take["path"] = str(target)
                except AudioCodecError as exc:
                    for mp3 in encoded_paths:
                        mp3.unlink(missing_ok=True)
                    self._finish(job_id, "failed", exc.code, {"detail": exc.detail})
                    return None
                except Exception:
                    for mp3 in encoded_paths:
                        mp3.unlink(missing_ok=True)
                    raise
        finally:
            for rp in raw_paths:
                rp.unlink(missing_ok=True)
        runtime = result.get("runtime") or {}
        conditions = self.trial_conditions(ctx, plan, fields, runtime, settings)
        files = [(Path(t["path"]), int(t["seed"]), float(t["duration_sec"]), int(t["sample_rate"])) for t in result.get("takes", [])]
        with self.db.transaction() as conn:
            if not repo.generation_job_running(conn, job_id):
                return
            ids = record_trials(conn, self.paths, ctx, files, conditions)
            conn.execute("UPDATE generation_jobs SET done_count = ? WHERE id = ?", (done + len(ids), job_id))
        for trial_id in ids:
            self.bus.publish({"type": "trial", "job_id": job_id, "trial_id": trial_id})
        self._finish(job_id, "done")
        return None

    def _run_batch(self, location: str, runner: Any) -> None:
        """All waiting jobs of a batch runner (Colab) in one go (D-46): one rented GPU, one package."""
        settings = self.settings.get_all()
        with self.db.readonly() as conn:
            rows = [dict(r) for r in conn.execute(
                "SELECT * FROM generation_jobs WHERE status = 'queued' ORDER BY queue_order, created_at"
            )]
        jobs = [j for j in rows if loads_json(j["options_json"], {}).get("location", "local") == location][: self.MAX_BATCH_JOBS]
        tasks: list[dict[str, Any]] = []
        requested: dict[str, int] = {}
        for selected in jobs:
            with self._cond:
                if self._paused or self._stopping:
                    break
                job = self._claim(selected["id"], location)
            if job is None:
                continue
            options = loads_json(job["options_json"], {})
            left = int(job["requested_count"]) - int(job["done_count"])
            if left <= 0:
                self._finish(job["id"], "done")
                continue
            if job["kind"] != "line":
                trial = self._prepare_trial(job, settings)
                if trial is None:
                    continue
                tasks.append(self._trial_task(job, trial, settings, first_index=int(job["done_count"]), count=left))
                requested[job["id"]] = int(job["requested_count"])
                continue
            prepared = self._prepare(job, settings, options)
            if prepared is None:
                continue
            ctx, plan, fields, parts, fingerprint, base = prepared
            tasks.append(build_task(
                line_id=ctx.line["id"], project_id=ctx.project["id"], fields=fields, plan=plan, data_dir=self.paths.data_dir,
                fingerprint=fingerprint, fingerprint_parts=parts, model_kind=settings["model_kind"], base_seed=base,
                first_index=int(job["done_count"]), count=left, job_id=job["id"],
            ))
            requested[job["id"]] = int(job["requested_count"])
        with self._cond:
            with self.db.readonly() as conn:
                running_locations = dict(conn.execute(
                    "SELECT id, json_extract(options_json, '$.location') FROM generation_jobs WHERE status = 'running'"
                ).fetchall())
            ready = []
            for task in tasks:
                job_id = task["job_id"]
                if job_id not in running_locations:
                    continue
                if self._paused or self._stopping:
                    self._park(job_id, "paused")
                elif running_locations[job_id] != location:
                    self._park(job_id, "queued")
                else:
                    ready.append(task)
            if not ready:
                return
            first = ready[0]
            self._batch_jobs = {task["job_id"] for task in ready}
            self._current = {"job_id": first["job_id"], "line_id": first["line_id"], "stage": "preparing", "step": None,
                             "location": location, "batch_lines": len(ready)}
            self._current_runner = runner
        self._publish_status(force=True)
        last_take = [time.monotonic()]

        def on_status(update: dict[str, Any]) -> None:
            if self._current is not None:
                self._current.update({k: v for k, v in update.items() if v is not None})
            self._publish_status(force=update.get("stage") != "generating")

        def on_take(task: dict[str, Any], take_ids: list[str]) -> None:
            now = time.monotonic()
            self._recent.append((len(take_ids), now - last_take[0]))
            last_take[0] = now
            self._publish_status(force=True)

        outcome = {"tasks": {}}
        if settings.get("take_audio_format", "wav") == "mp3":
            try:
                ensure_ffmpeg(settings.get("ffmpeg_path", ""))
            except AudioCodecError as exc:
                for task in ready:
                    self._finish(task["job_id"], "failed", exc.code, {"detail": exc.detail})
                return
        if not self._stop_current.is_set():
            outcome = runner.run_batch(
                ready, settings, on_status=on_status, on_take=on_take, canceled=self._stop_current.is_set,
            )
        with self._cond:
            for task in ready:
                job_id = task["job_id"]
                with self.db.readonly() as conn:
                    row = conn.execute(
                        "SELECT done_count FROM generation_jobs WHERE id = ? AND status = 'running'", (job_id,)
                    ).fetchone()
                if row is None:
                    continue
                error = outcome["tasks"].get(task["task_id"], {}).get("error")
                if row["done_count"] >= requested[job_id]:
                    self._finish(job_id, "done")
                elif self._paused or self._stopping:
                    self._park(job_id, "paused")
                elif self._stop_current.is_set():
                    self._park(job_id, "queued")
                else:
                    self._finish(job_id, "failed", error or outcome.get("error") or "colab_incomplete")

    def _store_takes(
        self, job_id: str, ctx: repo.LineContext, plan: Any, task: dict[str, Any], fields: dict[str, Any],
        names: list[tuple[int, str]], result: dict[str, Any], settings: dict[str, Any],
    ) -> None:
        runtime = result.get("runtime") or {}
        now = utc_now_iso()
        done = task["first_index"]
        with self.db.transaction() as conn:
            if not repo.generation_job_running(conn, job_id):
                return
            for index, ((take_no, _), take) in enumerate(zip(names, result.get("takes", []), strict=True)):
                path = Path(take["path"]).resolve()
                expected = candidate_seed(task["base_seed"], done + index)
                if int(take["seed"]) != expected:
                    log.warning("Seed differs from the plan: %s != %s", take["seed"], expected)
                conditions = {
                    "model": {"kind": settings["model_kind"], **(runtime.get("model") or {})},
                    "irodori_commit": (runtime.get("versions") or {}).get("irodori_commit"),
                    "request": dict(fields),
                    "voice": {
                        "mode": plan.mode, "character": plan.character_slug, "ref_set": plan.ref_set_name,
                        "ref_files": [{"path": str(p), "sha256": s} for p, s in zip(plan.ref_paths, plan.ref_sha256, strict=True)],
                        "speaker_inversion_sha256": plan.si_sha256, "lora_sha256": plan.lora_sha256,
                    },
                    "speed": plan.speed,
                    "warnings": plan.warnings,
                    "messages": result.get("messages", []),
                    "head_trim_sec": take.get("head_trim_sec"),
                    "num_candidates_in_call": len(names),
                    "location": runtime.get("location", "local"),
                    "gpu": runtime.get("gpu_name"),
                    "versions": runtime.get("versions") or {},
                    **_audio_conditions(settings),
                    "line_detail": {
                        "reading": ctx.line["reading"],
                        "style_caption": ctx.line["style_caption"],
                        "ref_set_name": ctx.line["ref_set_name"],
                        "voice_caption": ctx.line["voice_caption"],
                        "speed": ctx.line["speed"],
                        "seed": ctx.line["seed"],
                        "cfg_override": loads_json(ctx.line["cfg_override_json"], {}),
                    },
                }
                take_id = insert_take(
                    conn, line_id=ctx.line["id"], take_no=take_no,
                    file_rel_path=path.relative_to(self.paths.data_dir.resolve()).as_posix(),
                    duration_sec=take["duration_sec"], sample_rate=take["sample_rate"], seed=take["seed"],
                    base_seed=task["base_seed"], candidate_index=done + index, fingerprint=task["fingerprint"],
                    fingerprint_parts=task["fingerprint_parts"], conditions=conditions, job_id=job_id, created_at=now,
                    location=runtime.get("location", "local"), gpu_name=runtime.get("gpu_name"), task_id=task["task_id"],
                )
                self.bus.publish({"type": "take", "line_id": ctx.line["id"], "take_id": take_id, "take_no": take_no})
            conn.execute(
                "UPDATE generation_jobs SET done_count = ? WHERE id = ?", (done + len(names), job_id)
            )

    # ---------------------------------------------------------------------------- events
    def _on_worker_event(self, event: dict[str, Any]) -> None:
        current = self._current
        if not current or event.get("job_id") != current.get("job_id"):
            return
        if event.get("event") == "step":
            current["step"] = {"done": event.get("done"), "total": event.get("total")}
        elif event.get("event") == "stage":
            current["stage"] = event.get("stage")
        self._publish_status()

    def publish_status(self) -> None:
        """Send the current status to the screen now (for example when the Colab GPU stopped)."""
        self._publish_status(force=True)

    def _publish_status(self, *, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._last_status < STATUS_INTERVAL:
            return
        self._last_status = now
        try:
            self.bus.publish({"type": "status", "status": self.status()})
        except Exception:  # noqa: BLE001 - status is best effort
            log.debug("status publish failed", exc_info=True)
