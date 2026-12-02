"""Forward-compatible SQLite schema migrations."""
from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from app.core.config import SYSTEM_UNASSIGNED_NAME, SYSTEM_UNASSIGNED_SLUG
from app.db.database import Database, dumps_json, new_id, utc_now_iso


def _exec_ddl(conn: sqlite3.Connection, sql_script: str) -> None:
    """Execute semicolon-separated DDL statements within the active transaction."""
    for stmt in sql_script.split(";"):
        cleaned = stmt.strip()
        if cleaned:
            conn.execute(cleaned)


def _migration_001_initial_schema(conn: sqlite3.Connection) -> None:
    _exec_ddl(
        conn,
        """
        CREATE TABLE IF NOT EXISTS app_settings (
            key TEXT PRIMARY KEY,
            value_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            project_type TEXT NOT NULL DEFAULT 'video_script',
            thumbnail_path TEXT,
            tags_json TEXT NOT NULL DEFAULT '[]',
            default_settings_json TEXT NOT NULL DEFAULT '{}',
            output_dir TEXT,
            archived INTEGER NOT NULL DEFAULT 0,
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS characters (
            id TEXT PRIMARY KEY,
            slug TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            thumbnail_path TEXT,
            description TEXT NOT NULL DEFAULT '',
            tags_json TEXT NOT NULL DEFAULT '[]',
            notes TEXT NOT NULL DEFAULT '',
            archived INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS character_presets (
            id TEXT PRIMARY KEY,
            character_id TEXT NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            is_default INTEGER NOT NULL DEFAULT 0,
            base_model TEXT NOT NULL DEFAULT 'Aratako/Irodori-TTS-v4.1-Small',
            model_precision TEXT NOT NULL DEFAULT 'fp32',
            speaker_mode TEXT NOT NULL DEFAULT 'no_ref',
            ref_audio_paths_json TEXT NOT NULL DEFAULT '[]',
            ref_latent_paths_json TEXT NOT NULL DEFAULT '[]',
            speaker_inversion_path TEXT,
            lora_adapter_path TEXT,
            base_caption TEXT NOT NULL DEFAULT '',
            duration_mode TEXT NOT NULL DEFAULT 'auto',
            default_speed REAL NOT NULL DEFAULT 1.0,
            target_seconds REAL,
            seed_mode TEXT NOT NULL DEFAULT 'random',
            fixed_seed INTEGER,
            inference_params_json TEXT NOT NULL DEFAULT '{}',
            dictionary_ids_json TEXT NOT NULL DEFAULT '[]',
            notes TEXT NOT NULL DEFAULT '',
            archived INTEGER NOT NULL DEFAULT 0,
            version INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_presets_character ON character_presets(character_id);

        CREATE TABLE IF NOT EXISTS audio_assets (
            id TEXT PRIMARY KEY,
            character_id TEXT REFERENCES characters(id) ON DELETE SET NULL,
            asset_type TEXT NOT NULL DEFAULT 'reference',
            storage_mode TEXT NOT NULL DEFAULT 'reference',
            filename TEXT NOT NULL,
            file_path TEXT NOT NULL,
            sha256 TEXT,
            duration_ms INTEGER,
            sample_rate INTEGER,
            channels INTEGER,
            file_size INTEGER,
            content_text TEXT NOT NULL DEFAULT '',
            source_info TEXT NOT NULL DEFAULT '',
            tags_json TEXT NOT NULL DEFAULT '[]',
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_audio_assets_char ON audio_assets(character_id);

        CREATE TABLE IF NOT EXISTS import_sources (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            source_type TEXT NOT NULL,
            source_identifier TEXT NOT NULL,
            sheet_name TEXT,
            sheet_gid INTEGER,
            cell_range TEXT,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            last_imported_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS import_mappings (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            format_type TEXT NOT NULL DEFAULT 'wide',
            mapping_json TEXT NOT NULL,
            is_builtin INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS dialogues (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            external_id TEXT NOT NULL DEFAULT '',
            category TEXT NOT NULL DEFAULT '',
            original_text TEXT NOT NULL DEFAULT '',
            text TEXT NOT NULL,
            tts_text TEXT,
            original_speaker TEXT NOT NULL DEFAULT '',
            scene_id TEXT NOT NULL DEFAULT '',
            cut_id TEXT NOT NULL DEFAULT '',
            sort_order INTEGER NOT NULL DEFAULT 0,
            common_caption TEXT,
            common_speed REAL,
            source TEXT NOT NULL DEFAULT '',
            source_url TEXT NOT NULL DEFAULT '',
            citation_display_required TEXT NOT NULL DEFAULT '',
            reference_notes TEXT NOT NULL DEFAULT '',
            motion_prompt TEXT NOT NULL DEFAULT '',
            motion_prompt_ja TEXT NOT NULL DEFAULT '',
            extended_motion_prompt TEXT NOT NULL DEFAULT '',
            extended_motion_prompt_ja TEXT NOT NULL DEFAULT '',
            extra_metadata_json TEXT NOT NULL DEFAULT '{}',
            tags_json TEXT NOT NULL DEFAULT '[]',
            notes TEXT NOT NULL DEFAULT '',
            import_source_id TEXT REFERENCES import_sources(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_dialogues_project_order ON dialogues(project_id, sort_order);

        CREATE TABLE IF NOT EXISTS dialogue_characters (
            id TEXT PRIMARY KEY,
            dialogue_id TEXT NOT NULL REFERENCES dialogues(id) ON DELETE CASCADE,
            character_id TEXT NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
            preset_id TEXT REFERENCES character_presets(id) ON DELETE SET NULL,
            tts_text TEXT,
            apply_dictionary_to_manual_tts INTEGER NOT NULL DEFAULT 1,
            dictionary_enabled INTEGER NOT NULL DEFAULT 1,
            caption_mode TEXT NOT NULL DEFAULT 'preset_plus_character_line',
            caption TEXT,
            emotion TEXT NOT NULL DEFAULT '',
            acting_instruction TEXT NOT NULL DEFAULT '',
            duration_mode TEXT,
            speed REAL,
            target_seconds REAL,
            post_speed REAL,
            seed INTEGER,
            inference_params_json TEXT NOT NULL DEFAULT '{}',
            enabled INTEGER NOT NULL DEFAULT 1,
            output_filename TEXT,
            generation_status TEXT NOT NULL DEFAULT 'not_generated',
            review_status TEXT NOT NULL DEFAULT 'unreviewed',
            staleness_flags_json TEXT NOT NULL DEFAULT '[]',
            selected_audio_type TEXT,
            selected_audio_id TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(dialogue_id, character_id)
        );
        CREATE INDEX IF NOT EXISTS idx_dc_dialogue ON dialogue_characters(dialogue_id);
        CREATE INDEX IF NOT EXISTS idx_dc_character ON dialogue_characters(character_id);
        CREATE INDEX IF NOT EXISTS idx_dc_status ON dialogue_characters(generation_status, review_status);

        CREATE TABLE IF NOT EXISTS generation_jobs (
            id TEXT PRIMARY KEY,
            batch_id TEXT,
            project_id TEXT REFERENCES projects(id) ON DELETE CASCADE,
            dialogue_character_id TEXT REFERENCES dialogue_characters(id) ON DELETE CASCADE,
            job_kind TEXT NOT NULL DEFAULT 'dialogue',
            status TEXT NOT NULL DEFAULT 'queued',
            priority INTEGER NOT NULL DEFAULT 100,
            queue_order INTEGER NOT NULL DEFAULT 0,
            num_candidates INTEGER NOT NULL DEFAULT 1,
            snapshot_json TEXT NOT NULL,
            effective_generation_hash TEXT NOT NULL DEFAULT '',
            error_code TEXT,
            error_message TEXT,
            error_detail TEXT,
            started_at TEXT,
            finished_at TEXT,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_jobs_status_order ON generation_jobs(status, priority, queue_order, created_at);
        CREATE INDEX IF NOT EXISTS idx_jobs_dc ON generation_jobs(dialogue_character_id);

        CREATE TABLE IF NOT EXISTS audio_takes (
            id TEXT PRIMARY KEY,
            dialogue_character_id TEXT NOT NULL REFERENCES dialogue_characters(id) ON DELETE CASCADE,
            job_id TEXT REFERENCES generation_jobs(id) ON DELETE SET NULL,
            take_number INTEGER NOT NULL,
            file_path TEXT NOT NULL,
            file_size INTEGER NOT NULL DEFAULT 0,
            duration_ms INTEGER NOT NULL DEFAULT 0,
            sample_rate INTEGER NOT NULL DEFAULT 48000,
            channels INTEGER NOT NULL DEFAULT 1,
            used_seed INTEGER,
            snapshot_json TEXT NOT NULL,
            effective_generation_hash TEXT NOT NULL DEFAULT '',
            review_status TEXT NOT NULL DEFAULT 'unreviewed',
            issue_tags_json TEXT NOT NULL DEFAULT '[]',
            notes TEXT NOT NULL DEFAULT '',
            is_incomplete INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            UNIQUE(dialogue_character_id, take_number)
        );
        CREATE INDEX IF NOT EXISTS idx_takes_dc ON audio_takes(dialogue_character_id);

        CREATE TABLE IF NOT EXISTS audio_variants (
            id TEXT PRIMARY KEY,
            source_take_id TEXT NOT NULL REFERENCES audio_takes(id) ON DELETE CASCADE,
            dialogue_character_id TEXT NOT NULL REFERENCES dialogue_characters(id) ON DELETE CASCADE,
            variant_type TEXT NOT NULL DEFAULT 'speed',
            post_speed REAL,
            params_json TEXT NOT NULL DEFAULT '{}',
            file_path TEXT NOT NULL,
            file_size INTEGER NOT NULL DEFAULT 0,
            duration_ms INTEGER NOT NULL DEFAULT 0,
            sample_rate INTEGER NOT NULL DEFAULT 48000,
            channels INTEGER NOT NULL DEFAULT 1,
            review_status TEXT NOT NULL DEFAULT 'unreviewed',
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_variants_take ON audio_variants(source_take_id);
        CREATE INDEX IF NOT EXISTS idx_variants_dc ON audio_variants(dialogue_character_id);

        CREATE TABLE IF NOT EXISTS dictionaries (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            scope TEXT NOT NULL DEFAULT 'global',
            description TEXT NOT NULL DEFAULT '',
            enabled INTEGER NOT NULL DEFAULT 1,
            priority INTEGER NOT NULL DEFAULT 100,
            version INTEGER NOT NULL DEFAULT 1,
            archived INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS dictionary_entries (
            id TEXT PRIMARY KEY,
            dictionary_id TEXT NOT NULL REFERENCES dictionaries(id) ON DELETE CASCADE,
            surface TEXT NOT NULL,
            reading TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT '',
            tags_json TEXT NOT NULL DEFAULT '[]',
            priority INTEGER NOT NULL DEFAULT 100,
            match_type TEXT NOT NULL DEFAULT 'exact',
            enabled INTEGER NOT NULL DEFAULT 1,
            notes TEXT NOT NULL DEFAULT '',
            source TEXT NOT NULL DEFAULT '',
            source_url TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_dict_entries_dict ON dictionary_entries(dictionary_id, enabled);

        CREATE TABLE IF NOT EXISTS dictionary_assignments (
            id TEXT PRIMARY KEY,
            dictionary_id TEXT NOT NULL REFERENCES dictionaries(id) ON DELETE CASCADE,
            target_type TEXT NOT NULL,
            target_id TEXT NOT NULL,
            priority INTEGER NOT NULL DEFAULT 100,
            enabled INTEGER NOT NULL DEFAULT 1,
            UNIQUE(dictionary_id, target_type, target_id)
        );

        CREATE TABLE IF NOT EXISTS reading_overrides (
            id TEXT PRIMARY KEY,
            target_type TEXT NOT NULL,
            target_id TEXT NOT NULL,
            override_type TEXT NOT NULL DEFAULT 'replace',
            surface TEXT NOT NULL DEFAULT '',
            reading TEXT NOT NULL DEFAULT '',
            excluded_entry_id TEXT,
            enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_reading_overrides_target ON reading_overrides(target_type, target_id);
        """
    )

    # Seed default global dictionary if none exists
    row = conn.execute("SELECT COUNT(*) AS cnt FROM dictionaries").fetchone()
    if row["cnt"] == 0:
        now = utc_now_iso()
        conn.execute(
            """
            INSERT INTO dictionaries (id, name, scope, description, enabled, priority, version, archived, created_at, updated_at)
            VALUES (?, ?, ?, ?, 1, 100, 1, 0, ?, ?)
            """,
            (new_id(), "共通辞書", "global", "全プロジェクト共通の基本読み上げ辞書", now, now),
        )

    # Seed builtin column mapping preset for the reference spreadsheet structure (A-P)
    m_row = conn.execute("SELECT COUNT(*) AS cnt FROM import_mappings WHERE is_builtin = 1").fetchone()
    if m_row["cnt"] == 0:
        now = utc_now_iso()
        builtin_mapping = {
            "id": ["id", "line_id", "dialogue_id", "セリフID"],
            "category": ["category", "カテゴリー"],
            "original_text": ["original_text", "原文"],
            "text": ["text", "dialogue", "セリフ", "セリフ本文"],
            "original_speaker": ["発言者", "original_speaker"],
            "motion_prompt": ["身体動作の演技指示（動画生成用のプロンプト）", "motion_prompt"],
            "motion_prompt_ja": ["身体動作の演技指示（動画生成用のプロンプト）（日本語訳）", "motion_prompt_ja"],
            "extended_motion_prompt": ["I列の増補改訂版：LongCat-Video-Avatar 1.6用", "extended_motion_prompt"],
            "extended_motion_prompt_ja": ["K列の日本語訳", "extended_motion_prompt_ja"],
            "citation_display_required": ["サブタイトル以下の表記の必要性", "citation_display_required"],
            "source": ["引用元（作品名、話数・サブタイトル、引用箇所（時間・ページ等））", "source"],
            "reference_notes": ["参考情報", "reference_notes"],
            "source_url": ["各話のURL", "source_url"],
            "character_caption_pattern": r"^(?P<slug>[a-zA-Z0-9_-]+)_caption(?:（.*）|\(.*\))?$",
        }
        conn.execute(
            """
            INSERT INTO import_mappings (id, name, format_type, mapping_json, is_builtin, created_at, updated_at)
            VALUES (?, ?, 'wide', ?, 1, ?, ?)
            """,
            (
                new_id(),
                "既存Googleスプレッドシート標準（横持ち A〜P列）",
                dumps_json(builtin_mapping),
                now,
                now,
            ),
        )


