from __future__ import annotations

import json
from zipfile import ZipFile

import pytest

from app.services.repo import create_line, create_project


@pytest.fixture
def original(client, data_dir):
    db = client.app.state.container.db
    with db.transaction() as conn:
        project = create_project(conn, "台本")
        line = create_line(conn, project["id"], source_id_text="007", order_value=1.5,
                           speaker="未登録", text="セリフ", passthrough_json=[["場面", "A"]])
        relative = f'projects/{project["folder_name"]}/takes/t1.wav'
        conn.execute(
            "INSERT INTO takes (id, line_id, take_no, file_rel_path, duration_sec, sample_rate, "
            "seed, base_seed, candidate_index, fingerprint, fingerprint_parts_json, conditions_json, "
            "rating, created_at) VALUES ('take', ?, 1, ?, 1, 24000, 1, 1, 0, '', '{}', '{}', 5, '')",
            (line["id"], relative),
        )
        second_relative = f'projects/{project["folder_name"]}/takes/t2.wav'
        conn.execute(
            "INSERT INTO takes (id, line_id, take_no, file_rel_path, duration_sec, sample_rate, "
            "seed, base_seed, candidate_index, fingerprint, fingerprint_parts_json, conditions_json, "
            "rating, rejected, created_at) VALUES ('other-take', ?, 2, ?, 1, 24000, 1, 1, 0, '', '{}', '{}', 2, 1, '')",
            (line["id"], second_relative),
        )
        conn.execute("UPDATE lines SET adopted_take_id='take' WHERE id=?", (line["id"],))
        conn.execute(
            "INSERT INTO dictionary_entries (id, dictionary_id, surface, reading, match_mode, enabled, sort_order) "
            "VALUES ('entry', ?, '台本', 'だいほん', 'exact', 1, 1)", (project["id"],),
        )
        conn.execute("UPDATE lines SET dict_excludes_json=? WHERE id=?", ('["entry"]', line["id"]))
        conn.execute(
            "INSERT INTO dictionaries (id,kind,name,use_for_new_projects) VALUES ('common','common','共通',1)",
        )
        conn.execute("INSERT INTO project_dictionaries VALUES (?,'common',1)", (project["id"],))
        conn.execute("INSERT INTO sources (id, project_id, kind, locator, created_at) "
                     "VALUES ('src', ?, 'csv', 'sample.csv', '')",
                     (project["id"],))
    audio = data_dir / relative
    audio.parent.mkdir(parents=True)
    audio.write_bytes(b"sample")
    (data_dir / second_relative).write_bytes(b"other sample")
    return project


def check_copy(client, data_dir, project, with_takes):
    db = client.app.state.container.db
    with db.readonly() as conn:
        line = conn.execute("SELECT * FROM lines WHERE project_id=?", (project["id"],)).fetchone()
        assert (line["source_id_text"], line["order_value"], line["text"], line["speaker"]) == (
            "007", 1.5, "セリフ", "未登録",
        )
        assert "場面" in line["passthrough_json"]
        assert conn.execute("SELECT 1 FROM sources WHERE project_id=?", (project["id"],)).fetchone() is None
        entry = conn.execute("SELECT * FROM dictionary_entries WHERE dictionary_id=?", (project["id"],)).fetchone()
        assert entry["reading"] == "だいほん"
        assert json.loads(line["dict_excludes_json"]) == [entry["id"]]
        takes = conn.execute("SELECT * FROM takes WHERE line_id=? ORDER BY take_no", (line["id"],)).fetchall()
    if with_takes:
        take, other = takes
        assert take["id"] == line["adopted_take_id"] != "take"
        assert take["rating"] == 5
        assert take["file_rel_path"].startswith(f'projects/{project["folder_name"]}/')
        assert (data_dir / take["file_rel_path"]).read_bytes() == b"sample"
        assert (other["rating"], other["rejected"]) == (2, 1)
        assert (data_dir / other["file_rel_path"]).read_bytes() == b"other sample"
    else:
        assert not takes
        assert line["adopted_take_id"] is None


def test_duplicate(client, data_dir, original):
    url = f'/api/v1/projects/{original["id"]}/duplicate'
    first = client.post(url, json={}).raise_for_status().json()
    second = client.post(url, json={"copy_takes": True}).raise_for_status().json()
    assert first["name"] == "台本（コピー）"
    assert second["name"] == "台本（コピー 2）"
    assert len({original["project_code"], first["project_code"], second["project_code"]}) == 3
    check_copy(client, data_dir, first, False)
    check_copy(client, data_dir, second, True)


def test_project_zip_round_trip(client, data_dir, original, tmp_path):
    folder = tmp_path / "archives"
    result = client.post(f'/api/v1/projects/{original["id"]}/archive', json={"directory": str(folder)})
    archive = result.raise_for_status().json()["path"]
    with ZipFile(archive) as zipped:
        manifest = json.loads(zipped.read("project.json"))
        assert manifest["source"]["locator"] == "sample.csv"
        assert {row["kind"] for row in manifest["dictionaries"]} == {"project"}
    imported = client.post("/api/v1/projects/from-archive", json={"path": archive}).raise_for_status().json()
    assert imported["name"] == "台本（2）"
    check_copy(client, data_dir, imported, True)


@pytest.mark.parametrize("name", ["../escape.wav", "/escape.wav", "C:/escape.wav", "takes/CON.wav"])
def test_zip_rejects_unsafe_paths(client, original, tmp_path, name):
    result = client.post(f'/api/v1/projects/{original["id"]}/archive', json={"directory": str(tmp_path)})
    path = result.raise_for_status().json()["path"]
    with ZipFile(path, "a") as archive:
        archive.writestr(name, b"invalid")
    response = client.post("/api/v1/projects/from-archive", json={"path": path})
    assert response.status_code == 422
    assert len(client.get("/api/v1/projects").json()) == 1


def test_zip_refuses_newer_format(client, original, tmp_path):
    path = tmp_path / "new-format.zip"
    with ZipFile(path, "w") as zipped:
        zipped.writestr("project.json", '{"format":2}')
    response = client.post("/api/v1/projects/from-archive", json={"path": str(path)})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "archive_too_new"
    assert len(client.get("/api/v1/projects").json()) == 1


def test_duplicate_leaves_original_on_missing_audio(client, data_dir, original):
    audio = next(data_dir.glob("projects/*/takes/t1.wav"))
    audio.unlink()
    response = client.post(f'/api/v1/projects/{original["id"]}/duplicate', json={"copy_takes": True})
    assert response.status_code == 422
    assert len(client.get("/api/v1/projects").json()) == 1
    assert list((data_dir / "projects").iterdir()) == [audio.parent.parent]
