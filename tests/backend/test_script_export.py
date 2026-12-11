"""Tests for stage 5a-C: script export (E-2 to E-6) and take line_detail snapshot (Y-3)."""
from __future__ import annotations

import csv
import io
import json
import time
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import httpx
import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.db.database import dumps_json, loads_json, new_id, utc_now_iso
from app.engine.engine import fake_worker_command
from app.main import create_app
from app.services import repo
from app.sources.google_source import GoogleSheets


def _c(client: TestClient) -> Any:
    return client.app.state.container


def _setup_rich_project(client: TestClient, tmp_path: Path) -> tuple[str, list[dict[str, Any]]]:
    """Create a project with lines out of creation order, pass-through columns, adopted take & export."""
    exported_wav = tmp_path / "exported_001.wav"
    exported_wav.write_bytes(b"RIFF")
    with _c(client).db.transaction() as conn:
        project = repo.create_project(conn, "朝の公園")
        # Create order 20 before order 10 to verify export uses script order (E-2).
        l2 = repo.create_line(
            conn, project["id"], source_id_text="2", order_value=20, order_text="20",
            generate=0, speaker="SE", voice_caption="", text="（鳥の鳴き声）", reading="",
            ref_set_name="", style_caption="", speed=None, seed=None,
            passthrough_json=[["シーン", "朝の公園"], ["カット", "2"]], origin="app",
        )
        l1 = repo.create_line(
            conn, project["id"], source_id_text="0001", order_value=10, order_text="10",
            generate=1, speaker="あかり", voice_caption="明るい声", text="=おはよう！",
            reading="[cheerful]おはよう！", ref_set_name="ふだん用", style_caption="元気よく",
            speed=1.15, seed=42, passthrough_json=[["シーン", "朝の公園"], ["カット", "1"]], origin="app",
        )
        take_id = new_id()
        conn.execute(
            "INSERT INTO takes (id, line_id, take_no, file_rel_path, duration_sec, sample_rate, seed, base_seed, "
            "candidate_index, fingerprint, fingerprint_parts_json, conditions_json, created_at) "
            "VALUES (?, ?, 1, 'projects/x/takes/t001.wav', 2.345, 48000, 42, 42, 0, 'fp', '{}', '{}', ?)",
            (take_id, l1["id"], utc_now_iso()),
        )
        conn.execute("UPDATE lines SET adopted_take_id = ? WHERE id = ?", (take_id, l1["id"]))
        export_id = new_id()
        conn.execute(
            "INSERT INTO exports (id, project_id, kind, folder, filename_template, created_at) "
            "VALUES (?, ?, 'audio', ?, '', ?)",
            (export_id, project["id"], str(tmp_path), utc_now_iso()),
        )
        conn.execute(
            "INSERT INTO export_items (export_id, line_id, take_id, file_path) VALUES (?, ?, ?, ?)",
            (export_id, l1["id"], take_id, str(exported_wav)),
        )
    return project["id"], [l1, l2]


