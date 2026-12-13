from __future__ import annotations

import ctypes
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock, call

import pytest
from fastapi.testclient import TestClient
from test_generation import make_client, setup_project, takes_of, wait_idle  # noqa: F401 - fixture

from app.services import repo


def listing(client: TestClient, project_id: str) -> dict[str, dict[str, Any]]:
    data = client.get(f"/api/v1/projects/{project_id}/lines").json()
    return {line["source_id"]: line for line in data["lines"]}


def generate(client: TestClient, project_id: str, line_ids: list[str], count: int = 2) -> None:
    client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": line_ids, "count": count})
    wait_idle(client)


@pytest.fixture
def c(make_client):  # noqa: F811
    return make_client()


def test_list_shows_state_and_takes(c: TestClient) -> None:
    project_id, (l1, l2, l3) = setup_project(c, [{}, {"speaker": "店員", "voice_caption": "若い声"}, {"generate": 0, "speaker": "SE"}])
    generate(c, project_id, [l1, l2], 3)
    data = c.get(f"/api/v1/projects/{project_id}/lines").json()
    assert data["model"]["kind"] == "normal"
    lines = {x["source_id"]: x for x in data["lines"]}
    assert lines["1"]["takes"] == 3 and lines["1"]["unrated"] == 3 and lines["1"]["adopted_take_id"] is None
    assert lines["1"]["stale"] == [] and lines["1"]["character"]["slug"] == "akari"
    assert lines["2"]["voice"]["mode"] == "voice_caption" and "voice_varies_per_line" in lines["2"]["voice"]["warnings"]  # 6-11
    assert lines["3"]["takes"] == 0 and lines["3"]["generate"] is False and lines["3"]["voice"]["mode"] == "none"
    assert [x["source_id"] for x in data["lines"]] == ["1", "2", "3"]


def test_edit_marks_stale_with_reasons_and_ack_clears_it(c: TestClient) -> None:
    project_id, (l1,) = setup_project(c, [{}])
    generate(c, project_id, [l1], 1)
    assert listing(c, project_id)["1"]["stale"] == []
    c.patch(f"/api/v1/lines/{l1}", json={"reading": "[cheerful]変えた読み上げ", "style_caption": "叫ぶ"})
    stale = listing(c, project_id)["1"]["stale"]
    assert stale == ["text", "style"]  # decision 9-4: with reasons
    c.patch(f"/api/v1/lines/{l1}", json={"speed": 1.1})
    assert listing(c, project_id)["1"]["stale"] == ["text", "style", "speed"]
    r = c.post(f"/api/v1/projects/{project_id}/lines/bulk", json={"line_ids": [l1], "action": "ack_stale"})
    assert r.json() == {"changed": 1} and listing(c, project_id)["1"]["stale"] == []  # 作り直さずに印を消す
    c.patch(f"/api/v1/lines/{l1}", json={"style_caption": "ささやく"})
    assert listing(c, project_id)["1"]["stale"] == ["text", "style", "speed"]  # changed again: the mark returns
    c.patch(f"/api/v1/lines/{l1}", json={"reading": "", "style_caption": "", "speed": None})  # back to the generated conditions
    assert listing(c, project_id)["1"]["stale"] == []


def test_edit_validation_and_unsynced(c: TestClient) -> None:
    project_id, (l1,) = setup_project(c, [{}])
    for bad in ({"speed": 9}, {"seed": -1}, {"text": 5}, {"cfg_override_json": {"x": 1}}, {"nope": 1}, {"generate": "yes"}):
        assert c.patch(f"/api/v1/lines/{l1}", json=bad).status_code == 422, bad
    assert c.patch(f"/api/v1/lines/{l1}", json={"cfg_override_json": {"speaker": 3, "tag": 7}}).status_code == 200
    assert listing(c, project_id)["1"]["cfg_override"] == {"speaker": 3.0, "tag": 7.0}


