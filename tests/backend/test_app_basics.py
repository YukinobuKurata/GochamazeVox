from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app import __version__
from app.core.config import DB_FILE_NAME
from app.db.migrations import latest_version


def test_health(client: TestClient) -> None:
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "app_name": "GochamazeVox", "version": __version__}


def test_version_is_0_10_1() -> None:
    assert __version__ == "0.11.1"


def test_startup_creates_data_folders_and_database(client: TestClient, data_dir: Path) -> None:
    for name in ("projects", "characters", "trials", "secrets", "logs", "cache", "run"):
        assert (data_dir / name).is_dir(), name
    for name in ("daily", "pre-migrate", "pre-restore"):
        assert (data_dir / "backups" / name).is_dir(), name
    assert (data_dir / DB_FILE_NAME).is_file()
    assert (data_dir / "logs" / "backend.log").is_file()


def test_app_info(client: TestClient, data_dir: Path) -> None:
    info = client.get("/api/v1/app/info").json()
    assert info["version"] == __version__
    assert info["schema_version"] == latest_version()
    assert info["data_dir"] == str(data_dir.resolve())


def test_unknown_api_path_returns_error_code(client: TestClient) -> None:
    r = client.get("/api/v1/nope")
    assert r.status_code == 404
    assert r.json() == {"error": {"code": "not_found", "params": {}}}


def test_settings_defaults_and_update(client: TestClient) -> None:
    defaults = client.get("/api/v1/settings").json()
    assert defaults["language"] == "ja" and defaults["color_mode"] == "system"
    assert defaults["model_kind"] == "normal" and defaults["itts_v5_dir"] == ""
    assert defaults["notify_enabled"] is True
    assert defaults["notify_method"] == "both"
    assert defaults["notify_on_stop"] is True
    r = client.patch("/api/v1/settings", json={"color_mode": "dark"})
    assert r.status_code == 200
    assert r.json()["color_mode"] == "dark" and r.json()["language"] == "ja"
    assert client.get("/api/v1/settings").json()["color_mode"] == "dark"
    r = client.patch(
        "/api/v1/settings",
        json={"notify_enabled": False, "notify_method": "sound", "notify_on_stop": False},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["notify_enabled"] is False
    assert body["notify_method"] == "sound"
    assert body["notify_on_stop"] is False


def test_settings_reject_bad_values(client: TestClient) -> None:
    r = client.patch("/api/v1/settings", json={"language": "fr"})
    assert r.status_code == 422
    assert r.json()["error"] == {"code": "validation_error", "params": {"fields": ["language"]}}
    r = client.patch("/api/v1/settings", json={"unknown": 1})
    assert r.status_code == 422
    assert r.json()["error"] == {"code": "unsupported_setting", "params": {"key": "unknown"}}
    r = client.patch("/api/v1/settings", json={"itts_v5_dir": "a\nb"})
    assert r.status_code == 422
    r = client.patch("/api/v1/settings", json={"notify_method": "popup"})
    assert r.status_code == 422
    assert r.json()["error"] == {"code": "validation_error", "params": {"fields": ["notify_method"]}}
    r = client.patch("/api/v1/settings", json={"notify_enabled": "yes"})
    assert r.status_code == 422
    r = client.patch("/api/v1/settings", json={"notify_on_stop": 1})
    assert r.status_code == 422
    r = client.patch("/api/v1/settings", json={"colab_wait_limit_min": 0})
    assert r.status_code == 422
    r = client.patch("/api/v1/settings", json={"colab_max_units_per_run": 2001})
    assert r.status_code == 422


def test_dialog_start_folder(tmp_path) -> None:
    """Q-12b: the chooser opens where the setting points; a file opens the folder that holds it."""
    from app.services.native_dialog import _start_dir

    file_path = tmp_path / "script.csv"
    file_path.write_text("a", encoding="utf-8")
    assert _start_dir(str(tmp_path)) == str(tmp_path)
    assert _start_dir(str(file_path)) == str(tmp_path)
    assert _start_dir(str(tmp_path / "not-made-yet" / "作品_20261211")) == ""
    assert _start_dir(str(tmp_path / "作品_20261211")) == str(tmp_path)
    assert _start_dir("") == ""
