from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from app.core.errors import AppError
from app.db.database import Database
from app.db.migrations import MIGRATIONS, Migration, latest_version, migrate


def _create_table_a(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE a (id INTEGER PRIMARY KEY)")


def _create_table_b(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE b (id INTEGER PRIMARY KEY)")
    conn.execute("INSERT INTO a VALUES (1)")  # fine


def _broken(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE c (id INTEGER PRIMARY KEY)")
    raise RuntimeError("boom")


def test_fresh_database_gets_latest_version_without_backup(tmp_path: Path) -> None:
    db = Database(tmp_path / "x.sqlite3")
    applied = migrate(db, tmp_path / "pre")
    assert applied == [m.version for m in MIGRATIONS]
    assert db.user_version() == latest_version()
    assert not list((tmp_path / "pre").glob("*")) if (tmp_path / "pre").exists() else True
    assert migrate(db, tmp_path / "pre") == []  # already up to date


def test_backup_is_made_before_updating_an_existing_database(tmp_path: Path) -> None:
    db = Database(tmp_path / "x.sqlite3")
    first = (Migration(1, "a", _create_table_a),)
    migrate(db, tmp_path / "pre", first)
    with db.transaction() as conn:
        conn.execute("INSERT INTO a VALUES (7)")
    both = (*first, Migration(2, "b", _create_table_b))
    assert migrate(db, tmp_path / "pre", both) == [2]
    backups = list((tmp_path / "pre").glob("*.sqlite3"))
    assert len(backups) == 1 and "_v1_to_v2_" in backups[0].name
    copy = sqlite3.connect(backups[0])
    try:
        assert copy.execute("SELECT id FROM a").fetchall() == [(7,)]
        assert copy.execute("PRAGMA user_version").fetchone()[0] == 1
        assert copy.execute("SELECT name FROM sqlite_master WHERE name = 'b'").fetchone() is None
    finally:
        copy.close()


def test_failed_update_rolls_back_including_the_version(tmp_path: Path) -> None:
    db = Database(tmp_path / "x.sqlite3")
    first = (Migration(1, "a", _create_table_a),)
    migrate(db, tmp_path / "pre", first)
    bad = (*first, Migration(2, "broken", _broken))
    with pytest.raises(RuntimeError):
        migrate(db, tmp_path / "pre", bad)
    assert db.user_version() == 1
    with db.readonly() as conn:
        assert conn.execute("SELECT name FROM sqlite_master WHERE name = 'c'").fetchone() is None


def test_database_made_by_a_newer_build_is_left_alone(tmp_path: Path) -> None:
    db = Database(tmp_path / "x.sqlite3")
    with db.transaction() as conn:
        conn.execute("PRAGMA user_version = 99")
    with pytest.raises(AppError) as info:
        migrate(db, tmp_path / "pre")
    assert info.value.code == "db_too_new"
    assert db.user_version() == 99
