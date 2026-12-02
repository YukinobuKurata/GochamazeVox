"""Phase 3B tests: Policy 2 strict 6-tier scoping, multi-dictionary CRUD/assignments, conflict resolution, and full reading overrides."""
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


def test_policy2_strict_scope_and_six_tier_precedence(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        # Setup characters & 2 projects (能楽プロジェクト vs 通常会話プロジェクト)
        char_a = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        char_b = client.post("/api/v1/characters", json={"slug": "speaker_c", "name": "キャラクターC"}).json()
        preset_a = char_a["presets"][0]["id"]

        proj_noh = client.post("/api/v1/projects", json={"name": "能楽解説"}).json()
        proj_talk = client.post("/api/v1/projects", json={"name": "通常会話"}).json()

        # Global dictionary: 上手 -> じょうず
        dicts = client.get("/api/v1/dictionaries").json()
        global_dict = next(d for d in dicts if d["scope"] == "global")
        g_entry = client.post(
            f"/api/v1/dictionaries/{global_dict['id']}/entries",
            json={"surface": "上手", "reading": "じょうず"},
        ).json()

        # Domain dictionary: 上手 -> かみて (assigned ONLY to proj_noh!)
        noh_dict = client.post(
            "/api/v1/dictionaries",
            json={
                "name": "能楽辞書",
                "scope": "domain",
                "assign_project_id": proj_noh["id"],
            },
        ).json()
        assert noh_dict["assigned_project_count"] == 1
        noh_entry = client.post(
            f"/api/v1/dictionaries/{noh_dict['id']}/entries",
            json={"surface": "上手", "reading": "かみて"},
        ).json()

        # Character-scoped dictionary for char_a preset: 鏡板 -> かがみいた_a
        char_dict = client.post(
            "/api/v1/dictionaries",
            json={
                "name": "キャラクターA専用辞書",
                "scope": "character",
                "assign_preset_id": preset_a,
            },
        ).json()
        client.post(
            f"/api/v1/dictionaries/{char_dict['id']}/entries",
            json={"surface": "鏡板", "reading": "かがみいた_a"},
        )
        client.post(
            f"/api/v1/dictionaries/{noh_dict['id']}/entries",
            json={"surface": "鏡板", "reading": "かがみいた_のう"},
        )

        # Project-scoped dictionary for proj_noh: 鏡板 -> かがみいた_ぷろじぇくと (beats character!)
        proj_dict = client.post(
            "/api/v1/dictionaries",
            json={
                "name": "能楽プロジェクト専用",
                "scope": "project",
                "assign_project_id": proj_noh["id"],
            },
        ).json()
        client.post(
            f"/api/v1/dictionaries/{proj_dict['id']}/entries",
            json={"surface": "鏡板", "reading": "かがみいた_ぷろじぇくと"},
        )

        # Add dialogue to proj_talk -> unassigned domain/project dicts MUST NOT apply (Policy 2!)
        d_talk = client.post(
            f"/api/v1/projects/{proj_talk['id']}/dialogues",
            json={"text": "上手に鏡板を描きました。", "character_ids": [char_a["id"], char_b["id"]]},
        ).json()
        dc_talk_a = next(a["id"] for a in d_talk["assignments"] if a["character_id"] == char_a["id"])
        dc_talk_b = next(a["id"] for a in d_talk["assignments"] if a["character_id"] == char_b["id"])

        eff_talk_a = client.get(f"/api/v1/dialogue-characters/{dc_talk_a}/effective-config").json()
        assert eff_talk_a["resolved_tts_text"] == "じょうずにかがみいた_aを描きました。"

        eff_talk_b = client.get(f"/api/v1/dialogue-characters/{dc_talk_b}/effective-config").json()
        assert eff_talk_b["resolved_tts_text"] == "じょうずに鏡板を描きました。"

        # Add dialogue to proj_noh -> project(3) > character(4) > domain(5) > global(6)
        d_noh = client.post(
            f"/api/v1/projects/{proj_noh['id']}/dialogues",
            json={"text": "上手の鏡板を見る。", "character_ids": [char_a["id"], char_b["id"]]},
        ).json()
        dc_noh_a = next(a["id"] for a in d_noh["assignments"] if a["character_id"] == char_a["id"])
        dc_noh_b = next(a["id"] for a in d_noh["assignments"] if a["character_id"] == char_b["id"])

        eff_noh_a = client.get(f"/api/v1/dialogue-characters/{dc_noh_a}/effective-config").json()
        assert eff_noh_a["resolved_tts_text"] == "かみてのかがみいた_ぷろじぇくとを見る。"

        # Tier 2 (dialogue override) beats Tier 3/5 for both characters
        ov_dlg = client.post(
            f"/api/v1/dialogue-characters/{dc_noh_a}/reading-override",
            json={"scope": "dialogue", "surface": "上手", "reading": "うわて"},
        )
        assert ov_dlg.status_code == 201
        assert (
            client.get(f"/api/v1/dialogue-characters/{dc_noh_b}/effective-config").json()["resolved_tts_text"]
            == "うわてのかがみいた_ぷろじぇくとを見る。"
        )

        # Tier 1 (dialogue_character override) beats Tier 2 for char_a only
        ov_dc = client.post(
            f"/api/v1/dialogue-characters/{dc_noh_a}/reading-override",
            json={"scope": "dialogue_character", "surface": "上手", "reading": "じょうて"},
        )
        assert ov_dc.status_code == 201
        assert (
            client.get(f"/api/v1/dialogue-characters/{dc_noh_a}/effective-config").json()["resolved_tts_text"]
            == "じょうてのかがみいた_ぷろじぇくとを見る。"
        )

        # Delete Tier 1 & Tier 2 overrides, then test exclude_entry (exclude noh_entry -> falls back to global!)
        overrides = client.get(f"/api/v1/dialogue-characters/{dc_noh_a}/reading-overrides").json()
        assert len(overrides) == 2
        for ov in overrides:
            assert client.delete(f"/api/v1/reading-overrides/{ov['id']}").status_code == 200

        excl = client.post(
            f"/api/v1/dialogue-characters/{dc_noh_a}/reading-override",
            json={
                "override_type": "exclude_entry",
                "scope": "dialogue_character",
                "excluded_entry_id": noh_entry["id"],
            },
        )
        assert excl.status_code == 201
        eff_excluded = client.get(f"/api/v1/dialogue-characters/{dc_noh_a}/effective-config").json()
        assert eff_excluded["resolved_tts_text"] == "じょうずのかがみいた_ぷろじぇくとを見る。"
        # Also exclude global entry -> raw kanji remains
        client.post(
            f"/api/v1/dialogue-characters/{dc_noh_a}/reading-override",
            json={
                "override_type": "exclude_entry",
                "scope": "dialogue_character",
                "excluded_entry_id": g_entry["id"],
            },
        )
        eff_both_excl = client.get(f"/api/v1/dialogue-characters/{dc_noh_a}/effective-config").json()
        assert eff_both_excl["resolved_tts_text"] == "上手のかがみいた_ぷろじぇくとを見る。"


def test_dictionary_crud_duplicate_bulk_and_conflict_resolution(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        proj = client.post("/api/v1/projects", json={"name": "競合テスト"}).json()
        d1 = client.post(
            "/api/v1/dictionaries",
            json={"name": "辞書A", "scope": "domain", "priority": 100},
        ).json()
        d2 = client.post(
            "/api/v1/dictionaries",
            json={"name": "辞書B", "scope": "domain", "priority": 100},
        ).json()
        e1 = client.post(
            f"/api/v1/dictionaries/{d1['id']}/entries",
            json={"surface": "日本橋", "reading": "にほんばし", "category": "地名"},
        ).json()
        e2 = client.post(
            f"/api/v1/dictionaries/{d2['id']}/entries",
            json={"surface": "日本橋", "reading": "にっぽんばし", "category": "地名"},
        ).json()

        # Assign both at identical priority -> hard conflict detected
        client.put(
            f"/api/v1/projects/{proj['id']}/dictionaries",
            json={
                "assignments": [
                    {"dictionary_id": d1["id"], "priority": 100, "enabled": True},
                    {"dictionary_id": d2["id"], "priority": 100, "enabled": True},
                ]
            },
        )
        c_res = client.get(f"/api/v1/dictionaries/conflicts?project_id={proj['id']}").json()
        assert c_res["conflict_count"] == 1
        assert c_res["conflicts"][0]["surface"] == "日本橋"

        # Resolve conflict by giving d2 higher priority (lower integer: 50 < 100)
        client.put(
            f"/api/v1/projects/{proj['id']}/dictionaries",
            json={
                "assignments": [
                    {"dictionary_id": d1["id"], "priority": 100, "enabled": True},
                    {"dictionary_id": d2["id"], "priority": 50, "enabled": True},
                ]
            },
        )
        c_res2 = client.get(f"/api/v1/dictionaries/conflicts?project_id={proj['id']}").json()
        assert c_res2["conflict_count"] == 0
        assert c_res2["duplicate_count"] == 1
        assert c_res2["duplicates"][0]["winner_reading"] == "にっぽんばし"

        # Duplicate dictionary & bulk entry disable/delete
        dup_d = client.post(f"/api/v1/dictionaries/{d1['id']}/duplicate", json={"name": "辞書Aコピー"}).json()
        dup_entries = client.get(f"/api/v1/dictionaries/{dup_d['id']}/entries").json()
        assert len(dup_entries) == 1
        dup_e = client.post(f"/api/v1/dictionary-entries/{dup_entries[0]['id']}/duplicate").json()
        assert dup_e["surface"] == "日本橋"
        bulk_res = client.post(
            f"/api/v1/dictionaries/{dup_d['id']}/entries/bulk",
            json={"entry_ids": [dup_entries[0]["id"], dup_e["id"]], "action": "disable"},
        ).json()
        assert bulk_res["updated_count"] == 2

        # Last global dictionary deletion is protected
        global_d = next(d for d in client.get("/api/v1/dictionaries").json() if d["scope"] == "global")
        del_g = client.delete(f"/api/v1/dictionaries/{global_d['id']}")
        assert del_g.status_code == 400
        # Non-global can be updated & deleted
        assert client.patch(f"/api/v1/dictionaries/{dup_d['id']}", json={"name": "辞書A改"}).status_code == 200
        assert client.delete(f"/api/v1/dictionaries/{dup_d['id']}").status_code == 200
        assert e1["id"] != e2["id"]
