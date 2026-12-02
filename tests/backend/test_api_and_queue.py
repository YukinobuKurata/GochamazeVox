"""Integration tests for REST API, M:N dialogues, queue persistence, takes, retakes, and backup."""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import AppPaths
from app.db.database import Database, dumps_json, new_id, utc_now_iso
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app


def _make_client(tmp_path: Path, engine: MockTTSEngineAdapter | None = None) -> tuple[TestClient, MockTTSEngineAdapter]:
    mock = engine or MockTTSEngineAdapter()
    paths = AppPaths(user_data_dir=tmp_path / "user-data")
    app = create_app(paths=paths, engine_override=mock, start_worker=True)
    return TestClient(app), mock


def test_end_to_end_generation_retake_snapshot_and_adoption(tmp_path: Path) -> None:
    client_ctx, mock = _make_client(tmp_path)
    with client_ctx as client:
        # 1. Create project & 2 characters
        proj = client.post("/api/v1/projects", json={"name": "能楽解説テスト", "project_type": "video_script"}).json()
        c1 = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        c2 = client.post("/api/v1/characters", json={"slug": "speaker_b", "name": "キャラクターB"}).json()
        preset_sp_a = c1["presets"][0]["id"]
        client.patch(f"/api/v1/presets/{preset_sp_a}", json={"base_caption": "明るく元気な声"})

        # 2. Add dictionary entry
        dicts = client.get("/api/v1/dictionaries").json()
        global_dict_id = dicts[0]["id"]
        entry = client.post(
            f"/api/v1/dictionaries/{global_dict_id}/entries",
            json={"surface": "役小角", "reading": "えんのおづぬ", "category": "歴史"},
        ).json()

        # 3. Create 1 dialogue assigned to BOTH characters (M:N)
        dlg = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={
                "external_id": "0001",
                "text": "役小角は修験道の開祖です。",
                "character_ids": [c1["id"], c2["id"]],
            },
        ).json()
        assert len(dlg["assignments"]) == 2
        dc_sp_a = next(a for a in dlg["assignments"] if a["character_slug"] == "speaker_a")
        dc_sp_b = next(a for a in dlg["assignments"] if a["character_slug"] == "speaker_b")

        # Customize only speaker_a's speed and caption
        client.patch(
            f"/api/v1/dialogue-characters/{dc_sp_a['id']}",
            json={"caption": "少し早口で", "duration_mode": "speed", "speed": 1.25},
        )
        eff = client.get(f"/api/v1/dialogue-characters/{dc_sp_a['id']}/effective-config").json()
        assert eff["resolved_tts_text"] == "えんのおづぬは修験道の開祖です。"
        assert eff["caption"] == "明るく元気な声 少し早口で"
        assert abs(eff["duration_scale"] - 0.8) < 1e-5

        # 4. Enqueue batch for both characters
        enq = client.post(
            "/api/v1/jobs/enqueue",
            json={"dialogue_character_ids": [dc_sp_a["id"], dc_sp_b["id"]]},
        )
        assert enq.status_code == 201
        assert client.app.state.studio.queue.wait_until_idle(10.0)

        takes_sp_a = client.get(f"/api/v1/dialogue-characters/{dc_sp_a['id']}/takes").json()
        assert len(takes_sp_a) == 1
        t1 = takes_sp_a[0]
        assert t1["take_number"] == 1
        assert Path(t1["file_path"]).is_file()
        assert t1["snapshot"]["resolved_tts_text"] == "えんのおづぬは修験道の開祖です。"
        assert t1["snapshot"]["caption"] == "明るく元気な声 少し早口で"
        assert t1["snapshot"]["engine_is_mock"] is True

        # Verify audio streaming endpoint works
        wav_resp = client.get(f"/api/v1/takes/{t1['id']}/audio")
        assert wav_resp.status_code == 200
        assert wav_resp.content[:4] == b"RIFF"

        # 5. Mutate preset AND dictionary AFTER generation -> past Take snapshot MUST stay immutable!
        client.patch(f"/api/v1/presets/{preset_sp_a}", json={"base_caption": "落ち着いた低めの声"})
        client.patch(f"/api/v1/dictionary-entries/{entry['id']}", json={"reading": "えんのぎょうじゃ"})
        takes_speaker_a_after = client.get(f"/api/v1/dialogue-characters/{dc_sp_a['id']}/takes").json()
        assert takes_speaker_a_after[0]["snapshot"]["caption"] == "明るく元気な声 少し早口で"
        assert takes_speaker_a_after[0]["snapshot"]["resolved_tts_text"] == "えんのおづぬは修験道の開祖です。"

        # 6. Retake speaker_a -> Take 2 created without overwriting Take 1!
        ret = client.post(
            f"/api/v1/dialogue-characters/{dc_sp_a['id']}/retake",
            json={"base_take_id": t1["id"], "seed_mode": "same", "use_latest_preset": True},
        )
        assert ret.status_code == 201
        assert client.app.state.studio.queue.wait_until_idle(10.0)
        takes_speaker_a_2 = client.get(f"/api/v1/dialogue-characters/{dc_sp_a['id']}/takes").json()
        assert len(takes_speaker_a_2) == 2
        t2 = takes_speaker_a_2[0]
        assert t2["take_number"] == 2
        assert t2["used_seed"] == t1["used_seed"]
        assert t2["file_path"] != t1["file_path"]
        assert Path(t1["file_path"]).is_file()
        assert Path(t2["file_path"]).is_file()
        assert t2["snapshot"]["resolved_tts_text"] == "えんのぎょうじゃは修験道の開祖です。"

        # 7. Adopt Take 1, then switch adoption to Take 2 -> Take 1 still preserved
        client.post(f"/api/v1/dialogue-characters/{dc_sp_a['id']}/adopt/{t1['id']}")
        dc_adopted = client.post(f"/api/v1/dialogue-characters/{dc_sp_a['id']}/adopt/{t2['id']}").json()
        assert dc_adopted["selected_audio_id"] == t2["id"]
        assert Path(t1["file_path"]).is_file()

        # 8. Preview synthesis ("試し読み")
        prev = client.post(
            "/api/v1/preview/synthesize",
            json={"text": "役小角テスト", "preset_id": preset_sp_a, "apply_dictionary": True},
        )
        assert prev.status_code == 200
        pdata = prev.json()
        assert pdata["resolved_tts_text"] == "えんのぎょうじゃテスト"
        assert Path(pdata["file_path"]).is_file()

        # 9. SQLite online backup & integrity check
        backup_db_path = tmp_path / "backup.db"
        client.app.state.studio.db.backup_to(backup_db_path)
        restored = Database(backup_db_path)
        with restored.readonly() as conn:
            cnt = conn.execute("SELECT COUNT(*) AS c FROM audio_takes").fetchone()["c"]
        assert cnt == 3


