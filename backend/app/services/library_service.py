"""Cross-project audio asset library, user-confirmed reuse links, and reference promotion (Phase 4B).

Design invariants (Requirements 8, 21):
- Never mutates, moves, or deletes external user audio files.
- Supports both 'reference' (in-place path reference) and 'managed' (copy into user-data/assets/reference-audio/)
  storage modes with SHA-256 duplicate detection and missing-file detection / relinking.
- Never auto-adopts reused audio purely from text matching; reuse is always explicitly confirmed by the user.
- Reference-link reuse stores an immutable snapshot of source file path & metadata in `audio_reuse_links`
  so exports and playback remain resilient even if the source project is archived or deleted.
"""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from typing import Any

from app.core.config import AppPaths
from app.core.i18n import bi
from app.core.security import resolve_unique_file_path, sanitize_filename_segment
from app.db.database import dumps_json, loads_json, new_id, utc_now_iso
from app.services.audio_service import inspect_wav
from app.services.repository import StudioRepository

SUPPORTED_AUDIO_EXTS = frozenset({".wav", ".flac", ".mp3", ".m4a", ".ogg", ".opus"})


def compute_file_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _probe_audio_metadata(file_path: Path) -> dict[str, Any]:
    size = file_path.stat().st_size
    if file_path.suffix.lower() == ".wav":
        try:
            meta = inspect_wav(file_path)
            return {
                "file_size": int(meta["file_size"]),
                "duration_ms": int(meta["duration_ms"]),
                "sample_rate": int(meta["sample_rate"]),
                "channels": int(meta["channels"]),
            }
        except Exception:
            pass
    return {
        "file_size": size,
        "duration_ms": None,
        "sample_rate": None,
        "channels": None,
    }


