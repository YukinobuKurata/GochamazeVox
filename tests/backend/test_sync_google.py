"""Google Sheets with a fake API (an in-memory sheet behind httpx.MockTransport)."""
from __future__ import annotations

import itertools
import json
import random
import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import httpx
import pytest
from fastapi.testclient import TestClient
from test_sync_csv import HEADER, ROWS, c, connect, do_import, edit_line, lines_by_id, sync_state

from app.main import create_app
from app.services import repo
from app.sources.google_source import GoogleSheets
from app.sync.diff import Move, reorder_moves

SHEET_ID = "1AbCdEfGhIjKlMnOpQrStUvWxYz012345"
URL = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit#gid=77"


def _col(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n - 1


class FakeSheet:
    def __init__(self, rows: list[list[Any]]) -> None:
        self.values: list[list[Any]] = [list(r) for r in rows]
        self.formulas: dict[tuple[int, int], str] = {}
        self.formats: list[str] = [f"fmt{i}" for i in range(len(rows))]  # one tag per row ("color")
        self.row_count, self.col_count = 100, 26
        self.merges: list[dict[str, int]] = []
        self.protected: list[dict[str, Any]] = []
        self.hidden: list[int] = []
        self.requests: list[dict[str, Any]] = []
        self.on_write_values = lambda: None
        self.fail_write_response = False
        self.fail_move = False

    def _grow(self, r: int) -> None:
        while len(self.values) <= r:
            self.values.append([])
            self.formats.append("")

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = unquote(request.url.path)
        params = dict(request.url.params)
        if request.method == "GET" and path.endswith(SHEET_ID):
            if "rowMetadata" in params.get("fields", ""):
                return httpx.Response(200, json={"sheets": [{"data": [{"rowMetadata": [
                    {"hiddenByFilter": i in self.hidden} for i in range(len(self.values))]}]}]})
            return httpx.Response(200, json={"properties": {"title": "台本"}, "sheets": [
                {"properties": {"sheetId": 77, "title": "第1話", "index": 0, "gridProperties": {"rowCount": self.row_count, "columnCount": self.col_count}},
                 "merges": self.merges, "protectedRanges": self.protected},
                {"properties": {"sheetId": 5, "title": "古い版", "index": 1, "gridProperties": {"rowCount": 10, "columnCount": 5}}}]})
        if request.method == "GET" and "/values/" in path:
            render = params["valueRenderOption"]
            out = []
            for r, row in enumerate(self.values):
                cells = []
                for c, v in enumerate(row):
                    if render == "FORMULA" and (r, c) in self.formulas:
                        cells.append(self.formulas[(r, c)])
                    elif render == "FORMATTED_VALUE":
                        cells.append("" if v is None else (str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)))
                    else:
                        cells.append("" if v is None else v)
                out.append(cells)
            while out and not any(x not in ("", None) for x in out[-1]):
                out.pop()
            return httpx.Response(200, json={"values": out})
        body = json.loads(request.content or b"{}")
        if path.endswith("values:batchUpdate"):
            assert body["valueInputOption"] == "RAW"
            self.on_write_values()
            for item in body["data"]:
                m = re.match(r"'.*'!([A-Z]+)(\d+)$", item["range"])
                r, c = int(m.group(2)) - 1, _col(m.group(1))
                self._grow(r)
                row = self.values[r]
                while len(row) <= c:
                    row.append("")
                row[c] = item["values"][0][0]
                self.formulas.pop((r, c), None)
            if self.fail_write_response:
                raise httpx.ReadError("simulated lost response", request=request)
            return httpx.Response(200, json={})
        if path.endswith(":batchUpdate"):
            if self.fail_move and any("moveDimension" in req for req in body["requests"]):
                return httpx.Response(400, json={"error": "simulated move failure"})
            for req in body["requests"]:
                self.requests.append(req)
                if "appendDimension" in req:
                    if req["appendDimension"]["dimension"] == "ROWS":
                        self.row_count += req["appendDimension"]["length"]
                    else:
                        self.col_count += req["appendDimension"]["length"]
                elif "copyPaste" in req:
                    src = req["copyPaste"]["source"]["startRowIndex"]
                    dst = req["copyPaste"]["destination"]["startRowIndex"]
                    assert req["copyPaste"]["pasteType"] == "PASTE_FORMAT"
                    self._grow(dst)
                    self.formats[dst] = self.formats[src]
                elif "moveDimension" in req:
                    s, e = req["moveDimension"]["source"]["startIndex"], req["moveDimension"]["source"]["endIndex"]
                    d = req["moveDimension"]["destinationIndex"]
                    order = _move(list(range(len(self.values))), s, e, d)
                    self.values, self.formats = (_move(x, s, e, d) for x in (self.values, self.formats))
                    self.formulas = {(order.index(r), c): f for (r, c), f in self.formulas.items()}
            return httpx.Response(200, json={})
        return httpx.Response(404)


