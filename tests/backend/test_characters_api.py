from __future__ import annotations

import io
import json
import struct
import wave
import zlib
from zipfile import ZipFile

from fastapi.testclient import TestClient
from test_generation import container, make_client, setup_project, wait_idle  # noqa: F401 - pytest fixture

from app.api import work_routes
from app.services.character_assets import BASE_MODEL

CHARACTERS = "/api/v1/characters"


def create(c: TestClient, name: str = "あかり", **settings) -> dict:
    response = c.post(CHARACTERS, json={"display_name": name, **settings})
    assert response.status_code == 201, response.json()
    return response.json()


def png(width: int = 256, height: int = 256) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    raw = (b"\0" + b"\xff\0\0" * width) * height
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def wav(seconds: int) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as track:
        track.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        track.writeframes(b"\0\0" * (8000 * seconds))
    return buffer.getvalue()


def tensors(name: str) -> bytes:
    header = json.dumps({name: {"dtype": "F32", "shape": [1], "data_offsets": [0, 4]}}).encode()
    return len(header).to_bytes(8, "little") + header + b"\0" * 4


def lora(base: str) -> bytes:
    config = json.dumps({"peft_type": "LORA"}).encode()
    record = json.dumps({"base_init": {"mode": "checkpoint", "checkpoint_path": f"C:/local/{base}/model.safetensors"}}).encode()
    return struct.pack(">II", len(config), len(record)) + config + record + tensors("base_model.lora_A.weight")


def test_settings_persist_and_reorder(make_client) -> None:  # noqa: F811
    c = make_client()
    first = create(c)
    second = create(c, "Narrator")
    ids = [first["id"], second["id"]]
    assert [first["slug"], second["slug"]] == ["speaker01", "Narrator"]
    assert c.post(f"{CHARACTERS}/reorder", json={"ids": ids[::-1]}).status_code == 200
    assert [item["id"] for item in c.get(CHARACTERS).json()] == ids[::-1]
    url = f"{CHARACTERS}/{first['id']}"
    for slug in ("Narrator", "narrator", "..", "COM1"):
        assert c.patch(url, json={"slug": slug}).status_code == 422
    assert c.patch(url, json={"slug": "Akari", "default_speed": 1.25, "seed_mode": "fixed", "fixed_seed": 123, "cfg": {"tag": 4}}).status_code == 200
    assert c.patch(url, json={"cfg": {"text": 5}}).status_code == 200
    actual = c.get(url).json()
    assert actual["slug"] == "Akari"
    assert (actual["default_speed"], actual["seed_mode"], actual["fixed_seed"]) == (1.25, "fixed", 123)
    assert actual["cfg"] == {"tag": 4, "text": 5}
    assert c.patch(url, json={"cfg": {}}).json()["cfg"] == {}


def test_png_is_copied_and_shown_in_line_data(make_client) -> None:  # noqa: F811
    c = make_client()
    project, _ = setup_project(c, [{}], with_character=False)
    speaker = create(c)
    url = f"{CHARACTERS}/{speaker['id']}"
    assert c.put(f"{url}/image", content=png(512)).status_code == 422
    assert c.put(f"{url}/image", content=png()).status_code == 200
    line = c.get(f"/api/v1/projects/{project}/lines").json()["lines"][0]
    assert c.get(line["character"]["image_url"]).content == png()
    assert c.get(CHARACTERS).json()[0]["image_url"].startswith(f"{url}/image")
    assert c.delete(f"{url}/image").json()["image_url"] is None
    assert c.get(f"{url}/image").status_code == 404