def test_export_csv_bom_columns_and_roundtrip_import(client: TestClient, tmp_path: Path) -> None:
    """E-2, E-3, E-6: CSV has UTF-8 BOM, new '参照音声グループ' header, script order, results, and round-trips."""
    project_id, _ = _setup_rich_project(client, tmp_path)
    out = tmp_path / "朝の公園.csv"

    r = client.post(
        f"/api/v1/projects/{project_id}/script/export",
        json={"format": "csv", "path": str(out), "connect_as_source": False},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["format"] == "csv" and body["path"] == str(out) and body["lines"] == 2 and body["connected"] is False

    raw = out.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")  # UTF-8 with BOM (E-3)
    assert b"\r\n" in raw
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline="")))
    assert rows[0] == [
        "ID", "並び順", "生成", "話者", "声質", "セリフ", "読み上げ", "参照音声グループ",
        "演技指示", "話速", "シード", "シーン", "カット", "採用ファイル", "書き出しファイル", "長さ（秒）",
    ]
    # Script order: 0001 (order 10) first, 2 (order 20) second.
    assert rows[1][0] == "0001" and rows[1][1] == "10" and rows[1][5] == "=おはよう！"
    assert rows[1][7] == "ふだん用" and rows[1][9] == "1.15" and rows[1][10] == "42"
    assert rows[1][11] == "朝の公園" and rows[1][12] == "1"
    assert rows[1][13].endswith("t001.wav") and rows[1][14].endswith("exported_001.wav") and rows[1][15] == "2.35"
    assert rows[2][0] == "2" and rows[2][2] == "しない" and rows[2][3] == "SE"

    # E-2 round-trip: creating a new project from the saved CSV reproduces the same lines.
    preview = client.post(
        "/api/v1/sources/import/preview",
        json={"kind": "csv", "locator": str(out), "tab_name": "", "id_prefix": ""},
    )
    assert preview.status_code == 200, preview.text
    created = client.post(
        "/api/v1/projects/from-source",
        json={"name": "取り込み確認", "preview_id": preview.json()["preview_id"]},
    )
    assert created.status_code == 200, created.text
    imported_lines = client.get(f"/api/v1/projects/{created.json()['project']['id']}/lines").json()["lines"]
    assert [(l["source_id"], l["order"], l["speaker"], l["text"], l["reading"], l["ref_set_name"], l["style_caption"],
             l["speed"], l["seed"], l["generate"], l["passthrough"]) for l in imported_lines] == [
        ("0001", 10.0, "あかり", "=おはよう！", "[cheerful]おはよう！", "ふだん用", "元気よく",
         1.15, 42, True, [["シーン", "朝の公園"], ["カット", "1"]]),
        ("2", 20.0, "SE", "（鳥の鳴き声）", "", "", "", None, None, False, [["シーン", "朝の公園"], ["カット", "2"]]),
    ]


def test_export_xlsx_single_sheet_and_roundtrip_import(client: TestClient, tmp_path: Path) -> None:
    """E-2, E-3, E-6: Excel has one sheet named '台本', formula-safe strings, and round-trips cleanly."""
    project_id, _ = _setup_rich_project(client, tmp_path)
    out = tmp_path / "朝の公園.xlsx"

    r = client.post(
        f"/api/v1/projects/{project_id}/script/export",
        json={"format": "xlsx", "path": str(out), "connect_as_source": False},
    )
    assert r.status_code == 200, r.text
    assert r.json()["tab_name"] == "台本"

    wb = openpyxl.load_workbook(out, data_only=False)
    assert wb.sheetnames == ["台本"]
    ws = wb["台本"]
    header = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    assert "参照音声グループ" in header and "参照の組" not in header
    # Formula-like text is explicitly stored as string, not formula; leading-zero ID stays string.
    assert ws.cell(2, 1).value == "0001" and ws.cell(2, 1).data_type == "s"
    assert ws.cell(2, 6).value == "=おはよう！" and ws.cell(2, 6).data_type == "s"
    assert ws.cell(2, 10).value == 1.15 and ws.cell(2, 11).value == 42
    wb.close()

    preview = client.post(
        "/api/v1/sources/import/preview",
        json={"kind": "xlsx", "locator": str(out), "tab_name": "台本", "id_prefix": ""},
    )
    assert preview.status_code == 200, preview.text
    created = client.post(
        "/api/v1/projects/from-source",
        json={"name": "Excel 確認", "preview_id": preview.json()["preview_id"]},
    )
    assert created.status_code == 200, created.text
    imported_lines = client.get(f"/api/v1/projects/{created.json()['project']['id']}/lines").json()["lines"]
    assert [l["source_id"] for l in imported_lines] == ["0001", "2"]
    assert imported_lines[0]["text"] == "=おはよう！" and imported_lines[0]["ref_set_name"] == "ふだん用"


