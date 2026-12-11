from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services import backup_service
from app.services.repo import create_project


def seed(client, data_dir):
    for folder in ("projects", "characters", "config", "dictionaries", "secrets", "logs", "cache",
                   "run", "backups", "trials", "exports"):
        target = data_dir / folder
        target.mkdir(exist_ok=True)
        (target / "sample.txt").write_bytes(b"old")
    with client.app.state.container.db.transaction() as conn:
        create_project(conn, "old")
    result = client.post("/api/v1/backups").raise_for_status().json()
    archive = Path(result["path"])
    assert archive.parent == data_dir.parent / "user-data-backups"
    with ZipFile(archive) as saved:
        files = set(saved.namelist())
        assert files == {
            "backup.json", "gochamazevox.sqlite3", "projects/sample.txt", "characters/sample.txt",
            "config/sample.txt", "dictionaries/sample.txt",
            "projects/", "characters/", "config/", "dictionaries/",
        }
    return archive, result


@pytest.mark.parametrize("failure", [None, "changed", "unpack", "migrate", "preserve", "swap", "interrupted"])
def test_restore_at_startup(data_dir, tmp_path, monkeypatch, failure):
    class Interrupted(BaseException):
        pass

    def start():
        return TestClient(create_app(data_dir, dist_dir=tmp_path / "no-dist"), base_url="http://127.0.0.1:8766")

    with start() as client:
        archive, result = seed(client, data_dir)
        change = data_dir / "projects" / "sample.txt"
        change.write_bytes(b"current")
        with client.app.state.container.db.transaction() as conn:
            conn.execute("UPDATE projects SET name='current'")
        confirm = {"token": result["token"]}
        url = f"/api/v1/backups/{archive.name}/restore"
        client.post(url, json=confirm).raise_for_status()
        assert client.get("/api/v1/backups").json()["pending"] == archive.name
        assert client.delete(f"/api/v1/backups/{archive.name}", params=confirm).status_code == 409
        client.delete("/api/v1/backups/restore").raise_for_status()
        assert client.get("/api/v1/backups").json()["pending"] is None
        client.post(url, json=confirm).raise_for_status()
        assert change.read_bytes() == b"current"
    if failure == "changed":
        with ZipFile(archive, "a") as saved:
            saved.writestr("../outside", b"bad")
    if failure == "unpack":
        extract = backup_service.extract_member

        def fail_unpack(zipped, item, root):
            if item.filename == "projects/sample.txt":
                raise OSError("interrupted during extraction")
            extract(zipped, item, root)

        monkeypatch.setattr(backup_service, "extract_member", fail_unpack)
    if failure == "migrate":
        def fail_migration(db, backup_dir):
            assert db.db_path.parent.name == "incoming"
            raise OSError("staged migration failed")

        monkeypatch.setattr(backup_service, "latest_version", lambda: result["db_version"] + 1)
        monkeypatch.setattr(backup_service, "migrate", fail_migration)
    if failure in ("preserve", "swap", "interrupted"):
        rename = Path.rename

        def fail_install(self, destination):
            if failure == "preserve" and self == data_dir / "projects":
                raise OSError("interrupted while saving the original")
            if failure == "swap" and self.parent.name == "incoming" and self.name == "characters":
                raise OSError("interrupted during replacement")
            if failure == "interrupted" and self.parent.name == "incoming" and self.name == "characters":
                raise Interrupted
            return rename(self, destination)

        monkeypatch.setattr(Path, "rename", fail_install)
    if failure == "interrupted":
        with pytest.raises(Interrupted), start():
            pass
        assert (data_dir / "run" / "restore-transaction.json").is_file()
    with start() as client:
        expected = "current" if failure else "old"
        assert change.read_bytes() == expected.encode()
        assert client.get("/api/v1/projects").json()[0]["name"] == expected
        assert (data_dir / "secrets" / "sample.txt").read_bytes() == b"old"
        metadata = client.get("/api/v1/backups").json()
        assert metadata["pending"] is None
        assert metadata["result"] == ("failed" if failure else "restored")
    with start() as client:
        # The next start forgets the message.
        assert client.get("/api/v1/backups").json()["result"] is None
    if not failure:
        copy, = (data_dir / "backups" / "pre-restore").glob("*/projects/sample.txt")
        assert copy.read_bytes() == b"current"


def test_daily_retention(client, data_dir):
    db = client.app.state.container.db
    paths = client.app.state.container.paths
    daily = paths.daily_backups_dir
    today = date.today()
    unrelated = daily / "notes.sqlite3"
    unrelated.write_bytes(b"keep")
    for offset in range(1, 17):
        (daily / f"GochamazeVox-daily_{today - timedelta(days=offset):%Y%m%d}.sqlite3").touch()
    backup_service.daily_backup(db, paths, 14, today)
    assert len(list(daily.glob("GochamazeVox-daily_*.sqlite3"))) == 14
    assert unrelated.read_bytes() == b"keep"
    with db.readonly() as conn:
        assert conn.execute("SELECT 1 FROM projects").fetchone() is None
    assert (daily / f"GochamazeVox-daily_{today:%Y%m%d}.sqlite3").stat().st_size > 0


def test_daily_backup_checks_the_clock_again_without_restarting(client, monkeypatch):
    container = client.app.state.container
    start_day = date.today()

    class Calendar(date):
        day = start_day

        @classmethod
        def today(cls):
            return cls.day

    monkeypatch.setattr(backup_service, "date", Calendar)
    backups = backup_service.DailyBackups(container.db, container.paths, lambda: 14)
    backups._check()
    Calendar.day += timedelta(days=1)
    backups._check()
    folder = container.paths.daily_backups_dir
    assert (folder / f"GochamazeVox-daily_{start_day:%Y%m%d}.sqlite3").is_file()
    assert (folder / f"GochamazeVox-daily_{Calendar.day:%Y%m%d}.sqlite3").is_file()


def test_full_backup_rejects_zip_slip_and_can_be_deleted(client, data_dir):
    path, _ = seed(client, data_dir)
    with ZipFile(path, "a") as zipped:
        zipped.writestr("../outside", b"bad")
    item, = client.get("/api/v1/backups").json()["items"]
    token = {"token": item["token"]}
    assert client.post(f"/api/v1/backups/{path.name}/restore", json=token).status_code == 422
    assert client.delete(f"/api/v1/backups/{path.name}", params=token).status_code == 200
    assert not path.exists()


def test_project_zip_with_backup_like_name_is_not_listed(client):
    with client.app.state.container.db.transaction() as conn:
        project = create_project(conn, "GochamazeVox-backup")
    reply = client.post(f'/api/v1/projects/{project["id"]}/archive', json={}).raise_for_status()
    assert Path(reply.json()["path"]).name.startswith("GochamazeVox-backup_")
    assert client.get("/api/v1/backups").json()["items"] == []