def test_crash_recovery_and_failure_isolation(tmp_path: Path) -> None:
    mock = MockTTSEngineAdapter(fail_on_substring="壊れる")
    client_ctx, _ = _make_client(tmp_path, engine=mock)
    with client_ctx as client:
        proj = client.post("/api/v1/projects", json={"name": "復旧テスト"}).json()
        c1 = client.post("/api/v1/characters", json={"slug": "speaker_c", "name": "キャラクターC"}).json()
        d_fail = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"text": "ここで壊れるセリフ", "character_ids": [c1["id"]]},
        ).json()
        d_ok = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"text": "こちらは成功するセリフ", "character_ids": [c1["id"]]},
        ).json()
        dc_fail = d_fail["assignments"][0]["id"]
        dc_ok = d_ok["assignments"][0]["id"]

        # One failing job MUST NOT stop the second job
        client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc_fail, dc_ok]})
        assert client.app.state.studio.queue.wait_until_idle(10.0)
        jobs = client.get("/api/v1/jobs").json()
        assert jobs["summary"]["failed"] == 1
        assert jobs["summary"]["completed"] == 1

        # Simulate leftover 'running' job from unexpected crash -> recover_interrupted_jobs()
        db = client.app.state.studio.db
        crashed_id = new_id()
        now = utc_now_iso()
        snap = {"resolved_tts_text": "復旧後リトライ", "base_model": "Aratako/Irodori-TTS-v4.1-Small", "no_ref": True, "character_slug": "speaker_c", "external_id": "0099"}
        with db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO generation_jobs (id, project_id, dialogue_character_id, status, snapshot_json, created_at)
                VALUES (?, ?, ?, 'running', ?, ?)
                """,
                (crashed_id, proj["id"], dc_ok, dumps_json(snap), now),
            )
        recovered = client.app.state.studio.queue.recover_interrupted_jobs()
        assert recovered == 1
        retried = client.post(f"/api/v1/jobs/{crashed_id}/retry")
        assert retried.status_code == 200
        assert client.app.state.studio.queue.wait_until_idle(10.0)
        all_jobs = client.get("/api/v1/jobs").json()["jobs"]
        recovered_job = next(j for j in all_jobs if j["id"] == crashed_id)
        assert recovered_job["status"] == "completed"


def test_preset_file_check_statuses_bulk_dialogues_and_reading_override(tmp_path: Path) -> None:
    client_ctx, _ = _make_client(tmp_path)
    with client_ctx as client:
        c1 = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        preset_id = c1["presets"][0]["id"]
        # Initially unset (NOT 'ok'!)
        fc = c1["presets"][0]["file_checks"]
        assert fc["ref_audio_status"] == "unset"
        assert fc["speaker_inversion_status"] == "unset"
        assert fc["lora_adapter_status"] == "unset"

        # Invalid LoRA dir (missing adapter_config.json) -> invalid_format
        empty_dir = tmp_path / "bad_lora"
        empty_dir.mkdir()
        updated = client.patch(
            f"/api/v1/presets/{preset_id}",
            json={
                "speaker_inversion_path": str(tmp_path / "missing.speaker.safetensors"),
                "lora_adapter_path": str(empty_dir),
            },
        ).json()
        assert updated["file_checks"]["speaker_inversion_status"] == "missing"
        assert updated["file_checks"]["lora_adapter_status"] == "invalid_format"

        # Valid LoRA dir & SI file -> ok
        (empty_dir / "adapter_config.json").write_text("{}", encoding="utf-8")
        si_file = tmp_path / "speaker_a.speaker.safetensors"
        si_file.write_bytes(b"ok")
        updated2 = client.patch(
            f"/api/v1/presets/{preset_id}",
            json={
                "speaker_inversion_path": str(si_file),
                "lora_adapter_path": str(empty_dir),
            },
        ).json()
        assert updated2["file_checks"]["speaker_inversion_status"] == "ok"
        assert updated2["file_checks"]["lora_adapter_status"] == "ok"

        # Bulk dialogue creation + reading override
        proj = client.post("/api/v1/projects", json={"name": "一括登録テスト"}).json()
        bulk = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues/bulk",
            json={
                "items": [
                    {"text": "上手から登場します。", "character_ids": [c1["id"]]},
                    {"text": "上手にできました！", "character_ids": [c1["id"]]},
                ]
            },
        )
        assert bulk.status_code == 201
        bulk_body = bulk.json()
        assert bulk_body["count"] == 2
        created_list = bulk_body["created"]
        assert len(created_list) == 2
        dc0 = created_list[0]["assignments"][0]["id"]

        ov = client.post(
            f"/api/v1/dialogue-characters/{dc0}/reading-override",
            json={"surface": "上手", "reading": "かみて", "scope": "dialogue_character"},
        )
        assert ov.status_code == 201
        eff = client.get(f"/api/v1/dialogue-characters/{dc0}/effective-config").json()
        assert eff["resolved_tts_text"] == "かみてから登場します。"

        # Global scope reading override adds to global dictionary
        ov_global = client.post(
            f"/api/v1/dialogue-characters/{dc0}/reading-override",
            json={"surface": "登場", "reading": "とうじょうだよ", "scope": "global"},
        )
        assert ov_global.status_code == 201
        assert ov_global.json()["scope"] == "global"
        eff2 = client.get(f"/api/v1/dialogue-characters/{dc0}/effective-config").json()
        assert eff2["resolved_tts_text"] == "かみてからとうじょうだよします。"


def test_ruby_project_rename_reorder_preset_delete_and_export_import(tmp_path: Path) -> None:
    client_ctx, _ = _make_client(tmp_path)
    with client_ctx as client:
        # 1. Create character + 2 presets & test preset delete (default promotion + assignment safety)
        c1 = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        p_default_id = c1["presets"][0]["id"]
        p_second = client.post(
            f"/api/v1/characters/{c1['id']}/presets",
            json={
                "name": "ナレーション用",
                "base_caption": "落ち着いた声",
                "default_speed": 1.15,
                "inference_params": {"num_steps": 32},
            },
        ).json()

        # Export single preset & all presets of character
        exp_single = client.get(f"/api/v1/presets/{p_second['id']}/export")
        assert exp_single.status_code == 200
        exp_single_json = exp_single.json()
        assert exp_single_json["export_type"] == "irodori_presets"
        assert len(exp_single_json["presets"]) == 1
        assert exp_single_json["presets"][0]["name"] == "ナレーション用"

        exp_all = client.get(f"/api/v1/characters/{c1['id']}/presets/export").json()
        assert len(exp_all["presets"]) == 2

        # Create project, rename it, and reject blank name
        proj = client.post("/api/v1/projects", json={"name": "旧プロジェクト名"}).json()
        bad_rename = client.patch(f"/api/v1/projects/{proj['id']}", json={"name": "   "})
        assert bad_rename.status_code == 400
        renamed = client.patch(f"/api/v1/projects/{proj['id']}", json={"name": "新プロジェクト名"}).json()
        assert renamed["name"] == "新プロジェクト名"

        # 2. Add 3 dialogues (including inline ruby!) & verify ruby TTS resolution
        d1 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"text": "|赤い花《レッドフラワー》が咲いています。", "character_ids": [c1["id"]]},
        ).json()
        d2 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"text": "二番目のセリフです。", "character_ids": [c1["id"]]},
        ).json()
        d3 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"text": "三番目のセリフです。", "character_ids": [c1["id"]]},
        ).json()

        dc1_id = d1["assignments"][0]["id"]
        eff_ruby = client.get(f"/api/v1/dialogue-characters/{dc1_id}/effective-config").json()
        assert eff_ruby["resolved_tts_text"] == "レッドフラワーが咲いています。"
        assert eff_ruby["input_text_before_dict"] == "|赤い花《レッドフラワー》が咲いています。"

        # 3. Reorder dialogues: [d3, d1, d2] -> order_index updates cleanly to [1, 2, 3]
        reordered = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues/reorder",
            json={"dialogue_ids": [d3["id"], d1["id"], d2["id"]]},
        )
        assert reordered.status_code == 200
        assert [d["id"] for d in reordered.json()] == [d3["id"], d1["id"], d2["id"]]
        assert [d["order_index"] for d in reordered.json()] == [1, 2, 3]
        listed = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        assert [d["id"] for d in listed] == [d3["id"], d1["id"], d2["id"]]
        assert [d["order_index"] for d in listed] == [1, 2, 3]

        # Verify {order} placeholder in Take filename uses current reordered position (d3 is now #0001)
        client.put(
            "/api/v1/system/settings",
            json={"take_filename_template": "{order}_{character}_{take}.wav"},
        )
        dc3_id = d3["assignments"][0]["id"]
        enq_ord = client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc3_id]})
        assert enq_ord.status_code == 201
        assert client.app.state.studio.queue.wait_until_idle(10.0)
        takes_d3 = client.get(f"/api/v1/dialogue-characters/{dc3_id}/takes").json()
        assert len(takes_d3) == 1
        assert Path(takes_d3[0]["file_path"]).name == "0001_speaker_a_take001.wav"
        # Diagnostics exposes filename_placeholders metadata
        diag = client.get("/api/v1/system/diagnostics").json()
        tokens = [p["token"] for p in diag["filename_placeholders"]]
        assert "{order}" in tokens and "{line_id}" in tokens

        # 4. Delete default preset -> second preset promoted to default & assignment updated cleanly
        del_resp = client.delete(f"/api/v1/presets/{p_default_id}")
        assert del_resp.status_code == 200
        chars_after = client.get("/api/v1/characters").json()
        speaker_a_after = next(c for c in chars_after if c["id"] == c1["id"])
        assert len(speaker_a_after["presets"]) == 1
        assert speaker_a_after["presets"][0]["id"] == p_second["id"]
        assert speaker_a_after["presets"][0]["is_default"] is True

        # 5. Import exported presets into another character (and re-import into same character with name dedupe)
        c2 = client.post("/api/v1/characters", json={"slug": "speaker_b", "name": "キャラクターB"}).json()
        imp_preset = client.post(
            f"/api/v1/characters/{c2['id']}/presets/import",
            json={"payload": exp_single_json},
        )
        assert imp_preset.status_code == 201
        assert imp_preset.json()["count"] == 1
        assert imp_preset.json()["imported"][0]["name"] == "ナレーション用"
        assert imp_preset.json()["imported"][0]["default_speed"] == 1.15

        imp_dup = client.post(
            f"/api/v1/characters/{c2['id']}/presets/import",
            json={"payload": exp_single_json},
        )
        assert imp_dup.status_code == 201
        assert imp_dup.json()["imported"][0]["name"] == "ナレーション用 (インポート)"

        # 6. Export project & re-import as a brand-new project preserving order, ruby & overrides
        client.post(
            f"/api/v1/dialogue-characters/{dc1_id}/reading-override",
            json={"surface": "咲いて", "reading": "さいて", "scope": "dialogue_character"},
        )
        proj_export = client.get(f"/api/v1/projects/{proj['id']}/export")
        assert proj_export.status_code == 200
        proj_json = proj_export.json()
        assert proj_json["export_type"] == "irodori_project"
        assert [d["text"] for d in proj_json["dialogues"]] == [
            "三番目のセリフです。",
            "|赤い花《レッドフラワー》が咲いています。",
            "二番目のセリフです。",
        ]

        proj_import = client.post(
            "/api/v1/projects/import",
            json={"payload": proj_json, "name_override": "復元プロジェクト"},
        )
        assert proj_import.status_code == 201
        imp_res = proj_import.json()
        assert imp_res["project"]["name"] == "復元プロジェクト"
        assert imp_res["project"]["id"] != proj["id"]
        assert imp_res["imported_dialogues"] == 3
        assert imp_res["imported_assignments"] == 3

        restored_dlgs = client.get(f"/api/v1/projects/{imp_res['project']['id']}/dialogues").json()
        assert [d["text"] for d in restored_dlgs] == [
            "三番目のセリフです。",
            "|赤い花《レッドフラワー》が咲いています。",
            "二番目のセリフです。",
        ]
        restored_dc_ruby = restored_dlgs[1]["assignments"][0]["id"]
        eff_restored = client.get(
            f"/api/v1/dialogue-characters/{restored_dc_ruby}/effective-config"
        ).json()
        assert eff_restored["resolved_tts_text"] == "レッドフラワーがさいています。"


def test_local_worker_status_does_not_block_while_rpc_lock_held(tmp_path: Path) -> None:
    """Verify status() returns immediately even while worker startup/synthesis holds _rpc_lock."""
    import threading
    import time

    from app.engines.local_worker import LocalIrodoriWorkerAdapter

    adapter = LocalIrodoriWorkerAdapter(
        irodori_python_path="",
        irodori_tts_dir="",
        worker_script_path=tmp_path / "dummy_worker.py",
    )
    entered = threading.Event()
    release = threading.Event()

    def _hold_rpc_lock() -> None:
        with adapter._rpc_lock:
            entered.set()
            release.wait(timeout=5.0)

    holder = threading.Thread(target=_hold_rpc_lock, daemon=True)
    holder.start()
    assert entered.wait(timeout=2.0)

    t0 = time.monotonic()
    st = adapter.status()
    elapsed = time.monotonic() - t0

    release.set()
    holder.join(timeout=2.0)

    assert st["adapter"] == "local_worker"
    assert elapsed < 0.2