def _migration_002_preset_lora_enabled(conn: sqlite3.Connection) -> None:
    cols = {row[1] for row in conn.execute("PRAGMA table_info(character_presets)").fetchall()}
    if "lora_enabled" not in cols:
        conn.execute(
            "ALTER TABLE character_presets ADD COLUMN lora_enabled INTEGER NOT NULL DEFAULT 1"
        )


def _migration_003_character_sort_order(conn: sqlite3.Connection) -> None:
    cols = {row[1] for row in conn.execute("PRAGMA table_info(characters)").fetchall()}
    if "sort_order" not in cols:
        conn.execute("ALTER TABLE characters ADD COLUMN sort_order INTEGER NOT NULL DEFAULT 0")
        rows = conn.execute(
            "SELECT id FROM characters ORDER BY name ASC, created_at ASC"
        ).fetchall()
        for idx, r in enumerate(rows, start=1):
            conn.execute(
                "UPDATE characters SET sort_order = ? WHERE id = ?",
                (idx * 10, r["id"]),
            )


def _migration_004_phase3_variants_and_staleness(conn: sqlite3.Connection) -> None:
    var_cols = {row[1] for row in conn.execute("PRAGMA table_info(audio_variants)").fetchall()}
    if "variant_number" not in var_cols:
        conn.execute(
            "ALTER TABLE audio_variants ADD COLUMN variant_number INTEGER NOT NULL DEFAULT 1"
        )
    if "issue_tags_json" not in var_cols:
        conn.execute(
            "ALTER TABLE audio_variants ADD COLUMN issue_tags_json TEXT NOT NULL DEFAULT '[]'"
        )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_variants_dc_created ON audio_variants(dialogue_character_id, created_at)"
    )

    dc_cols = {row[1] for row in conn.execute("PRAGMA table_info(dialogue_characters)").fetchall()}
    if "staleness_ack_json" not in dc_cols:
        conn.execute(
            "ALTER TABLE dialogue_characters ADD COLUMN staleness_ack_json TEXT NOT NULL DEFAULT '{}'"
        )

    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_dict_assign_target ON dictionary_assignments(target_type, target_id, enabled)"
    )