def test_add_paste_and_reorder_keep_other_values(c: TestClient) -> None:
    project_id, (l1, l2, l3) = setup_project(c, [{}, {}, {}])
    added = c.post(f"/api/v1/projects/{project_id}/lines", json={"after_id": l1, "speaker": "あかり", "text": "足した"}).json()
    assert added["source_id"] == "4" and 10 < added["order"] < 20  # between 10 and 20, nothing else changed
    pasted = c.post(f"/api/v1/projects/{project_id}/lines/paste", json={"text": "うき：こんにちは\nあかり\tやあ\nただの文\n\n", "after_id": l3}).json()
    assert len(pasted["ids"]) == 3
    lines = listing(c, project_id)
    assert [lines[i]["text"] for i in ("5", "6", "7")] == ["こんにちは", "やあ", "ただの文"]
    assert [lines[i]["speaker"] for i in ("5", "6", "7")] == ["うき", "あかり", ""]
    assert lines["5"]["order"] > lines["3"]["order"] and lines["5"]["origin"] == "app"
    before = {i: lines[i]["order"] for i in ("1", "2", "3")}
    # Move line 3 right after line 1, then to the top.
    moved = c.post(f"/api/v1/projects/{project_id}/lines/reorder", json={"line_id": l3, "after_id": l1}).json()
    assert before["1"] < moved["order"] < added["order"]
    top = c.post(f"/api/v1/projects/{project_id}/lines/reorder", json={"line_id": l2, "after_id": None}).json()
    now = listing(c, project_id)
    assert now["1"]["order"] == before["1"] and now["3"]["order"] == moved["order"] and top["order"] < before["1"]
    assert c.post(f"/api/v1/projects/{project_id}/lines/reorder", json={"line_id": l1, "after_id": l1}).status_code == 422


def test_many_reorders_never_collide(c: TestClient) -> None:
    project_id, ids = setup_project(c, [{}, {}])
    first, last = ids
    for _ in range(25):  # always insert between the same two lines
        added = c.post(f"/api/v1/projects/{project_id}/lines", json={"after_id": first, "text": "x"}).json()
    orders = sorted(line["order"] for line in c.get(f"/api/v1/projects/{project_id}/lines").json()["lines"])
    assert len(set(orders)) == len(orders)
    assert added["order"] > 10


def test_duplicate_line_copies_edits_and_extra_columns_without_takes(c: TestClient) -> None:
    project_id, (source, _) = setup_project(c, [{
        "reading": "おはよう", "voice_caption": "明るい声", "ref_set_name": "ふだん用",
        "style_caption": "静かに", "speed": 1.2, "seed": 42, "passthrough_json": [["場面", "公園"]],
        "cfg_override_json": {"speaker": 3},
    }, {}])
    generate(c, project_id, [source], 1)
    assert c.post(f"/api/v1/lines/{source}/adopt", json={"take_id": takes_of(c, source)[0]["id"]}).status_code == 200
    assert c.patch(f"/api/v1/lines/{source}", json={"generate": False}).status_code == 200

    result = c.post(f"/api/v1/lines/{source}/duplicate")
    assert result.status_code == 200
    lines = listing(c, project_id)
    original, copy = lines["1"], lines["3"]
    assert list(lines) == ["1", "3", "2"]
    assert copy["id"] == result.json()["id"] != source
    for column in ("speaker", "text", "reading", "voice_caption", "ref_set_name", "style_caption",
                   "speed", "seed", "generate", "passthrough", "cfg_override"):
        assert copy[column] == original[column], column
    assert original["takes"] == 1 and original["adopted_take_id"]
    assert copy["takes"] == 0 and copy["adopted_take_id"] is None and copy["playback"] is None
    assert copy["origin"] == "app" and copy["unsynced"] == ["new"]
    assert c.get("/api/v1/characters").json()[0]["ref_sets"] == ["ふだん用"]


