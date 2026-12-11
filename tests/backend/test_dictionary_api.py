from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from test_generation import setup_project, takes_of, wait_idle
from test_sync_google import URL, FakeSheet

from app.db.database import Database
from app.db.migrations import MIGRATIONS, migrate
from app.engine.engine import fake_worker_command
from app.main import create_app
from app.services import repo
from app.sources.google_source import GoogleSheets

ROOT = "/api/v1"
DICTS = f"{ROOT}/dictionaries"


def _common(client: TestClient, name: str) -> str:
    result = client.post(DICTS, json={"name": name})
    assert result.status_code == 200, result.text
    return result.json()["id"]


def _entry(client: TestClient, dictionary_id: str, surface: str, reading: str, **extra: Any) -> dict[str, Any]:
    result = client.post(f"{DICTS}/{dictionary_id}/entries", json={"surface": surface, "reading": reading, **extra})
    assert result.status_code == 200, result.text
    return result.json()


def _preview(client: TestClient, line_id: str) -> dict[str, Any]:
    result = client.get(f"{ROOT}/lines/{line_id}/send-preview")
    assert result.status_code == 200, result.text
    return result.json()


def _choose(client: TestClient, project_id: str, *ids: str) -> None:
    assert client.put(f"{ROOT}/projects/{project_id}/dictionaries", json={"ids": ids}).status_code == 200


def test_apply_text_uses_only_selected_dictionary_and_returns_output_spans(client: TestClient) -> None:
    chosen = _common(client, "試し読み")
    other = _common(client, "ほかの辞書")
    _entry(client, chosen, "赤", "あか")
    _entry(client, chosen, "赤い花", "あかいはな")
    _entry(client, chosen, "花", "おはな")
    _entry(client, chosen, "雪", "ゆき", enabled=False)
    _entry(client, other, "雪", "別の読み")
    url = f"{DICTS}/{chosen}/apply-text"

    response = client.post(url, json={"text": "😀赤い花[赤]<赤>｜花《はな》雪、赤"})
    assert response.status_code == 200, response.text
    assert response.json() == {
        "text": "😀あかいはな[赤]<赤>はな雪、あか",
        "spans": [[1, 6], [12, 14], [16, 18]],
    }
    assert client.post(url, json={"text": ""}).json() == {"text": "", "spans": []}
    assert client.post(url, json={"text": "😀" * 500}).status_code == 200
    assert client.post(url, json={"text": "雪" * 501}).status_code == 422
    assert client.post(f"{DICTS}/unknown/apply-text", json={"text": "赤"}).status_code == 404


def test_priority_reading_flags_and_choices(client: TestClient) -> None:
    project, (line, with_reading, skip_reading, skip_dictionary) = setup_project(client, [
        {"text": "赤"},
        {"text": "原文", "reading": "赤"},
        {"text": "原文", "reading": "赤", "dict_on_reading": 0},
        {"text": "赤 ｜花《はな》", "dict_enabled": 0},
    ])
    first, second = _common(client, "共通1"), _common(client, "共通2")
    catalog = client.get(DICTS).json()
    speaker = next(item["id"] for item in catalog["dictionaries"] if item["kind"] == "character")
    _entry(client, first, "赤", "共通1の読み")
    _entry(client, second, "赤", "共通2の読み")
    _choose(client, project, second, first)
    assert _preview(client, line)["text"] == "共通2の読み"
    _entry(client, speaker, "赤", "話者の読み")
    assert _preview(client, line)["text"] == "話者の読み"
    project_entry = _entry(client, project, "赤", "プロジェクトの読み")
    assert _preview(client, line)["text"] == "プロジェクトの読み"
    assert _preview(client, with_reading)["dictionaries_applied"] == 1
    assert _preview(client, skip_reading)["text"] == "赤"
    assert _preview(client, skip_dictionary)["text"] == "赤 はな"
    assert client.patch(f"{ROOT}/lines/{line}", json={"dict_excludes_json": [project_entry["id"]]}).status_code == 200
    assert _preview(client, line)["text"] == "話者の読み"
    for dictionary_id in (project, speaker):
        assert client.delete(f"{DICTS}/{dictionary_id}").status_code == 200
    _choose(client, project, first, second)
    assert _preview(client, line)["text"] == "共通1の読み"
    _choose(client, project)
    assert _preview(client, line)["text"] == "赤"

    response = client.put(f"{DICTS}/{first}/projects", json={"project_ids": [project], "use_for_new_projects": True})
    assert response.status_code == 200, response.text
    assert _preview(client, line)["text"] == "共通1の読み"
    new = client.post(f"{ROOT}/projects", json={"name": "新規"}).json()
    assert client.get(f"{ROOT}/projects/{new['id']}/dictionaries").json() == [first]


