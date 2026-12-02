"""Direct unit tests for StudioRepository public methods with previously thin coverage."""
from __future__ import annotations

import json
from pathlib import Path

from app.core.config import AppPaths
from app.db.database import Database, new_id, utc_now_iso
from app.db.migrations import run_migrations
from app.services.repository import StudioRepository


def _make_repo(tmp_path: Path) -> StudioRepository:
    repo_root = Path(__file__).resolve().parents[2]
    paths = AppPaths(repo_root=repo_root, user_data_dir=tmp_path / "ud")
    paths.ensure_directories()
    db = Database(paths.db_path)
    run_migrations(db)
    return StudioRepository(db=db, paths=paths)


def test_preset_default_duplicate_and_delete_fallback(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path)
    char = repo.create_character({"slug": "speaker_a", "name": "キャラクターA"})
    default_preset = repo.get_default_preset_for_character(char["id"])
    assert default_preset is not None
    assert default_preset["is_default"] is True

    dup = repo.duplicate_preset(default_preset["id"])
    assert dup is not None
    assert dup["id"] != default_preset["id"]
    assert dup["name"] == f"{default_preset['name']} (コピー)"
    assert dup["is_default"] is False

    custom_dup = repo.duplicate_preset(default_preset["id"], new_name="カスタム複製")
    assert custom_dup is not None
    assert custom_dup["name"] == "カスタム複製"
    assert repo.duplicate_preset("non-existent-id") is None

    # Deleting default preset promotes fallback preset & reassigns dialogue_characters
    proj = repo.create_project({"name": "P1"})
    dlg = repo.create_dialogue(proj["id"], {"text": "テスト", "character_ids": [char["id"]]})
    dc_id = dlg["assignments"][0]["id"]
    assert repo.delete_preset(default_preset["id"]) is True
    assert repo.delete_preset("non-existent-id") is False

    promoted = repo.get_default_preset_for_character(char["id"])
    assert promoted is not None
    assert promoted["id"] == dup["id"]
    assert promoted["is_default"] is True
    updated_dc = repo.get_dialogue_character(dc_id)
    assert updated_dc is not None
    assert updated_dc["preset_id"] == dup["id"]


def test_dialogue_order_index_and_delete_operations(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path)
    char = repo.create_character({"slug": "speaker_a", "name": "キャラクターA"})
    char2 = repo.create_character({"slug": "speaker_c", "name": "キャラクターC"})
    proj = repo.create_project({"name": "Order Test"})
    d1 = repo.create_dialogue(proj["id"], {"text": "1行目", "character_ids": [char["id"], char2["id"]]})
    d2 = repo.create_dialogue(proj["id"], {"text": "2行目", "character_ids": [char["id"]]})

    assert repo.get_dialogue_order_index(proj["id"], d1["id"]) == 1
    assert repo.get_dialogue_order_index(proj["id"], d2["id"]) == 2
    assert repo.get_dialogue_order_index(proj["id"], "missing") == 1

    # Delete a single character assignment without deleting the dialogue
    dc2_id = d1["assignments"][1]["id"]
    assert repo.delete_dialogue_character(dc2_id) is True
    assert repo.delete_dialogue_character(dc2_id) is False
    reloaded_d1 = repo.get_dialogue(d1["id"])
    assert reloaded_d1 is not None
    assert len(reloaded_d1["assignments"]) == 1

    # Delete dialogue
    assert repo.delete_dialogue(d2["id"]) is True
    assert repo.delete_dialogue(d2["id"]) is False
    assert repo.get_dialogue(d2["id"]) is None