def test_duplicate_multiple_lines_interleaves_them_and_rejects_removed_ids(c: TestClient) -> None:
    project_id, (first, second, third) = setup_project(c, [{}, {"order_value": 10}, {}])
    base = f"/api/v1/projects/{project_id}/lines/duplicate"
    result = c.post(base, json={"line_ids": [second, first, first]})
    assert result.status_code == 200
    lines = listing(c, project_id)
    assert list(lines) == ["1", "4", "2", "5", "3"]
    assert result.json()["ids"] == [lines["4"]["id"], lines["5"]["id"]]
    assert lines["4"]["text"] == lines["1"]["text"] and lines["5"]["text"] == lines["2"]["text"]
    assert c.delete(f"/api/v1/lines/{third}").status_code == 200
    assert c.post(f"/api/v1/lines/{third}/duplicate").status_code == 404
    assert c.post(base, json={"line_ids": [first, third]}).status_code == 404
    assert list(listing(c, project_id)) == ["1", "4", "2", "5"]


def test_bulk_generate_flag_set_and_delete(c: TestClient) -> None:
    project_id, (l1, l2) = setup_project(c, [{}, {}])
    assert c.post(f"/api/v1/projects/{project_id}/lines/bulk", json={"line_ids": [l1, l2], "action": "generate_off"}).json() == {"changed": 2}
    assert all(not x["generate"] for x in listing(c, project_id).values())
    c.post(f"/api/v1/projects/{project_id}/lines/bulk", json={"line_ids": [l1], "action": "generate_on"})
    r = c.post(f"/api/v1/projects/{project_id}/lines/bulk", json={"line_ids": [l1, l2], "action": "set", "values": {"style_caption": "明るく", "text": "ignored"}})
    assert r.json() == {"changed": 2}
    lines = listing(c, project_id)
    assert lines["1"]["style_caption"] == "明るく" and lines["1"]["text"] == "セリフ1"  # only the allowed fields
    assert c.delete(f"/api/v1/lines/{l2}").status_code == 200
    assert "2" not in listing(c, project_id)


def test_takes_rate_reject_adopt_and_delete_rejected(c: TestClient) -> None:
    project_id, (l1,) = setup_project(c, [{}])
    generate(c, project_id, [l1], 4)
    takes = c.get(f"/api/v1/lines/{l1}/takes").json()
    assert [t["take_no"] for t in takes] == [4, 3, 2, 1] and takes[0]["conditions"]["model"] == "normal"
    ids = {t["take_no"]: t["id"] for t in takes}
    assert c.patch(f"/api/v1/takes/{ids[1]}", json={"rating": 6}).status_code == 422
    c.patch(f"/api/v1/takes/{ids[1]}", json={"rating": 5})
    c.patch(f"/api/v1/takes/{ids[2]}", json={"rating": 3})
    assert c.post(f"/api/v1/lines/{l1}/adopt", json={"take_id": ids[1]}).status_code == 200
    line = listing(c, project_id)["1"]
    assert line["adopted_take_id"] == ids[1] and line["best_rating"] == 5 and line["unrated"] == 2 and line["duration"] > 0
    # Rejecting the adopted take also drops the adoption; a rejected take cannot be adopted.
    c.patch(f"/api/v1/takes/{ids[1]}", json={"rejected": True})
    assert listing(c, project_id)["1"]["adopted_take_id"] is None
    assert c.post(f"/api/v1/lines/{l1}/adopt", json={"take_id": ids[1]}).json()["error"]["code"] == "take_not_adoptable"
    c.patch(f"/api/v1/takes/{ids[3]}", json={"rejected": True})
    files = [Path(t["path"]) for t in takes]
    assert all(f.is_file() for f in files)
    assert c.post(f"/api/v1/lines/{l1}/takes/delete-rejected").json() == {"removed": 2}
    assert sum(f.is_file() for f in files) == 2
    after = c.get(f"/api/v1/lines/{l1}/takes").json()
    assert sum(t["file_deleted"] for t in after) == 2 and len(after) == 4  # the records stay
    assert c.get(f"/api/v1/takes/{ids[1]}/audio").status_code == 404
    assert listing(c, project_id)["1"]["takes"] == 2


