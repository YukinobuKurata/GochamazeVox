from pathlib import Path

import pytest
from fastapi.testclient import TestClient


def add_line(client: TestClient, project: str) -> str:
    result = client.post(f"/api/v1/projects/{project}/lines", json={"text": "元の文"})
    assert result.is_success, result.text
    return result.json()["id"]


@pytest.fixture
def project(client: TestClient) -> str:
    return client.post("/api/v1/projects", json={"name": "試験"}).json()["id"]


def change(id: str, expect: dict, set_values: dict, target: str = "line") -> dict:
    return {"target": target, "id": id, "expect": expect, "set": set_values}


def apply(client: TestClient, project: str, *changes: dict):
    return client.post(f"/api/v1/projects/{project}/history/apply", json={"changes": changes})


def lines(client: TestClient, project: str) -> list[dict]:
    return client.get(f"/api/v1/projects/{project}/lines").json()["lines"]


def test_conflict_leaves_every_line_unchanged(client: TestClient, project: str) -> None:
    first, second = add_line(client, project), add_line(client, project)
    client.patch(f"/api/v1/lines/{second}", json={"text": "ほかのタブで更新"})
    response = apply(
        client, project,
        change(first, {"text": "元の文"}, {"text": "変える"}),
        change(second, {"text": "元の文"}, {"text": "変える"}),
    )
    assert response.status_code == 409
    assert response.json() == {"error": {"code": "undo_conflict", "params": {"line_id": second, "source_id": "2"}}}
    assert [line["text"] for line in lines(client, project)] == ["元の文", "ほかのタブで更新"]


@pytest.mark.parametrize("changes", [
    [{"target": "line", "expect": {"source_id_text": "1"}, "set": {"source_id_text": "2"}}],
    [{"target": "take", "expect": {"file_rel_path": "old.wav"}, "set": {"file_rel_path": "new.wav"}}],
    [{"target": "line", "expect": {"generate": True}, "set": {"speed": 1.2}}],
    [{"target": "line", "expect": {"order_value": 10}, "set": {"order_value": True}}],
    [{"target": "take", "expect": {"rating": None}, "set": {"rating": 6}}],
    [{"target": "line", "expect": {"speed": None}, "set": {"speed": 100}}],
])
def test_rejects_disallowed_or_invalid_fields(client: TestClient, project: str, changes: list[dict]) -> None:
    line_id = add_line(client, project)
    response = apply(client, project, *[{"id": line_id, **item} for item in changes])
    assert response.status_code == 422
    assert lines(client, project)[0]["source_id"] == "1"


def test_rejects_targets_in_another_project(client: TestClient, project: str) -> None:
    other = client.post("/api/v1/projects", json={"name": "別の試験"}).json()["id"]
    foreign = add_line(client, other)
    take_id, _ = make_take(client, foreign)
    for entry in [
        change(foreign, {"removed": False}, {"removed": True}),
        change(take_id, {"rating": None}, {"rating": 3}, "take"),
    ]:
        result = apply(client, project, entry)
        assert result.status_code == 409
        assert result.json()["error"]["code"] == "undo_conflict"
    assert len(lines(client, other)) == 1


def test_round_trip_removal_order_and_edits(client: TestClient, project: str) -> None:
    first, second = add_line(client, project), add_line(client, project)
    db = client.app.state.container.db
    with db.transaction() as conn:
        conn.execute("UPDATE lines SET cfg_override_json = ?, text = ?, order_text = ? WHERE id = ?",
                     ('{ "style": 4, "text": 3 }', "  原稿  ", "10.0", first))
    before = {"order_value": 10, "generate": True, "speed": None, "text": "  原稿  ",
              "cfg_override_json": {"text": 3, "style": 4}}
    after = {"order_value": 27.5, "generate": False, "speed": 1, "text": "編集後",
             "cfg_override_json": {"tag": 8}}
    result = apply(client, project, change(first, before, after), change(second, {"removed": False}, {"removed": True}))
    assert result.status_code == 200, result.text
    [edited] = lines(client, project)
    assert (edited["id"], edited["order"], edited["generate"], edited["speed"], edited["cfg_override"]) == (
        first, 27.5, False, 1, {"tag": 8})
    result = apply(client, project, change(first, after, before), change(second, {"removed": True}, {"removed": False}))
    assert result.is_success, result.text
    assert [(line["id"], line["text"]) for line in lines(client, project)] == [(first, "  原稿  "), (second, "元の文")]
    with db.readonly() as conn:
        assert conn.execute("SELECT order_text FROM lines WHERE id = ?", (first,)).fetchone()[0] == "10"


def make_take(client: TestClient, line_id: str) -> tuple[str, Path]:
    container = client.app.state.container
    path = container.paths.data_dir / "projects" / "history-fixture" / "t001.wav"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"fixture")
    with container.db.transaction() as conn:
        conn.execute(
            "INSERT INTO takes (id, line_id, take_no, file_rel_path, duration_sec, sample_rate, seed, base_seed, "
            "candidate_index, fingerprint, fingerprint_parts_json, conditions_json, created_at) "
            "VALUES ('take1', ?, 1, ?, 1, 24000, 1, 1, 0, '', '{}', '{}', '')",
            (line_id, path.relative_to(container.paths.data_dir).as_posix()),
        )
    return "take1", path


def test_round_trip_rating_adoption_and_rejecting_adopted_take(client: TestClient, project: str) -> None:
    line_id = add_line(client, project)
    take_id, path = make_take(client, line_id)
    adopted = {"adopted_take_id": take_id}
    unadopted = {"adopted_take_id": None}
    rejected = {"rejected": True, "rating": 2}
    rated = {"rejected": False, "rating": 4}
    assert apply(client, project, change(line_id, unadopted, adopted),
                 change(take_id, {"rating": None}, {"rating": 4}, "take")).is_success
    assert apply(client, project, change(take_id, rated, rejected, "take")).status_code == 409
    assert apply(client, project, change(line_id, adopted, unadopted), change(take_id, rated, rejected, "take")).is_success
    assert apply(client, project, change(line_id, unadopted, adopted)).status_code == 409
    result = apply(client, project, change(line_id, unadopted, adopted), change(take_id, rejected, rated, "take"))
    assert result.is_success, result.text
    [take] = client.get(f"/api/v1/lines/{line_id}/takes").json()
    assert (take["adopted"], take["rejected"], take["rating"]) == (True, False, 4)
    assert path.read_bytes() == b"fixture"


def test_missing_audio_prevents_restoring_adoption_and_rejection(client: TestClient, project: str) -> None:
    line_id = add_line(client, project)
    take_id, path = make_take(client, line_id)
    client.patch(f"/api/v1/takes/{take_id}", json={"rejected": True})
    path.unlink()
    result = apply(
        client, project,
        change(take_id, {"rejected": True}, {"rejected": False}, "take"),
        change(line_id, {"adopted_take_id": None}, {"adopted_take_id": take_id}),
    )
    assert result.status_code == 409
    assert client.get(f"/api/v1/lines/{line_id}/takes").json()[0]["rejected"]