def test_export_connect_as_source_clears_unsynced_and_enables_sync(client: TestClient, tmp_path: Path) -> None:
    """E-4: saving with connect_as_source links the file, sets baselines, and clears unsynced marks."""
    project_id, lines = _setup_rich_project(client, tmp_path)
    before = client.get(f"/api/v1/projects/{project_id}/lines").json()["lines"]
    assert all(l["unsynced"] == ["new"] for l in before)

    out = tmp_path / "connected.csv"
    r = client.post(
        f"/api/v1/projects/{project_id}/script/export",
        json={"format": "csv", "path": str(out), "connect_as_source": True},
    )
    assert r.status_code == 200, r.text
    assert r.json()["connected"] is True and r.json()["source"]["kind"] == "csv"

    # Unsynced marks are gone and both import & writeback see zero diff.
    after = client.get(f"/api/v1/projects/{project_id}/lines").json()["lines"]
    assert all(l["unsynced"] == [] for l in after)
    wb_preview = client.post(f"/api/v1/projects/{project_id}/writeback/preview", json={}).json()
    assert wb_preview["nothing_to_write"] is True
    imp_preview = client.post(f"/api/v1/projects/{project_id}/import/preview").json()
    assert not (imp_preview["new"] or imp_preview["changes"] or imp_preview["conflicts"] or imp_preview["gone"] or imp_preview["passthrough_only"])

    # Subsequent edit marks only that column as unsynced and writes back cleanly.
    client.patch(f"/api/v1/lines/{lines[0]['id']}", json={"reading": "[happy]おはよう！"})
    edited = client.get(f"/api/v1/projects/{project_id}/lines").json()["lines"]
    assert edited[0]["unsynced"] == ["reading"] and edited[1]["unsynced"] == []
    wb2 = client.post(f"/api/v1/projects/{project_id}/writeback/preview", json={}).json()
    assert [(w["id"], w["key"], w["value"]) for w in wb2["writes"]] == [("0001", "reading", "[happy]おはよう！")]


