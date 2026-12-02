"""Phase 4D tests: bulk edit + staleness sync, model/LoRA grouping order, queue priority/reorder & 500-row performance."""
from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import AppPaths
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app


def _make_client(tmp_path: Path, *, start_worker: bool = True) -> TestClient:
    paths = AppPaths(repo_root=Path(__file__).resolve().parents[2], user_data_dir=tmp_path / "ud")
    paths.ensure_directories()
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=start_worker)
    return TestClient(app)


def _wait_idle(client: TestClient, timeout: float = 10.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        s = client.get("/api/v1/jobs").json()["summary"]
        if s["queued"] == 0 and s["running"] == 0:
            return
        time.sleep(0.05)


def test_bulk_edit_partial_updates_and_staleness_sync(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        ch = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        proj = client.post("/api/v1/projects", json={"name": "一括編集検証"}).json()
        d1 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0001", "text": "セリフ1です。", "character_ids": [ch["id"]]},
        ).json()
        d2 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0002", "text": "セリフ2です。", "character_ids": [ch["id"]]},
        ).json()
        dc1 = d1["assignments"][0]["id"]
        dc2 = d2["assignments"][0]["id"]

        # Generate initial Takes
        client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc1, dc2]})
        _wait_idle(client)

        # 1) Metadata-only bulk edit (category, scene_id, tags) -> MUST NOT trigger staleness
        meta_res = client.post(
            f"/api/v1/projects/{proj['id']}/bulk-edit",
            json={
                "dialogue_character_ids": [dc1, dc2],
                "set_category": True,
                "category": "解説",
                "set_scene_id": True,
                "scene_id": "S01",
                "tags_action": "add",
                "tags_value": ["冒頭", "重要"],
            },
        )
        assert meta_res.status_code == 200
        assert meta_res.json()["updated_dialogue_count"] == 2
        dlgs = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        assert dlgs[0]["category"] == "解説"
        assert dlgs[0]["scene_id"] == "S01"
        assert dlgs[0]["assignments"][0]["staleness_flags"] == []

        # 2) Generation-affecting bulk edit (caption replace + speed) -> triggers settings_changed
        gen_res = client.post(
            f"/api/v1/projects/{proj['id']}/bulk-edit",
            json={
                "dialogue_character_ids": [dc1, dc2],
                "caption_mode": "override",
                "caption_action": "replace",
                "caption_value": "明るく丁寧に",
                "set_speed": True,
                "speed": 1.1,
            },
        )
        assert gen_res.status_code == 200
        assert gen_res.json()["updated_assignment_count"] == 2
        assert gen_res.json()["staleness_summary"]["stale_count"] == 2

        # 3) Caption append works cleanly
        app_res = client.post(
            f"/api/v1/projects/{proj['id']}/bulk-edit",
            json={
                "dialogue_character_ids": [dc1],
                "caption_action": "append",
                "caption_value": "少し早口",
            },
        )
        assert app_res.status_code == 200
        dlgs_after = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        assert dlgs_after[0]["assignments"][0]["caption"] == "明るく丁寧に, 少し早口"
        assert dlgs_after[1]["assignments"][0]["caption"] == "明るく丁寧に"


def test_model_lora_grouping_order_and_queue_priority_reorder(tmp_path: Path) -> None:
    # Start without worker so jobs stay 'queued' for deterministic order inspection
    with _make_client(tmp_path, start_worker=False) as client:
        c_small = client.post("/api/v1/characters", json={"slug": "c1", "name": "Smallキャラ"}).json()
        c_large = client.post("/api/v1/characters", json={"slug": "c2", "name": "Largeキャラ"}).json()
        # Update c_large default preset to v4-Large
        p_large = c_large["presets"][0]["id"]
        client.patch(
            f"/api/v1/presets/{p_large}",
            json={"base_model": "Aratako/Irodori-TTS-v4-Large"},
        )

        proj = client.post("/api/v1/projects", json={"name": "グルーピング検証"}).json()
        # Interleave Small -> Large -> Small -> Large in script order
        d1 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0001", "text": "1番目", "character_ids": [c_small["id"]]},
        ).json()
        d2 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0002", "text": "2番目", "character_ids": [c_large["id"]]},
        ).json()
        d3 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0003", "text": "3番目", "character_ids": [c_small["id"]]},
        ).json()
        d4 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0004", "text": "4番目", "character_ids": [c_large["id"]]},
        ).json()
        dcs = [
            d1["assignments"][0]["id"],
            d2["assignments"][0]["id"],
            d3["assignments"][0]["id"],
            d4["assignments"][0]["id"],
        ]

        enq = client.post(
            "/api/v1/jobs/enqueue",
            json={"dialogue_character_ids": dcs, "order_strategy": "optimize_model_lora"},
        )
        assert enq.status_code == 201
        enq_jobs = enq.json()["enqueued"]
        ext_order = [j["snapshot"]["external_id"] for j in enq_jobs]
        # Small(0001, 0003) grouped first, then Large(0002, 0004)
        assert ext_order == ["0001", "0003", "0002", "0004"]

        # Dialogue sort_order in script MUST remain completely untouched!
        dlgs = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        assert [d["external_id"] for d in dlgs] == ["0001", "0002", "0003", "0004"]

        # Update priority of job 4 (0004) to high priority (10) -> moves to front in list_jobs
        j4_id = enq_jobs[3]["id"]
        prio_res = client.patch(f"/api/v1/jobs/{j4_id}", json={"priority": 10})
        assert prio_res.status_code == 200
        assert prio_res.json()["priority"] == 10

        jobs_now = client.get("/api/v1/jobs").json()["jobs"]
        assert jobs_now[0]["id"] == j4_id

        # Reorder queued jobs explicitly
        j_ids_rev = [enq_jobs[2]["id"], enq_jobs[1]["id"], enq_jobs[0]["id"], enq_jobs[3]["id"]]
        reord = client.post("/api/v1/jobs/reorder", json={"job_ids": j_ids_rev})
        assert reord.status_code == 200
        assert reord.json()["queued_count"] == 4


def test_500_dialogues_scale_list_and_staleness_scan_fast(tmp_path: Path) -> None:
    with _make_client(tmp_path, start_worker=False) as client:
        ch = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        proj = client.post("/api/v1/projects", json={"name": "大量500行検証"}).json()
        items = [
            {"external_id": f"{i:04d}", "text": f"大量テストセリフ第{i}番です。", "character_ids": [ch["id"]]}
            for i in range(1, 501)
        ]
        bulk_res = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues/bulk",
            json={"items": items},
        )
        assert bulk_res.status_code == 201
        assert bulk_res.json()["count"] == 500

        t0 = time.perf_counter()
        dlgs = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        list_elapsed = time.perf_counter() - t0
        assert len(dlgs) == 500
        assert list_elapsed < 5.0

        t1 = time.perf_counter()
        scan = client.post(
            f"/api/v1/projects/{proj['id']}/staleness/scan",
            json={"sync_flags": True},
        )
        scan_elapsed = time.perf_counter() - t1
        assert scan.status_code == 200
        assert scan_elapsed < 5.0
