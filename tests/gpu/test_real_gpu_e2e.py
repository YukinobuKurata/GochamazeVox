"""Real RTX GPU end-to-end test via FastAPI + persistent LocalIrodoriWorkerAdapter.

Skipped by default unless explicitly executed with `-m gpu`.
Uses an isolated temporary user-data directory and reads existing local Irodori-TTS read-only.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import AppPaths
from app.main import create_app


@pytest.mark.gpu
def test_real_gpu_persistent_worker_e2e(tmp_path: Path) -> None:
    defaults_path = Path(
        os.environ.get(
            "IRODORI_LOCAL_DEFAULTS",
            str(Path(__file__).resolve().parents[3] / "user-data" / "config" / "local_defaults.json"),
        )
    )
    if not defaults_path.is_file():
        pytest.skip("local_defaults.json not found for real GPU test")

    local_cfg = json.loads(defaults_path.read_text(encoding="utf-8"))
    irodori_py = local_cfg.get("irodori_python_path", "")
    irodori_dir = local_cfg.get("irodori_tts_dir", "")
    if not (irodori_py and Path(irodori_py).is_file() and irodori_dir and Path(irodori_dir).is_dir()):
        pytest.skip("Local Irodori-TTS environment not available")

    # Copy local_defaults.json into isolated tmp user-data so real user-data is untouched
    test_user_data = tmp_path / "user-data"
    (test_user_data / "config").mkdir(parents=True, exist_ok=True)
    (test_user_data / "config" / "local_defaults.json").write_text(
        defaults_path.read_text(encoding="utf-8"), encoding="utf-8"
    )

    paths = AppPaths(user_data_dir=test_user_data)
    app = create_app(paths=paths, engine_override=None, start_worker=True)
    with TestClient(app) as client:
        # 1. Probe worker
        diag = client.get("/api/v1/system/diagnostics", params={"probe_worker": "true"}).json()
        assert diag["worker_probe_error"] is None
        assert diag["worker_probe"]["vram"]["cuda_available"] is True

        # 2. Bootstrap local default characters (read-only asset references)
        boot = client.post("/api/v1/system/bootstrap-local-defaults").json()
        assert len(boot["created"]) >= 1
        chars = client.get("/api/v1/characters").json()
        primary_char = chars[0]
        # Speed up test with 16 steps while keeping real SI + LoRA
        default_preset = primary_char["presets"][0]
        client.patch(
            f"/api/v1/presets/{default_preset['id']}",
            json={"inference_params": {"num_steps": 16}, "base_caption": "明るく自然な声"},
        )

        # 3. Register dictionary entry & project & dialogue
        dicts = client.get("/api/v1/dictionaries").json()
        client.post(
            f"/api/v1/dictionaries/{dicts[0]['id']}/entries",
            json={"surface": "役小角", "reading": "えんのおづぬ"},
        )
        proj = client.post("/api/v1/projects", json={"name": "GPU実機結合テスト"}).json()
        dlg = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={
                "external_id": "0001",
                "text": "役小角は修験道の開祖とされています。",
                "character_ids": [primary_char["id"]],
                "initial_speed": 1.15,
            },
        ).json()
        dc_id = dlg["assignments"][0]["id"]

        # 4. Run real GPU synthesis via persistent queue!
        enq = client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc_id]})
        assert enq.status_code == 201
        assert client.app.state.studio.queue.wait_until_idle(120.0)

        takes = client.get(f"/api/v1/dialogue-characters/{dc_id}/takes").json()
        assert len(takes) == 1
        t1 = takes[0]
        assert t1["file_exists"] is True
        assert t1["duration_ms"] > 500
        assert t1["sample_rate"] == 48000
        assert t1["snapshot"]["engine_is_mock"] is False
        assert t1["snapshot"]["resolved_tts_text"] == "えんのおづぬは修験道の開祖とされています。"
        orig_take_bytes = Path(t1["file_path"]).read_bytes()

        # 5. Retake (non-destructive Take 002)
        rt = client.post(f"/api/v1/dialogue-characters/{dc_id}/retake", json={"seed_mode": "new"})
        assert rt.status_code == 201
        assert client.app.state.studio.queue.wait_until_idle(120.0)
        takes2 = client.get(f"/api/v1/dialogue-characters/{dc_id}/takes").json()
        assert len(takes2) == 2
        assert Path(t1["file_path"]).read_bytes() == orig_take_bytes

        # 6. Non-destructive FFmpeg post-speed variant + adopt variant + adopted audio export
        var_res = client.post(
            f"/api/v1/takes/{t1['id']}/variants/speed",
            json={"post_speed": 1.15, "adopt_after": True},
        )
        assert var_res.status_code == 201
        assert Path(t1["file_path"]).read_bytes() == orig_take_bytes

        exp_res = client.post(
            f"/api/v1/projects/{proj['id']}/export-audio",
            json={"selection_mode": "adopted_only", "include_json_manifest": True, "include_csv_manifest": True},
        )
        assert exp_res.status_code == 200
        assert exp_res.json()["exported_count"] == 1
        assert exp_res.json()["verified"] is True

        # 7. Project ZIP backup (with audio) & non-destructive restore
        pbak = client.post(
            f"/api/v1/backups/projects/{proj['id']}",
            json={"include_audio": True, "note": "GPU E2E バックアップ"},
        )
        assert pbak.status_code == 201
        prest = client.post(
            "/api/v1/backups/restore/project",
            json={"zip_path": pbak.json()["path"], "name_override": "GPU実機復元プロジェクト"},
        )
        assert prest.status_code == 201
        assert prest.json()["restored_takes"] == 2
        assert prest.json()["restored_variants"] == 1

        # 8. Unload VRAM cleanly
        unload = client.post("/api/v1/system/unload-model").json()
        assert unload["unloaded"] is True