def test_list_playback_falls_back_from_adopted_to_best_to_latest(c: TestClient) -> None:
    project_id, (line_id, empty_id) = setup_project(c, [{}, {}])
    generate(c, project_id, [line_id], 4)
    takes = {take["take_no"]: take["id"] for take in takes_of(c, line_id)}

    def playback(number: int, kind: str, *, rejected: bool = False) -> None:
        lines = listing(c, project_id)
        assert lines["1"]["playback"] == {"id": takes[number], "take_no": number, "kind": kind, "rejected": rejected}
        assert lines["2"]["id"] == empty_id and lines["2"]["playback"] is None

    playback(4, "latest")
    for number, rating in ((1, 3), (2, 3), (3, 5)):
        assert c.patch(f"/api/v1/takes/{takes[number]}", json={"rating": rating}).status_code == 200
    playback(3, "best")
    assert c.patch(f"/api/v1/takes/{takes[3]}", json={"rejected": True}).status_code == 200
    playback(2, "best")  # In a rating tie, play the newer take.
    assert c.post(f"/api/v1/lines/{line_id}/adopt", json={"take_id": takes[1]}).status_code == 200
    playback(1, "adopted")
    for number in (1, 2, 4):
        assert c.patch(f"/api/v1/takes/{takes[number]}", json={"rejected": True}).status_code == 200
    playback(4, "latest", rejected=True)
    assert c.post(f"/api/v1/lines/{line_id}/takes/delete-rejected").json() == {"removed": 4}
    assert listing(c, project_id)["1"]["playback"] is None


def test_restore_preserves_script_position_and_takes(c: TestClient) -> None:
    project_id, (first, line_id, last) = setup_project(c, [{}, {}, {}])
    generate(c, project_id, [line_id], 2)
    take_id = takes_of(c, line_id)[0]["id"]
    assert c.patch(f"/api/v1/takes/{take_id}", json={"rating": 4}).status_code == 200
    assert c.post(f"/api/v1/lines/{line_id}/adopt", json={"take_id": take_id}).status_code == 200
    before_lines = listing(c, project_id)
    before_takes = c.get(f"/api/v1/lines/{line_id}/takes").json()
    assert c.delete(f"/api/v1/lines/{line_id}").status_code == 200
    assert [line["id"] for line in listing(c, project_id).values()] == [first, last]
    assert all(Path(take["path"]).is_file() for take in before_takes)
    for _ in range(2):
        assert c.post(f"/api/v1/lines/{line_id}/restore").json() == {"id": line_id}
    after_lines = listing(c, project_id)
    assert [line["id"] for line in after_lines.values()] == [first, line_id, last]
    assert after_lines == before_lines
    assert c.get(f"/api/v1/lines/{line_id}/takes").json() == before_takes
    assert c.delete(f"/api/v1/lines/{line_id}").status_code == 200
    assert c.delete(f"/api/v1/projects/{project_id}").status_code == 200
    assert c.post(f"/api/v1/lines/{line_id}/restore").status_code == 404
    assert c.post("/api/v1/lines/unknown/restore").status_code == 404


def test_unsynced_and_project_editing(c: TestClient, tmp_path: Path) -> None:
    project_id, (l1,) = setup_project(c, [{}])
    added = c.post(f"/api/v1/projects/{project_id}/lines", json={"text": "足した"}).json()
    assert listing(c, project_id)[added["source_id"]]["unsynced"] == ["new"]  # added in the app, never written back
    assert c.patch(f"/api/v1/projects/{project_id}", json={"name": "新しい名前", "description": "メモ"}).status_code == 200
    projects = c.get("/api/v1/projects").json()
    assert projects[0]["name"] == "新しい名前" and projects[0]["folder_name"] == "朝の公園"  # the folder name is fixed (3-2l)
    assert c.post(f"/api/v1/projects/{project_id}/open").status_code == 200
    assert c.get("/api/v1/characters").json()[0]["display_name"] == "あかり"
    assert c.delete(f"/api/v1/projects/{project_id}").status_code == 200
    assert c.get("/api/v1/projects").json() == []
    assert c.get(f"/api/v1/projects/{project_id}/lines").status_code == 404