def test_reference_group_remains_unique_and_clip_order_and_duration_are_preserved(make_client) -> None:  # noqa: F811
    c = make_client()
    project, _ = setup_project(c, [{"ref_set_name": "通常"}], with_character=False)
    speaker = create(c, voice_mode="reference")
    url = f"{CHARACTERS}/{speaker['id']}/ref-sets"
    first, = speaker["ref_sets"]
    first_url = f"{url}/{first['id']}"
    initial = c.post(url, json={"name": "明るい"})
    assert initial.status_code == 201
    second = initial.json()["ref_sets"][1]
    second_url = f"{url}/{second['id']}"
    rows = c.patch(second_url, json={"is_default": True}).json()["ref_sets"]
    assert [group["is_default"] for group in rows] == [False, True]
    assert c.get(CHARACTERS).json()[0]["default_ref_set"] == "明るい"
    assert c.patch(first_url, json={"name": "落ち着いた声"}).status_code == 200
    assert c.get(f"/api/v1/projects/{project}/lines").json()["lines"][0]["ref_set_name"] == "落ち着いた声"
    for name, duration in (("a.wav", 1), ("b.wav", 2)):
        assert c.post(f"{first_url}/clips", params={"name": name}, content=wav(duration)).status_code == 201
    clips = c.get(f"{CHARACTERS}/{speaker['id']}").json()["ref_sets"][0]["clips"]
    assert all(clip["verified"] for clip in clips)
    assert sum(clip["duration_sec"] for clip in clips) == 3
    order = [clip["id"] for clip in clips[::-1]]
    assert [clip["id"] for clip in c.post(f"{first_url}/clips/reorder", json={"ids": order}).json()["ref_sets"][0]["clips"]] == order
    assert c.delete(f"{first_url}/clips/{order[0]}").status_code == 200
    remaining, = c.delete(second_url).json()["ref_sets"]
    assert remaining["is_default"] is True
    assert c.delete(first_url).status_code == 422


def test_reveal_reference_clip_selects_its_registered_copy(make_client, tmp_path, monkeypatch) -> None:  # noqa: F811
    c = make_client()
    app = container(c)
    speaker = create(c)
    other = create(c, "Narrator")
    groups_url = f"{CHARACTERS}/{speaker['id']}/ref-sets"
    groups = c.post(groups_url, json={"name": "明るい声"}).json()["ref_sets"]
    clips_urls = [f"{groups_url}/{group['id']}/clips" for group in groups]
    clip_ids = []
    for index, url in enumerate(clips_urls):
        uploaded = c.post(url, params={"name": "同じ名前.wav"}, content=wav(index + 1))
        assert uploaded.status_code == 201
        clip_ids.append(uploaded.json()["ref_sets"][index]["clips"][0]["id"])
    with app.db.readonly() as conn:
        paths = [app.paths.data_dir / conn.execute(
            "SELECT file_rel_path FROM ref_clips WHERE id = ?", (clip_id,),
        ).fetchone()[0] for clip_id in clip_ids]
    assert paths[0] != paths[1]
    first, second = [f"{url}/{clip_id}" for url, clip_id in zip(clips_urls, clip_ids, strict=True)]
    revealed = []
    monkeypatch.setattr(work_routes, "_reveal_file_in_explorer", revealed.append)

    assert c.post(f"{first}/reveal").json() == {"opened": True}
    assert c.post(f"{second}/reveal").json() == {"opened": True}
    assert revealed == [path.resolve() for path in paths]
    assert [path.read_bytes() for path in paths] == [wav(1), wav(2)]

    wrong_group = f"{clips_urls[1]}/{clip_ids[0]}/reveal"
    wrong_speaker = f"{CHARACTERS}/{other['id']}/ref-sets/{groups[0]['id']}/clips/{clip_ids[0]}/reveal"
    assert c.post(wrong_group).status_code == 404
    assert c.post(wrong_speaker).status_code == 404

    with app.db.transaction() as conn:
        conn.execute("UPDATE characters SET deleted_at = '2026-12-12T00:00:00Z' WHERE id = ?", (speaker["id"],))
    assert c.post(f"{first}/reveal").status_code == 404
    with app.db.transaction() as conn:
        conn.execute("UPDATE characters SET deleted_at = NULL WHERE id = ?", (speaker["id"],))

    outside_references = app.paths.data_dir / "unrelated.wav"
    outside_references.write_bytes(wav(1))
    outside_data = tmp_path / "outside-data.wav"
    outside_data.write_bytes(wav(1))
    for invalid_path in (outside_references.name, str(outside_data), "../outside-data.wav"):
        with app.db.transaction() as conn:
            conn.execute("UPDATE ref_clips SET file_rel_path = ? WHERE id = ?", (invalid_path, clip_ids[0]))
        assert c.post(f"{first}/reveal").status_code == 404
    with app.db.transaction() as conn:
        conn.execute("UPDATE ref_clips SET file_rel_path = ? WHERE id = ?", (
            paths[0].relative_to(app.paths.data_dir).as_posix(), clip_ids[0],
        ))

    assert c.delete(first).status_code == 200
    assert paths[0].is_file()
    assert c.post(f"{first}/reveal").status_code == 404
    paths[1].unlink()
    assert c.post(f"{second}/reveal").status_code == 404
    assert len(revealed) == 2