def test_real_generation_entry_point_uses_dictionary_and_marks_only_changed_takes(tmp_path: Path) -> None:
    app = create_app(tmp_path / "data", dist_dir=tmp_path / "no-dist", worker_command=lambda _: fake_worker_command())
    with TestClient(app, base_url="http://127.0.0.1:8766") as client:
        assert client.patch(f"{ROOT}/settings", json={"model_normal_path": "Z:/gochamazevox-test-fixtures/model.safetensors"}).status_code == 200
        project, (changed, unchanged) = setup_project(client, [{"text": "赤 赤 [赤]"}, {"text": "雲"}])

        def generate(ids: list[str]) -> None:
            response = client.post(f"{ROOT}/generation/jobs", json={"project_id": project, "line_ids": ids, "count": 1})
            assert response.status_code == 200, response.text
            wait_idle(client)

        def stale() -> dict[str, list[str]]:
            response = client.get(f"{ROOT}/projects/{project}/lines")
            return {line["id"]: line["stale"] for line in response.json()["lines"]}

        generate([changed, unchanged])
        before = takes_of(client, changed)[0]
        assert "source_text" not in json.loads(before["fingerprint_parts_json"])
        entry = _entry(client, project, "赤", "あか")
        assert entry["impact"]["count"] == 1
        edit = entry["impact"]["projects"][0]["lines"][0]
        assert (edit["before"], edit["after"]) == ("赤 赤 [赤]", "あか あか [赤]")
        assert stale() == {changed: ["dictionary"], unchanged: []}
        preview = _preview(client, changed)
        assert preview["text"] == "あか あか [赤]" and preview["dictionaries_applied"] == 1
        assert client.post(f"{DICTS}/{project}/impact", params={"entry_id": entry["id"]}).json() == entry["impact"]
        assert client.get(f"{DICTS}/{project}/entries").json()[0]["usage"] == 1
        generate([changed])
        after = takes_of(client, changed)[1]
        assert json.loads(after["conditions_json"])["request"]["text"] == preview["text"]
        assert stale() == {changed: [], unchanged: []}
        assert takes_of(client, changed)[0] == before
        assert client.delete(f"{DICTS}/{project}/entries/{entry['id']}").status_code == 200
        assert stale() == {changed: ["dictionary"], unchanged: []}
        assert client.post(f"{ROOT}/projects/{project}/lines/bulk", json={
            "line_ids": [changed], "action": "ack_stale",
        }).status_code == 200
        assert stale() == {changed: [], unchanged: []}


@pytest.mark.parametrize("format_", ["csv", "json"])
def test_import_preview_and_round_trip(client: TestClient, format_: str) -> None:
    source, target = _common(client, "元"), _common(client, "先")
    _entry(client, source, "ABC", '読み,「引用」', match_mode="case_insensitive", enabled=False, memo="メモ\n続き")
    _entry(client, source, "終わり", "おわり")
    existing = _entry(client, target, "ABC", "古い")
    content = client.get(f"{DICTS}/{source}/export", params={"format": format_}).json()["content"]
    path = f"{DICTS}/{target}/import"
    response = client.post(f"{path}/preview", json={"format": format_, "content": content})
    assert response.status_code == 200, response.text
    preview = response.json()
    assert (preview["add"], preview["replace"]) == (1, 1)
    assert client.get(f"{DICTS}/{target}/entries").json()[0]["reading"] == "古い"
    confirmed = {key: preview[key] for key in ("entries", "token")}
    assert client.post(f"{path}/apply", json=confirmed).status_code == 200
    assert client.get(f"{DICTS}/{target}/export", params={"format": format_}).json()["content"] == content
    assert client.get(f"{DICTS}/{target}/entries").json()[0]["id"] == existing["id"]
    assert client.post(f"{path}/apply", json=confirmed).status_code == 409