def _migration_005_phase4_library_and_processing(conn: sqlite3.Connection) -> None:
    # 1. Extend audio_assets forward-compatibly
    asset_cols = {row[1] for row in conn.execute("PRAGMA table_info(audio_assets)").fetchall()}
    add_cols = (
        ("category", "TEXT NOT NULL DEFAULT ''"),
        ("emotion", "TEXT NOT NULL DEFAULT ''"),
        ("acting_instruction", "TEXT NOT NULL DEFAULT ''"),
        ("source_project_id", "TEXT"),
        ("source_take_id", "TEXT"),
        ("source_variant_id", "TEXT"),
        ("is_missing", "INTEGER NOT NULL DEFAULT 0"),
        ("updated_at", "TEXT NOT NULL DEFAULT ''"),
    )
    for col_name, col_def in add_cols:
        if col_name not in asset_cols:
            conn.execute(f"ALTER TABLE audio_assets ADD COLUMN {col_name} {col_def}")
    conn.execute(
        "UPDATE audio_assets SET updated_at = created_at WHERE updated_at = '' OR updated_at IS NULL"
    )

    # 2. Cross-project audio reuse links (non-destructive reference links)
    _exec_ddl(
        conn,
        """
        CREATE TABLE IF NOT EXISTS audio_reuse_links (
            id TEXT PRIMARY KEY,
            dialogue_character_id TEXT NOT NULL REFERENCES dialogue_characters(id) ON DELETE CASCADE,
            source_type TEXT NOT NULL,
            source_id TEXT NOT NULL,
            source_project_id TEXT,
            source_project_name TEXT NOT NULL DEFAULT '',
            source_character_name TEXT NOT NULL DEFAULT '',
            source_text TEXT NOT NULL DEFAULT '',
            file_path_snapshot TEXT NOT NULL,
            duration_ms INTEGER NOT NULL DEFAULT 0,
            sample_rate INTEGER NOT NULL DEFAULT 48000,
            channels INTEGER NOT NULL DEFAULT 1,
            metadata_snapshot_json TEXT NOT NULL DEFAULT '{}',
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_reuse_links_dc ON audio_reuse_links(dialogue_character_id);
        CREATE INDEX IF NOT EXISTS idx_reuse_links_source ON audio_reuse_links(source_type, source_id);
        CREATE INDEX IF NOT EXISTS idx_audio_assets_sha256 ON audio_assets(sha256);
        CREATE INDEX IF NOT EXISTS idx_audio_assets_type_char ON audio_assets(asset_type, character_id);
        CREATE INDEX IF NOT EXISTS idx_audio_assets_category ON audio_assets(category);
        CREATE INDEX IF NOT EXISTS idx_dialogues_project_ext ON dialogues(project_id, external_id);
        CREATE INDEX IF NOT EXISTS idx_dialogues_project_cat ON dialogues(project_id, category);
        CREATE INDEX IF NOT EXISTS idx_takes_dc_number ON audio_takes(dialogue_character_id, take_number DESC);
        """,
    )