def test_reveal_reference_clip_reports_explorer_launch_failure(make_client, monkeypatch) -> None:  # noqa: F811
    c = make_client()
    speaker = create(c)
    group, = speaker["ref_sets"]
    clips_url = f"{CHARACTERS}/{speaker['id']}/ref-sets/{group['id']}/clips"
    uploaded = c.post(clips_url, params={"name": "voice.wav"}, content=wav(1))
    clip, = uploaded.json()["ref_sets"][0]["clips"]

    def fail_to_start(_path):
        raise OSError("Explorer unavailable")

    monkeypatch.setattr(work_routes, "_reveal_file_in_explorer", fail_to_start)
    result = c.post(f"{clips_url}/{clip['id']}/reveal")
    assert result.status_code == 500
    assert result.json()["error"]["code"] == "character_clip_reveal_failed"


def test_adapter_registration_requires_v5_and_lora_is_disabled_on_int8(make_client) -> None:  # noqa: F811
    c = make_client()
    speaker = create(c)
    url = f"{CHARACTERS}/{speaker['id']}"
    data = tensors("speaker_embedding")
    for model in ("", "Irodori-TTS-v4.1"):
        assert c.put(f"{url}/si", params={"name": "voice.speaker.safetensors", "model": model}, content=data).status_code == 422
    assert c.put(f"{url}/si", params={"name": "../voice.speaker.safetensors", "model": BASE_MODEL}, content=data).status_code == 422
    assert c.put(f"{url}/si", params={"name": "voice.speaker.safetensors", "model": BASE_MODEL}, content=data).json()["si_name"] == "voice.speaker.safetensors"
    assert c.put(f"{url}/lora", content=lora("Irodori-TTS-v4.1")).status_code == 422
    assert c.put(f"{url}/lora", content=lora(BASE_MODEL)).json()["lora_name"] == "adapter_model.safetensors"
    assert c.patch("/api/v1/settings", json={"model_kind": "int8"}).status_code == 200
    assert c.put(f"{url}/lora", content=lora(BASE_MODEL)).json()["error"]["code"] == "character_normal_only"


def test_reference_group_order_persists_and_requires_every_group_id(make_client) -> None:  # noqa: F811
    c = make_client()
    speaker = create(c, voice_mode="reference")
    detail_url = f"{CHARACTERS}/{speaker['id']}"
    groups_url = f"{detail_url}/ref-sets"
    added = c.post(groups_url, json={"name": "落ち着いた声"})
    assert added.status_code == 201
    normal, calm = added.json()["ref_sets"]
    other, = create(c, "Narrator", voice_mode="reference")["ref_sets"]
    first, second = normal["id"], calm["id"]

    updated = c.post(f"{groups_url}/reorder", json={"ids": [second, first]})
    assert updated.status_code == 200
    assert [group["id"] for group in updated.json()["ref_sets"]] == [second, first]
    for ids in ([first], [first, first], [first, other["id"]], [first, second, other["id"]]):
        response = c.post(f"{groups_url}/reorder", json={"ids": ids})
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "character_order_changed"

    saved = c.get(detail_url).json()["ref_sets"]
    assert [(group["id"], group["is_default"]) for group in saved] == [(second, False), (first, True)]
    listed = next(item for item in c.get(CHARACTERS).json() if item["id"] == speaker["id"])
    assert listed["ref_sets"] == ["落ち着いた声", "通常"]
    assert listed["default_ref_set"] == "通常"