def test_google_preview_uses_read_only_adapter(tmp_path: Path) -> None:
    fake = FakeSheet([["言葉", "読み方", "一致の仕方", "有効", "メモ"], ["英語", "えいご", "完全一致", True, ""]])
    read_only = []

    def token(write: bool) -> str:
        read_only.append(write)
        return "fake"

    app = create_app(tmp_path / "data", dist_dir=tmp_path / "no-dist",
                     google_api=lambda: GoogleSheets(token, httpx.MockTransport(fake.handle)))
    with TestClient(app, base_url="http://127.0.0.1:8766") as client:
        item = _common(client, "Google の辞書")
        response = client.post(f"{DICTS}/{item}/import/preview", json={"format": "google", "locator": URL, "tab_name": "第1話"})
        assert response.status_code == 200, response.text
        assert response.json()["entries"] == [{
            "surface": "英語", "reading": "えいご", "match_mode": "exact", "enabled": True, "memo": "",
        }]
        assert read_only == [False, False, False]
        assert client.get(f"{DICTS}/{item}/entries").json() == []


def test_migration_creates_owner_dictionaries_for_existing_data(tmp_path: Path) -> None:
    db = Database(tmp_path / "data.sqlite3")
    backups = tmp_path / "backups"
    migrate(db, backups, MIGRATIONS[:4])
    with db.transaction() as conn:
        project = repo.create_project(conn, "既存")
        character = repo.create_character(conn, "speaker", "話者")
    assert migrate(db, backups, MIGRATIONS[:5]) == [5]
    with db.readonly() as conn:
        rows = {row["owner_id"]: row["kind"] for row in conn.execute("SELECT * FROM dictionaries")}
    assert rows == {project["id"]: "project", character["id"]: "character"}


def test_an_entry_moves_or_copies_to_another_dictionary_after_a_look(client: TestClient) -> None:
    """docs/STAGE_S.md S-8: a look first (conflict and lines affected), then move or copy."""
    project, (line,) = setup_project(client, [{"text": "赤"}])
    common = _common(client, "共通")
    other = _common(client, "別の共通")
    _choose(client, project, common)
    entry = _entry(client, project, "赤", "あか")
    url = f"{DICTS}/{project}/entries/{entry['id']}/transfer"

    # Moving it to a common dictionary the project uses: same reading, so no line changes.
    look = client.post(url, json={"target_id": common, "mode": "move"}).json()
    assert look == {"conflict": False, "impact": {"count": 0, "projects": []}, "id": None}
    # Moving it to a dictionary the project does not use: the line goes back to 「赤」.
    look = client.post(url, json={"target_id": other, "mode": "move"}).json()
    assert look["impact"]["count"] == 1
    assert look["impact"]["projects"][0]["lines"][0]["before"] == "あか"
    assert _preview(client, line)["text"] == "あか"  # looking saved nothing
    assert client.post(url, json={"target_id": project, "mode": "move"}).status_code == 422

    # A copy keeps the entry where it was.
    done = client.post(url, json={"target_id": other, "mode": "copy", "apply": True}).json()
    assert done["id"]
    assert [item["surface"] for item in client.get(f"{DICTS}/{other}/entries").json()] == ["赤"]
    assert len(client.get(f"{DICTS}/{project}/entries").json()) == 1

    # The same word in the target: told before, refused without overwrite, replaced with it.
    _entry(client, common, "赤", "べつのよみ")
    assert client.post(url, json={"target_id": common, "mode": "move"}).json()["conflict"] is True
    assert client.post(url, json={"target_id": common, "mode": "move", "apply": True}).status_code == 409
    moved = client.post(url, json={"target_id": common, "mode": "move", "overwrite": True, "apply": True})
    assert moved.status_code == 200, moved.text
    assert client.get(f"{DICTS}/{project}/entries").json() == []
    assert [(item["surface"], item["reading"]) for item in client.get(f"{DICTS}/{common}/entries").json()] == [("赤", "あか")]
    assert _preview(client, line)["text"] == "あか"