def _migration_006_unassigned_and_quick_generation(conn: sqlite3.Connection) -> None:
    char_cols = {row[1] for row in conn.execute("PRAGMA table_info(characters)").fetchall()}
    if "is_system" not in char_cols:
        conn.execute("ALTER TABLE characters ADD COLUMN is_system INTEGER NOT NULL DEFAULT 0")

    now = utc_now_iso()
    existing = conn.execute(
        "SELECT id FROM characters WHERE slug = ?",
        (SYSTEM_UNASSIGNED_SLUG,),
    ).fetchone()
    if existing:
        conn.execute(
            "UPDATE characters SET is_system = 1, archived = 0, updated_at = ? WHERE id = ?",
            (now, existing["id"]),
        )
    else:
        conn.execute(
            """
            INSERT INTO characters (
                id, slug, name, thumbnail_path, description, tags_json, notes,
                sort_order, archived, is_system, created_at, updated_at
            ) VALUES (?, ?, ?, NULL, ?, '[]', '', 999999, 0, 1, ?, ?)
            """,
            (
                new_id(),
                SYSTEM_UNASSIGNED_SLUG,
                SYSTEM_UNASSIGNED_NAME,
                "Built-in system slot for preset-free / unassigned TTS synthesis.",
                now,
                now,
            ),
        )

    _exec_ddl(
        conn,
        """
        CREATE TABLE IF NOT EXISTS quick_generations (
            id TEXT PRIMARY KEY,
            text TEXT NOT NULL,
            resolved_tts_text TEXT NOT NULL,
            caption TEXT,
            base_model TEXT NOT NULL,
            model_precision TEXT NOT NULL DEFAULT 'fp32',
            file_path TEXT NOT NULL,
            file_size INTEGER NOT NULL DEFAULT 0,
            duration_ms INTEGER NOT NULL DEFAULT 0,
            sample_rate INTEGER NOT NULL DEFAULT 48000,
            channels INTEGER NOT NULL DEFAULT 1,
            used_seed INTEGER,
            snapshot_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_quick_generations_created ON quick_generations(created_at DESC);
        """,
    )