def _row_to_asset(row: Any, *, char_map: dict[str, dict[str, Any]] | None = None, dup_counts: dict[str, int] | None = None) -> dict[str, Any]:
    fp = Path(row["file_path"])
    exists = fp.is_file()
    char = char_map.get(row["character_id"]) if (char_map and row["character_id"]) else None
    sha = row["sha256"]
    return {
        "id": row["id"],
        "character_id": row["character_id"],
        "character_name": char["name"] if char else "",
        "character_slug": char["slug"] if char else "",
        "asset_type": row["asset_type"],
        "storage_mode": row["storage_mode"],
        "filename": row["filename"],
        "file_path": row["file_path"],
        "file_exists": exists,
        "is_missing": not exists,
        "sha256": sha,
        "duplicate_count": (dup_counts.get(sha, 1) if (dup_counts and sha) else 1),
        "duration_ms": row["duration_ms"],
        "sample_rate": row["sample_rate"],
        "channels": row["channels"],
        "file_size": row["file_size"],
        "content_text": row["content_text"],
        "category": row["category"] if "category" in row.keys() else "",
        "emotion": row["emotion"] if "emotion" in row.keys() else "",
        "acting_instruction": row["acting_instruction"] if "acting_instruction" in row.keys() else "",
        "source_info": row["source_info"],
        "source_project_id": row["source_project_id"] if "source_project_id" in row.keys() else None,
        "source_take_id": row["source_take_id"] if "source_take_id" in row.keys() else None,
        "source_variant_id": row["source_variant_id"] if "source_variant_id" in row.keys() else None,
        "tags": loads_json(row["tags_json"], []),
        "notes": row["notes"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"] if "updated_at" in row.keys() else row["created_at"],
    }


def _row_to_reuse_link(row: Any) -> dict[str, Any]:
    fp = Path(row["file_path_snapshot"])
    return {
        "id": row["id"],
        "dialogue_character_id": row["dialogue_character_id"],
        "source_type": row["source_type"],
        "source_id": row["source_id"],
        "source_project_id": row["source_project_id"],
        "source_project_name": row["source_project_name"],
        "source_character_name": row["source_character_name"],
        "source_text": row["source_text"],
        "file_path": row["file_path_snapshot"],
        "file_exists": fp.is_file(),
        "duration_ms": int(row["duration_ms"] or 0),
        "sample_rate": int(row["sample_rate"] or 48000),
        "channels": int(row["channels"] or 1),
        "metadata_snapshot": loads_json(row["metadata_snapshot_json"], {}),
        "notes": row["notes"],
        "created_at": row["created_at"],
    }


def get_reuse_link(repo: StudioRepository, link_id: str) -> dict[str, Any] | None:
    with repo.db.readonly() as conn:
        row = conn.execute("SELECT * FROM audio_reuse_links WHERE id = ?", (link_id,)).fetchone()
    return _row_to_reuse_link(row) if row else None


def list_reuse_links_for_dc(repo: StudioRepository, dc_id: str) -> list[dict[str, Any]]:
    with repo.db.readonly() as conn:
        rows = conn.execute(
            "SELECT * FROM audio_reuse_links WHERE dialogue_character_id = ? ORDER BY created_at DESC",
            (dc_id,),
        ).fetchall()
    return [_row_to_reuse_link(r) for r in rows]


def search_library_audio(
    repo: StudioRepository,
    *,
    query: str = "",
    character_id: str | None = None,
    preset_id: str | None = None,
    project_id: str | None = None,
    exclude_project_id: str | None = None,
    category: str | None = None,
    tag: str | None = None,
    emotion: str | None = None,
    review_status: str | None = None,
    adopted_only: bool = True,
    audio_kind: str = "all",  # all | take | variant
    min_duration_ms: int | None = None,
    max_duration_ms: int | None = None,
    min_speed: float | None = None,
    max_speed: float | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    """Search generated Takes and AudioVariants across all projects."""
    q_norm = (query or "").strip().lower()
    cat_norm = (category or "").strip()
    tag_norm = (tag or "").strip().lower()
    emo_norm = (emotion or "").strip().lower()

    with repo.db.readonly() as conn:
        reuse_counts: dict[tuple[str, str], int] = {}
        for rc in conn.execute(
            "SELECT source_type, source_id, COUNT(*) AS cnt FROM audio_reuse_links GROUP BY source_type, source_id"
        ).fetchall():
            reuse_counts[(rc["source_type"], rc["source_id"])] = int(rc["cnt"])

        presets_by_id = {
            r["id"]: r["name"]
            for r in conn.execute("SELECT id, name FROM character_presets").fetchall()
        }

        items: list[dict[str, Any]] = []

        # 1. Generated Takes
        if audio_kind in {"all", "take"}:
            t_rows = conn.execute(
                """
                SELECT t.*,
                       dc.id AS dc_id, dc.dialogue_id, dc.character_id, dc.preset_id,
                       dc.emotion, dc.acting_instruction, dc.caption AS dc_caption,
                       dc.selected_audio_type, dc.selected_audio_id,
                       d.project_id, d.external_id, d.category, d.text, d.tags_json,
                       p.name AS project_name, p.project_type,
                       c.name AS character_name, c.slug AS character_slug
                FROM audio_takes t
                JOIN dialogue_characters dc ON dc.id = t.dialogue_character_id
                JOIN dialogues d ON d.id = dc.dialogue_id
                JOIN projects p ON p.id = d.project_id
                JOIN characters c ON c.id = dc.character_id
                WHERE p.archived = 0
                ORDER BY t.created_at DESC
                """
            ).fetchall()
            for r in t_rows:
                is_adopted = (
                    r["selected_audio_type"] in {None, "take"}
                    and r["selected_audio_id"] == r["id"]
                )
                if adopted_only and not is_adopted:
                    continue
                if character_id and r["character_id"] != character_id:
                    continue
                if project_id and r["project_id"] != project_id:
                    continue
                if exclude_project_id and r["project_id"] == exclude_project_id:
                    continue
                if cat_norm and (r["category"] or "").strip() != cat_norm:
                    continue
                if review_status and r["review_status"] != review_status:
                    continue
                dur = int(r["duration_ms"] or 0)
                if min_duration_ms is not None and dur < min_duration_ms:
                    continue
                if max_duration_ms is not None and dur > max_duration_ms:
                    continue

                snap = loads_json(r["snapshot_json"], {})
                snap_preset_id = snap.get("preset_id") or r["preset_id"]
                if preset_id and snap_preset_id != preset_id:
                    continue
                spd = float(snap.get("speed") or 1.0)
                if min_speed is not None and spd < min_speed:
                    continue
                if max_speed is not None and spd > max_speed:
                    continue

                tags = loads_json(r["tags_json"], [])
                if tag_norm and not any(tag_norm in str(tg).lower() for tg in tags):
                    continue
                if emo_norm and emo_norm not in str(r["emotion"] or "").lower():
                    continue

                caption = str(snap.get("caption") or r["dc_caption"] or "")
                resolved_text = str(snap.get("resolved_tts_text") or r["text"] or "")
                if q_norm:
                    hay = " ".join(
                        [
                            str(r["text"] or ""),
                            resolved_text,
                            caption,
                            str(r["category"] or ""),
                            str(r["emotion"] or ""),
                            str(r["acting_instruction"] or ""),
                            str(r["character_name"] or ""),
                            str(r["project_name"] or ""),
                            str(r["notes"] or ""),
                            " ".join(str(tg) for tg in tags),
                        ]
                    ).lower()
                    if q_norm not in hay:
                        continue

                fp = Path(r["file_path"])
                items.append(
                    {
                        "item_key": f"take:{r['id']}",
                        "audio_type": "take",
                        "audio_id": r["id"],
                        "take_id": r["id"],
                        "variant_id": None,
                        "take_number": int(r["take_number"]),
                        "post_speed": None,
                        "variant_type": None,
                        "project_id": r["project_id"],
                        "project_name": r["project_name"],
                        "project_type": r["project_type"],
                        "dialogue_id": r["dialogue_id"],
                        "dialogue_character_id": r["dc_id"],
                        "external_id": r["external_id"],
                        "character_id": r["character_id"],
                        "character_slug": r["character_slug"],
                        "character_name": r["character_name"],
                        "preset_id": snap_preset_id,
                        "preset_name": snap.get("preset_name") or presets_by_id.get(snap_preset_id or "", ""),
                        "category": r["category"] or "",
                        "tags": tags,
                        "text": r["text"],
                        "resolved_tts_text": resolved_text,
                        "caption": caption,
                        "emotion": r["emotion"] or "",
                        "acting_instruction": r["acting_instruction"] or "",
                        "speed": spd,
                        "duration_ms": dur,
                        "sample_rate": int(r["sample_rate"] or 48000),
                        "channels": int(r["channels"] or 1),
                        "file_path": r["file_path"],
                        "file_exists": fp.is_file(),
                        "review_status": r["review_status"],
                        "issue_tags": loads_json(r["issue_tags_json"], []),
                        "is_adopted": is_adopted,
                        "reuse_count": reuse_counts.get(("take", r["id"]), 0),
                        "notes": r["notes"] or "",
                        "created_at": r["created_at"],
                    }
                )

        # 2. Processed AudioVariants
        if audio_kind in {"all", "variant"}:
            v_rows = conn.execute(
                """
                SELECT v.*,
                       t.take_number, t.snapshot_json,
                       dc.id AS dc_id, dc.dialogue_id, dc.character_id, dc.preset_id,
                       dc.emotion, dc.acting_instruction, dc.caption AS dc_caption,
                       dc.selected_audio_type, dc.selected_audio_id,
                       d.project_id, d.external_id, d.category, d.text, d.tags_json,
                       p.name AS project_name, p.project_type,
                       c.name AS character_name, c.slug AS character_slug
                FROM audio_variants v
                JOIN audio_takes t ON t.id = v.source_take_id
                JOIN dialogue_characters dc ON dc.id = v.dialogue_character_id
                JOIN dialogues d ON d.id = dc.dialogue_id
                JOIN projects p ON p.id = d.project_id
                JOIN characters c ON c.id = dc.character_id
                WHERE p.archived = 0
                ORDER BY v.created_at DESC
                """
            ).fetchall()
            for r in v_rows:
                is_adopted = (
                    r["selected_audio_type"] == "variant"
                    and r["selected_audio_id"] == r["id"]
                )
                if adopted_only and not is_adopted:
                    continue
                if character_id and r["character_id"] != character_id:
                    continue
                if project_id and r["project_id"] != project_id:
                    continue
                if exclude_project_id and r["project_id"] == exclude_project_id:
                    continue
                if cat_norm and (r["category"] or "").strip() != cat_norm:
                    continue
                if review_status and r["review_status"] != review_status:
                    continue
                dur = int(r["duration_ms"] or 0)
                if min_duration_ms is not None and dur < min_duration_ms:
                    continue
                if max_duration_ms is not None and dur > max_duration_ms:
                    continue

                snap = loads_json(r["snapshot_json"], {})
                snap_preset_id = snap.get("preset_id") or r["preset_id"]
                if preset_id and snap_preset_id != preset_id:
                    continue
                eff_spd = float(r["post_speed"] or snap.get("speed") or 1.0)
                if min_speed is not None and eff_spd < min_speed:
                    continue
                if max_speed is not None and eff_spd > max_speed:
                    continue

                tags = loads_json(r["tags_json"], [])
                if tag_norm and not any(tag_norm in str(tg).lower() for tg in tags):
                    continue
                if emo_norm and emo_norm not in str(r["emotion"] or "").lower():
                    continue

                caption = str(snap.get("caption") or r["dc_caption"] or "")
                resolved_text = str(snap.get("resolved_tts_text") or r["text"] or "")
                if q_norm:
                    hay = " ".join(
                        [
                            str(r["text"] or ""),
                            resolved_text,
                            caption,
                            str(r["category"] or ""),
                            str(r["emotion"] or ""),
                            str(r["acting_instruction"] or ""),
                            str(r["character_name"] or ""),
                            str(r["project_name"] or ""),
                            str(r["notes"] or ""),
                            " ".join(str(tg) for tg in tags),
                        ]
                    ).lower()
                    if q_norm not in hay:
                        continue

                fp = Path(r["file_path"])
                items.append(
                    {
                        "item_key": f"variant:{r['id']}",
                        "audio_type": "variant",
                        "audio_id": r["id"],
                        "take_id": r["source_take_id"],
                        "variant_id": r["id"],
                        "take_number": int(r["take_number"]),
                        "post_speed": r["post_speed"],
                        "variant_type": r["variant_type"],
                        "project_id": r["project_id"],
                        "project_name": r["project_name"],
                        "project_type": r["project_type"],
                        "dialogue_id": r["dialogue_id"],
                        "dialogue_character_id": r["dc_id"],
                        "external_id": r["external_id"],
                        "character_id": r["character_id"],
                        "character_slug": r["character_slug"],
                        "character_name": r["character_name"],
                        "preset_id": snap_preset_id,
                        "preset_name": snap.get("preset_name") or presets_by_id.get(snap_preset_id or "", ""),
                        "category": r["category"] or "",
                        "tags": tags,
                        "text": r["text"],
                        "resolved_tts_text": resolved_text,
                        "caption": caption,
                        "emotion": r["emotion"] or "",
                        "acting_instruction": r["acting_instruction"] or "",
                        "speed": eff_spd,
                        "duration_ms": dur,
                        "sample_rate": int(r["sample_rate"] or 48000),
                        "channels": int(r["channels"] or 1),
                        "file_path": r["file_path"],
                        "file_exists": fp.is_file(),
                        "review_status": r["review_status"],
                        "issue_tags": loads_json(r["issue_tags_json"], []) if "issue_tags_json" in r.keys() else [],
                        "is_adopted": is_adopted,
                        "reuse_count": reuse_counts.get(("variant", r["id"]), 0),
                        "notes": r["notes"] or "",
                        "created_at": r["created_at"],
                    }
                )

    items.sort(key=lambda x: (x["created_at"], x["is_adopted"]), reverse=True)
    categories = sorted({it["category"] for it in items if it["category"]})
    total = len(items)
    sliced = items[max(0, offset) : max(0, offset) + max(1, min(500, limit))]
    return {
        "total": total,
        "categories": categories,
        "items": sliced,
    }


def find_reuse_candidates_for_dc(
    repo: StudioRepository,
    dc_id: str,
    *,
    query: str | None = None,
    same_character_only: bool = True,
    adopted_only: bool = True,
    limit: int = 50,
) -> dict[str, Any]:
    """Suggest reusable audio candidates for a dialogue_character (never auto-adopted)."""
    dc = repo.get_dialogue_character(dc_id)
    if not dc:
        raise KeyError(
            bi("セリフ×キャラクター割当が見つかりません。", "Dialogue-character assignment not found.")
        )
    dlg = repo.get_dialogue(dc["dialogue_id"])
    if not dlg:
        raise KeyError(bi("セリフが見つかりません。", "Dialogue line not found."))

    target_text = (dlg.get("text") or "").strip()
    search_q = (query if query is not None else "").strip()

    # Load broadly and score matches so exact text / same character appear first
    res = search_library_audio(
        repo,
        query=search_q,
        character_id=dc["character_id"] if same_character_only else None,
        adopted_only=adopted_only,
        limit=300,
    )

    scored: list[tuple[int, dict[str, Any]]] = []
    for it in res["items"]:
        if it["dialogue_character_id"] == dc_id:
            continue
        if not it["file_exists"]:
            continue
        score = 0
        it_text = (it["text"] or "").strip()
        match_reason = bi("キーワード一致", "Keyword match")
        if target_text and it_text == target_text:
            score += 100
            match_reason = bi("セリフ本文が完全一致", "Exact text match")
        elif target_text and (target_text in it_text or it_text in target_text):
            score += 50
            match_reason = bi("セリフ本文が部分一致", "Partial text match")
        if it["character_id"] == dc["character_id"]:
            score += 30
        if it["is_adopted"]:
            score += 20
        if it["project_id"] != dlg["project_id"]:
            score += 10
        if dlg.get("category") and it["category"] == dlg.get("category"):
            score += 5
        it_copy = dict(it)
        it_copy["match_score"] = score
        it_copy["match_reason"] = match_reason
        scored.append((score, it_copy))

    scored.sort(key=lambda pair: (pair[0], pair[1]["created_at"]), reverse=True)
    return {
        "dialogue_character_id": dc_id,
        "target_text": target_text,
        "character_id": dc["character_id"],
        "candidates": [it for _, it in scored[:limit]],
    }


def apply_audio_reuse(
    repo: StudioRepository,
    dc_id: str,
    *,
    source_type: str,  # take | variant | asset
    source_id: str,
    notes: str = "",
) -> dict[str, Any]:
    """Attach a user-confirmed reference link to existing audio and adopt it for dc_id."""
    dc = repo.get_dialogue_character(dc_id)
    if not dc:
        raise KeyError("セリフ×キャラクター割当が見つかりません。")

    if source_type == "take":
        take = repo.get_take(source_id)
        if not take:
            raise KeyError("再利用元の Take が見つかりません。")
        src_path = Path(take["file_path"])
        if not src_path.is_file():
            raise FileNotFoundError(f"再利用元の音声ファイルが見つかりません: {src_path}")
        snap = take.get("snapshot") or {}
        with repo.db.readonly() as conn:
            meta_row = conn.execute(
                """
                SELECT d.project_id, p.name AS project_name, d.text, c.name AS character_name
                FROM dialogue_characters dc
                JOIN dialogues d ON d.id = dc.dialogue_id
                JOIN projects p ON p.id = d.project_id
                JOIN characters c ON c.id = dc.character_id
                WHERE dc.id = ?
                """,
                (take["dialogue_character_id"],),
            ).fetchone()
        src_proj_id = meta_row["project_id"] if meta_row else None
        src_proj_name = meta_row["project_name"] if meta_row else ""
        src_char_name = meta_row["character_name"] if meta_row else str(snap.get("character_name") or "")
        src_text = meta_row["text"] if meta_row else str(snap.get("text") or "")
        duration_ms = int(take["duration_ms"] or 0)
        sample_rate = int(take["sample_rate"] or 48000)
        channels = int(take["channels"] or 1)
        meta_snap = {
            "take_number": take["take_number"],
            "used_seed": take["used_seed"],
            "caption": snap.get("caption"),
            "resolved_tts_text": snap.get("resolved_tts_text"),
            "speed": snap.get("speed"),
            "duration_mode": snap.get("duration_mode"),
            "base_model": snap.get("base_model"),
        }
    elif source_type == "variant":
        variant = repo.get_variant(source_id)
        if not variant:
            raise KeyError("再利用元の派生音声（AudioVariant）が見つかりません。")
        src_path = Path(variant["file_path"])
        if not src_path.is_file():
            raise FileNotFoundError(f"再利用元の派生音声ファイルが見つかりません: {src_path}")
        take = repo.get_take(variant["source_take_id"])
        snap = (take.get("snapshot") or {}) if take else {}
        with repo.db.readonly() as conn:
            meta_row = conn.execute(
                """
                SELECT d.project_id, p.name AS project_name, d.text, c.name AS character_name
                FROM dialogue_characters dc
                JOIN dialogues d ON d.id = dc.dialogue_id
                JOIN projects p ON p.id = d.project_id
                JOIN characters c ON c.id = dc.character_id
                WHERE dc.id = ?
                """,
                (variant["dialogue_character_id"],),
            ).fetchone()
        src_proj_id = meta_row["project_id"] if meta_row else None
        src_proj_name = meta_row["project_name"] if meta_row else ""
        src_char_name = meta_row["character_name"] if meta_row else str(snap.get("character_name") or "")
        src_text = meta_row["text"] if meta_row else str(snap.get("text") or "")
        duration_ms = int(variant["duration_ms"] or 0)
        sample_rate = int(variant["sample_rate"] or 48000)
        channels = int(variant["channels"] or 1)
        meta_snap = {
            "source_take_id": variant["source_take_id"],
            "variant_type": variant["variant_type"],
            "post_speed": variant["post_speed"],
            "params": variant.get("params") or {},
            "caption": snap.get("caption"),
            "resolved_tts_text": snap.get("resolved_tts_text"),
        }
    elif source_type == "asset":
        asset = get_audio_asset(repo, source_id)
        if not asset:
            raise KeyError("再利用元の音声素材（AudioAsset）が見つかりません。")
        src_path = Path(asset["file_path"])
        if not src_path.is_file():
            raise FileNotFoundError(f"再利用元の音声素材ファイルが見つかりません: {src_path}")
        src_proj_id = asset.get("source_project_id")
        src_proj_name = asset.get("source_info") or "外部音声素材"
        src_char_name = asset.get("character_name") or ""
        src_text = asset.get("content_text") or asset.get("filename") or ""
        duration_ms = int(asset.get("duration_ms") or 0)
        sample_rate = int(asset.get("sample_rate") or 48000)
        channels = int(asset.get("channels") or 1)
        meta_snap = {
            "filename": asset["filename"],
            "asset_type": asset["asset_type"],
            "category": asset.get("category", ""),
            "sha256": asset.get("sha256"),
        }
    else:
        raise ValueError(f"未対応の再利用元種別です: {source_type}")

    link_id = new_id()
    now = utc_now_iso()
    with repo.db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO audio_reuse_links (
                id, dialogue_character_id, source_type, source_id,
                source_project_id, source_project_name, source_character_name, source_text,
                file_path_snapshot, duration_ms, sample_rate, channels,
                metadata_snapshot_json, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                link_id,
                dc_id,
                source_type,
                source_id,
                src_proj_id,
                src_proj_name,
                src_char_name,
                src_text,
                str(src_path.resolve()),
                duration_ms,
                sample_rate,
                channels,
                dumps_json(meta_snap),
                notes.strip(),
                now,
            ),
        )
        conn.execute(
            """
            UPDATE dialogue_characters
            SET selected_audio_type = 'reuse',
                selected_audio_id = ?,
                review_status = 'adopted',
                staleness_flags_json = '[]',
                updated_at = ?
            WHERE id = ?
            """,
            (link_id, now, dc_id),
        )
        link_row = conn.execute("SELECT * FROM audio_reuse_links WHERE id = ?", (link_id,)).fetchone()
    return {
        "reuse_link": _row_to_reuse_link(link_row),
        "dialogue_character": repo.get_dialogue_character(dc_id),
    }


def clear_audio_reuse(repo: StudioRepository, dc_id: str) -> dict[str, Any]:
    """Clear an active reuse selection on a dialogue_character (falling back to unreviewed)."""
    dc = repo.get_dialogue_character(dc_id)
    if not dc:
        raise KeyError("セリフ×キャラクター割当が見つかりません。")
    now = utc_now_iso()
    with repo.db.transaction() as conn:
        if dc.get("selected_audio_type") == "reuse":
            conn.execute(
                """
                UPDATE dialogue_characters
                SET selected_audio_type = NULL,
                    selected_audio_id = NULL,
                    review_status = 'unreviewed',
                    updated_at = ?
                WHERE id = ?
                """,
                (now, dc_id),
            )
    updated = repo.get_dialogue_character(dc_id)
    assert updated is not None
    return updated


# ---------------- External & Reference Audio Assets Ledger (Req 8) ----------------


def _load_char_and_dup_maps(repo: StudioRepository) -> tuple[dict[str, dict[str, Any]], dict[str, int]]:
    with repo.db.readonly() as conn:
        char_map = {
            r["id"]: {"id": r["id"], "slug": r["slug"], "name": r["name"]}
            for r in conn.execute("SELECT id, slug, name FROM characters").fetchall()
        }
        dup_counts = {
            r["sha256"]: int(r["cnt"])
            for r in conn.execute(
                "SELECT sha256, COUNT(*) AS cnt FROM audio_assets WHERE sha256 IS NOT NULL AND sha256 != '' GROUP BY sha256"
            ).fetchall()
        }
    return char_map, dup_counts


def get_audio_asset(repo: StudioRepository, asset_id: str) -> dict[str, Any] | None:
    char_map, dup_counts = _load_char_and_dup_maps(repo)
    with repo.db.readonly() as conn:
        row = conn.execute("SELECT * FROM audio_assets WHERE id = ?", (asset_id,)).fetchone()
    return _row_to_asset(row, char_map=char_map, dup_counts=dup_counts) if row else None


def list_audio_assets(
    repo: StudioRepository,
    *,
    query: str = "",
    character_id: str | None = None,
    asset_type: str | None = None,
    category: str | None = None,
    missing_only: bool = False,
) -> list[dict[str, Any]]:
    char_map, dup_counts = _load_char_and_dup_maps(repo)
    with repo.db.readonly() as conn:
        rows = conn.execute("SELECT * FROM audio_assets ORDER BY created_at DESC").fetchall()
    q_norm = (query or "").strip().lower()
    cat_norm = (category or "").strip()
    out: list[dict[str, Any]] = []
    for r in rows:
        item = _row_to_asset(r, char_map=char_map, dup_counts=dup_counts)
        if character_id and item["character_id"] != character_id:
            continue
        if asset_type and item["asset_type"] != asset_type:
            continue
        if cat_norm and (item["category"] or "").strip() != cat_norm:
            continue
        if missing_only and not item["is_missing"]:
            continue
        if q_norm:
            hay = " ".join(
                [
                    item["filename"],
                    item["content_text"],
                    item["category"],
                    item["character_name"],
                    item["source_info"],
                    item["notes"],
                    " ".join(str(t) for t in item["tags"]),
                ]
            ).lower()
            if q_norm not in hay:
                continue
        out.append(item)
    return out


def register_audio_asset(
    repo: StudioRepository,
    paths: AppPaths,
    *,
    file_path: str,
    character_id: str | None = None,
    asset_type: str = "reference",
    storage_mode: str = "reference",
    content_text: str = "",
    category: str = "",
    emotion: str = "",
    acting_instruction: str = "",
    source_info: str = "",
    source_project_id: str | None = None,
    source_take_id: str | None = None,
    source_variant_id: str | None = None,
    tags: list[str] | None = None,
    notes: str = "",
) -> dict[str, Any]:
    src = Path(file_path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"音声ファイルが見つかりません: {src}")
    if src.suffix.lower() not in SUPPORTED_AUDIO_EXTS:
        raise ValueError(f"未対応の音声ファイル拡張子です: {src.suffix}")

    if storage_mode == "managed":
        dest_dir = paths.reference_audio_dir
        dest_dir.mkdir(parents=True, exist_ok=True)
        safe_stem = sanitize_filename_segment(src.stem, fallback="audio", max_length=80)
        dest_path = resolve_unique_file_path(dest_dir, f"{safe_stem}{src.suffix.lower()}")
        shutil.copy2(str(src), str(dest_path))
        final_path = dest_path.resolve()
    else:
        final_path = src

    sha = compute_file_sha256(final_path)
    meta = _probe_audio_metadata(final_path)
    aid = new_id()
    now = utc_now_iso()

    with repo.db.readonly() as conn:
        dups = conn.execute(
            "SELECT id, filename, file_path FROM audio_assets WHERE sha256 = ?", (sha,)
        ).fetchall()
    duplicate_existing = [{"id": d["id"], "filename": d["filename"], "file_path": d["file_path"]} for d in dups]

    with repo.db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO audio_assets (
                id, character_id, asset_type, storage_mode, filename, file_path,
                sha256, duration_ms, sample_rate, channels, file_size,
                content_text, category, emotion, acting_instruction,
                source_info, source_project_id, source_take_id, source_variant_id,
                is_missing, tags_json, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)
            """,
            (
                aid,
                character_id,
                asset_type,
                storage_mode,
                final_path.name,
                str(final_path),
                sha,
                meta["duration_ms"],
                meta["sample_rate"],
                meta["channels"],
                meta["file_size"],
                content_text.strip(),
                category.strip(),
                emotion.strip(),
                acting_instruction.strip(),
                source_info.strip(),
                source_project_id,
                source_take_id,
                source_variant_id,
                dumps_json(tags or []),
                notes.strip(),
                now,
                now,
            ),
        )

    asset = get_audio_asset(repo, aid)
    assert asset is not None
    return {
        "asset": asset,
        "duplicate_existing": duplicate_existing,
    }


def scan_folder_and_register_assets(
    repo: StudioRepository,
    paths: AppPaths,
    *,
    folder_path: str,
    character_id: str | None = None,
    asset_type: str = "reference",
    storage_mode: str = "reference",
    category: str = "",
    recursive: bool = False,
    skip_duplicates: bool = True,
) -> dict[str, Any]:
    root = Path(folder_path).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(bi(f"フォルダが見つかりません: {root}", f"Folder not found: {root}"))

    with repo.db.readonly() as conn:
        existing_paths = {
            str(Path(r["file_path"]).resolve()).lower()
            for r in conn.execute("SELECT file_path FROM audio_assets").fetchall()
        }
        existing_hashes = {
            r["sha256"]
            for r in conn.execute("SELECT sha256 FROM audio_assets WHERE sha256 IS NOT NULL").fetchall()
        }

    iterator = root.rglob("*") if recursive else root.iterdir()
    files = sorted(
        [p for p in iterator if p.is_file() and p.suffix.lower() in SUPPORTED_AUDIO_EXTS],
        key=lambda p: p.name.lower(),
    )

    registered: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    for f in files:
        norm_p = str(f.resolve()).lower()
        if norm_p in existing_paths:
            skipped.append({"file_path": str(f), "reason": bi("登録済みパス", "Already registered path")})
            continue
        try:
            sha = compute_file_sha256(f)
            if skip_duplicates and sha in existing_hashes:
                skipped.append(
                    {
                        "file_path": str(f),
                        "reason": bi(
                            "同一内容の重複ファイル (SHA-256一致)",
                            "Duplicate file content (SHA-256 match)",
                        ),
                    }
                )
                continue
            res = register_audio_asset(
                repo,
                paths,
                file_path=str(f),
                character_id=character_id,
                asset_type=asset_type,
                storage_mode=storage_mode,
                category=category,
                source_info=bi(f"フォルダ一括登録 ({root.name})", f"Folder scan ({root.name})"),
            )
            registered.append(res["asset"])
            existing_paths.add(norm_p)
            existing_hashes.add(sha)
        except Exception as exc:
            errors.append({"file_path": str(f), "error": str(exc)})

    return {
        "folder_path": str(root),
        "scanned_files": len(files),
        "registered_count": len(registered),
        "skipped_count": len(skipped),
        "error_count": len(errors),
        "registered": registered,
        "skipped": skipped,
        "errors": errors,
    }


def update_audio_asset(
    repo: StudioRepository,
    asset_id: str,
    patch: dict[str, Any],
) -> dict[str, Any] | None:
    existing = get_audio_asset(repo, asset_id)
    if not existing:
        return None
    now = utc_now_iso()
    sets: list[str] = ["updated_at = ?"]
    vals: list[Any] = [now]

    if "file_path" in patch and patch["file_path"]:
        new_p = Path(str(patch["file_path"])).expanduser().resolve()
        if not new_p.is_file():
            raise FileNotFoundError(f"指定された音声ファイルが見つかりません: {new_p}")
        meta = _probe_audio_metadata(new_p)
        sha = compute_file_sha256(new_p)
        sets.extend(
            [
                "file_path = ?",
                "filename = ?",
                "sha256 = ?",
                "duration_ms = ?",
                "sample_rate = ?",
                "channels = ?",
                "file_size = ?",
                "is_missing = 0",
            ]
        )
        vals.extend(
            [
                str(new_p),
                new_p.name,
                sha,
                meta["duration_ms"],
                meta["sample_rate"],
                meta["channels"],
                meta["file_size"],
            ]
        )

    for col in ("character_id", "asset_type", "content_text", "category", "emotion", "acting_instruction", "source_info", "notes"):
        if col in patch:
            sets.append(f"{col} = ?")
            vals.append(patch[col])
    if "tags" in patch:
        sets.append("tags_json = ?")
        vals.append(dumps_json(patch["tags"] or []))

    vals.append(asset_id)
    with repo.db.transaction() as conn:
        conn.execute(f"UPDATE audio_assets SET {', '.join(sets)} WHERE id = ?", vals)
    return get_audio_asset(repo, asset_id)


def delete_audio_asset(repo: StudioRepository, asset_id: str) -> bool:
    """Remove asset ledger record only (never deletes the user's audio file on disk)."""
    with repo.db.transaction() as conn:
        cur = conn.execute("DELETE FROM audio_assets WHERE id = ?", (asset_id,))
    return cur.rowcount > 0


def verify_audio_assets(repo: StudioRepository) -> dict[str, Any]:
    """Verify file existence for all registered assets and report duplicates."""
    now = utc_now_iso()
    with repo.db.readonly() as conn:
        rows = conn.execute("SELECT id, filename, file_path, sha256, is_missing FROM audio_assets").fetchall()

    missing_ids: list[str] = []
    updates: list[tuple[int, str, str]] = []
    by_hash: dict[str, list[dict[str, Any]]] = {}

    for r in rows:
        exists = Path(r["file_path"]).is_file()
        want_missing = 0 if exists else 1
        if not exists:
            missing_ids.append(r["id"])
        if want_missing != int(r["is_missing"] or 0):
            updates.append((want_missing, now, r["id"]))
        if r["sha256"]:
            by_hash.setdefault(r["sha256"], []).append(
                {"id": r["id"], "filename": r["filename"], "file_path": r["file_path"], "exists": exists}
            )

    if updates:
        with repo.db.transaction() as conn:
            for flag, ts, aid in updates:
                conn.execute(
                    "UPDATE audio_assets SET is_missing = ?, updated_at = ? WHERE id = ?",
                    (flag, ts, aid),
                )

    duplicate_groups = [
        {"sha256": sha, "count": len(group), "assets": group}
        for sha, group in by_hash.items()
        if len(group) > 1
    ]
    return {
        "total_assets": len(rows),
        "missing_count": len(missing_ids),
        "missing_asset_ids": missing_ids,
        "duplicate_group_count": len(duplicate_groups),
        "duplicate_groups": duplicate_groups,
    }


def promote_audio_to_reference_asset(
    repo: StudioRepository,
    paths: AppPaths,
    *,
    source_type: str,  # take | variant
    source_id: str,
    storage_mode: str = "managed",
    apply_to_preset_id: str | None = None,
    notes: str = "",
) -> dict[str, Any]:
    """Promote a generated Take or AudioVariant into a reusable reference audio asset."""
    if source_type == "take":
        take = repo.get_take(source_id)
        if not take:
            raise KeyError("対象の Take が見つかりません。")
        dc_id = take["dialogue_character_id"]
        src_file = take["file_path"]
        src_take_id = take["id"]
        src_variant_id = None
        src_label = f"生成 Take #{take['take_number']} から参照音声へ転用"
    elif source_type == "variant":
        variant = repo.get_variant(source_id)
        if not variant:
            raise KeyError("対象の派生音声が見つかりません。")
        dc_id = variant["dialogue_character_id"]
        src_file = variant["file_path"]
        src_take_id = variant["source_take_id"]
        src_variant_id = variant["id"]
        src_label = f"派生音声 ({variant['variant_type']}) から参照音声へ転用"
    else:
        raise ValueError(f"未対応の転用元種別です: {source_type}")

    dc = repo.get_dialogue_character(dc_id)
    dlg = repo.get_dialogue(dc["dialogue_id"]) if dc else None

    reg = register_audio_asset(
        repo,
        paths,
        file_path=src_file,
        character_id=dc["character_id"] if dc else None,
        asset_type="reference",
        storage_mode=storage_mode,
        content_text=(dlg.get("text") or "") if dlg else "",
        category=(dlg.get("category") or "") if dlg else "",
        emotion=(dc.get("emotion") or "") if dc else "",
        acting_instruction=(dc.get("acting_instruction") or "") if dc else "",
        source_info=src_label,
        source_project_id=dlg["project_id"] if dlg else None,
        source_take_id=src_take_id,
        source_variant_id=src_variant_id,
        notes=notes,
    )

    updated_preset = None
    if apply_to_preset_id:
        preset = repo.get_preset(apply_to_preset_id)
        if not preset:
            raise KeyError("適用先プリセットが見つかりません。")
        new_path = reg["asset"]["file_path"]
        cur_refs = list(preset.get("ref_audio_paths") or [])
        if new_path not in cur_refs:
            cur_refs.append(new_path)
        patch: dict[str, Any] = {"ref_audio_paths": cur_refs}
        if preset.get("speaker_mode") == "no_ref":
            patch["speaker_mode"] = "ref_wav" if len(cur_refs) == 1 else "ref_wavs"
        elif preset.get("speaker_mode") == "ref_wav" and len(cur_refs) > 1:
            patch["speaker_mode"] = "ref_wavs"
        updated_preset = repo.update_preset(apply_to_preset_id, patch)

    return {
        "asset": reg["asset"],
        "duplicate_existing": reg["duplicate_existing"],
        "updated_preset": updated_preset,
    }