def _move(items: list[Any], s: int, e: int, d: int) -> list[Any]:
    """Sheets API moveDimension: destination is counted before the rows are removed."""
    block = items[s:e]
    rest = items[:s] + items[e:]
    insert = d if d <= s else d - (e - s)
    return rest[:insert] + block + rest[insert:]


@pytest.fixture
def sheet() -> FakeSheet:
    rows = [HEADER] + [[float(v) if v.replace(".", "", 1).isdigit() else v for v in r] for r in ROWS]
    rows.insert(3, ["", "", "", "", "", "", "", "", "", "", "", "メモ：ここで場面転換"])  # a row without an ID after ID 2
    return FakeSheet(rows)


@pytest.fixture
def gclient(tmp_path: Path, sheet: FakeSheet):
    transport = httpx.MockTransport(sheet.handle)
    app = create_app(tmp_path / "data", dist_dir=tmp_path / "nodist",
                     google_api=lambda: GoogleSheets(lambda write: "token", transport=transport))
    with TestClient(app, base_url="http://127.0.0.1:8766") as client:
        yield client


def test_google_tabs_import_write_and_move_rows(gclient: TestClient, sheet: FakeSheet) -> None:
    inspected = gclient.post("/api/v1/sources/inspect", json={"kind": "google", "locator": URL}).json()
    assert [t["name"] for t in inspected["tabs"]] == ["第1話", "古い版"] and inspected["selected_tab_id"] == "77"
    sheet.formulas[(4, 8)] = '="驚いて"'  # delivery of ID 3 (sheet row 5) is a formula
    project_id = connect(gclient, URL, kind="google", tab="第1話")
    do_import(gclient, project_id)
    lines = lines_by_id(gclient, project_id)
    assert lines["1"]["order_value"] == 10 and lines["2"]["speed"] == 0.9
    # Move ID 4 (order 40) before ID 1, edit text, add a line between 2 and 3, change a formula cell.
    edit_line(gclient, lines["4"]["id"], order_value=5, order_text="5")
    edit_line(gclient, lines["1"]["id"], text="=おはよう")
    edit_line(gclient, lines["3"]["id"], style_caption="アプリ")
    with gclient.app.state.container.db.transaction() as conn:
        repo.create_line(conn, project_id, source_id_text="5", order_value=25, speaker="うき", text="足した", origin="app")
    preview = gclient.post(f"/api/v1/projects/{project_id}/writeback/preview", json={"reorder_rows": True}).json()
    assert [(u["id"], u["key"]) for u in preview["unwritable"]] == [("3", "style_caption")]
    assert preview["reorder"]["blocked_by"] == [] and set(preview["reorder"]["moved_ids"]) <= {"4", "5", "1", "2", "3"}
    r = gclient.post(f"/api/v1/projects/{project_id}/writeback/apply", json={"preview_id": preview["preview_id"], "reorder_rows": True})
    assert r.status_code == 200, r.text
    ids = [str(int(row[0])) if isinstance(row[0], int | float) else row[0] for row in sheet.values[1:]]
    assert ids == ["4", "1", "2", "", "5", "3"]  # the memo row moved with ID 2; the new line sits between 2 and 3
    assert sheet.values[2][5] == "=おはよう"  # written as text with RAW
    assert sheet.formats[1:] == ["fmt5", "fmt1", "fmt2", "fmt3", "fmt2", "fmt4"]  # colors moved; the new row copied ID 2's
    assert sheet.formulas == {(6, 8): '="驚いて"'}  # the formula cell was not written; it moved with ID 3
    assert len([q for q in sheet.requests if "moveDimension" in q]) <= 2
    again = gclient.post(f"/api/v1/projects/{project_id}/writeback/preview", json={"reorder_rows": True}).json()
    assert again["reorder"]["moves"] == [] and again["writes"] == [] and again["appended"] == []


