"""Repository mixin for AudioTakes and non-destructive FFmpeg AudioVariants."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.core.config import AppPaths
from app.core.security import (
    format_local_yymmdd,
    is_path_within_roots,
    resolve_unique_file_path,
    sanitize_filename_segment,
)
from app.db.database import Database, dumps_json, new_id, utc_now_iso
from app.services.audio_service import (
    apply_audio_processing_ffmpeg,
    apply_post_speed_ffmpeg,
    compute_expected_duration_ms,
    format_process_tag,
    format_speed_tag,
    validate_audio_process_params,
    validate_post_speed,
)
from app.services.repositories.mappers import row_to_dc, row_to_take, row_to_variant


class TakeVariantRepositoryMixin:
    db: Database
    paths: AppPaths

    # ---- Takes ----
    def list_takes(self, dc_id: str) -> list[dict[str, Any]]:
        with self.db.readonly() as conn:
            rows = conn.execute(
                "SELECT * FROM audio_takes WHERE dialogue_character_id = ? ORDER BY take_number DESC",
                (dc_id,),
            ).fetchall()
        return [row_to_take(r) for r in rows]

    def get_take(self, take_id: str) -> dict[str, Any] | None:
        with self.db.readonly() as conn:
            row = conn.execute("SELECT * FROM audio_takes WHERE id = ?", (take_id,)).fetchone()
        return row_to_take(row) if row else None

    def update_take_review(
        self,
        take_id: str,
        *,
        review_status: str | None = None,
        issue_tags: list[str] | None = None,
        notes: str | None = None,
    ) -> dict[str, Any] | None:
        existing = self.get_take(take_id)
        if not existing:
            return None
        new_status = review_status if review_status is not None else existing["review_status"]
        new_tags = issue_tags if issue_tags is not None else existing["issue_tags"]
        new_notes = notes if notes is not None else existing["notes"]
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE audio_takes SET review_status = ?, issue_tags_json = ?, notes = ? WHERE id = ?",
                (new_status, dumps_json(new_tags), new_notes, take_id),
            )
            if new_status == "adopted":
                conn.execute(
                    """
                    UPDATE dialogue_characters
                    SET selected_audio_type = 'take', selected_audio_id = ?, review_status = 'adopted', updated_at = ?
                    WHERE id = ?
                    """,
                    (take_id, utc_now_iso(), existing["dialogue_character_id"]),
                )
            elif new_status in {"needs_retake", "hold", "rejected", "unreviewed"}:
                conn.execute(
                    """
                    UPDATE dialogue_characters
                    SET review_status = CASE
                        WHEN selected_audio_id = ? OR selected_audio_id IS NULL THEN ?
                        ELSE review_status
                    END,
                    updated_at = ?
                    WHERE id = ?
                    """,
                    (take_id, new_status, utc_now_iso(), existing["dialogue_character_id"]),
                )
            row = conn.execute("SELECT * FROM audio_takes WHERE id = ?", (take_id,)).fetchone()
        return row_to_take(row)

    def select_adopted_take(self, dc_id: str, take_id: str) -> dict[str, Any] | None:
        take = self.get_take(take_id)
        if not take or take["dialogue_character_id"] != dc_id:
            return None
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute("UPDATE audio_takes SET review_status = 'adopted' WHERE id = ?", (take_id,))
            conn.execute(
                """
                UPDATE dialogue_characters
                SET selected_audio_type = 'take', selected_audio_id = ?, review_status = 'adopted', updated_at = ?
                WHERE id = ?
                """,
                (take_id, now, dc_id),
            )
            row = conn.execute("SELECT * FROM dialogue_characters WHERE id = ?", (dc_id,)).fetchone()
        return row_to_dc(row)

    # ---- Audio Variants ----
    def list_variants(self, dc_id: str) -> list[dict[str, Any]]:
        with self.db.readonly() as conn:
            rows = conn.execute(
                """
                SELECT v.*, t.take_number AS source_take_number, t.duration_ms AS source_duration_ms
                FROM audio_variants v
                JOIN audio_takes t ON t.id = v.source_take_id
                WHERE v.dialogue_character_id = ?
                ORDER BY v.created_at DESC, v.variant_number DESC
                """,
                (dc_id,),
            ).fetchall()
        return [row_to_variant(r) for r in rows]

    def get_variant(self, variant_id: str) -> dict[str, Any] | None:
        with self.db.readonly() as conn:
            row = conn.execute(
                """
                SELECT v.*, t.take_number AS source_take_number, t.duration_ms AS source_duration_ms
                FROM audio_variants v
                JOIN audio_takes t ON t.id = v.source_take_id
                WHERE v.id = ?
                """,
                (variant_id,),
            ).fetchone()
        return row_to_variant(row) if row else None

    def _resolve_variant_source_context(
        self, take_id: str
    ) -> tuple[dict[str, Any], dict[str, Any], Path, Path]:
        take = self.get_take(take_id)
        if not take:
            raise KeyError("元の Take が見つかりません。")
        src_path = Path(take["file_path"])
        if not src_path.is_file():
            raise FileNotFoundError(f"元の音声ファイルが見つかりません: {src_path}")

        dc = self.get_dialogue_character(take["dialogue_character_id"])  # type: ignore[attr-defined]
        if not dc:
            raise KeyError("セリフ×キャラクター割当が見つかりません。")
        dlg = self.get_dialogue(dc["dialogue_id"])  # type: ignore[attr-defined]
        if not dlg:
            raise KeyError("セリフが見つかりません。")
        project_id = dlg["project_id"]

        yymmdd = format_local_yymmdd()
        proj_prefix = str(project_id)[:8]
        out_dir = (self.paths.variants_dir / project_id / f"{yymmdd}_{proj_prefix}").resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        return take, dc, src_path, out_dir

    def _persist_variant_record(
        self,
        *,
        take: dict[str, Any],
        dc: dict[str, Any],
        variant_type: str,
        post_speed: float | None,
        params: dict[str, Any],
        meta: dict[str, Any],
        notes: str,
        adopt_after: bool,
    ) -> dict[str, Any]:
        vid = new_id()
        now = utc_now_iso()
        with self.db.transaction() as conn:
            max_v = conn.execute(
                "SELECT COALESCE(MAX(variant_number), 0) AS m FROM audio_variants WHERE source_take_id = ?",
                (take["id"],),
            ).fetchone()["m"]
            v_num = int(max_v) + 1
            review_status = "adopted" if adopt_after else "unreviewed"
            conn.execute(
                """
                INSERT INTO audio_variants (
                    id, source_take_id, dialogue_character_id, variant_number,
                    variant_type, post_speed, params_json, file_path, file_size,
                    duration_ms, sample_rate, channels, review_status, issue_tags_json, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', ?, ?)
                """,
                (
                    vid,
                    take["id"],
                    dc["id"],
                    v_num,
                    variant_type,
                    post_speed,
                    dumps_json(params),
                    meta["file_path"],
                    int(meta["file_size"]),
                    int(meta["duration_ms"]),
                    int(meta["sample_rate"]),
                    int(meta["channels"]),
                    review_status,
                    notes.strip(),
                    now,
                ),
            )
            if adopt_after:
                conn.execute(
                    """
                    UPDATE dialogue_characters
                    SET selected_audio_type = 'variant', selected_audio_id = ?, review_status = 'adopted', updated_at = ?
                    WHERE id = ?
                    """,
                    (vid, now, dc["id"]),
                )
        variant = self.get_variant(vid)
        assert variant is not None
        return variant

    def _run_batch_variant_creation(
        self,
        *,
        project_id: str,
        dialogue_character_ids: list[str],
        source_mode: str,
        create_one: Callable[[str], dict[str, Any]],
        allow_reuse_fallback: bool,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        if not self.get_project(project_id):  # type: ignore[attr-defined]
            raise KeyError("プロジェクトが見つかりません。")

        created: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []
        failed: list[dict[str, Any]] = []

        for dc_id in dialogue_character_ids:
            dc = self.get_dialogue_character(dc_id)  # type: ignore[attr-defined]
            if not dc:
                skipped.append({"dialogue_character_id": dc_id, "reason": "割当が見つかりません"})
                continue
            dlg = self.get_dialogue(dc["dialogue_id"])  # type: ignore[attr-defined]
            if not dlg or dlg["project_id"] != project_id:
                skipped.append({"dialogue_character_id": dc_id, "reason": "別プロジェクトの割当です"})
                continue

            source_take_id: str | None = None
            if source_mode == "adopted_or_latest" and dc.get("selected_audio_id"):
                if dc.get("selected_audio_type") == "variant":
                    v = self.get_variant(dc["selected_audio_id"])
                    if v:
                        source_take_id = v["source_take_id"]
                elif not allow_reuse_fallback or dc.get("selected_audio_type") in {None, "take"}:
                    source_take_id = dc["selected_audio_id"]

            if not source_take_id:
                takes = self.list_takes(dc_id)
                if takes:
                    source_take_id = takes[0]["id"]

            if not source_take_id:
                skipped.append(
                    {
                        "dialogue_character_id": dc_id,
                        "external_id": dlg.get("external_id", ""),
                        "reason": "未生成（元となる Take がありません）",
                    }
                )
                continue

            try:
                res = create_one(source_take_id)
                created.append(
                    {
                        "dialogue_character_id": dc_id,
                        "external_id": dlg.get("external_id", ""),
                        "source_take_id": source_take_id,
                        "variant_id": res["variant"]["id"],
                        "duration_ms": res["variant"]["duration_ms"],
                        "adopted": res["adopted"],
                    }
                )
            except Exception as exc:
                failed.append(
                    {
                        "dialogue_character_id": dc_id,
                        "external_id": dlg.get("external_id", ""),
                        "error": str(exc),
                    }
                )

        return created, skipped, failed

    def create_speed_variant(
        self,
        take_id: str,
        *,
        post_speed: float,
        notes: str = "",
        adopt_after: bool = False,
    ) -> dict[str, Any]:
        """Create a pitch-preserving FFmpeg atempo variant derived strictly from an original Take."""
        speed_val, warnings = validate_post_speed(post_speed)
        take, dc, src_path, out_dir = self._resolve_variant_source_context(take_id)

        speed_tag = format_speed_tag(speed_val)
        base_stem = sanitize_filename_segment(
            src_path.stem, fallback=f"take{int(take['take_number']):03d}", max_length=120
        )
        out_path = resolve_unique_file_path(out_dir, f"{base_stem}_{speed_tag}.wav")

        meta = apply_post_speed_ffmpeg(src_path, out_path, speed_val)
        src_dur = int(take.get("duration_ms") or 0)
        expected_ms = compute_expected_duration_ms(src_dur, speed_val)
        params = {
            "processor": "ffmpeg_atempo",
            "post_speed": speed_val,
            "source_take_id": take["id"],
            "source_take_number": int(take["take_number"]),
            "source_duration_ms": src_dur,
            "expected_duration_ms": expected_ms,
        }
        variant = self._persist_variant_record(
            take=take,
            dc=dc,
            variant_type="speed",
            post_speed=speed_val,
            params=params,
            meta=meta,
            notes=notes,
            adopt_after=adopt_after,
        )
        return {
            "variant": variant,
            "source_duration_ms": src_dur,
            "expected_duration_ms": expected_ms,
            "warnings": warnings,
            "adopted": bool(adopt_after),
        }

    def batch_create_speed_variants(
        self,
        project_id: str,
        dialogue_character_ids: list[str],
        *,
        post_speed: float,
        source_mode: str = "adopted_or_latest",
        adopt_after: bool = False,
        notes: str = "",
    ) -> dict[str, Any]:
        """Batch-apply FFmpeg atempo to multiple assignments, always sourcing original Takes."""
        speed_val, warnings = validate_post_speed(post_speed)
        created, skipped, failed = self._run_batch_variant_creation(
            project_id=project_id,
            dialogue_character_ids=dialogue_character_ids,
            source_mode=source_mode,
            create_one=lambda take_id: self.create_speed_variant(
                take_id, post_speed=speed_val, notes=notes, adopt_after=adopt_after
            ),
            allow_reuse_fallback=False,
        )
        return {
            "project_id": project_id,
            "post_speed": speed_val,
            "warnings": warnings,
            "created_count": len(created),
            "skipped_count": len(skipped),
            "failed_count": len(failed),
            "created": created,
            "skipped": skipped,
            "failed": failed,
        }

    def create_processed_variant(
        self,
        take_id: str,
        *,
        post_speed: float | None = None,
        gain_db: float | None = None,
        normalize_lufs: float | None = None,
        trim_silence: bool = False,
        trim_threshold_db: float = -45.0,
        pad_start_ms: int = 0,
        pad_end_ms: int = 0,
        target_sample_rate: int | None = None,
        notes: str = "",
        adopt_after: bool = False,
    ) -> dict[str, Any]:
        """Create a non-destructive processed AudioVariant derived strictly from an original Take."""
        norm_params, warnings = validate_audio_process_params(
            post_speed=post_speed,
            gain_db=gain_db,
            normalize_lufs=normalize_lufs,
            trim_silence=trim_silence,
            trim_threshold_db=trim_threshold_db,
            pad_start_ms=pad_start_ms,
            pad_end_ms=pad_end_ms,
            target_sample_rate=target_sample_rate,
        )
        take, dc, src_path, out_dir = self._resolve_variant_source_context(take_id)

        proc_tag = format_process_tag(norm_params)
        base_stem = sanitize_filename_segment(
            src_path.stem, fallback=f"take{int(take['take_number']):03d}", max_length=110
        )
        out_path = resolve_unique_file_path(out_dir, f"{base_stem}_{proc_tag}.wav")

        meta = apply_audio_processing_ffmpeg(src_path, out_path, norm_params)
        src_dur = int(take.get("duration_ms") or 0)
        eff_speed = norm_params["post_speed"]
        expected_ms = (
            compute_expected_duration_ms(src_dur, eff_speed) if eff_speed is not None else src_dur
        )
        expected_ms += int(norm_params["pad_start_ms"]) + int(norm_params["pad_end_ms"])

        only_speed = (
            eff_speed is not None
            and norm_params["gain_db"] is None
            and norm_params["normalize_lufs"] is None
            and not norm_params["trim_silence"]
            and norm_params["pad_start_ms"] == 0
            and norm_params["pad_end_ms"] == 0
            and norm_params["target_sample_rate"] is None
        )
        variant_type = "speed" if only_speed else "processed"
        stored_params = {
            "processor": "ffmpeg_atempo" if only_speed else "ffmpeg_pipeline",
            "tag": proc_tag,
            **norm_params,
            "source_take_id": take["id"],
            "source_take_number": int(take["take_number"]),
            "source_duration_ms": src_dur,
            "expected_duration_ms": expected_ms,
        }
        variant = self._persist_variant_record(
            take=take,
            dc=dc,
            variant_type=variant_type,
            post_speed=eff_speed,
            params=stored_params,
            meta=meta,
            notes=notes,
            adopt_after=adopt_after,
        )
        return {
            "variant": variant,
            "source_duration_ms": src_dur,
            "expected_duration_ms": expected_ms,
            "warnings": warnings,
            "adopted": bool(adopt_after),
        }

    def batch_create_processed_variants(
        self,
        project_id: str,
        dialogue_character_ids: list[str],
        *,
        post_speed: float | None = None,
        gain_db: float | None = None,
        normalize_lufs: float | None = None,
        trim_silence: bool = False,
        trim_threshold_db: float = -45.0,
        pad_start_ms: int = 0,
        pad_end_ms: int = 0,
        target_sample_rate: int | None = None,
        source_mode: str = "adopted_or_latest",
        adopt_after: bool = False,
        notes: str = "",
    ) -> dict[str, Any]:
        """Batch-apply unified FFmpeg audio processing, always sourcing original Takes."""
        norm_params, warnings = validate_audio_process_params(
            post_speed=post_speed,
            gain_db=gain_db,
            normalize_lufs=normalize_lufs,
            trim_silence=trim_silence,
            trim_threshold_db=trim_threshold_db,
            pad_start_ms=pad_start_ms,
            pad_end_ms=pad_end_ms,
            target_sample_rate=target_sample_rate,
        )
        created, skipped, failed = self._run_batch_variant_creation(
            project_id=project_id,
            dialogue_character_ids=dialogue_character_ids,
            source_mode=source_mode,
            create_one=lambda take_id: self.create_processed_variant(
                take_id,
                post_speed=norm_params["post_speed"],
                gain_db=norm_params["gain_db"],
                normalize_lufs=norm_params["normalize_lufs"],
                trim_silence=norm_params["trim_silence"],
                trim_threshold_db=norm_params["trim_threshold_db"],
                pad_start_ms=norm_params["pad_start_ms"],
                pad_end_ms=norm_params["pad_end_ms"],
                target_sample_rate=norm_params["target_sample_rate"],
                notes=notes,
                adopt_after=adopt_after,
            ),
            allow_reuse_fallback=True,
        )
        return {
            "project_id": project_id,
            "params": norm_params,
            "warnings": warnings,
            "created_count": len(created),
            "skipped_count": len(skipped),
            "failed_count": len(failed),
            "created": created,
            "skipped": skipped,
            "failed": failed,
        }

    def update_variant_review(
        self,
        variant_id: str,
        *,
        review_status: str | None = None,
        issue_tags: list[str] | None = None,
        notes: str | None = None,
    ) -> dict[str, Any] | None:
        existing = self.get_variant(variant_id)
        if not existing:
            return None
        new_status = review_status if review_status is not None else existing["review_status"]
        new_tags = issue_tags if issue_tags is not None else existing["issue_tags"]
        new_notes = notes if notes is not None else existing["notes"]
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE audio_variants SET review_status = ?, issue_tags_json = ?, notes = ? WHERE id = ?",
                (new_status, dumps_json(new_tags), new_notes, variant_id),
            )
            if new_status == "adopted":
                conn.execute(
                    """
                    UPDATE dialogue_characters
                    SET selected_audio_type = 'variant', selected_audio_id = ?, review_status = 'adopted', updated_at = ?
                    WHERE id = ?
                    """,
                    (variant_id, now, existing["dialogue_character_id"]),
                )
            elif new_status in {"needs_retake", "hold", "rejected", "unreviewed"}:
                conn.execute(
                    """
                    UPDATE dialogue_characters
                    SET review_status = CASE
                        WHEN selected_audio_type = 'variant' AND selected_audio_id = ? THEN ?
                        ELSE review_status
                    END,
                    updated_at = ?
                    WHERE id = ?
                    """,
                    (variant_id, new_status, now, existing["dialogue_character_id"]),
                )
        return self.get_variant(variant_id)

    def select_adopted_variant(self, dc_id: str, variant_id: str) -> dict[str, Any] | None:
        variant = self.get_variant(variant_id)
        if not variant or variant["dialogue_character_id"] != dc_id:
            return None
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE audio_variants SET review_status = 'adopted' WHERE id = ?",
                (variant_id,),
            )
            conn.execute(
                """
                UPDATE dialogue_characters
                SET selected_audio_type = 'variant', selected_audio_id = ?, review_status = 'adopted', updated_at = ?
                WHERE id = ?
                """,
                (variant_id, now, dc_id),
            )
            row = conn.execute("SELECT * FROM dialogue_characters WHERE id = ?", (dc_id,)).fetchone()
        return row_to_dc(row)

    def delete_variant(self, variant_id: str, *, delete_file: bool = True) -> dict[str, Any] | None:
        """Delete a derived AudioVariant explicitly (never touches original Take; reverts adoption if active)."""
        variant = self.get_variant(variant_id)
        if not variant:
            return None
        dc_id = variant["dialogue_character_id"]
        source_take_id = variant["source_take_id"]
        reverted_to_take_id: str | None = None
        now = utc_now_iso()
        with self.db.transaction() as conn:
            dc_row = conn.execute(
                "SELECT selected_audio_type, selected_audio_id FROM dialogue_characters WHERE id = ?",
                (dc_id,),
            ).fetchone()
            if (
                dc_row
                and dc_row["selected_audio_type"] == "variant"
                and dc_row["selected_audio_id"] == variant_id
            ):
                conn.execute(
                    """
                    UPDATE dialogue_characters
                    SET selected_audio_type = 'take', selected_audio_id = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (source_take_id, now, dc_id),
                )
                reverted_to_take_id = source_take_id
            conn.execute("DELETE FROM audio_variants WHERE id = ?", (variant_id,))

        file_deleted = False
        if delete_file:
            p = Path(variant["file_path"])
            if p.is_file() and is_path_within_roots(p, [self.paths.variants_dir]):
                try:
                    p.unlink()
                    file_deleted = True
                except OSError:
                    file_deleted = False

        return {
            "deleted": True,
            "variant_id": variant_id,
            "reverted_to_take_id": reverted_to_take_id,
            "file_deleted": file_deleted,
        }