def test_export_import_and_duplicate_round_trip_without_trainer_paths(make_client, tmp_path) -> None:  # noqa: F811
    c = make_client()
    original = create(c, "Akari", voice_mode="reference", default_style_caption="ささやく")
    url = f"{CHARACTERS}/{original['id']}"
    group, = original["ref_sets"]
    reference = wav(1)
    assert c.post(f"{url}/ref-sets/{group['id']}/clips", params={"name": "声.wav"}, content=reference).status_code == 201
    assert c.put(f"{url}/image", content=png()).status_code == 200
    assert c.put(f"{url}/lora", content=lora(BASE_MODEL)).status_code == 200
    archive = c.get(f"{url}/export")
    assert archive.status_code == 200
    with ZipFile(io.BytesIO(archive.content)) as packed:
        assert packed.read("references/0-0.wav") == reference
        assert packed.read("image.png") == png()
        assert b"C:/local" not in packed.read("lora/irodori_lora_metadata.json")
    other = make_client(data_dir=tmp_path / "import")
    imported = other.post(f"{CHARACTERS}/import", content=archive.content)
    assert imported.status_code == 201, imported.json()
    new = imported.json()
    assert new["id"] != original["id"]
    assert (new["display_name"], new["slug"], new["default_style_caption"]) == ("Akari", "Akari", "ささやく")
    assert new["ref_sets"][0]["clips"][0]["duration_sec"] == 1
    assert other.get(new["image_url"]).content == png()
    duplicate = c.post(f"{url}/duplicate").json()
    assert duplicate["display_name"] == "Akari (2)" and duplicate["slug"] != "Akari"
    broken = io.BytesIO()
    with ZipFile(broken, "w") as packed:
        packed.writestr("../escaped", b"bad")
    assert other.post(f"{CHARACTERS}/import", content=broken.getvalue()).status_code == 422
    assert len(other.get(CHARACTERS).json()) == 1


def test_changes_recompute_stale_and_deleting_keeps_the_line(make_client) -> None:  # noqa: F811
    c = make_client()
    project, (line_id,) = setup_project(c, [{}], with_character=False)
    speaker = create(c, voice_mode="voice_caption", voice_caption="明るい声")
    base = f"/api/v1/projects/{project}/lines"
    url = f"{CHARACTERS}/{speaker['id']}"
    assert c.post("/api/v1/generation/jobs", json={"project_id": project, "line_ids": [line_id], "count": 1}).status_code == 200
    wait_idle(c)
    assert c.get(base).json()["lines"][0]["takes"] == 1
    assert c.get(base).json()["lines"][0]["stale"] == []
    assert c.patch(url, json={"default_style_caption": "静かに"}).status_code == 200
    assert c.get(base).json()["lines"][0]["stale"] == ["style"]
    assert c.delete(url).status_code == 200
    result, = c.get(base).json()["lines"]
    assert result["id"] == line_id and result["speaker"] == "あかり" and result["character"] is None
    with container(c).db.readonly() as conn:
        assert conn.execute("SELECT COUNT(*) FROM takes WHERE line_id = ?", (line_id,)).fetchone()[0] == 1


def test_a_deleted_speakers_id_can_be_used_again(make_client) -> None:  # noqa: F811
    """Q-11b: deleting a speaker gives its ID up, also for rows deleted before the change."""
    c = make_client()
    first = create(c, "一人目", slug="hero")
    assert c.post(CHARACTERS, json={"display_name": "二人目", "slug": "hero"}).status_code == 422
    assert c.delete(f"{CHARACTERS}/{first['id']}").status_code == 200
    second = create(c, "二人目", slug="hero")
    assert second["slug"] == "hero"
    # A row deleted the old way still holds its ID until someone wants it.
    third = create(c, "三人目", slug="villain")
    with container(c).db.transaction() as conn:
        conn.execute("UPDATE characters SET deleted_at = '2026-12-10T00:00:00Z' WHERE id = ?", (third["id"],))
    other = create(c, "四人目")
    patched = c.patch(f"{CHARACTERS}/{other['id']}", json={"slug": "VILLAIN"})
    assert patched.status_code == 200 and patched.json()["slug"] == "VILLAIN"