def test_google_rows_do_not_move_when_blocked(gclient: TestClient, sheet: FakeSheet) -> None:
    sheet.merges.append({"sheetId": 77, "startRowIndex": 2, "endRowIndex": 4, "startColumnIndex": 11, "endColumnIndex": 12})
    project_id = connect(gclient, URL, kind="google", tab="第1話")
    do_import(gclient, project_id)
    lines = lines_by_id(gclient, project_id)
    edit_line(gclient, lines["4"]["id"], order_value=5, order_text="5")
    preview = gclient.post(f"/api/v1/projects/{project_id}/writeback/preview", json={"reorder_rows": True}).json()
    assert preview["reorder"]["blocked_by"] == ["vertical_merge"]
    gclient.post(f"/api/v1/projects/{project_id}/writeback/apply", json={"preview_id": preview["preview_id"], "reorder_rows": True})
    assert not [q for q in sheet.requests if "moveDimension" in q]
    assert sheet.values[5][1] == 5  # the order value is still written


@pytest.mark.parametrize("operation", ["import", "writeback"])
def test_google_tab_switch_invalidates_preview_with_same_source_id(
    gclient: TestClient, sheet: FakeSheet, operation: str,
) -> None:
    project_id = connect(gclient, URL, kind="google", tab="第1話")
    do_import(gclient, project_id)
    edit_line(gclient, lines_by_id(gclient, project_id)["1"]["id"], text="App change")
    url = f"/api/v1/projects/{project_id}"
    preview = gclient.post(f"{url}/{operation}/preview").json()
    original = c(gclient).sync.source(project_id)
    switched = gclient.put(f"{url}/source", json={"kind": "google", "locator": URL, "tab_name": "古い版"}).json()
    assert switched["id"] == original["id"] and switched["tab_id"] != original["tab_id"]
    before = sync_state(gclient, project_id), [row[:] for row in sheet.values]
    applied = gclient.post(f"{url}/{operation}/apply", json={"preview_id": preview["preview_id"]})
    assert applied.status_code == 409 and applied.json()["error"]["code"] == "source_changed"
    assert (sync_state(gclient, project_id), sheet.values) == before


def test_google_saves_other_edits_during_write_and_reports_conflict_not_applied(
    gclient: TestClient, sheet: FakeSheet,
) -> None:
    project_id = connect(gclient, URL, kind="google", tab="第1話")
    do_import(gclient, project_id)
    lines = lines_by_id(gclient, project_id)
    first, second = lines["1"]["id"], lines["2"]["id"]
    edit_line(gclient, first, text="App conflict value")
    edit_line(gclient, second, text="Write this")
    sheet.values[1][5] = "Source conflict value"
    url = f"/api/v1/projects/{project_id}/writeback"
    preview = gclient.post(f"{url}/preview", json={"reorder_rows": False}).json()

    def save_during_network_request() -> None:
        for line_id in (first, second):
            response = gclient.patch(f"/api/v1/lines/{line_id}", json={"text": "Saved during write"})
            assert response.status_code == 200, response.text

    sheet.on_write_values = save_during_network_request
    applied = gclient.post(f"{url}/apply", json={
        "preview_id": preview["preview_id"], "choices": {preview["conflicts"][0]["conflict_id"]: "source"},
    })
    assert applied.status_code == 409 and applied.json()["error"]["code"] == "writeback_partial"
    assert sheet.values[1][5] == "Source conflict value"
    assert sheet.values[2][5] == "Write this"
    assert [lines_by_id(gclient, project_id)[i]["text"] for i in ("1", "2")] == ["Saved during write"] * 2
    fresh = gclient.post(f"{url}/preview", json={"reorder_rows": False}).json()
    assert [item["id"] for item in fresh["conflicts"]] == ["1"]
    assert [(item["id"], item["value"]) for item in fresh["writes"]] == [("2", "Saved during write")]


