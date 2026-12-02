"""Phase 4A tests: normalized-hash staleness detection and granular re-import diff management."""
from __future__ import annotations

import os
import time
import wave
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import AppPaths
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    paths = AppPaths(repo_root=Path(__file__).resolve().parents[2], user_data_dir=tmp_path / "ud")
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=True)
    return TestClient(app)


def _wait_queue_idle(client: TestClient, timeout: float = 10.0) -> None:
    assert client.app.state.studio.queue.wait_until_idle(timeout_sec=timeout)


def _write_dummy_wav(path: Path, frames: int = 2400) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(b"\x01\x00" * frames)


def test_staleness_classification_and_false_positive_prevention(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        # Setup 2 characters & project
        c1 = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        c2 = client.post("/api/v1/characters", json={"slug": "speaker_b", "name": "キャラクターB"}).json()
        p1 = c1["presets"][0]
        ref_wav = tmp_path / "ref_speaker_a.wav"
        _write_dummy_wav(ref_wav, frames=2400)
        client.patch(
            f"/api/v1/presets/{p1['id']}",
            json={"speaker_mode": "ref_wav", "ref_audio_paths": [str(ref_wav)]},
        )

        proj = client.post("/api/v1/projects", json={"name": "差分テスト"}).json()
        d1 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={
                "external_id": "0001",
                "text": "こんにちは、世界。",
                "character_ids": [c1["id"], c2["id"]],
            },
        ).json()
        d2 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={
                "external_id": "0002",
                "text": "字幕テキスト",
                "tts_text": "よみあげてきすと",
                "character_ids": [c1["id"]],
            },
        ).json()

        dc_sp_a_1 = next(a for a in d1["assignments"] if a["character_id"] == c1["id"])
        dc_kas_1 = next(a for a in d1["assignments"] if a["character_id"] == c2["id"])
        dc_sp_a_2 = d2["assignments"][0]

        # Generate all 3
        resp = client.post(
            "/api/v1/jobs/enqueue",
            json={"dialogue_character_ids": [dc_sp_a_1["id"], dc_kas_1["id"], dc_sp_a_2["id"]]},
        )
        assert resp.status_code == 201
        _wait_queue_idle(client)

        # Immediately after generation -> 0 stale items
        scan0 = client.get(f"/api/v1/projects/{proj['id']}/staleness").json()
        assert scan0["scanned_count"] == 3
        assert scan0["stale_count"] == 0

        # 1. Req 22.2: Non-affecting edits MUST NOT trigger staleness
        # 1a. Subtitle text change when manual tts_text keeps resolved_tts_text identical
        client.patch(f"/api/v1/dialogues/{d2['id']}", json={"text": "字幕テキスト（修正版）"})
        # 1b. Metadata / notes / sort_order / character display name / thumbnail
        client.patch(
            f"/api/v1/dialogues/{d1['id']}",
            json={"notes": "編集メモ", "original_text": "原文", "category": "導入"},
        )
        client.post(
            f"/api/v1/projects/{proj['id']}/dialogues/reorder",
            json={"dialogue_ids": [d2["id"], d1["id"]]},
        )
        client.patch(f"/api/v1/characters/{c1['id']}", json={"name": "キャラクターA（改名）"})

        scan1 = client.get(f"/api/v1/projects/{proj['id']}/staleness").json()
        assert scan1["stale_count"] == 0

        # 2. Req 22.4: Character-scoped Caption edit affects ONLY speaker_a, NOT speaker_b
        updated_dc = client.patch(
            f"/api/v1/dialogue-characters/{dc_sp_a_1['id']}",
            json={"caption": "驚きながら早口で"},
        ).json()
        assert "settings_changed" in updated_dc["staleness_flags"]

        scan2 = client.get(f"/api/v1/projects/{proj['id']}/staleness").json()
        assert scan2["stale_count"] == 1
        assert scan2["counts_by_flag"]["settings_changed"] == 1
        assert scan2["items"][0]["dialogue_character_id"] == dc_sp_a_1["id"]
        assert scan2["items"][0]["needs_regeneration"] is True
        assert scan2["items"][0]["needs_reprocess"] is False

        # 3. Script text change on d1 -> script_changed on BOTH speaker_a and speaker_b
        client.patch(f"/api/v1/dialogues/{d1['id']}", json={"text": "こんばんは、世界！"})
        scan3 = client.get(f"/api/v1/projects/{proj['id']}/staleness").json()
        by_dc = {it["dialogue_character_id"]: it for it in scan3["items"]}
        assert "script_changed" in by_dc[dc_sp_a_1["id"]]["flags"]
        assert "settings_changed" in by_dc[dc_sp_a_1["id"]]["flags"]
        assert by_dc[dc_kas_1["id"]]["flags"] == ["script_changed"]

        # 4. Post-processing speed change -> post_process_changed (separate from regeneration)
        client.patch(
            f"/api/v1/dialogue-characters/{dc_sp_a_2['id']}",
            json={"post_speed": 1.2},
        )
        scan4 = client.get(f"/api/v1/projects/{proj['id']}/staleness").json()
        it2 = next(it for it in scan4["items"] if it["dialogue_character_id"] == dc_sp_a_2["id"])
        assert it2["flags"] == ["post_process_changed"]
        assert it2["needs_regeneration"] is False
        assert it2["needs_reprocess"] is True

        # 5. Asset file modification (ref_wav size/mtime changes) -> asset_changed on speaker_a only
        _write_dummy_wav(ref_wav, frames=4800)
        os.utime(ref_wav, (time.time() + 10, time.time() + 10))
        scan5 = client.post(
            f"/api/v1/projects/{proj['id']}/staleness/scan",
            json={"sync_flags": True, "include_acknowledged": True},
        ).json()
        by_dc5 = {it["dialogue_character_id"]: it for it in scan5["items"]}
        assert "asset_changed" in by_dc5[dc_sp_a_1["id"]]["flags"]
        assert "asset_changed" in by_dc5[dc_sp_a_2["id"]]["flags"]
        assert "asset_changed" not in by_dc5[dc_kas_1["id"]]["flags"]

        # 6. Acknowledge all flags on dc_kas_1 -> becomes acknowledged; subsequent edit re-alerts
        ack_res = client.post(
            f"/api/v1/dialogue-characters/{dc_kas_1['id']}/acknowledge-staleness",
            json={"flag": "all"},
        ).json()
        assert ack_res["staleness_flags"] == []

        scan6 = client.get(
            f"/api/v1/projects/{proj['id']}/staleness?include_acknowledged=false"
        ).json()
        assert dc_kas_1["id"] not in {it["dialogue_character_id"] for it in scan6["items"]}

        # Further script edit re-triggers warning even after acknowledgement
        client.patch(f"/api/v1/dialogues/{d1['id']}", json={"text": "おはようございます！"})
        scan7 = client.get(
            f"/api/v1/projects/{proj['id']}/staleness?include_acknowledged=false"
        ).json()
        assert dc_kas_1["id"] in {it["dialogue_character_id"] for it in scan7["items"]}