def test_export_overwrite_confirmation_and_locked_file_errors(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """E-5: existing file returns 409 file_exists unless overwrite=True; locked file returns 409 file_locked (P-4)."""
    project_id, _ = _setup_rich_project(client, tmp_path)
    csv_path = tmp_path / "existing.csv"
    csv_path.write_text("old", encoding="utf-8")

    r = client.post(
        f"/api/v1/projects/{project_id}/script/export",
        json={"format": "csv", "path": str(csv_path), "overwrite": False},
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "file_exists"
    assert csv_path.read_text(encoding="utf-8") == "old"

    r_ok = client.post(
        f"/api/v1/projects/{project_id}/script/export",
        json={"format": "csv", "path": str(csv_path), "overwrite": True},
    )
    assert r_ok.status_code == 200
    assert csv_path.read_bytes().startswith(b"\xef\xbb\xbf")

    # P-4: Excel lock file (~$<name>.xlsx) causes 409 file_locked.
    xlsx_path = tmp_path / "locked.xlsx"
    xlsx_path.write_bytes(b"placeholder")
    lock_file = tmp_path / "~$locked.xlsx"
    lock_file.write_bytes(b"lock")
    r_locked_xlsx = client.post(
        f"/api/v1/projects/{project_id}/script/export",
        json={"format": "xlsx", "path": str(xlsx_path), "overwrite": True},
    )
    assert r_locked_xlsx.status_code == 409 and r_locked_xlsx.json()["error"]["code"] == "file_locked"

    # P-4: PermissionError on CSV replace returns 409 file_locked and removes temp file.
    from app.sources import csv_source

    def locked_replace(src: Any, dst: Any) -> None:
        raise PermissionError(13, "Permission denied", str(dst))

    monkeypatch.setattr(csv_source.os, "replace", locked_replace)
    r_locked_csv = client.post(
        f"/api/v1/projects/{project_id}/script/export",
        json={"format": "csv", "path": str(csv_path), "overwrite": True},
    )
    assert r_locked_csv.status_code == 409 and r_locked_csv.json()["error"]["code"] == "file_locked"
    assert not csv_path.with_name(csv_path.name + ".gochamazevox-tmp").exists()


def test_export_google_spreadsheet_creates_and_connects(tmp_path: Path) -> None:
    """E-3, E-4, E-6: Google Sheets export creates a new spreadsheet via fake API and connects it."""
    created_calls: list[dict[str, Any]] = []
    sheet_values: list[list[Any]] = []
    created_id = "1NewSheetIdForExportTest12345"

    def handle(request: httpx.Request) -> httpx.Response:
        path = unquote(request.url.path)
        body = json.loads(request.content or b"{}") if request.content else {}
        if request.method == "POST" and path.endswith("/v4/spreadsheets"):
            created_calls.append(body)
            tab = body["sheets"][0]["properties"]["title"]
            return httpx.Response(200, json={
                "spreadsheetId": created_id,
                "spreadsheetUrl": f"https://docs.google.com/spreadsheets/d/{created_id}/edit#gid=0",
                "properties": {"title": body["properties"]["title"]},
                "sheets": [{"properties": {"sheetId": 0, "title": tab}}],
            })
        if request.method == "POST" and path.endswith("values:batchUpdate"):
            assert body["valueInputOption"] == "RAW"
            sheet_values.clear()
            sheet_values.extend(body["data"][0]["values"])
            return httpx.Response(200, json={})
        if request.method == "GET" and path.endswith(created_id):
            return httpx.Response(200, json={
                "properties": {"title": "朝の公園"},
                "sheets": [{"properties": {"sheetId": 0, "title": "台本", "index": 0, "gridProperties": {"rowCount": 1000, "columnCount": 26}}}],
            })
        if request.method == "GET" and "/values/" in path:
            return httpx.Response(200, json={"values": sheet_values})
        return httpx.Response(404)

    transport = httpx.MockTransport(handle)
    app = create_app(
        tmp_path / "data",
        dist_dir=tmp_path / "nodist",
        google_api=lambda: GoogleSheets(lambda write: "fake-write-token", transport=transport),
    )
    with TestClient(app, base_url="http://127.0.0.1:8766") as client:
        project_id, _ = _setup_rich_project(client, tmp_path)
        r = client.post(
            f"/api/v1/projects/{project_id}/script/export",
            json={"format": "google", "title": "朝の公園", "connect_as_source": True},
        )
        assert r.status_code == 200, r.text
        res = r.json()
        assert res["spreadsheet_id"] == created_id and res["tab_name"] == "台本" and res["connected"] is True
        assert created_calls[0]["properties"]["title"] == "朝の公園"
        assert "参照音声グループ" in sheet_values[0]
        assert sheet_values[1][0] == "0001" and sheet_values[1][5] == "=おはよう！"
        # Connected and synced immediately.
        lines = client.get(f"/api/v1/projects/{project_id}/lines").json()["lines"]
        assert all(l["unsynced"] == [] for l in lines)
        wb = client.post(f"/api/v1/projects/{project_id}/writeback/preview", json={"reorder_rows": False}).json()
        assert wb["nothing_to_write"] is True


def test_export_english_language_headers(client: TestClient, tmp_path: Path) -> None:
    """E-6: English UI exports 'Reference audio group', 'Script' sheet, and 'skip'."""
    client.patch("/api/v1/settings", json={"language": "en"})
    project_id, _ = _setup_rich_project(client, tmp_path)
    out = tmp_path / "script_en.xlsx"
    r = client.post(f"/api/v1/projects/{project_id}/script/export", json={"format": "xlsx", "path": str(out)})
    assert r.status_code == 200, r.text
    wb = openpyxl.load_workbook(out)
    assert wb.sheetnames == ["Script"]
    ws = wb["Script"]
    header = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    assert "Reference audio group" in header and "Reference set" not in header
    assert ws.cell(3, 3).value == "skip"
    wb.close()


def test_generation_records_line_detail_and_old_takes_have_none(tmp_path: Path) -> None:
    """Y-3: new takes store pre-dictionary line_detail in conditions_json; old takes expose line_detail=None."""
    app = create_app(
        tmp_path / "data",
        dist_dir=tmp_path / "no-dist",
        worker_command=lambda _settings: fake_worker_command(),
    )
    with TestClient(app, base_url="http://127.0.0.1:8766") as client:
        client.patch("/api/v1/settings", json={"model_normal_path": "Z:/gochamazevox-test-fixtures/model.safetensors"})
        c = _c(client)
        with c.db.transaction() as conn:
            project = repo.create_project(conn, "Y3試験")
            char = repo.create_character(conn, "akari", "あかり", voice_mode="reference")
            ref_set_id = repo.add_ref_set(conn, char["id"], "ふだん用", is_default=True)
            clip_rel = "characters/akari/refs/a.wav"
            clip_path = c.paths.data_dir / clip_rel
            clip_path.parent.mkdir(parents=True, exist_ok=True)
            clip_path.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")
            repo.add_ref_clip(conn, ref_set_id, clip_rel, "0" * 64, "a.wav")
            line = repo.create_line(
                conn, project["id"], source_id_text="1", order_value=10,
                speaker="あかり", text="元のセリフ", reading="読み上げの元の文",
                ref_set_name="ふだん用", style_caption="ささやく", voice_caption="声質メモ",
                speed=1.1, seed=777, cfg_override_json=dumps_json({"text": 4.5, "style": 6.0}),
            )
            # Also insert an older take without line_detail in conditions_json.
            old_take_id = new_id()
            old_conditions = {
                "model": {"kind": "normal"},
                "request": {
                    "text": "辞書後の文",
                    "style_caption": "古い演技",
                    "voice_caption": "古い声質",
                    "cfg_scale_text": 3.0,
                    "cfg_scale_speaker": 5.0,
                    "cfg_scale_voice": 3.0,
                    "cfg_scale_style": 6.5,
                    "cfg_scale_tag": 5.0,
                },
                "voice": {"mode": "reference", "ref_set": "ふだん用"},
                "speed": 0.9,
            }
            conn.execute(
                "INSERT INTO takes (id, line_id, take_no, file_rel_path, duration_sec, sample_rate, seed, base_seed, "
                "candidate_index, fingerprint, fingerprint_parts_json, conditions_json, created_at) "
                "VALUES (?, ?, 1, 'projects/old/takes/t001.wav', 1.2, 48000, 111, 111, 0, 'oldfp', '{}', ?, ?)",
                (old_take_id, line["id"], dumps_json(old_conditions), utc_now_iso()),
            )

        res = client.post(
            "/api/v1/generation/jobs",
            json={"project_id": project["id"], "line_ids": [line["id"]], "count": 1},
        )
        assert res.status_code == 200, res.text
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            takes = client.get(f"/api/v1/lines/{line['id']}/takes").json()
            if len(takes) >= 2:
                break
            time.sleep(0.05)
        takes = client.get(f"/api/v1/lines/{line['id']}/takes").json()
        assert len(takes) == 2

        by_no = {t["take_no"]: t for t in takes}
        # New take (take_no=2) has line_detail with all 7 line detail fields.
        detail = by_no[2]["conditions"]["line_detail"]
        assert detail == {
            "reading": "読み上げの元の文",
            "style_caption": "ささやく",
            "ref_set_name": "ふだん用",
            "voice_caption": "声質メモ",
            "speed": 1.1,
            "seed": 777,
            "cfg_override": {"text": 4.5, "style": 6.0},
        }
        # Also verify raw conditions_json in DB persisted it.
        with c.db.readonly() as conn:
            raw_cond = loads_json(
                conn.execute("SELECT conditions_json FROM takes WHERE id = ?", (by_no[2]["id"],)).fetchone()[0],
                {},
            )
            assert raw_cond["line_detail"] == detail

        # Old take (take_no=1) has line_detail=None and exposes voice_caption/style/speed/cfg.
        assert by_no[1]["conditions"]["line_detail"] is None
        assert by_no[1]["conditions"]["style_caption"] == "古い演技"
        assert by_no[1]["conditions"]["voice_caption"] == "古い声質"
        assert by_no[1]["conditions"]["speed"] == 0.9