MIGRATIONS: list[tuple[int, str, Callable[[sqlite3.Connection], None]]] = [
    (1, "001_initial_schema", _migration_001_initial_schema),
    (2, "002_preset_lora_enabled", _migration_002_preset_lora_enabled),
    (3, "003_character_sort_order", _migration_003_character_sort_order),
    (4, "004_phase3_variants_and_staleness", _migration_004_phase3_variants_and_staleness),
    (5, "005_phase4_library_and_processing", _migration_005_phase4_library_and_processing),
    (6, "006_unassigned_and_quick_generation", _migration_006_unassigned_and_quick_generation),
]


def run_migrations(db: Database, *, backups_dir: Path | None = None) -> list[int]:
    """Apply all pending migrations atomically and return newly applied version numbers.

    When upgrading an existing database with pending migrations and *backups_dir* is provided,
    creates a consistent SQLite online backup before applying DDL changes.
    """
    applied: list[int] = []

    # Check if an existing migrated database needs new migrations -> online backup first
    if backups_dir is not None and db.db_path.is_file() and db.db_path.stat().st_size > 0:
        try:
            with db.readonly() as rconn:
                has_table = rconn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
                ).fetchone()
                if has_table:
                    existing_pre = {
                        int(row["version"])
                        for row in rconn.execute("SELECT version FROM schema_migrations").fetchall()
                    }
                    pending = [v for v, _, _ in MIGRATIONS if v not in existing_pre]
                    if existing_pre and pending:
                        ts = datetime.now().astimezone().strftime("%y%m%d_%H%M%S")
                        from_ver = max(existing_pre)
                        to_ver = max(pending)
                        pre_path = (
                            Path(backups_dir)
                            / f"pre-migrate_v{from_ver}_to_v{to_ver}_{ts}.db"
                        )
                        db.backup_to(pre_path)
        except Exception:
            # Never block startup if pre-migration check cannot inspect an empty/new DB
            pass

    with db.transaction() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
            """
        )
        existing = {
            int(row["version"])
            for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
        }
        for version, name, fn in MIGRATIONS:
            if version in existing:
                continue
            fn(conn)
            conn.execute(
                "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                (version, name, utc_now_iso()),
            )
            applied.append(version)
    return applied