def test_reimport_granular_diff_and_source_isolation(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        c1 = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        c2 = client.post("/api/v1/characters", json={"slug": "speaker_b", "name": "キャラクターB"}).json()
        proj = client.post("/api/v1/projects", json={"name": "再インポート差分"}).json()

        csv_v1 = "\n".join(
            [
                "id,category,text,speaker_a_caption,speaker_b_caption,notes",
                "0001,導入,最初のセリフ,明るく,落ち着いて,メモ1",
                "0002,本編,二番目のセリフ,普通に,優しく,メモ2",
                "0003,結び,三番目のセリフ,元気に,丁寧に,メモ3",
                "0004,余談,削除予定のセリフ,普通に,,メモ4",
            ]
        )
        src_a = {"source_type": "csv", "source_identifier": "script_episode01.csv"}
        commit1 = client.post(
            f"/api/v1/projects/{proj['id']}/import/commit",
            json={"raw_text": csv_v1, "duplicate_policy": "skip_existing", "source_meta": src_a},
        )
        assert commit1.status_code == 201
        src_a_id = commit1.json()["import_source_id"]
        assert src_a_id

        # Generate audio for all dialogues from v1
        dlgs = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        all_dc_ids = [a["id"] for d in dlgs for a in d["assignments"]]
        client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": all_dc_ids})
        _wait_queue_idle(client)

        # v2 from same source_a:
        # 0001: text changed
        # 0002: speaker_a_caption changed ONLY (speaker_b unchanged)
        # 0003: metadata-only change (notes)
        # 0004: removed from source (missing_in_source)
        # 0005: newly added
        csv_v2 = "\n".join(
            [
                "id,category,text,speaker_a_caption,speaker_b_caption,notes",
                "0001,導入,最初のセリフ（改訂）,明るく,落ち着いて,メモ1",
                "0002,本編,二番目のセリフ,少し早口で,優しく,メモ2",
                "0003,結び,三番目のセリフ,元気に,丁寧に,メモ3（追記のみ）",
                "0005,追加,新しいセリフ,楽しく,,メモ5",
            ]
        )
        prev2 = client.post(
            f"/api/v1/projects/{proj['id']}/import/preview",
            json={
                "raw_text": csv_v2,
                "duplicate_policy": "update_existing",
                "source_meta": src_a,
            },
        ).json()

        diff_counts = prev2["summary"]["diff_counts"]
        assert diff_counts["added"] == 1
        assert diff_counts["text_changed"] == 1
        assert diff_counts["settings_changed"] == 1
        assert diff_counts["metadata_only"] == 1
        assert diff_counts["missing_in_source"] == 1
        assert prev2["missing_in_source"][0]["external_id"] == "0004"

        rows_by_ext = {r["external_id"]: r for r in prev2["preview_rows"]}
        assert rows_by_ext["0001"]["diff_status"] == "text_changed"
        assert rows_by_ext["0002"]["diff_status"] == "settings_changed"
        assert [c["character_slug"] for c in rows_by_ext["0002"]["changed_characters"]] == ["speaker_a"]
        assert rows_by_ext["0003"]["diff_status"] == "metadata_only"
        assert rows_by_ext["0005"]["diff_status"] == "added"

        # Commit v2 -> takes preserved, missing line 0004 preserved, staleness flags scoped accurately
        c2_res = client.post(
            f"/api/v1/projects/{proj['id']}/import/commit",
            json={
                "raw_text": csv_v2,
                "duplicate_policy": "update_existing",
                "source_meta": src_a,
            },
        ).json()
        assert c2_res["updated_dialogues"] == 3
        assert c2_res["created_dialogues"] == 1
        assert c2_res["missing_in_source_count"] == 1

        dlgs_after = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        by_ext_after = {d["external_id"]: d for d in dlgs_after}
        # 0004 is NOT auto-deleted
        assert "0004" in by_ext_after
        # 0001: both speaker_a & speaker_b got script_changed; existing takes kept
        for a in by_ext_after["0001"]["assignments"]:
            assert a["take_count"] == 1
            assert "script_changed" in a["staleness_flags"]
        # 0002: ONLY speaker_a got settings_changed; speaker_b has NO staleness flags
        a_0002 = {a["character_id"]: a for a in by_ext_after["0002"]["assignments"]}
        assert a_0002[c1["id"]]["staleness_flags"] == ["settings_changed"]
        assert a_0002[c2["id"]]["staleness_flags"] == []
        # 0003: metadata-only edit -> NO staleness flags
        for a in by_ext_after["0003"]["assignments"]:
            assert a["staleness_flags"] == []

        # Source isolation: a DIFFERENT CSV file with the same ID "0001" under strict_source
        src_b = {"source_type": "csv", "source_identifier": "completely_different_episode02.csv"}
        csv_other = "id,text,speaker_a_caption\n0001,別エピソードの1行目,明るく"
        prev_strict = client.post(
            f"/api/v1/projects/{proj['id']}/import/preview",
            json={
                "raw_text": csv_other,
                "duplicate_policy": "update_existing",
                "source_meta": src_b,
                "source_match_mode": "strict_source",
            },
        ).json()
        assert prev_strict["summary"]["create_count"] == 1
        assert prev_strict["summary"]["update_count"] == 0
        assert "0001" in prev_strict["source_mismatch_ids"]

        # Explicit source mapping (e.g., revised/copied sheet) maps back to src_a cleanly
        prev_mapped = client.post(
            f"/api/v1/projects/{proj['id']}/import/preview",
            json={
                "raw_text": csv_other,
                "duplicate_policy": "update_existing",
                "source_meta": src_b,
                "match_import_source_id": src_a_id,
                "source_match_mode": "strict_source",
            },
        ).json()
        assert prev_mapped["summary"]["update_count"] == 1
        assert prev_mapped["source_mismatch_ids"] == []


def test_dictionary_note_edit_does_not_reflag_acknowledged_script_change(tmp_path: Path) -> None:
    """Editing a dictionary entry's notes must NOT flag an already-acknowledged script_changed row as dictionary_changed."""
    with _make_client(tmp_path) as client:
        ch = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        proj = client.post("/api/v1/projects", json={"name": "辞書メモ回帰"}).json()
        dlg = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0013", "text": "元のセリフです。", "character_ids": [ch["id"]]},
        ).json()
        dc_id = dlg["assignments"][0]["id"]

        client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc_id]})
        _wait_queue_idle(client)

        # Edit script text -> script_changed -> acknowledge it
        client.patch(f"/api/v1/dialogues/{dlg['id']}", json={"text": "変更後のセリフです。"})
        ack = client.post(
            f"/api/v1/dialogue-characters/{dc_id}/acknowledge-staleness",
            json={"flag": "all"},
        )
        assert ack.status_code == 200
        assert ack.json()["staleness_flags"] == []

        # Create a dictionary entry (unrelated word) and edit its notes only
        dicts = client.get("/api/v1/dictionaries").json()
        global_dict_id = dicts[0]["id"]
        entry = client.post(
            f"/api/v1/dictionaries/{global_dict_id}/entries",
            json={"surface": "役小角", "reading": "えんのおづぬ", "notes": "初版メモ"},
        ).json()
        upd = client.patch(
            f"/api/v1/dictionary-entries/{entry['id']}",
            json={"notes": "メモだけ更新"},
        )
        assert upd.status_code == 200
        assert upd.json()["impact_summary"]["affected_count"] == 0

        # The acknowledged script_changed row must STILL have zero staleness_flags
        dlgs_after = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        assert dlgs_after[0]["assignments"][0]["staleness_flags"] == []
