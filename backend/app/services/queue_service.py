"""Persistent SQLite job queue and background worker for non-blocking TTS synthesis."""
from __future__ import annotations

import asyncio
import logging
import threading
import time
from pathlib import Path
from typing import Any

from app.core.config import SYSTEM_UNASSIGNED_FILENAME_TAG, SYSTEM_UNASSIGNED_SLUG, AppPaths
from app.core.security import (
    DiskSpaceError,
    build_safe_filename,
    ensure_sufficient_disk_space,
    format_local_yymmdd,
    format_target_seconds_tag,
    resolve_unique_file_path,
)
from app.db.database import Database, dumps_json, new_id, utc_now_iso
from app.domain.config_resolver import resolve_effective_config
from app.domain.lora_compat import classify_generation_error
from app.engines.base import EngineSynthesisRequest, TTSEngineAdapter
from app.services.dictionary_service import strip_ruby_to_subtitle
from app.services.repository import StudioRepository, _row_to_job
from app.services.shortcut_service import ensure_projects_export_shortcut

logger = logging.getLogger(__name__)


class EventBroadcaster:
    """In-memory pub/sub for SSE clients."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]] = []

    def subscribe(self, loop: asyncio.AbstractEventLoop) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
        with self._lock:
            self._subscribers.append((loop, q))
        return q

    def unsubscribe(self, q: asyncio.Queue[dict[str, Any]]) -> None:
        with self._lock:
            self._subscribers = [(lp, sub) for lp, sub in self._subscribers if sub is not q]

    def publish(self, event_type: str, payload: dict[str, Any]) -> None:
        msg = {"event": event_type, "data": payload, "timestamp": utc_now_iso()}
        with self._lock:
            subs = list(self._subscribers)
        for loop, q in subs:
            def _push(target_q: asyncio.Queue[dict[str, Any]] = q) -> None:
                try:
                    target_q.put_nowait(msg)
                except asyncio.QueueFull:
                    pass

            try:
                loop.call_soon_threadsafe(_push)
            except RuntimeError:
                pass


class GenerationQueueService:
    """Single-worker persistent generation queue with crash recovery & immutable snapshots."""

    def __init__(
        self,
        *,
        db: Database,
        paths: AppPaths,
        repo: StudioRepository,
        engine: TTSEngineAdapter,
        broadcaster: EventBroadcaster | None = None,
    ) -> None:
        self.db = db
        self.paths = paths
        self.repo = repo
        self.engine = engine
        self.broadcaster = broadcaster or EventBroadcaster()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._paused = False
        self._state_lock = threading.RLock()
        self._current_job_id: str | None = None
        self._current_started_mono: float | None = None
        self._recent_durations: list[float] = []
        self._thread: threading.Thread | None = None

    def recover_interrupted_jobs(self) -> int:
        """Mark any leftover 'running' jobs from an unexpected shutdown as 'interrupted'."""
        now = utc_now_iso()
        with self.db.transaction() as conn:
            rows = conn.execute(
                "SELECT id, dialogue_character_id FROM generation_jobs WHERE status = 'running'"
            ).fetchall()
            if not rows:
                return 0
            conn.execute(
                """
                UPDATE generation_jobs
                SET status = 'interrupted',
                    error_code = 'INTERRUPTED',
                    error_message = '前回の異常終了または再起動により生成が中断されました。再試行できます。',
                    finished_at = ?
                WHERE status = 'running'
                """,
                (now,),
            )
            for r in rows:
                if r["dialogue_character_id"]:
                    conn.execute(
                        "UPDATE dialogue_characters SET generation_status = 'interrupted', updated_at = ? WHERE id = ?",
                        (now, r["dialogue_character_id"]),
                    )
        return len(rows)

    def start(self) -> None:
        self.recover_interrupted_jobs()
        with self._state_lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._run_loop, name="irodori-queue-worker", daemon=True
            )
            self._thread.start()
            self._wake.set()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=10.0)
        self.engine.shutdown()

    def pause(self) -> dict[str, Any]:
        with self._state_lock:
            self._paused = True
        st = self.get_summary()
        self.broadcaster.publish("queue_state", st)
        return st

    def resume(self) -> dict[str, Any]:
        with self._state_lock:
            self._paused = False
        self._wake.set()
        st = self.get_summary()
        self.broadcaster.publish("queue_state", st)
        return st

    def validate_targets(
        self,
        dialogue_character_ids: list[str],
        job_overrides: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        valid: list[dict[str, Any]] = []
        invalid: list[dict[str, Any]] = []
        for dc_id in dialogue_character_ids:
            try:
                resolved, ctx = self.repo.resolve_for_dialogue_character(dc_id, job_overrides)
                entry = {
                    "dialogue_character_id": dc_id,
                    "dialogue_id": ctx["dialogue"]["id"],
                    "external_id": ctx["dialogue"]["external_id"],
                    "character_slug": ctx["character"]["slug"],
                    "character_name": ctx["character"]["name"],
                    "resolved_tts_text": resolved.resolved_tts_text,
                    "caption": resolved.caption,
                    "base_model": resolved.base_model,
                    "speaker_mode": resolved.speaker_mode,
                    "duration_mode": resolved.duration_mode,
                    "speed": resolved.speed,
                    "duration_scale": resolved.duration_scale,
                    "seconds": resolved.seconds,
                    "warnings": resolved.warnings,
                    "errors": resolved.errors,
                }
                if resolved.errors:
                    invalid.append(entry)
                else:
                    valid.append(entry)
            except KeyError as exc:
                invalid.append(
                    {
                        "dialogue_character_id": dc_id,
                        "errors": [str(exc)],
                        "warnings": [],
                    }
                )
        return {
            "total": len(dialogue_character_ids),
            "valid_count": len(valid),
            "invalid_count": len(invalid),
            "valid": valid,
            "invalid": invalid,
        }

    def enqueue_batch(
        self,
        dialogue_character_ids: list[str],
        *,
        num_candidates: int = 1,
        priority: int = 100,
        skip_invalid: bool = False,
        job_overrides: dict[str, Any] | None = None,
        order_strategy: str = "script_order",
    ) -> dict[str, Any]:
        if not dialogue_character_ids:
            return {"batch_id": None, "enqueued": [], "skipped": [], "order_strategy": order_strategy}
        batch_id = new_id()
        enqueued: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []
        prepared: list[tuple[str, str, dict[str, Any], str]] = []

        for dc_id in dialogue_character_ids:
            resolved, ctx = self.repo.resolve_for_dialogue_character(dc_id, job_overrides)
            if resolved.errors:
                item = {
                    "dialogue_character_id": dc_id,
                    "external_id": ctx["dialogue"]["external_id"],
                    "character_name": ctx["character"]["name"],
                    "errors": resolved.errors,
                }
                if not skip_invalid:
                    raise ValueError(
                        f"生成前検証エラー ({ctx['dialogue']['external_id']} / {ctx['character']['name']}): "
                        + "; ".join(resolved.errors)
                    )
                skipped.append(item)
                continue
            snapshot = resolved.to_snapshot_dict()
            snapshot["dialogue_id"] = ctx["dialogue"]["id"]
            snapshot["external_id"] = ctx["dialogue"]["external_id"]
            snapshot["order_index"] = int(ctx.get("order_index", 1))
            snapshot["scene_id"] = ctx["dialogue"]["scene_id"]
            snapshot["cut_id"] = ctx["dialogue"]["cut_id"]
            snapshot["text"] = ctx["dialogue"]["text"]
            snapshot["character_id"] = ctx["character"]["id"]
            snapshot["character_slug"] = ctx["character"]["slug"]
            snapshot["character_name"] = ctx["character"]["name"]
            snapshot["preset_id"] = ctx["preset"]["id"] if ctx["preset"] else None
            snapshot["preset_name"] = ctx["preset"]["name"] if ctx["preset"] else None
            snapshot["order_strategy"] = order_strategy
            prepared.append(
                (ctx["project"]["id"], dc_id, snapshot, resolved.effective_generation_hash)
            )

        # Stable grouping for model/LoRA or character execution order (never mutates dialogue sort_order)
        if order_strategy == "optimize_model_lora" and len(prepared) > 1:
            group_order: dict[tuple[str, str, str, str], int] = {}
            for _, _, snap, _ in prepared:
                gk = (
                    str(snap.get("base_model") or ""),
                    str(snap.get("model_precision") or ""),
                    str(snap.get("lora_adapter") or ""),
                    str(snap.get("speaker_mode") or ""),
                )
                if gk not in group_order:
                    group_order[gk] = len(group_order)
            prepared.sort(
                key=lambda item: group_order[
                    (
                        str(item[2].get("base_model") or ""),
                        str(item[2].get("model_precision") or ""),
                        str(item[2].get("lora_adapter") or ""),
                        str(item[2].get("speaker_mode") or ""),
                    )
                ]
            )
        elif order_strategy == "by_character" and len(prepared) > 1:
            char_order: dict[str, int] = {}
            for _, _, snap, _ in prepared:
                ck = str(snap.get("character_id") or "")
                if ck not in char_order:
                    char_order[ck] = len(char_order)
            prepared.sort(key=lambda item: char_order[str(item[2].get("character_id") or "")])

        now = utc_now_iso()
        with self.db.transaction() as conn:
            max_q = conn.execute(
                "SELECT COALESCE(MAX(queue_order), 0) AS m FROM generation_jobs"
            ).fetchone()["m"]
            for idx, (project_id, dc_id, snapshot, gen_hash) in enumerate(prepared, start=1):
                job_id = new_id()
                conn.execute(
                    """
                    INSERT INTO generation_jobs (
                        id, batch_id, project_id, dialogue_character_id, job_kind,
                        status, priority, queue_order, num_candidates,
                        snapshot_json, effective_generation_hash, created_at
                    ) VALUES (?, ?, ?, ?, 'dialogue', 'queued', ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        job_id,
                        batch_id,
                        project_id,
                        dc_id,
                        int(priority),
                        int(max_q) + idx,
                        max(1, int(num_candidates)),
                        dumps_json(snapshot),
                        gen_hash,
                        now,
                    ),
                )
                conn.execute(
                    "UPDATE dialogue_characters SET generation_status = 'queued', updated_at = ? WHERE id = ?",
                    (now, dc_id),
                )
                row = conn.execute("SELECT * FROM generation_jobs WHERE id = ?", (job_id,)).fetchone()
                enqueued.append(_row_to_job(row))

        self._wake.set()
        self.broadcaster.publish("queue_updated", self.get_summary())
        return {
            "batch_id": batch_id,
            "order_strategy": order_strategy,
            "enqueued": enqueued,
            "skipped": skipped,
        }

    def enqueue_retake(
        self,
        dc_id: str,
        *,
        base_take_id: str | None = None,
        seed_mode: str = "new",  # new | same | fixed
        fixed_seed: int | None = None,
        use_latest_preset: bool = True,
        caption_override: str | None = None,
        tts_text_override: str | None = None,
        duration_mode: str | None = None,
        speed_override: float | None = None,
        target_seconds_override: float | None = None,
        num_candidates: int = 1,
        use_lora: bool | None = None,
    ) -> dict[str, Any]:
        overrides: dict[str, Any] = {}
        base_snap: dict[str, Any] = {}
        if base_take_id:
            take = self.repo.get_take(base_take_id)
            if take:
                base_snap = take["snapshot"]

        if not use_latest_preset and base_snap:
            for k in (
                "base_model",
                "model_precision",
                "speaker_mode",
                "lora_adapter",
            ):
                if k in base_snap:
                    overrides[k if k != "lora_adapter" else "lora_adapter_path"] = base_snap[k]
            if base_snap.get("ref_wav"):
                overrides["ref_audio_paths"] = [base_snap["ref_wav"]]
            elif base_snap.get("ref_wavs"):
                overrides["ref_audio_paths"] = base_snap["ref_wavs"]
            if base_snap.get("ref_embed"):
                overrides["speaker_inversion_path"] = base_snap["ref_embed"]

        if seed_mode == "same" and base_snap:
            take = self.repo.get_take(base_take_id) if base_take_id else None
            if take and take["used_seed"] is not None:
                overrides["seed"] = int(take["used_seed"])
        elif seed_mode == "fixed" and fixed_seed is not None:
            overrides["seed"] = int(fixed_seed)
        elif seed_mode == "new":
            overrides["seed"] = None

        if caption_override is not None:
            overrides["caption"] = caption_override
        if tts_text_override is not None:
            overrides["tts_text"] = tts_text_override
        if duration_mode is not None:
            overrides["duration_mode"] = duration_mode
        if target_seconds_override is not None:
            overrides["duration_mode"] = "seconds"
            overrides["target_seconds"] = float(target_seconds_override)
        elif speed_override is not None:
            overrides["duration_mode"] = "speed"
            overrides["speed"] = float(speed_override)
        if use_lora is False:
            overrides["lora_enabled"] = False

        return self.enqueue_batch(
            [dc_id],
            num_candidates=num_candidates,
            priority=50,
            job_overrides=overrides,
        )

    def synthesize_preview_sync(
        self,
        *,
        text: str,
        preset_id: str | None = None,
        caption: str | None = None,
        duration_mode: str | None = None,
        speed: float = 1.0,
        target_seconds: float | None = None,
        apply_dictionary: bool = True,
        seed: int | None = None,
    ) -> dict[str, Any]:
        """Run a quick preview synthesis for preset or dictionary testing (stored in cache/previews)."""
        app_settings = self.repo.get_app_settings()
        preset = self.repo.get_preset(preset_id) if preset_id else None
        rules, _ = (
            self.repo.load_effective_dictionary_rules(preset_id=preset["id"] if preset else None)
            if apply_dictionary
            else ([], set())
        )
        dc_duration_mode = duration_mode
        if dc_duration_mode is None:
            if target_seconds is not None:
                dc_duration_mode = "seconds"
            elif abs(speed - 1.0) > 1e-6:
                dc_duration_mode = "speed"
            elif preset and preset.get("duration_mode"):
                dc_duration_mode = None  # inherit from preset
            else:
                dc_duration_mode = "auto"

        resolved = resolve_effective_config(
            app_settings=app_settings,
            project_defaults={},
            preset=preset,
            dialogue={"text": text, "tts_text": None, "common_caption": None, "common_speed": None},
            dialogue_character={
                "tts_text": None,
                "dictionary_enabled": apply_dictionary,
                "apply_dictionary_to_manual_tts": True,
                "caption_mode": "preset_plus_character_line",
                "caption": caption,
                "duration_mode": dc_duration_mode,
                "speed": speed if abs(speed - 1.0) > 1e-6 or dc_duration_mode == "speed" else None,
                "target_seconds": target_seconds,
                "seed": seed,
            },
            dictionary_rules=rules,
        )
        if resolved.errors:
            raise ValueError("; ".join(resolved.errors))

        preview_id = new_id()[:12]
        out_path = resolve_unique_file_path(self.paths.previews_dir, f"preview_{preview_id}.wav")
        req = self._build_engine_request(resolved.to_snapshot_dict(), [out_path], app_settings, 1)
        result = self.engine.synthesize(req)
        meta = result.files[0]
        return {
            "preview_id": preview_id,
            "file_path": meta.file_path,
            "duration_ms": meta.duration_ms,
            "sample_rate": meta.sample_rate,
            "used_seed": result.used_seed,
            "elapsed_sec": result.elapsed_sec,
            "is_mock": result.is_mock,
            "resolved_tts_text": resolved.resolved_tts_text,
            "final_caption": resolved.caption,
            "duration_mode": resolved.duration_mode,
            "target_seconds": resolved.seconds,
            "warnings": resolved.warnings,
            "applied_dictionary": resolved.dictionary_result.to_dict(),
            "messages": result.messages,
        }

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self.db.readonly() as conn:
            row = conn.execute(
                "SELECT * FROM generation_jobs WHERE id = ?",
                (job_id,),
            ).fetchone()
        return _row_to_job(row) if row else None

    def list_jobs(
        self,
        limit: int = 100,
        *,
        job_ids: list[str] | None = None,
        project_id: str | None = None,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        where_clauses: list[str] = []
        params: list[Any] = []
        if job_ids is not None:
            cleaned_ids = [jid.strip() for jid in job_ids if jid and jid.strip()]
            if not cleaned_ids:
                return []
            placeholders = ", ".join("?" for _ in cleaned_ids)
            where_clauses.append(f"id IN ({placeholders})")
            params.extend(cleaned_ids)
        if project_id is not None and project_id.strip():
            where_clauses.append("project_id = ?")
            params.append(project_id.strip())
        if status is not None and status.strip():
            where_clauses.append("status = ?")
            params.append(status.strip())
        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        params.append(limit)
        with self.db.readonly() as conn:
            rows = conn.execute(
                f"""
                SELECT * FROM generation_jobs
                {where_sql}
                ORDER BY
                    CASE status
                        WHEN 'running' THEN 0
                        WHEN 'queued' THEN 1
                        WHEN 'interrupted' THEN 2
                        WHEN 'failed' THEN 3
                        ELSE 4
                    END ASC,
                    priority ASC,
                    queue_order ASC,
                    created_at DESC
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
        return [_row_to_job(r) for r in rows]

    def cancel_job(self, job_id: str) -> dict[str, Any] | None:
        now = utc_now_iso()
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM generation_jobs WHERE id = ?", (job_id,)).fetchone()
            if not row:
                return None
            if row["status"] != "queued":
                raise ValueError("待機中（queued）のジョブのみ取り消し可能です。")
            conn.execute(
                "UPDATE generation_jobs SET status = 'cancelled', finished_at = ? WHERE id = ?",
                (now, job_id),
            )
            if row["dialogue_character_id"]:
                take_cnt = conn.execute(
                    "SELECT COUNT(*) AS c FROM audio_takes WHERE dialogue_character_id = ?",
                    (row["dialogue_character_id"],),
                ).fetchone()["c"]
                restored_status = "generated" if take_cnt > 0 else "not_generated"
                conn.execute(
                    "UPDATE dialogue_characters SET generation_status = ?, updated_at = ? WHERE id = ?",
                    (restored_status, now, row["dialogue_character_id"]),
                )
            updated = conn.execute("SELECT * FROM generation_jobs WHERE id = ?", (job_id,)).fetchone()
        self.broadcaster.publish("queue_updated", self.get_summary())
        return _row_to_job(updated)

    def retry_job(self, job_id: str) -> dict[str, Any] | None:
        now = utc_now_iso()
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM generation_jobs WHERE id = ?", (job_id,)).fetchone()
            if not row:
                return None
            if row["status"] not in {"failed", "interrupted", "cancelled"}:
                raise ValueError("失敗・中断・取り消し状態のジョブのみ再試行可能です。")
            conn.execute(
                """
                UPDATE generation_jobs
                SET status = 'queued', error_code = NULL, error_message = NULL,
                    error_detail = NULL, started_at = NULL, finished_at = NULL
                WHERE id = ?
                """,
                (job_id,),
            )
            if row["dialogue_character_id"]:
                conn.execute(
                    "UPDATE dialogue_characters SET generation_status = 'queued', updated_at = ? WHERE id = ?",
                    (now, row["dialogue_character_id"]),
                )
            updated = conn.execute("SELECT * FROM generation_jobs WHERE id = ?", (job_id,)).fetchone()
        self._wake.set()
        self.broadcaster.publish("queue_updated", self.get_summary())
        return _row_to_job(updated)

    def update_job_priority(self, job_id: str, priority: int) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM generation_jobs WHERE id = ?", (job_id,)).fetchone()
            if not row:
                return None
            if row["status"] != "queued":
                raise ValueError("待機中（queued）のジョブのみ優先度を変更できます。")
            conn.execute(
                "UPDATE generation_jobs SET priority = ? WHERE id = ?",
                (int(priority), job_id),
            )
            updated = conn.execute("SELECT * FROM generation_jobs WHERE id = ?", (job_id,)).fetchone()
        self.broadcaster.publish("queue_updated", self.get_summary())
        return _row_to_job(updated)

    def reorder_queued_jobs(self, job_ids: list[str]) -> list[dict[str, Any]]:
        """Reorder queued jobs cleanly while keeping any unspecified queued jobs after them."""
        with self.db.transaction() as conn:
            queued_rows = conn.execute(
                "SELECT id FROM generation_jobs WHERE status = 'queued' ORDER BY queue_order ASC, created_at ASC"
            ).fetchall()
            queued_set = [r["id"] for r in queued_rows]
            valid_given = [jid for jid in job_ids if jid in queued_set]
            seen = set(valid_given)
            rest = [jid for jid in queued_set if jid not in seen]
            final_order = valid_given + rest
            for idx, jid in enumerate(final_order, start=1):
                conn.execute(
                    "UPDATE generation_jobs SET queue_order = ? WHERE id = ?",
                    (idx, jid),
                )
            rows = conn.execute(
                "SELECT * FROM generation_jobs WHERE status = 'queued' ORDER BY priority ASC, queue_order ASC"
            ).fetchall()
        self.broadcaster.publish("queue_updated", self.get_summary())
        return [_row_to_job(r) for r in rows]

    def get_summary(self) -> dict[str, Any]:
        with self.db.readonly() as conn:
            counts_rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM generation_jobs GROUP BY status"
            ).fetchall()
            counts = {r["status"]: int(r["cnt"]) for r in counts_rows}
            running_row = conn.execute(
                "SELECT * FROM generation_jobs WHERE status = 'running' LIMIT 1"
            ).fetchone()

        with self._state_lock:
            paused = self._paused
            elapsed = (
                round(time.monotonic() - self._current_started_mono, 1)
                if self._current_started_mono is not None and running_row is not None
                else 0.0
            )
            avg_sec = (
                sum(self._recent_durations) / len(self._recent_durations)
                if self._recent_durations
                else None
            )

        queued = counts.get("queued", 0)
        running = counts.get("running", 0)
        completed = counts.get("completed", 0)
        failed = counts.get("failed", 0)
        interrupted = counts.get("interrupted", 0)
        cancelled = counts.get("cancelled", 0)
        total = queued + running + completed + failed + interrupted + cancelled

        est_remaining = (
            round(avg_sec * (queued + running), 1)
            if avg_sec is not None and (queued + running) > 0
            else None
        )
        current_job = _row_to_job(running_row) if running_row else None
        return {
            "paused": paused,
            "total": total,
            "queued": queued,
            "running": running,
            "completed": completed,
            "failed": failed,
            "interrupted": interrupted,
            "cancelled": cancelled,
            "current_job": current_job,
            "current_elapsed_sec": elapsed,
            "estimated_remaining_sec": est_remaining,
            "engine": self.engine.status(),
        }

    def _build_engine_request(
        self,
        snapshot: dict[str, Any],
        output_paths: list[Path],
        app_settings: dict[str, Any],
        num_candidates: int,
    ) -> EngineSynthesisRequest:
        return EngineSynthesisRequest(
            text=str(snapshot["resolved_tts_text"]),
            base_model=str(snapshot["base_model"]),
            output_paths=output_paths,
            model_precision=str(snapshot.get("model_precision", "fp32")),
            model_device=str(app_settings.get("default_model_device", "cuda")),
            codec_device=str(app_settings.get("default_codec_device", "cuda")),
            codec_precision="fp32",
            caption=snapshot.get("caption"),
            ref_wav=snapshot.get("ref_wav"),
            ref_wavs=snapshot.get("ref_wavs"),
            ref_latent=snapshot.get("ref_latent"),
            ref_latents=snapshot.get("ref_latents"),
            ref_embed=snapshot.get("ref_embed"),
            no_ref=bool(snapshot.get("no_ref", False)),
            lora_adapter=snapshot.get("lora_adapter"),
            duration_scale=float(snapshot.get("duration_scale", 1.0)),
            seconds=snapshot.get("seconds"),
            num_candidates=num_candidates,
            num_steps=int(snapshot.get("num_steps", 40)),
            cfg_scale_text=float(snapshot.get("cfg_scale_text", 3.0)),
            cfg_scale_caption=float(snapshot.get("cfg_scale_caption", 3.0)),
            cfg_scale_speaker=float(snapshot.get("cfg_scale_speaker", 5.0)),
            cfg_guidance_mode=str(snapshot.get("cfg_guidance_mode", "independent")),
            t_schedule_mode=str(snapshot.get("t_schedule_mode", "linear")),
            sway_coeff=float(snapshot.get("sway_coeff", -1.0)),
            trim_tail=bool(snapshot.get("trim_tail", True)),
            speaker_uncond_mode=str(snapshot.get("speaker_uncond_mode", "mask")),
            seed=snapshot.get("seed"),
        )

    def _claim_next_job(self) -> dict[str, Any] | None:
        with self._state_lock:
            if self._paused:
                return None
        now = utc_now_iso()
        with self.db.transaction() as conn:
            row = conn.execute(
                """
                SELECT * FROM generation_jobs
                WHERE status = 'queued'
                ORDER BY priority ASC, queue_order ASC, created_at ASC
                LIMIT 1
                """
            ).fetchone()
            if not row:
                return None
            conn.execute(
                "UPDATE generation_jobs SET status = 'running', started_at = ? WHERE id = ?",
                (now, row["id"]),
            )
            if row["dialogue_character_id"]:
                conn.execute(
                    "UPDATE dialogue_characters SET generation_status = 'running', updated_at = ? WHERE id = ?",
                    (now, row["dialogue_character_id"]),
                )
            claimed = conn.execute("SELECT * FROM generation_jobs WHERE id = ?", (row["id"],)).fetchone()
        return _row_to_job(claimed)

    def _execute_job(self, job: dict[str, Any]) -> None:
        job_id = job["id"]
        dc_id = job["dialogue_character_id"]
        snapshot = job["snapshot"]
        num_candidates = max(1, int(job.get("num_candidates", 1)))
        app_settings = self.repo.get_app_settings()
        template = app_settings.get("take_filename_template", "{line_id}_{character}_{take}.wav")

        with self._state_lock:
            self._current_job_id = job_id
            self._current_started_mono = time.monotonic()
        self.broadcaster.publish("job_started", self.get_summary())

        t0 = time.monotonic()
        try:
            min_free_mb = max(0, int(app_settings.get("min_free_disk_mb", 500) or 500))
            if min_free_mb > 0:
                ensure_sufficient_disk_space(
                    self.paths.takes_dir,
                    required_bytes=min_free_mb * 1024 * 1024,
                )
            with self.db.readonly() as conn:
                max_take = conn.execute(
                    "SELECT COALESCE(MAX(take_number), 0) AS m FROM audio_takes WHERE dialogue_character_id = ?",
                    (dc_id,),
                ).fetchone()["m"]

            exports_projects_dir = self.paths.exports_dir / "projects"
            project_dir = self.paths.takes_dir / (job["project_id"] or "default")
            if not project_dir.exists():
                project_dir.mkdir(parents=True, exist_ok=True)
                ensure_projects_export_shortcut(project_dir, exports_projects_dir)

            output_paths: list[Path] = []
            take_numbers: list[int] = []
            order_idx = int(snapshot.get("order_index") or 1)
            gen_yymmdd = format_local_yymmdd()
            proj_prefix = str(job["project_id"] or "proj")[:8]
            session_dir = project_dir / f"{gen_yymmdd}_{proj_prefix}"
            if not session_dir.exists():
                session_dir.mkdir(parents=True, exist_ok=True)
                ensure_projects_export_shortcut(session_dir, exports_projects_dir)

            si_active = (
                snapshot.get("speaker_mode") in {"ref_embed", "speaker_inversion"}
                and bool(snapshot.get("ref_embed"))
            )
            lora_active = bool(snapshot.get("lora_adapter"))
            optional_vars = {
                "Speaker Inversion": "_SI" if si_active else "",
                "LoRA": "_LoRA" if lora_active else "",
                "target_seconds": format_target_seconds_tag(
                    snapshot.get("duration_mode") or snapshot.get("speed_mode"),
                    snapshot.get("seconds") if snapshot.get("seconds") is not None else snapshot.get("target_seconds"),
                ),
                "variant": "",
            }
            for idx in range(num_candidates):
                t_num = int(max_take) + 1 + idx
                take_numbers.append(t_num)
                fname = build_safe_filename(
                    template,
                    {
                        "YYMMDD": gen_yymmdd,
                        "order": f"{order_idx:04d}",
                        "order_num": str(order_idx),
                        "project_id": proj_prefix,
                        "scene_id": str(snapshot.get("scene_id") or "scene"),
                        "cut_id": str(snapshot.get("cut_id") or "cut"),
                        "line_id": str(snapshot.get("external_id") or snapshot.get("dialogue_id", "line")[:8]),
                        "character": (
                            SYSTEM_UNASSIGNED_FILENAME_TAG
                            if str(snapshot.get("character_slug") or "") == SYSTEM_UNASSIGNED_SLUG
                            else str(snapshot.get("character_slug") or "char")
                        ),
                        "take": f"take{t_num:03d}",
                        "text": strip_ruby_to_subtitle(
                            str(snapshot.get("text") or snapshot.get("resolved_tts_text") or "")
                        ),
                    },
                    default_ext=".wav",
                    optional_variables=optional_vars,
                )
                output_paths.append(resolve_unique_file_path(session_dir, fname))

            req = self._build_engine_request(snapshot, output_paths, app_settings, num_candidates)
            result = self.engine.synthesize(req)
            elapsed = time.monotonic() - t0
            now = utc_now_iso()

            with self.db.transaction() as conn:
                created_take_ids: list[str] = []
                for t_num, meta in zip(take_numbers, result.files, strict=False):
                    take_id = new_id()
                    snap_copy = dict(snapshot)
                    snap_copy["engine_name"] = result.engine_name
                    snap_copy["engine_is_mock"] = result.is_mock
                    snap_copy["engine_messages"] = result.messages
                    snap_copy["elapsed_sec"] = result.elapsed_sec
                    conn.execute(
                        """
                        INSERT INTO audio_takes (
                            id, dialogue_character_id, job_id, take_number,
                            file_path, file_size, duration_ms, sample_rate, channels,
                            used_seed, snapshot_json, effective_generation_hash,
                            review_status, issue_tags_json, notes, is_incomplete, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'unreviewed', '[]', '', 0, ?)
                        """,
                        (
                            take_id,
                            dc_id,
                            job_id,
                            t_num,
                            meta.file_path,
                            meta.file_size,
                            meta.duration_ms,
                            meta.sample_rate,
                            meta.channels,
                            result.used_seed,
                            dumps_json(snap_copy),
                            job["effective_generation_hash"],
                            now,
                        ),
                    )
                    created_take_ids.append(take_id)

                conn.execute(
                    "UPDATE generation_jobs SET status = 'completed', finished_at = ? WHERE id = ?",
                    (now, job_id),
                )
                # Keep existing adopted selection intact if already chosen; update status to generated
                conn.execute(
                    """
                    UPDATE dialogue_characters
                    SET generation_status = 'generated',
                        staleness_flags_json = '[]',
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (now, dc_id),
                )

            with self._state_lock:
                self._recent_durations.append(elapsed)
                if len(self._recent_durations) > 20:
                    self._recent_durations = self._recent_durations[-20:]
            self.broadcaster.publish(
                "job_completed",
                {"job_id": job_id, "dialogue_character_id": dc_id, "summary": self.get_summary()},
            )
        except Exception as exc:
            logger.exception("Generation job failed: %s", job_id)
            now = utc_now_iso()
            err_msg = str(exc)
            if isinstance(exc, DiskSpaceError):
                err_code, err_short = "DISK_FULL", err_msg
            else:
                err_code, err_short = classify_generation_error(err_msg)
            with self.db.transaction() as conn:
                conn.execute(
                    """
                    UPDATE generation_jobs
                    SET status = 'failed', error_code = ?, error_message = ?, error_detail = ?, finished_at = ?
                    WHERE id = ?
                    """,
                    (err_code, err_short[:500], err_msg, now, job_id),
                )
                if dc_id:
                    conn.execute(
                        "UPDATE dialogue_characters SET generation_status = 'failed', updated_at = ? WHERE id = ?",
                        (now, dc_id),
                    )
            self.broadcaster.publish(
                "job_failed",
                {
                    "job_id": job_id,
                    "dialogue_character_id": dc_id,
                    "error": err_short,
                    "summary": self.get_summary(),
                },
            )
        finally:
            with self._state_lock:
                self._current_job_id = None
                self._current_started_mono = None

    def _run_loop(self) -> None:
        while not self._stop.is_set():
            job = self._claim_next_job()
            if job is None:
                self._wake.wait(timeout=0.5)
                self._wake.clear()
                continue
            self._execute_job(job)

    def wait_until_idle(self, timeout_sec: float = 30.0) -> bool:
        """Helper for deterministic tests: wait until no queued/running jobs remain."""
        deadline = time.monotonic() + timeout_sec
        while time.monotonic() < deadline:
            summary = self.get_summary()
            if summary["queued"] == 0 and summary["running"] == 0:
                return True
            time.sleep(0.05)
        return False
