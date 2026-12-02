"""Tests for Phase 2C: bulk character assignments for Matrix UI."""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import AppPaths
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    paths = AppPaths(user_data_dir=tmp_path / "user-data")
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=False)
    return TestClient(app)


def test_bulk_assign_characters_idempotent_and_preserves_existing_captions(tmp_path: Path) -> None:
    """Verify POST /projects/{id}/assignments/bulk creates missing pairs without touching existing ones."""
    with _make_client(tmp_path) as client:
        proj = client.post("/api/v1/projects", json={"name": "マトリックス検証", "project_type": "voice_library"}).json()
        c_sp_a = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        c_sp_c = client.post("/api/v1/characters", json={"slug": "speaker_c", "name": "苔椿キャラクターC"}).json()

        d1 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={
                "external_id": "0001",
                "text": "こんにちは！",
                "character_ids": [c_sp_a["id"]],
                "initial_caption": "明るく元気に",
            },
        ).json()
        d2 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={
                "external_id": "0002",
                "text": "ありがとう！",
                "character_ids": [],
            },
        ).json()

        # Bulk assign both characters to both dialogues -> 3 new pairs created, 1 existing skipped
        res = client.post(
            f"/api/v1/projects/{proj['id']}/assignments/bulk",
            json={
                "dialogue_ids": [d1["id"], d2["id"]],
                "character_ids": [c_sp_a["id"], c_sp_c["id"]],
            },
        )
        assert res.status_code == 201
        body = res.json()
        assert body["created_count"] == 3
        assert body["skipped_count"] == 1
        assert len(body["created_ids"]) == 3

        # Existing speaker_a caption on d1 MUST be untouched
        dlgs = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        d1_after = next(d for d in dlgs if d["id"] == d1["id"])
        speaker_a_assign = next(a for a in d1_after["assignments"] if a["character_id"] == c_sp_a["id"])
        assert speaker_a_assign["caption"] == "明るく元気に"
        assert len(d1_after["assignments"]) == 2

        d2_after = next(d for d in dlgs if d["id"] == d2["id"])
        assert len(d2_after["assignments"]) == 2

        # Re-running same bulk assign is completely idempotent (0 created, 4 skipped)
        res2 = client.post(
            f"/api/v1/projects/{proj['id']}/assignments/bulk",
            json={
                "dialogue_ids": [d1["id"], d2["id"]],
                "character_ids": [c_sp_a["id"], c_sp_c["id"]],
            },
        )
        assert res2.status_code == 201
        assert res2.json()["created_count"] == 0
        assert res2.json()["skipped_count"] == 4

        # Unknown project returns 404
        res_404 = client.post(
            "/api/v1/projects/nonexistent-id/assignments/bulk",
            json={"dialogue_ids": [d1["id"]], "character_ids": [c_sp_a["id"]]},
        )
        assert res_404.status_code == 404


def test_normalize_project_dialogue_ids_zero_pads_pure_digits(tmp_path: Path) -> None:
    """Verify POST /projects/{id}/dialogues/normalize-ids zero-pads 3/125 while preserving 10000/A1."""
    with _make_client(tmp_path) as client:
        proj = client.post("/api/v1/projects", json={"name": "ID統一テスト"}).json()
        c_sp_a = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        for ext, txt in (("3", "三番"), ("125", "百二十五番"), ("10000", "五桁"), ("A1", "英字")):
            client.post(
                f"/api/v1/projects/{proj['id']}/dialogues",
                json={"external_id": ext, "text": txt, "character_ids": [c_sp_a["id"]]},
            )

        res = client.post(f"/api/v1/projects/{proj['id']}/dialogues/normalize-ids?width=4")
        assert res.status_code == 200
        assert res.json()["updated_count"] == 2

        dlgs = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        assert [d["external_id"] for d in dlgs] == ["0003", "0125", "10000", "A1"]

        # Running again is a no-op
        res2 = client.post(f"/api/v1/projects/{proj['id']}/dialogues/normalize-ids?width=4")
        assert res2.status_code == 200
        assert res2.json()["updated_count"] == 0