def test_send_preview(c: TestClient) -> None:
    project_id, (l1,) = setup_project(c, [{"reading": "<whisper>ないしょ</whisper>", "speed": 1.2}])
    preview = c.get(f"/api/v1/lines/{l1}/send-preview").json()
    assert preview["text"] == "<whisper>ないしょ</whisper>" and preview["ref_set"] == "ふだん用" and preview["speed"] == 1.2
    assert preview["model"].startswith("Irodori-TTS v5") and preview["error"] is None


def test_editing_bumps_updated_at_so_a_writeback_preview_is_refused(c: TestClient, tmp_path: Path) -> None:
    from test_sync_csv import HEADER, ROWS, connect, do_import, write_csv

    path = tmp_path / "s.csv"
    write_csv(path, HEADER, ROWS)
    project_id = connect(c, path)
    do_import(c, project_id)
    ids = {x["source_id"]: x["id"] for x in c.get(f"/api/v1/projects/{project_id}/lines").json()["lines"]}
    c.patch(f"/api/v1/lines/{ids['1']}", json={"text": "アプリで直した"})
    preview = c.post(f"/api/v1/projects/{project_id}/writeback/preview", json={}).json()
    time.sleep(0.01)
    c.patch(f"/api/v1/lines/{ids['2']}", json={"text": "別の操作"})
    r = c.post(f"/api/v1/projects/{project_id}/writeback/apply", json={"preview_id": preview["preview_id"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "app_changed"  # D-31
    assert repo  # imported for the fixtures above


def test_paste_headered_csv_and_tsv_skips_duplicate_ids_and_keeps_passthrough(c: TestClient) -> None:
    # P-3: headered CSV/TSV paste uses import column names, preserves pass-through columns, skips duplicate IDs.
    project = c.post("/api/v1/projects", json={"name": "貼り付け試験"}).json()
    project_id = project["id"]
    assert Path(project["folder_path"]).name == project["folder_name"]  # P-7

    csv_text = (
        "ID,並び順,生成,話者,声質,セリフ,読み上げ,参照の組,演技指示,話速,シード,シーン,カット\n"
        "1,10,,あかり,,おはよう！,[cheerful]おはよう！,,明るく,1.1,,朝の公園,1\n"
        "2,20,しない,SE,,（鳥の鳴き声）,,,,,,,朝の公園,2\n"
    )
    prev = c.post(f"/api/v1/projects/{project_id}/lines/paste/preview", json={"text": csv_text}).json()
    assert prev["mode"] == "table" and prev["add"] == 2 and prev["skip"] == 0
    assert prev["passthrough"] == ["シーン", "カット"]

    pasted = c.post(f"/api/v1/projects/{project_id}/lines/paste", json={"text": csv_text}).json()
    assert pasted["added"] == 2 and pasted["skipped"] == 0 and len(pasted["ids"]) == 2
    lines = listing(c, project_id)
    assert lines["1"]["speaker"] == "あかり" and lines["1"]["text"] == "おはよう！"
    assert lines["1"]["reading"] == "[cheerful]おはよう！" and lines["1"]["style_caption"] == "明るく"
    assert lines["1"]["speed"] == 1.1 and lines["1"]["order"] == 10
    assert lines["1"]["passthrough"] == [["シーン", "朝の公園"], ["カット", "1"]]
    assert lines["2"]["generate"] is False and lines["2"]["speaker"] == "SE"

    # Pasting the same CSV again skips every existing ID.
    prev_again = c.post(f"/api/v1/projects/{project_id}/lines/paste/preview", json={"text": csv_text}).json()
    assert prev_again["mode"] == "table" and prev_again["add"] == 0 and prev_again["skip"] == 2
    pasted_again = c.post(f"/api/v1/projects/{project_id}/lines/paste", json={"text": csv_text}).json()
    assert pasted_again["ids"] == [] and pasted_again["added"] == 0 and pasted_again["skipped"] == 2

    # TSV paste with zero-padded duplicate ("0001" == "1"), duplicate within paste, and a new ID ("5").
    tsv_text = "ID\t話者\tセリフ\tメモ\n0001\tあかり\t重複\tA\n5\tうき\t新しいセリフ\tB\n5\tうき\t貼付内重複\tC\n"
    prev_tsv = c.post(f"/api/v1/projects/{project_id}/lines/paste/preview", json={"text": tsv_text}).json()
    assert prev_tsv["mode"] == "table" and prev_tsv["add"] == 1 and prev_tsv["skip"] == 2
    pasted_tsv = c.post(f"/api/v1/projects/{project_id}/lines/paste", json={"text": tsv_text}).json()
    assert pasted_tsv["added"] == 1 and pasted_tsv["skipped"] == 2
    lines = listing(c, project_id)
    assert lines["5"]["speaker"] == "うき" and lines["5"]["text"] == "新しいセリフ"
    assert lines["5"]["passthrough"] == [["メモ", "B"]]

    # Classic "speaker：line" format continues to work as simple mode.
    simple_text = "あかり：おはよう！\nうき\tやあ"
    prev_simple = c.post(f"/api/v1/projects/{project_id}/lines/paste/preview", json={"text": simple_text}).json()
    assert prev_simple["mode"] == "simple" and prev_simple["add"] == 2 and prev_simple["skip"] == 0
    pasted_simple = c.post(f"/api/v1/projects/{project_id}/lines/paste", json={"text": simple_text}).json()
    assert pasted_simple["added"] == 2 and pasted_simple["skipped"] == 0


def test_paste_renumber_duplicates_assigns_new_ids_without_collision(c: TestClient) -> None:
    # P-8: renumber_duplicates adds duplicate IDs with new IDs and avoids colliding with explicit new IDs in the same paste.
    project_id = c.post("/api/v1/projects", json={"name": "重複再採番試験"}).json()["id"]
    first_csv = "ID,話者,セリフ\n1,あかり,最初1\n2,うき,最初2\n"
    assert c.post(f"/api/v1/projects/{project_id}/lines/paste", json={"text": first_csv}).json()["added"] == 2

    # IDs 1 (dup), 3 (explicit new), 1 (dup again), 3 (dup within paste): max explicit is 3 -> renumbered become 4, 5, 6.
    mixed_csv = "ID,話者,セリフ\n1,あかり,重複A\n3,うき,新規3\n1,あかり,重複B\n3,うき,貼付内重複\n"
    prev = c.post(
        f"/api/v1/projects/{project_id}/lines/paste/preview",
        json={"text": mixed_csv, "renumber_duplicates": True},
    ).json()
    assert prev["mode"] == "table" and prev["add"] == 4 and prev["skip"] == 0 and prev["renumbered"] == 3

    pasted = c.post(
        f"/api/v1/projects/{project_id}/lines/paste",
        json={"text": mixed_csv, "renumber_duplicates": True},
    ).json()
    assert pasted["added"] == 4 and pasted["skipped"] == 0 and pasted["renumbered"] == 3
    lines = listing(c, project_id)
    assert lines["3"]["text"] == "新規3"
    assert [lines[i]["text"] for i in ("4", "5", "6")] == ["重複A", "重複B", "貼付内重複"]


@pytest.mark.parametrize("failure", [None, "CoInitializeEx", "SHParseDisplayName", "SHOpenFolderAndSelectItems"])
def test_explorer_selects_the_item_and_releases_shell_resources(tmp_path, monkeypatch, failure):
    from app.api import work_routes

    path = tmp_path / "声, 2.wav"
    path.touch()
    native = Mock()
    pidl = 0x1_2345_6789

    def parse(_path, _bind, out, _attributes, _out_attributes):
        ctypes.cast(out, ctypes.POINTER(ctypes.c_void_p))[0] = pidl

    native.SHParseDisplayName.side_effect = parse
    if failure:
        getattr(native, failure).side_effect = OSError("simulated HRESULT failure")
    monkeypatch.setattr(work_routes, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(ctypes, "OleDLL", lambda _name: native, raising=False)
    monkeypatch.setattr(ctypes, "WinDLL", lambda _name: native, raising=False)
    monkeypatch.setattr(work_routes.subprocess, "Popen", Mock(side_effect=AssertionError("used Explorer command line")))

    if failure:
        with pytest.raises(OSError, match="simulated HRESULT failure"):
            work_routes._reveal_file_in_explorer(path)
    else:
        work_routes._reveal_file_in_explorer(path)

    expected = ["CoInitializeEx"]
    if failure != "CoInitializeEx":
        expected += ["SHParseDisplayName"]
        if failure != "SHParseDisplayName":
            expected += ["SHOpenFolderAndSelectItems", "CoTaskMemFree"]
            opened_pidl, count, items, flags = native.SHOpenFolderAndSelectItems.call_args.args
            assert (opened_pidl.value, count, items, flags) == (pidl, 0, None, 0)
            assert native.CoTaskMemFree.call_args == call(opened_pidl)
        expected += ["CoUninitialize"]
        assert native.SHParseDisplayName.call_args.args[0] == str(path)
    assert [name for name, *_ in native.mock_calls] == expected


def test_project_open_folder_and_source_reveal_use_db_paths_only(
    c: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # P-10: open-folder and source/reveal only open the project's own folder / connected source from the DB.
    from test_sync_csv import HEADER, ROWS, connect, write_csv

    from app.api import work_routes

    opened_folders: list[Path] = []
    revealed_files: list[Path] = []
    opened_urls: list[str] = []
    monkeypatch.setattr(work_routes, "_open_folder_in_explorer", opened_folders.append)
    monkeypatch.setattr(work_routes, "_reveal_file_in_explorer", revealed_files.append)
    monkeypatch.setattr(work_routes, "_open_external_url", opened_urls.append)

    csv_path = tmp_path / "script.csv"
    write_csv(csv_path, HEADER, ROWS)
    project_id = connect(c, csv_path)
    project = c.get(f"/api/v1/projects/{project_id}").json()
    folder = Path(project["folder_path"])

    # Project folder not created yet -> 404 project_folder_not_found.
    missing = c.post(f"/api/v1/projects/{project_id}/open-folder")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "project_folder_not_found"
    assert opened_folders == []

    # Once created, opens that project's folder.
    folder.mkdir(parents=True, exist_ok=True)
    assert c.post(f"/api/v1/projects/{project_id}/open-folder").status_code == 200
    assert opened_folders == [folder.resolve()]

    # Source file exists -> reveals that exact file.
    res = c.post(f"/api/v1/projects/{project_id}/source/reveal")
    assert res.status_code == 200 and res.json()["kind"] == "csv"
    assert revealed_files == [csv_path]

    # Source file removed -> 404 source_not_found.
    csv_path.unlink()
    gone = c.post(f"/api/v1/projects/{project_id}/source/reveal")
    assert gone.status_code == 404 and gone.json()["error"]["code"] == "source_not_found"
    assert len(revealed_files) == 1

    # Disconnected project -> 404 source_not_connected.
    empty_id = c.post("/api/v1/projects", json={"name": "未接続"}).json()["id"]
    unconn = c.post(f"/api/v1/projects/{empty_id}/source/reveal")
    assert unconn.status_code == 404 and unconn.json()["error"]["code"] == "source_not_connected"

    # Google Sheets source -> opens the sheet URL with gid in default browser.
    with c.app.state.container.db.transaction() as conn:
        conn.execute(
            "INSERT INTO sources (id, project_id, kind, locator, tab_name, tab_id, display_name, id_prefix, created_at) "
            "VALUES ('s1', ?, 'google', '1AbCdEfGhIjKlMnOpQrSt', 'Sheet1', '42', 'Sheet1', '', '2026-12-10T00:00:00Z')",
            (empty_id,),
        )
    gs = c.post(f"/api/v1/projects/{empty_id}/source/reveal")
    assert gs.status_code == 200
    assert gs.json()["url"] == "https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrSt/edit#gid=42"
    assert opened_urls == ["https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrSt/edit#gid=42"]


def test_restore_project_brings_back_project_and_lines(c: TestClient) -> None:
    # P-13: deleting a project hides it; restoring clears deleted_at idempotently.
    project_id, (l1,) = setup_project(c, [{"text": "残るセリフ"}])
    assert c.delete(f"/api/v1/projects/{project_id}").status_code == 200
    assert c.get("/api/v1/projects").json() == []
    assert c.get(f"/api/v1/projects/{project_id}/lines").status_code == 404

    for _ in range(2):
        res = c.post(f"/api/v1/projects/{project_id}/restore")
        assert res.status_code == 200 and res.json() == {"id": project_id}
    projects = c.get("/api/v1/projects").json()
    assert [p["id"] for p in projects] == [project_id]
    assert listing(c, project_id)["1"]["id"] == l1
    assert c.post("/api/v1/projects/unknown/restore").status_code == 404


def test_system_open_url_accepts_only_https(c: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    # P-14: only valid https:// URLs are accepted; everything else returns 422.
    from app.api import work_routes

    opened: list[str] = []
    monkeypatch.setattr(work_routes, "_open_external_url", opened.append)

    good = "https://github.com/YukinobuKurata/GochamazeVox/blob/main/docs/ja/GOOGLE_SHEETS_SETUP.md"
    r = c.post("/api/v1/system/open-url", json={"url": good})
    assert r.status_code == 200 and r.json() == {"opened": True}
    assert opened == [good]

    for bad in (
        "http://example.com",
        "file:///C:/Windows/win.ini",
        "javascript:alert(1)",
        "https://",
        "https://example.com/a b",
        "https://example.com/\nfoo",
        "ftp://example.com/a",
        "",
    ):
        resp = c.post("/api/v1/system/open-url", json={"url": bad})
        assert resp.status_code == 422, bad
    assert opened == [good]


def test_app_window_size_is_saved_for_the_next_launch(c: TestClient) -> None:
    # P-12: the page saves the window size; start.ps1 reads config/app_window.json.
    import json

    saved = c.put("/api/v1/system/app-window", json={"width": 1500, "height": 880, "maximized": False})
    assert saved.status_code == 200
    data_dir = Path(c.get("/api/v1/app/info").json()["data_dir"])
    assert json.loads((data_dir / "config" / "app_window.json").read_text(encoding="utf-8")) == {"width": 1500, "height": 880, "maximized": False}
    assert c.put("/api/v1/system/app-window", json={"width": 10, "height": 880}).status_code == 422


def test_paste_always_adds_at_the_end_in_pasted_order(c: TestClient) -> None:
    # Q-10b: an "order" column in the pasted table must not slot new lines between existing ones.
    project_id, _ = setup_project(c, [{}, {}, {}])
    table = "ID\t並び順\t話者\tセリフ\n1\t15\tあかり\t一つ目\n2\t5\tうき\t二つ目\n"
    pasted = c.post(f"/api/v1/projects/{project_id}/lines/paste", json={"text": table, "renumber_duplicates": True}).json()
    assert pasted["added"] == 2
    data = c.get(f"/api/v1/projects/{project_id}/lines").json()["lines"]
    assert [line["text"] for line in data][-2:] == ["一つ目", "二つ目"]
    assert data[-2]["order"] > data[-3]["order"]