GROUPS = "/api/v1/speaker-groups"


def test_speaker_groups_hold_speakers_and_deleting_one_keeps_them(make_client) -> None:  # noqa: F811
    """docs/STAGE_S.md S-3: one speaker group per speaker, no group by default."""
    c = make_client()
    akari = create(c)
    assert akari["speaker_group_id"] is None
    groups = c.post(GROUPS, json={"name": " メイン "}).json()
    assert [g["name"] for g in groups] == ["メイン"]
    assert c.post(GROUPS, json={"name": "メイン"}).json()["error"]["code"] == "speaker_group_taken"
    groups = c.post(GROUPS, json={"name": "サブ"}).json()
    main, sub = (g["id"] for g in groups)
    url = f"{CHARACTERS}/{akari['id']}"
    assert c.patch(url, json={"speaker_group_id": main}).json()["speaker_group_id"] == main
    assert c.patch(url, json={"speaker_group_id": "nope"}).status_code == 404
    assert c.get(CHARACTERS).json()[0]["speaker_group_id"] == main
    # Other settings still save together with the group.
    assert c.patch(url, json={"speaker_group_id": sub, "voice_caption": "低い声"}).json()["voice_caption"] == "低い声"
    assert [g["name"] for g in c.post(f"{GROUPS}/reorder", json={"ids": [sub, main]}).json()] == ["サブ", "メイン"]
    assert c.post(f"{GROUPS}/reorder", json={"ids": [sub]}).status_code == 409
    assert c.patch(f"{GROUPS}/{sub}", json={"name": "メイン"}).json()["error"]["code"] == "speaker_group_taken"
    assert [g["name"] for g in c.patch(f"{GROUPS}/{sub}", json={"name": "脇役"}).json()] == ["脇役", "メイン"]
    assert [g["name"] for g in c.delete(f"{GROUPS}/{sub}").json()] == ["メイン"]
    assert c.get(url).json()["speaker_group_id"] is None
    assert c.get(url).json()["display_name"] == "あかり"


def test_speaker_group_travels_with_the_archive_and_the_copy(make_client) -> None:  # noqa: F811
    c = make_client()
    akari = create(c)
    group = c.post(GROUPS, json={"name": "作品A"}).json()[0]["id"]
    c.patch(f"{CHARACTERS}/{akari['id']}", json={"speaker_group_id": group})
    copy = c.post(f"{CHARACTERS}/{akari['id']}/duplicate").json()
    assert copy["speaker_group_id"] == group
    archive = c.get(f"{CHARACTERS}/{akari['id']}/export").content
    with ZipFile(io.BytesIO(archive)) as z:
        assert json.loads(z.read("speaker.json"))["speaker_group"] == "作品A"
    # In another data folder the group is made by name.
    other = make_client()
    imported = other.post(f"{CHARACTERS}/import", content=archive).json()
    groups = other.get(GROUPS).json()
    assert [g["name"] for g in groups] == ["作品A"]
    assert imported["speaker_group_id"] == groups[0]["id"]


def test_dictionary_catalog_counts_entries_and_names_speaker_groups(make_client) -> None:  # noqa: F811
    c = make_client()
    akari = create(c)
    group = c.post(GROUPS, json={"name": "メイン"}).json()[0]["id"]
    c.patch(f"{CHARACTERS}/{akari['id']}", json={"speaker_group_id": group})
    added = c.post(f"/api/v1/dictionaries/{akari['id']}/entries", json={"surface": "苔椿", "reading": "こけつばき", "match_mode": "exact", "enabled": True, "memo": ""})
    assert added.status_code == 200, added.json()
    catalog = c.get("/api/v1/dictionaries").json()
    assert catalog["speaker_groups"] == [{"id": group, "name": "メイン"}]
    item = next(d for d in catalog["dictionaries"] if d["id"] == akari["id"])
    assert item["speaker_group_id"] == group
    assert item["entry_count"] == 1
    assert all(d["entry_count"] == 0 for d in catalog["dictionaries"] if d["id"] != akari["id"])