@pytest.mark.parametrize("failure", ["lost_response", "move"])
def test_google_retry_rereads_after_uncertain_or_partial_write(
    gclient: TestClient, sheet: FakeSheet, failure: str,
) -> None:
    project_id = connect(gclient, URL, kind="google", tab="第1話")
    do_import(gclient, project_id)
    edit_line(gclient, lines_by_id(gclient, project_id)["4"]["id"], order_value=5, order_text="5")
    with c(gclient).db.transaction() as conn:
        added = repo.create_line(conn, project_id, source_id_text="5", order_value=25, speaker="A", text="Added", origin="app")
    url = f"/api/v1/projects/{project_id}/writeback"
    preview = gclient.post(f"{url}/preview").json()
    assert preview["reorder"]["moves"]
    sheet.fail_move = failure == "move"
    sheet.fail_write_response = failure == "lost_response"
    applied = gclient.post(f"{url}/apply", json={"preview_id": preview["preview_id"]})
    expected = "writeback_partial" if failure == "move" else "writeback_uncertain"
    assert applied.status_code == 409 and applied.json()["error"]["code"] == expected
    with c(gclient).db.readonly() as conn:
        baseline = conn.execute(
            "SELECT value FROM line_baseline WHERE line_id = ? AND column_key = 'id'", (added["id"],),
        ).fetchone()
    assert (baseline[0] if baseline else None) == ("5" if failure == "move" else None)
    sheet.fail_move = sheet.fail_write_response = False
    fresh = gclient.post(f"{url}/preview").json()
    assert fresh["appended"] == [] and fresh["reorder"]["moves"]
    assert gclient.post(f"{url}/apply", json={"preview_id": fresh["preview_id"]}).status_code == 200
    assert sum(row[0] == 5 for row in sheet.values if row) == 1


def test_google_write_needs_edit_permission(tmp_path: Path) -> None:
    from app.sources.csv_source import SourceReadError
    from app.sources.google_source import GoogleAuth

    auth = GoogleAuth(tmp_path)
    with pytest.raises(SourceReadError) as info:
        auth.access_token(write=True)
    assert info.value.code == "google_not_signed_in"
    (tmp_path / "google").mkdir()
    (tmp_path / "google" / "token.json").write_text(json.dumps({
        "token": "t", "refresh_token": "r", "client_id": "c", "client_secret": "s",
        "scopes": ["https://www.googleapis.com/auth/spreadsheets.readonly"], "expiry": "2999-01-01T00:00:00Z"}))
    assert auth.info()["signed_in"] and not auth.info()["can_write"]
    with pytest.raises(SourceReadError) as info:
        auth.access_token(write=True)
    assert info.value.code == "google_write_permission_needed"  # decision 3-2a
    assert auth.access_token(write=False) == "t"


def _apply_moves(rows: list[str], moves: list[Move]) -> list[str]:
    for m in moves:
        rows = _move(rows, m.start, m.end, m.destination)
    return rows


@pytest.mark.parametrize("seed", range(40))
def test_reorder_moves_reach_the_order_with_few_moves(seed: int) -> None:
    rng = random.Random(seed)
    keys = [f"k{i}" for i in range(rng.randint(1, 9))]
    layout: list[tuple[int, str | None]] = []
    grid = ["header"]
    lead = rng.randint(0, 2)
    for i in range(lead):
        layout.append((len(grid) + 1, None))
        grid.append(f"lead{i}")
    for key in keys:
        layout.append((len(grid) + 1, key))
        grid.append(key)
        for j in range(rng.randint(0, 2)):
            layout.append((len(grid) + 1, None))
            grid.append(f"{key}-note{j}")
    order = {k: float(v) for k, v in zip(keys, rng.sample(range(100), len(keys)), strict=True)}
    moves, moved = reorder_moves(layout, order)
    result = _apply_moves(list(grid), moves)
    expected_keys = sorted(keys, key=lambda k: order[k])
    assert [x for x in result if x in keys] == expected_keys
    assert result[: 1 + lead] == grid[: 1 + lead]  # rows above the first ID stay
    for key in keys:  # notes stay right under their ID row
        i = result.index(key)
        notes = [x for x in grid if x.startswith(f"{key}-note")]
        assert result[i + 1: i + 1 + len(notes)] == notes
    # minimal: everything outside one longest increasing run moves
    ranks = [expected_keys.index(k) for k in keys]
    lis = max((len(c) for n in range(len(ranks), 0, -1) for c in itertools.combinations(ranks, n) if list(c) == sorted(c)), default=0)
    assert len(moves) <= len(keys) - lis
