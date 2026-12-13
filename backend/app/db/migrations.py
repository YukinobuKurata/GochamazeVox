"""Numbered schema updates. The version is PRAGMA user_version (docs/DATA_SCHEMA.md, chapter 2).

Before any update is applied, the database is copied to backups/pre-migrate (decision 12-3).
Add a new update by appending to MIGRATIONS. Never edit one that has shipped.
"""
from __future__ import annotations

import logging
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.core.errors import AppError
from app.db import activity
from app.db.database import Database

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    apply: Callable[[sqlite3.Connection], None]


def _m001_app_settings(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE app_settings (
            key TEXT PRIMARY KEY,
            value_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )


_M002_SQL = """
CREATE TABLE projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    folder_name TEXT NOT NULL UNIQUE,
    project_code TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    last_opened_at TEXT,
    deleted_at TEXT
);
CREATE TABLE characters (
    id TEXT PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    sort_order REAL NOT NULL DEFAULT 0,
    image_rel_path TEXT,
    voice_mode TEXT NOT NULL DEFAULT 'none'
        CHECK (voice_mode IN ('reference', 'speaker_inversion', 'voice_caption', 'none')),
    voice_caption TEXT NOT NULL DEFAULT '',
    default_style_caption TEXT NOT NULL DEFAULT '',
    default_speed REAL,
    seed_mode TEXT NOT NULL DEFAULT 'random' CHECK (seed_mode IN ('random', 'fixed')),
    fixed_seed INTEGER,
    cfg_json TEXT NOT NULL DEFAULT '{}',
    si_rel_path TEXT,
    si_base_model TEXT,
    si_sha256 TEXT,
    lora_rel_path TEXT,
    lora_base_model TEXT,
    lora_sha256 TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);
CREATE TABLE ref_sets (
    id TEXT PRIMARY KEY,
    character_id TEXT NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    is_default INTEGER NOT NULL DEFAULT 0,
    sort_order REAL NOT NULL DEFAULT 0,
    UNIQUE (character_id, name)
);
CREATE TABLE ref_clips (
    id TEXT PRIMARY KEY,
    ref_set_id TEXT NOT NULL REFERENCES ref_sets(id) ON DELETE CASCADE,
    file_rel_path TEXT NOT NULL,
    original_name TEXT NOT NULL DEFAULT '',
    sha256 TEXT NOT NULL,
    duration_sec REAL,
    sort_order REAL NOT NULL DEFAULT 0
);
CREATE TABLE lines (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id),
    source_id_text TEXT NOT NULL,
    match_key TEXT NOT NULL,
    order_value REAL NOT NULL,
    order_text TEXT NOT NULL DEFAULT '',
    generate INTEGER NOT NULL DEFAULT 1,
    speaker TEXT NOT NULL DEFAULT '',
    voice_caption TEXT NOT NULL DEFAULT '',
    text TEXT NOT NULL DEFAULT '',
    reading TEXT NOT NULL DEFAULT '',
    ref_set_name TEXT NOT NULL DEFAULT '',
    style_caption TEXT NOT NULL DEFAULT '',
    speed REAL,
    seed INTEGER,
    cfg_override_json TEXT NOT NULL DEFAULT '{}',
    dict_enabled INTEGER NOT NULL DEFAULT 1,
    dict_on_reading INTEGER NOT NULL DEFAULT 1,
    dict_excludes_json TEXT NOT NULL DEFAULT '[]',
    passthrough_json TEXT NOT NULL DEFAULT '[]',
    origin TEXT NOT NULL DEFAULT 'source' CHECK (origin IN ('source', 'app')),
    in_source INTEGER NOT NULL DEFAULT 1,
    deleted_at TEXT,
    adopted_take_id TEXT,
    stale_ack_fingerprint TEXT,
    sheet_row_hint INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (project_id, match_key)
);
CREATE INDEX lines_project_order ON lines (project_id, order_value);
CREATE TABLE generation_jobs (
    id TEXT PRIMARY KEY,
    project_id TEXT REFERENCES projects(id),
    kind TEXT NOT NULL CHECK (kind IN ('line', 'trial', 'try_read')),
    line_id TEXT REFERENCES lines(id),
    requested_count INTEGER NOT NULL,
    done_count INTEGER NOT NULL DEFAULT 0,
    options_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'running', 'done', 'failed', 'canceled', 'paused')),
    error_code TEXT,
    error_detail TEXT,
    queue_order REAL NOT NULL,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT
);
CREATE INDEX generation_jobs_status_order ON generation_jobs (status, queue_order);
CREATE TABLE takes (
    id TEXT PRIMARY KEY,
    line_id TEXT NOT NULL REFERENCES lines(id),
    take_no INTEGER NOT NULL,
    file_rel_path TEXT NOT NULL UNIQUE,
    duration_sec REAL NOT NULL,
    sample_rate INTEGER NOT NULL,
    seed INTEGER NOT NULL,
    base_seed INTEGER NOT NULL,
    candidate_index INTEGER NOT NULL,
    fingerprint TEXT NOT NULL,
    fingerprint_parts_json TEXT NOT NULL,
    conditions_json TEXT NOT NULL,
    rating INTEGER CHECK (rating IS NULL OR rating BETWEEN 1 AND 5),
    rejected INTEGER NOT NULL DEFAULT 0,
    job_id TEXT REFERENCES generation_jobs(id),
    created_at TEXT NOT NULL,
    file_deleted_at TEXT,
    UNIQUE (line_id, take_no)
)
"""


def _m002_generation_core(conn: sqlite3.Connection) -> None:
    for statement in _M002_SQL.split(";"):
        if statement.strip():
            conn.execute(statement)


_M003_SQL = """
CREATE TABLE sources (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL UNIQUE REFERENCES projects(id),
    kind TEXT NOT NULL CHECK (kind IN ('google', 'xlsx', 'ods', 'csv')),
    locator TEXT NOT NULL,
    tab_name TEXT NOT NULL DEFAULT '',
    tab_id TEXT,
    display_name TEXT NOT NULL DEFAULT '',
    id_prefix TEXT NOT NULL DEFAULT '',
    header_json TEXT NOT NULL DEFAULT '[]',
    csv_encoding TEXT,
    csv_newline TEXT,
    last_imported_at TEXT,
    last_written_at TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE line_baseline (
    line_id TEXT NOT NULL REFERENCES lines(id) ON DELETE CASCADE,
    column_key TEXT NOT NULL,
    value TEXT NOT NULL,
    PRIMARY KEY (line_id, column_key)
);
CREATE TABLE exports (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id),
    kind TEXT NOT NULL CHECK (kind IN ('audio', 'csv')),
    folder TEXT NOT NULL,
    filename_template TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE export_items (
    export_id TEXT NOT NULL REFERENCES exports(id) ON DELETE CASCADE,
    line_id TEXT NOT NULL REFERENCES lines(id),
    take_id TEXT REFERENCES takes(id),
    file_path TEXT NOT NULL
);
CREATE INDEX export_items_line ON export_items (line_id)
"""


def _m003_sources(conn: sqlite3.Connection) -> None:
    for statement in _M003_SQL.split(";"):
        if statement.strip():
            conn.execute(statement)


_M004_SQL = """
ALTER TABLE takes ADD COLUMN location TEXT NOT NULL DEFAULT 'local'
    CHECK (location IN ('local', 'colab', 'external'));
ALTER TABLE takes ADD COLUMN gpu_name TEXT;
ALTER TABLE takes ADD COLUMN task_id TEXT;
CREATE UNIQUE INDEX takes_task_candidate ON takes (task_id, candidate_index) WHERE task_id IS NOT NULL;
CREATE TABLE external_tasks (
    id TEXT PRIMARY KEY,
    package_id TEXT NOT NULL,
    project_id TEXT REFERENCES projects(id),
    line_id TEXT NOT NULL REFERENCES lines(id),
    task_json TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    take_count INTEGER NOT NULL,
    imported_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    last_imported_at TEXT
);
CREATE INDEX external_tasks_package ON external_tasks (package_id)
"""


def _m004_generation_location(conn: sqlite3.Connection) -> None:
    for statement in _M004_SQL.split(";"):
        if statement.strip():
            conn.execute(statement)


def _m005_dictionaries(conn: sqlite3.Connection) -> None:
    statements = (
        """CREATE TABLE dictionaries (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL CHECK (kind IN ('common', 'character', 'project')),
            owner_id TEXT,
            name TEXT NOT NULL,
            sort_order INTEGER NOT NULL DEFAULT 0,
            use_for_new_projects INTEGER NOT NULL DEFAULT 0,
            CHECK ((kind = 'common') = (owner_id IS NULL)),
            UNIQUE (kind, owner_id)
        )""",
        """CREATE TABLE dictionary_entries (
            id TEXT PRIMARY KEY,
            dictionary_id TEXT NOT NULL REFERENCES dictionaries(id) ON DELETE CASCADE,
            surface TEXT NOT NULL,
            reading TEXT NOT NULL,
            match_mode TEXT NOT NULL CHECK (match_mode IN ('exact', 'word_boundary', 'case_insensitive')),
            enabled INTEGER NOT NULL,
            memo TEXT NOT NULL DEFAULT '',
            sort_order INTEGER NOT NULL,
            UNIQUE (dictionary_id, surface)
        )""",
        """CREATE TABLE project_dictionaries (
            project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            dictionary_id TEXT NOT NULL REFERENCES dictionaries(id) ON DELETE CASCADE,
            sort_order INTEGER NOT NULL,
            PRIMARY KEY (project_id, dictionary_id)
        )""",
        "CREATE INDEX project_dictionaries_by_dictionary ON project_dictionaries (dictionary_id)",
        """INSERT INTO dictionaries (id, kind, owner_id, name)
            SELECT id, 'project', id, name FROM projects
            UNION ALL SELECT id, 'character', id, display_name FROM characters""",
        """CREATE TRIGGER project_dictionary_on_insert AFTER INSERT ON projects BEGIN
            INSERT INTO dictionaries (id, kind, owner_id, name)
            VALUES (NEW.id, 'project', NEW.id, NEW.name);
            INSERT INTO project_dictionaries (project_id, dictionary_id, sort_order)
            SELECT NEW.id, id, sort_order FROM dictionaries WHERE kind = 'common' AND use_for_new_projects = 1;
        END""",
        """CREATE TRIGGER character_dictionary_on_insert AFTER INSERT ON characters BEGIN
            INSERT INTO dictionaries (id, kind, owner_id, name)
            VALUES (NEW.id, 'character', NEW.id, NEW.display_name);
        END""",
    )
    for statement in statements:
        conn.execute(statement)


_M006_SQL = """
CREATE TABLE trials (
    id TEXT PRIMARY KEY,
    job_id TEXT REFERENCES generation_jobs(id),
    kind TEXT NOT NULL CHECK (kind IN ('trial', 'try_read')),
    character_id TEXT REFERENCES characters(id),
    dictionary_id TEXT,
    project_id TEXT REFERENCES projects(id),
    input_json TEXT NOT NULL,
    sent_text TEXT NOT NULL,
    file_rel_path TEXT NOT NULL UNIQUE,
    duration_sec REAL NOT NULL,
    sample_rate INTEGER NOT NULL,
    seed INTEGER NOT NULL,
    conditions_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX trials_by_character ON trials (character_id, created_at);
CREATE INDEX trials_by_dictionary ON trials (dictionary_id, created_at)
"""


def _m006_trials(conn: sqlite3.Connection) -> None:
    """Trial voices and dictionary try-reads (stage 5a K-1). Files live in data/trials."""
    for statement in _M006_SQL.split(";"):
        if statement.strip():
            conn.execute(statement)


def _m007_speaker_groups(conn: sqlite3.Connection) -> None:
    """Speaker groups (docs/STAGE_S.md S-3a). A speaker is in one group or none."""
    conn.execute(
        """CREATE TABLE speaker_groups (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            sort_order INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )"""
    )
    conn.execute("ALTER TABLE characters ADD COLUMN speaker_group_id TEXT REFERENCES speaker_groups(id) ON DELETE SET NULL")


def _m008_export_preferences(conn: sqlite3.Connection) -> None:
    conn.execute("ALTER TABLE projects ADD COLUMN export_prefs_json TEXT NOT NULL DEFAULT '{}'")


# Each stage adds the tables it needs as a new numbered update (docs/DECISIONS.md D-11).
MIGRATIONS: tuple[Migration, ...] = (
    Migration(1, "app_settings", _m001_app_settings),
    Migration(2, "projects, lines, characters, takes, generation jobs", _m002_generation_core),
    Migration(3, "sources, line baselines, exports", _m003_sources),
    Migration(4, "generation location, external tasks", _m004_generation_location),
    Migration(5, "pronunciation dictionaries", _m005_dictionaries),
    Migration(6, "trial voices and dictionary try-reads", _m006_trials),
    Migration(7, "speaker groups", _m007_speaker_groups),
    Migration(8, "audio export preferences", _m008_export_preferences),
    Migration(9, "generation requests and activity", activity.install),
)


def latest_version(migrations: tuple[Migration, ...] = MIGRATIONS) -> int:
    return migrations[-1].version if migrations else 0


def migrate(
    db: Database,
    pre_migrate_dir: Path,
    migrations: tuple[Migration, ...] = MIGRATIONS,
) -> list[int]:
    """Apply pending updates. Returns the versions applied (empty when already up to date)."""
    current = db.user_version()
    target = latest_version(migrations)
    if current > target:
        # A newer build made this database. Do not touch it.
        raise AppError("db_too_new", status=500, params={"found": current, "supported": target})
    pending = [m for m in migrations if m.version > current]
    if not pending:
        return []
    if current > 0:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = pre_migrate_dir / f"{db.db_path.stem}_v{current}_to_v{target}_{stamp}.sqlite3"
        db.backup_to(backup)
        log.info("Backed up the database before updating: %s", backup.name)
    applied: list[int] = []
    for migration in pending:
        with db.transaction() as conn:
            migration.apply(conn)
            conn.execute(f"PRAGMA user_version = {int(migration.version)};")
        applied.append(migration.version)
        log.info("Applied database update %d (%s)", migration.version, migration.name)
    return applied
