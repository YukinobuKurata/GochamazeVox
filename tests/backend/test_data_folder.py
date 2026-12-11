"""The data folder: neutral names, the development-time database name, and 0.8 app and data folders
(docs/STAGE7.md)."""
from __future__ import annotations

from pathlib import Path
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from app.core.config import (
    DB_FILE_NAME,
    LEGACY_DB_FILE_NAMES,
    V08_APP_MARKERS,
    OldVersionAppFolderError,
    OldVersionDataError,
    check_app_folder,
)
from app.main import create_app
from app.services.repo import create_project

LEGACY = LEGACY_DB_FILE_NAMES[0]


def start(data_dir: Path, tmp_path: Path) -> TestClient:
    return TestClient(create_app(data_dir, dist_dir=tmp_path / "no-dist"), base_url="http://127.0.0.1:8766")


def test_database_under_the_development_name_is_kept(data_dir, tmp_path):
    with start(data_dir, tmp_path) as client:
        with client.app.state.container.db.transaction() as conn:
            create_project(conn, "kept")
    (data_dir / DB_FILE_NAME).rename(data_dir / LEGACY)
    for suffix in ("-wal", "-shm"):
        (data_dir / f"{DB_FILE_NAME}{suffix}").unlink(missing_ok=True)

    with start(data_dir, tmp_path) as client:
        assert [p["name"] for p in client.get("/api/v1/projects").json()] == ["kept"]
    assert (data_dir / DB_FILE_NAME).is_file()
    assert not (data_dir / LEGACY).exists()


def test_a_08_data_folder_is_refused(data_dir, tmp_path):
    (data_dir / "database").mkdir(parents=True)
    (data_dir / "database" / "irodori_studio.db").write_bytes(b"0.8")
    with pytest.raises(OldVersionDataError), start(data_dir, tmp_path):
        pass
    # Nothing of 0.9 was written into the 0.8 folder.
    assert not (data_dir / DB_FILE_NAME).exists()
    assert sorted(p.name for p in data_dir.iterdir()) == ["database"]


def test_a_backup_with_the_development_database_name_restores(data_dir, tmp_path):
    with start(data_dir, tmp_path) as client:
        with client.app.state.container.db.transaction() as conn:
            create_project(conn, "backed up")
        archive = Path(client.post("/api/v1/backups").raise_for_status().json()["path"])
        # Rewrite the archive as a development-time backup: the database under its earlier name.
        legacy = archive.with_name(archive.stem + "_legacy.zip")
        with ZipFile(archive) as source, ZipFile(legacy, "w") as target:
            for item in source.infolist():
                data = source.read(item) if not item.is_dir() else b""
                name = LEGACY if item.filename == DB_FILE_NAME else item.filename
                target.writestr(name, data)
        archive.unlink()
        legacy = legacy.rename(archive)
        with client.app.state.container.db.transaction() as conn:
            conn.execute("UPDATE projects SET name = 'changed'")
        item = next(i for i in client.get("/api/v1/backups").json()["items"] if i["name"] == archive.name)
        assert not item.get("invalid")
        client.post(f"/api/v1/backups/{archive.name}/restore", json={"token": item["token"]}).raise_for_status()

    with start(data_dir, tmp_path) as client:
        assert [p["name"] for p in client.get("/api/v1/projects").json()] == ["backed up"]
        assert client.get("/api/v1/backups").json()["result"] == "restored"


def make_v08_app(folder: Path) -> Path:
    for marker in V08_APP_MARKERS:
        (folder / marker).parent.mkdir(parents=True, exist_ok=True)
        (folder / marker).write_text("# 0.8", encoding="utf-8")
    return folder


@pytest.mark.parametrize("marker", V08_APP_MARKERS)
def test_09_extracted_over_a_08_app_folder_is_refused(tmp_path, marker):
    app_root = tmp_path / "GochamazeVox"
    (app_root / marker).parent.mkdir(parents=True)
    (app_root / marker).write_text("# 0.8", encoding="utf-8")
    with pytest.raises(OldVersionAppFolderError, match="上書き"):
        check_app_folder(app_root)


def test_09_inside_a_08_app_folder_is_refused(tmp_path):
    app_root = make_v08_app(tmp_path / "GochamazeVox") / "app"
    app_root.mkdir()
    with pytest.raises(OldVersionAppFolderError, match="中にあります"):
        check_app_folder(app_root)


def test_a_normal_layout_is_accepted(tmp_path):
    app_root = tmp_path / "GochamazeVox" / "app"
    (app_root / "backend" / "app").mkdir(parents=True)
    check_app_folder(app_root)
    # A 0.8 app folder next to the 0.9 one (not around it) is fine.
    make_v08_app(tmp_path / "GochamazeVox-0.8")
    check_app_folder(app_root)


def test_the_app_stops_before_writing_when_inside_a_08_app_folder(data_dir, tmp_path, monkeypatch):
    app_root = make_v08_app(tmp_path / "GochamazeVox") / "app"
    app_root.mkdir()
    monkeypatch.setattr("app.main.repo_root", lambda: app_root)
    with pytest.raises(OldVersionAppFolderError), start(data_dir, tmp_path):
        pass
    assert not data_dir.exists() or not any(data_dir.iterdir())