def test_rename_project_category_bulk_merge_and_clear(tmp_path: Path) -> None:
    """Verify POST /projects/{id}/categories/rename renames, merges, clears, and isolates projects."""
    with _make_client(tmp_path) as client:
        p1 = client.post("/api/v1/projects", json={"name": "P1"}).json()
        p2 = client.post("/api/v1/projects", json={"name": "P2"}).json()
        c_sp_a = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()

        client.post(
            f"/api/v1/projects/{p1['id']}/dialogues",
            json={"external_id": "0001", "category": "導入", "text": "A", "character_ids": [c_sp_a["id"]]},
        )
        client.post(
            f"/api/v1/projects/{p1['id']}/dialogues",
            json={"external_id": "0002", "category": "導入", "text": "B", "character_ids": [c_sp_a["id"]]},
        )
        client.post(
            f"/api/v1/projects/{p1['id']}/dialogues",
            json={"external_id": "0003", "category": "解説", "text": "C", "character_ids": [c_sp_a["id"]]},
        )
        # Other project with same category name must remain untouched
        client.post(
            f"/api/v1/projects/{p2['id']}/dialogues",
            json={"external_id": "0001", "category": "導入", "text": "Other", "character_ids": [c_sp_a["id"]]},
        )

        # 1. Rename '導入' -> 'プロローグ'
        r1 = client.post(
            f"/api/v1/projects/{p1['id']}/categories/rename",
            json={"old_category": "導入", "new_category": "プロローグ"},
        )
        assert r1.status_code == 200
        assert r1.json() == {
            "old_category": "導入",
            "new_category": "プロローグ",
            "updated_count": 2,
        }
        p1_dlgs = client.get(f"/api/v1/projects/{p1['id']}/dialogues").json()
        assert [d["category"] for d in p1_dlgs] == ["プロローグ", "プロローグ", "解説"]
        p2_dlgs = client.get(f"/api/v1/projects/{p2['id']}/dialogues").json()
        assert [d["category"] for d in p2_dlgs] == ["導入"]

        # 2. Merge 'プロローグ' -> '解説'
        r2 = client.post(
            f"/api/v1/projects/{p1['id']}/categories/rename",
            json={"old_category": "プロローグ", "new_category": "解説"},
        )
        assert r2.status_code == 200
        assert r2.json()["updated_count"] == 2
        p1_dlgs = client.get(f"/api/v1/projects/{p1['id']}/dialogues").json()
        assert [d["category"] for d in p1_dlgs] == ["解説", "解説", "解説"]

        # 3. Clear '解説' -> ''
        r3 = client.post(
            f"/api/v1/projects/{p1['id']}/categories/rename",
            json={"old_category": "解説", "new_category": ""},
        )
        assert r3.status_code == 200
        assert r3.json()["updated_count"] == 3
        p1_dlgs = client.get(f"/api/v1/projects/{p1['id']}/dialogues").json()
        assert [d["category"] for d in p1_dlgs] == ["", "", ""]

        # 4. Reject whitespace-only old_category
        r4 = client.post(
            f"/api/v1/projects/{p1['id']}/categories/rename",
            json={"old_category": "   ", "new_category": "X"},
        )
        assert r4.status_code == 400


def test_reorder_characters_persists_and_orders_dialogue_assignments(tmp_path: Path) -> None:
    """Verify POST /characters/reorder persists sort_order and affects dialogue assignment order."""
    with _make_client(tmp_path) as client:
        c1 = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        c2 = client.post("/api/v1/characters", json={"slug": "speaker_c", "name": "苔椿キャラクターC"}).json()
        c3 = client.post("/api/v1/characters", json={"slug": "speaker_b", "name": "餅草キャラクターB"}).json()
        proj = client.post("/api/v1/projects", json={"name": "並び順テスト"}).json()
        client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={
                "external_id": "0001",
                "text": "テスト",
                "character_ids": [c1["id"], c2["id"], c3["id"]],
            },
        )

        # Reorder to [speaker_b, speaker_a, speaker_c]
        res = client.post(
            "/api/v1/characters/reorder",
            json={"character_ids": [c3["id"], c1["id"], c2["id"]]},
        )
        assert res.status_code == 200
        assert [c["slug"] for c in res.json()] == ["speaker_b", "speaker_a", "speaker_c"]

        # GET /characters preserves new order
        chars = client.get("/api/v1/characters").json()
        assert [c["slug"] for c in chars] == ["speaker_b", "speaker_a", "speaker_c"]

        # GET /projects/{id}/dialogues assignments follow the same order
        dlgs = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        assert [a["character_slug"] for a in dlgs[0]["assignments"]] == ["speaker_b", "speaker_a", "speaker_c"]


def test_open_folder_allows_recently_exported_csv_outside_user_data(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify CSV saved via native dialog outside user-data can be opened via /system/open-folder."""
    outside_dir = tmp_path / "external_desktop"
    outside_dir.mkdir(parents=True, exist_ok=True)
    exported_csv = outside_dir / "exported_script.csv"
    unrelated_file = outside_dir / "other_secret.txt"
    unrelated_file.write_text("nope", encoding="utf-8")

    monkeypatch.setattr(
        "app.api.routes.open_native_picker",
        lambda **_kwargs: {"cancelled": False, "paths": [str(exported_csv)]},
    )
    opened_calls: list[Path] = []
    monkeypatch.setattr("app.api.routes.reveal_in_explorer", lambda target: opened_calls.append(target))

    with _make_client(tmp_path) as client:
        proj = client.post("/api/v1/projects", json={"name": "CSV出力テスト"}).json()
        c_sp_a = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0001", "text": "テスト", "character_ids": [c_sp_a["id"]]},
        )

        # Unrelated path outside user-data must still be blocked (403)
        r_blocked = client.post(
            "/api/v1/system/open-folder", json={"file_path": str(unrelated_file)}
        )
        assert r_blocked.status_code == 403

        # Export CSV to outside_dir via mocked native save dialog
        r_exp = client.post(
            f"/api/v1/projects/{proj['id']}/export-csv",
            json={"format_type": "wide", "use_native_dialog": True},
        )
        assert r_exp.status_code == 200
        assert Path(r_exp.json()["saved_path"]) == exported_csv.resolve()

        # Now opening the exported CSV path succeeds (200)
        r_open = client.post(
            "/api/v1/system/open-folder", json={"file_path": str(exported_csv)}
        )
        assert r_open.status_code == 200
        assert Path(r_open.json()["opened"]) == exported_csv.resolve()

        # Unrelated file in same folder is still blocked (403)
        r_still_blocked = client.post(
            "/api/v1/system/open-folder", json={"file_path": str(unrelated_file)}
        )
        assert r_still_blocked.status_code == 403
