"""Phase 3C tests: dictionary change impact diff detection, acknowledgement, and CSV/TSV/Sheets tabular I/O."""
from __future__ import annotations

import base64
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import AppPaths
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    paths = AppPaths(user_data_dir=tmp_path / "user-data")
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=True)
    return TestClient(app)


def test_dictionary_impact_detects_only_actual_text_changes_and_supports_ack(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        char = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        proj = client.post("/api/v1/projects", json={"name": "影響範囲テスト"}).json()
        d1 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0001", "text": "役小角は修験道の開祖です。", "character_ids": [char["id"]]},
        ).json()
        d2 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0002", "text": "今日は良い天気ですね。", "character_ids": [char["id"]]},
        ).json()
        dc1 = d1["assignments"][0]["id"]
        dc2 = d2["assignments"][0]["id"]

        # Register initial entry in global dictionary
        global_d = next(d for d in client.get("/api/v1/dictionaries").json() if d["scope"] == "global")
        entry = client.post(
            f"/api/v1/dictionaries/{global_d['id']}/entries",
            json={"surface": "役小角", "reading": "えんのおづぬ", "notes": "初版"},
        ).json()

        # Generate Takes for both dialogues
        assert client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc1, dc2]}).status_code == 201
        assert client.app.state.studio.queue.wait_until_idle(timeout_sec=10.0)

        # 1) Updating ONLY notes or adding an unused word MUST report 0 affected lines!
        r_notes = client.patch(f"/api/v1/dictionary-entries/{entry['id']}", json={"notes": "メモ更新のみ"})
        assert r_notes.status_code == 200
        assert r_notes.json()["impact_summary"]["affected_count"] == 0

        r_unused = client.post(
            f"/api/v1/dictionaries/{global_d['id']}/entries",
            json={"surface": "天照大神", "reading": "あまてらすおおみかみ"},
        )
        assert r_unused.json()["impact_summary"]["affected_count"] == 0

        # 2) Changing the reading of 役小角 MUST flag ONLY dc1 (not dc2!)
        r_chg = client.patch(
            f"/api/v1/dictionary-entries/{entry['id']}",
            json={"reading": "えんのぎょうじゃ"},
        )
        assert r_chg.status_code == 200
        assert r_chg.json()["impact_summary"]["affected_count"] == 1

        scan = client.get(f"/api/v1/projects/{proj['id']}/dictionary-impact").json()
        assert scan["affected_count"] == 1
        assert len(scan["items"]) == 1
        item = scan["items"][0]
        assert item["dialogue_character_id"] == dc1
        assert item["before_resolved_tts_text"] == "えんのおづぬは修験道の開祖です。"
        assert item["after_resolved_tts_text"] == "えんのぎょうじゃは修験道の開祖です。"
        assert item["causing_entries"][0]["surface"] == "役小角"

        # Verify staleness_flags updated ONLY on dc1
        dlgs = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        assert "dictionary_changed" in dlgs[0]["assignments"][0]["staleness_flags"]
        assert dlgs[1]["assignments"][0]["staleness_flags"] == []

        # 3) User acknowledges warning to keep existing adopted audio -> clears flag!
        ack_res = client.post(
            f"/api/v1/dialogue-characters/{dc1}/acknowledge-staleness",
            json={"flag": "dictionary_changed"},
        )
        assert ack_res.status_code == 200
        assert "dictionary_changed" not in ack_res.json()["staleness_flags"]

        scan_after_ack = client.get(f"/api/v1/projects/{proj['id']}/dictionary-impact").json()
        assert scan_after_ack["affected_count"] == 0
        assert scan_after_ack["acknowledged_count"] == 1

        # 4) A SUBSEQUENT dictionary change altering resolved_tts_text again MUST re-flag dc1!
        r_chg2 = client.patch(
            f"/api/v1/dictionary-entries/{entry['id']}",
            json={"reading": "えんのおづの"},
        )
        assert r_chg2.json()["impact_summary"]["affected_count"] == 1

        # 5) Reverting reading back to original Take's reading clears the impact automatically!
        r_revert = client.patch(
            f"/api/v1/dictionary-entries/{entry['id']}",
            json={"reading": "えんのおづぬ"},
        )
        assert r_revert.json()["impact_summary"]["affected_count"] == 0


def test_dictionary_tabular_import_cp932_tsv_sheets_and_export(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        d = client.post("/api/v1/dictionaries", json={"name": "能楽用語", "scope": "domain"}).json()

        # 1) CP932 CSV upload preview & commit
        csv_cp932 = "表記,読み,カテゴリー,一致方式,メモ\r\n鏡板,かがみいた,能楽,exact,背景の松\r\nLoRA,ローラ,AI,word_boundary,アダプター\r\n".encode("cp932")
        b64 = base64.b64encode(csv_cp932).decode("ascii")
        prev = client.post(
            "/api/v1/dictionaries/import-tabular/preview",
            json={"file_content_base64": b64, "target_dictionary_id": d["id"]},
        )
        assert prev.status_code == 200, prev.text
        pdata = prev.json()
        assert pdata["detected_encoding"] == "cp932"
        assert pdata["new_count"] == 2
        assert pdata["error_count"] == 0

        com = client.post(
            "/api/v1/dictionaries/import-tabular/commit",
            json={"file_content_base64": b64, "target_dictionary_id": d["id"], "mode": "merge_skip"},
        )
        assert com.status_code == 201
        assert com.json()["added_entries"] == 2

        # 2) TSV paste with duplicate + overwrite mode
        tsv_text = "surface\treading\tcategory\n鏡板\tかがみいた_改\t能楽\n橋掛り\tはしがかり\t能楽\n"
        com2 = client.post(
            "/api/v1/dictionaries/import-tabular/commit",
            json={"raw_text": tsv_text, "target_dictionary_id": d["id"], "mode": "merge_overwrite"},
        )
        assert com2.status_code == 201
        assert com2.json()["added_entries"] == 1
        assert com2.json()["updated_entries"] == 1

        # 3) Google Sheets 2D rows commit into new dictionary
        com3 = client.post(
            "/api/v1/dictionaries/import-tabular/commit",
            json={
                "rows": [["表記", "読み", "カテゴリー"], ["修験道", "しゅげんどう", "宗教"]],
                "mode": "create_new",
                "new_dictionary_name": "シート取込辞書",
                "new_dictionary_scope": "domain",
            },
        )
        assert com3.status_code == 201
        assert com3.json()["added_entries"] == 1

        # 4) Export CSV filtered by category & TSV template download
        exp_csv = client.post(
            f"/api/v1/dictionaries/{d['id']}/export-tabular",
            json={"format_type": "csv", "category": "能楽"},
        )
        assert exp_csv.status_code == 200
        assert exp_csv.json()["entry_count"] == 2
        assert "かがみいた_改" in exp_csv.json()["content"]
        assert "ローラ" not in exp_csv.json()["content"]

        tpl = client.get("/api/v1/dictionaries/csv-template")
        assert tpl.status_code == 200
        assert "役小角" in tpl.text