def test_select_adopted_variant_directly_and_rejects_mismatched_dc(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path)
    char = repo.create_character({"slug": "speaker_a", "name": "キャラクターA"})
    proj = repo.create_project({"name": "Variant Adopt"})
    dlg = repo.create_dialogue(proj["id"], {"text": "テスト", "character_ids": [char["id"]]})
    dc_id = dlg["assignments"][0]["id"]

    # Insert a take and a variant directly for unit-testing select_adopted_variant
    take_id = new_id()
    variant_id = new_id()
    now = utc_now_iso()
    wav_path = repo.paths.takes_dir / "t.wav"
    wav_path.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")
    var_path = repo.paths.variants_dir / "v.wav"
    var_path.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")
    with repo.db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO audio_takes (
                id, dialogue_character_id, take_number, file_path, file_size,
                duration_ms, sample_rate, channels, snapshot_json, effective_generation_hash, created_at
            ) VALUES (?, ?, 1, ?, 12, 1000, 24000, 1, '{}', 'h1', ?)
            """,
            (take_id, dc_id, str(wav_path), now),
        )
        conn.execute(
            """
            INSERT INTO audio_variants (
                id, source_take_id, dialogue_character_id, variant_number, variant_type,
                post_speed, params_json, file_path, file_size, duration_ms, sample_rate,
                channels, review_status, issue_tags_json, notes, created_at
            ) VALUES (?, ?, ?, 1, 'post_speed', 1.1, '{}', ?, 12, 900, 24000, 1, 'unreviewed', '[]', '', ?)
            """,
            (variant_id, take_id, dc_id, str(var_path), now),
        )

    assert repo.select_adopted_variant("wrong-dc-id", variant_id) is None
    assert repo.select_adopted_variant(dc_id, "missing-var") is None

    adopted = repo.select_adopted_variant(dc_id, variant_id)
    assert adopted is not None
    assert adopted["selected_audio_type"] == "variant"
    assert adopted["selected_audio_id"] == variant_id
    assert adopted["review_status"] == "adopted"
    var_after = repo.get_variant(variant_id)
    assert var_after is not None
    assert var_after["review_status"] == "adopted"


def test_dictionary_entry_delete_and_preset_dictionary_assignments(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path)
    char = repo.create_character({"slug": "speaker_a", "name": "キャラクターA"})
    preset = repo.get_default_preset_for_character(char["id"])
    assert preset is not None

    d_char = repo.create_dictionary({"name": "キャラ専用辞書", "scope": "character"})
    entry = repo.create_dictionary_entry(
        d_char["id"],
        {"surface": "能舞台", "reading": "のうぶたい", "match_type": "exact"},
    )
    assert repo.delete_dictionary_entry(entry["id"]) is True
    assert repo.delete_dictionary_entry(entry["id"]) is False
    assert repo.list_dictionary_entries(d_char["id"]) == []

    # Preset-level dictionary assignment
    assigned = repo.set_dictionary_assignments(
        "preset",
        preset["id"],
        [{"dictionary_id": d_char["id"], "priority": 20, "enabled": True}],
    )
    assert len(assigned) == 1
    assert assigned[0]["dictionary_id"] == d_char["id"]
    listed = repo.list_dictionary_assignments("preset", preset["id"])
    assert len(listed) == 1
    assert listed[0]["priority"] == 20


def test_import_mapping_crud_and_bootstrap_local_characters(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path)

    created = repo.create_import_mapping(
        {
            "name": "カスタムマッピング",
            "format_type": "wide",
            "mapping": {"column_mappings": [{"column_index": 0, "target": "text"}]},
        }
    )
    fetched = repo.get_import_mapping(created["id"])
    assert fetched is not None
    assert fetched["name"] == "カスタムマッピング"
    assert fetched["format_type"] == "wide"
    assert repo.get_import_mapping("does-not-exist") is None
    assert repo.delete_import_mapping(created["id"]) is True
    assert repo.get_import_mapping(created["id"]) is None

    # Bootstrap local characters using isolated temp files in tmp_path
    ref_wav = tmp_path / "sample_ref.wav"
    ref_wav.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")
    si_file = tmp_path / "sample.speaker.safetensors"
    si_file.write_bytes(b"\x08\x00\x00\x00\x00\x00\x00\x00{}")
    lora_dir = tmp_path / "sample_lora"
    lora_dir.mkdir()
    local_defaults = {
        "default_base_model": "Aratako/Irodori-TTS-v4.1-Small",
        "known_character_assets": {
            "demo": {
                "display_name": "デモキャラ",
                "speaker_inversion": str(si_file),
                "lora_adapter": str(lora_dir),
                "ref_wav": str(ref_wav),
            }
        },
    }
    (repo.paths.config_dir / "local_defaults.json").write_text(
        json.dumps(local_defaults, ensure_ascii=False), encoding="utf-8"
    )

    first = repo.bootstrap_local_characters()
    assert first == {"created": ["demo"], "skipped": []}
    chars = repo.list_characters()
    assert len(chars) == 1
    assert len(chars[0]["presets"]) == 2

    # Second run skips existing slug idempotently
    second = repo.bootstrap_local_characters()
    assert second == {"created": [], "skipped": ["demo"]}
