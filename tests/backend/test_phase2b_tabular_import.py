"""Tests for Phase 2B: unified CSV/TSV/Google Sheets import, mapping presets, CSV export, and SPA cache headers."""
from __future__ import annotations

import base64
import csv
import io
import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import AppPaths
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app
from app.services.google_sheets_service import parse_spreadsheet_url


def _make_client(tmp_path: Path) -> TestClient:
    paths = AppPaths(user_data_dir=tmp_path / "user-data")
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=False)
    return TestClient(app)


def _setup_project_and_chars(client: TestClient) -> tuple[dict, dict, dict, dict]:
    proj = client.post("/api/v1/projects", json={"name": "Phase2Bテスト"}).json()
    c_sp_a = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
    c_sp_b = client.post("/api/v1/characters", json={"slug": "speaker_b", "name": "餅草キャラクターB"}).json()
    c_sp_c = client.post("/api/v1/characters", json={"slug": "speaker_c", "name": "苔椿キャラクターC"}).json()
    return proj, c_sp_a, c_sp_b, c_sp_c


def test_wide_a_to_p_csv_cp932_embedded_newline_leading_zero_and_unknown_column_roundtrip(
    tmp_path: Path,
) -> None:
    """Verify CP932 CSV decoding, embedded newlines, leading-zero IDs, A-P auto-mapping, unknown column retention, and Wide CSV re-export."""
    with _make_client(tmp_path) as client:
        proj, _, _, _ = _setup_project_and_chars(client)

        headers = [
            "id",
            "category",
            "original_text",
            "text",
            "発言者",
            "speaker_a_caption（声の生成用のプロンプト）",
            "speaker_b_caption（声の生成用のプロンプト）",
            "speaker_c_caption（声の生成用のプロンプト）",
            "身体動作の演技指示（動画生成用のプロンプト）",
            "身体動作の演技指示（動画生成用のプロンプト）（日本語訳）",
            "I列の増補改訂版：LongCat-Video-Avatar 1.6用",
            "K列の日本語訳",
            "サブタイトル以下の表記の必要性",
            "引用元（作品名、話数・サブタイトル、引用箇所（時間・ページ等））",
            "参考情報",
            "各話のURL",
            "編集メモ列",
        ]
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\r\n")
        w.writerow(headers)
        w.writerow(
            [
                "0001",
                "導入",
                "原文テキスト",
                "一行目です。\n二行目も「引用符」付き！",
                "主人公",
                "明るく元気な声で",
                "",
                "優しく微笑みながら",
                "Smile warmly and nod",
                "温かく微笑んで頷く",
                "Extended motion prompt",
                "増補日本語訳",
                "必要",
                "作品A 第1話 01:23",
                "参考ノート1",
                "https://example.invalid/ep1",
                "未知列の値A",
            ]
        )
        w.writerow(
            [
                "0002",
                "解説",
                "",
                "先頭ゼロのIDが保持されます。",
                "ナレーター",
                "",
                "落ち着いた低めのトーン",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "未知列の値B",
            ]
        )
        cp932_bytes = buf.getvalue().encode("cp932")
        b64 = base64.b64encode(cp932_bytes).decode("ascii")

        # 1. Preview
        prev = client.post(
            f"/api/v1/projects/{proj['id']}/import/preview",
            json={"file_content_base64": b64, "encoding": "auto"},
        )
        assert prev.status_code == 200
        pb = prev.json()
        assert pb["detected_encoding"] == "cp932"
        assert pb["format_type"] == "wide"
        assert pb["can_commit"] is True
        assert pb["summary"]["create_count"] == 2
        assert pb["summary"]["assignment_count"] == 3  # row1: speaker_a+speaker_c, row2: speaker_b
        assert pb["preview_rows"][0]["external_id"] == "0001"
        assert "\n" in pb["preview_rows"][0]["text"]
        assert "編集メモ列" in pb["preview_rows"][0]["extra_metadata_keys"]

        # 2. Commit
        commit = client.post(
            f"/api/v1/projects/{proj['id']}/import/commit",
            json={
                "file_content_base64": b64,
                "encoding": "auto",
                "source_meta": {"source_type": "csv", "source_identifier": "test_cp932.csv"},
            },
        )
        assert commit.status_code == 201
        cb = commit.json()
        assert cb["created_dialogues"] == 2
        assert cb["upserted_assignments"] == 3
        assert cb["auto_generation_started"] is False

        # Ensure NO generation jobs were enqueued automatically
        jobs = client.get("/api/v1/jobs").json()["jobs"]
        assert len(jobs) == 0

        # Verify persisted fields in DB
        dlgs = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        assert len(dlgs) == 2
        d1 = dlgs[0]
        assert d1["external_id"] == "0001"
        assert d1["original_speaker"] == "主人公"
        assert d1["motion_prompt"] == "Smile warmly and nod"
        assert d1["extended_motion_prompt_ja"] == "増補日本語訳"
        assert d1["source"] == "作品A 第1話 01:23"
        assert d1["source_url"] == "https://example.invalid/ep1"
        assert d1["extra_metadata"] == {"編集メモ列": "未知列の値A"}
        assert {a["character_slug"] for a in d1["assignments"]} == {"speaker_a", "speaker_c"}

        # 3. Export Wide CSV and verify unknown column + leading zero + newline preserved
        exp = client.post(
            f"/api/v1/projects/{proj['id']}/export-csv",
            json={"format_type": "wide", "use_native_dialog": False},
        )
        assert exp.status_code == 200
        eb = exp.json()
        assert eb["row_count"] == 2
        assert "編集メモ列" in eb["extra_columns"]
        csv_text = eb["csv_content"]
        assert csv_text.startswith("\ufeff")
        parsed_rows = list(csv.reader(io.StringIO(csv_text[1:], newline="")))
        assert parsed_rows[0][-1] == "編集メモ列"
        assert parsed_rows[1][0] == "0001"
        assert "\n" in parsed_rows[1][3]
        assert parsed_rows[1][-1] == "未知列の値A"


def test_long_format_tsv_conflict_warnings_and_long_csv_export(tmp_path: Path) -> None:
    """Verify Long format TSV paste, multi-character grouping, text conflict warnings, and Long CSV export."""
    with _make_client(tmp_path) as client:
        proj, _, _, _ = _setup_project_and_chars(client)
        tsv = (
            "id\tcharacter_id\ttext\tcaption\tspeed\tカスタム列\n"
            "0010\tspeaker_a\t共通セリフです\t明るく\t1.1\tメモ1\n"
            "0010\tspeaker_c\t別テキストで競合\t落ち着いて\t0.95\tメモ1\n"
            "0010\tspeaker_a\t共通セリフです\t上書きキャプション\t1.2\tメモ1\n"
        )
        prev = client.post(
            f"/api/v1/projects/{proj['id']}/import/preview",
            json={"raw_text": tsv, "delimiter": "tsv"},
        )
        assert prev.status_code == 200
        pb = prev.json()
        assert pb["format_type"] == "long"
        assert pb["summary"]["create_count"] == 1
        assert pb["summary"]["assignment_count"] == 2  # speaker_a + speaker_c
        warn_codes = {w["code"] for w in pb["warnings"]}
        assert "long_text_conflict" in warn_codes
        assert "duplicate_character_in_dialogue" in warn_codes

        commit = client.post(
            f"/api/v1/projects/{proj['id']}/import/commit",
            json={"raw_text": tsv, "delimiter": "tsv"},
        )
        assert commit.status_code == 201
        dlgs = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        assert len(dlgs) == 1
        assert dlgs[0]["text"] == "共通セリフです"
        by_slug = {a["character_slug"]: a for a in dlgs[0]["assignments"]}
        assert by_slug["speaker_a"]["caption"] == "上書きキャプション"
        assert by_slug["speaker_a"]["speed"] == 1.2
        assert by_slug["speaker_c"]["caption"] == "落ち着いて"

        exp = client.post(
            f"/api/v1/projects/{proj['id']}/export-csv",
            json={"format_type": "long", "use_native_dialog": False},
        )
        assert exp.status_code == 200
        eb = exp.json()
        assert eb["row_count"] == 2
        assert "カスタム列" in eb["extra_columns"]


def test_duplicate_policies_and_unknown_character_actions(tmp_path: Path) -> None:
    """Verify skip_existing, update_existing, append_new, and unknown character map/create/ignore."""
    with _make_client(tmp_path) as client:
        proj, c_sp_a, _, _ = _setup_project_and_chars(client)
        # Initial dialogue with external_id=0001
        initial_csv = "id,text,speaker_a_caption,mystery_caption,skipme_caption\n0001,最初の本文,元気,未知プロンプト,無視対象\n"

        # Preview should report mystery and skipme as unknown characters
        prev = client.post(
            f"/api/v1/projects/{proj['id']}/import/preview",
            json={"raw_text": initial_csv},
        ).json()
        unknown_refs = {u["ref"] for u in prev["unknown_characters"]}
        assert unknown_refs == {"mystery", "skipme"}

        # Commit with create_new for mystery and ignore for skipme
        c1 = client.post(
            f"/api/v1/projects/{proj['id']}/import/commit",
            json={
                "raw_text": initial_csv,
                "unknown_character_actions": {
                    "mystery": {"action": "create_new", "slug": "mystery", "name": "新キャラ"},
                    "skipme": {"action": "ignore"},
                },
            },
        )
        assert c1.status_code == 201
        assert c1.json()["created_characters"] == ["mystery"]

        # Re-import with updated text & mapped unknown char 'alias_speaker_a' -> existing speaker_a
        second_csv = "id,text,alias_speaker_a_caption\n0001,更新後の本文,しっとり\n"

        # Policy 1: skip_existing
        r_skip = client.post(
            f"/api/v1/projects/{proj['id']}/import/commit",
            json={
                "raw_text": second_csv,
                "duplicate_policy": "skip_existing",
                "unknown_character_actions": {
                    "alias_speaker_a": {"action": "map_existing", "character_id": c_sp_a["id"]}
                },
            },
        ).json()
        assert r_skip["skipped_dialogues"] == 1
        assert r_skip["updated_dialogues"] == 0

        # Policy 2: update_existing (updates dialogue + speaker_a caption, keeps mystery assignment!)
        r_upd = client.post(
            f"/api/v1/projects/{proj['id']}/import/commit",
            json={
                "raw_text": second_csv,
                "duplicate_policy": "update_existing",
                "unknown_character_actions": {
                    "alias_speaker_a": {"action": "map_existing", "character_id": c_sp_a["id"]}
                },
            },
        ).json()
        assert r_upd["updated_dialogues"] == 1
        dlgs = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        assert len(dlgs) == 1
        assert dlgs[0]["text"] == "更新後の本文"
        by_slug = {a["character_slug"]: a for a in dlgs[0]["assignments"]}
        assert by_slug["speaker_a"]["caption"] == "しっとり"
        assert "mystery" in by_slug  # untouched existing assignment preserved!

        # Policy 3: append_new
        r_app = client.post(
            f"/api/v1/projects/{proj['id']}/import/commit",
            json={
                "raw_text": second_csv,
                "duplicate_policy": "append_new",
                "unknown_character_actions": {
                    "alias_speaker_a": {"action": "map_existing", "character_id": c_sp_a["id"]}
                },
            },
        ).json()
        assert r_app["created_dialogues"] == 1
        assert len(client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()) == 2


def test_import_mapping_presets_crud_and_csv_templates(tmp_path: Path) -> None:
    """Verify builtin + custom mapping presets CRUD and UTF-8 BOM CSV template downloads."""
    with _make_client(tmp_path) as client:
        _setup_project_and_chars(client)
        # Builtin presets exist
        initial = client.get("/api/v1/import-mappings").json()
        assert any(p["id"] == "builtin_google_sheet_a_to_p" and p["is_builtin"] for p in initial)
        assert any(p["id"] == "builtin_standard_long" and p["is_builtin"] for p in initial)

        # Cannot delete builtin
        assert client.delete("/api/v1/import-mappings/builtin_google_sheet_a_to_p").status_code == 400

        # Create & delete custom preset
        created = client.post(
            "/api/v1/import-mappings",
            json={
                "name": "カスタム横持ち",
                "format_type": "wide",
                "mapping": {
                    "header_row_index": 0,
                    "column_mappings": [{"column_index": 0, "header": "台本", "target": "text"}],
                },
            },
        )
        assert created.status_code == 201
        cid = created.json()["id"]
        listed = client.get("/api/v1/import-mappings").json()
        assert any(p["id"] == cid for p in listed)
        assert client.delete(f"/api/v1/import-mappings/{cid}").status_code == 200

        # CSV templates
        for fmt in ("wide", "long"):
            tpl = client.get(f"/api/v1/import/csv-template?format={fmt}")
            assert tpl.status_code == 200
            assert tpl.content.startswith(b"\xef\xbb\xbf")
            assert "0001" in tpl.text


def test_google_sheets_url_parsing_mocked_inspect_fetch_and_oauth_isolation(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify URL/gid parsing, mocked read-only inspect/fetch + import_sources, and OAuth non-leakage in settings export."""
    sid, gid = parse_spreadsheet_url(
        "https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz123456/edit?usp=sharing#gid=987654"
    )
    assert sid == "1AbCdEfGhIjKlMnOpQrStUvWxYz123456"
    assert gid == 987654

    with _make_client(tmp_path) as client:
        proj, _, _, _ = _setup_project_and_chars(client)
        gs_service = client.app.state.studio.google_sheets

        # Save a dummy client_secret.json outside Git (inside tmp user-data/config/google_oauth)
        dummy_secret = tmp_path / "dummy_client_secret.json"
        dummy_secret.write_text(
            json.dumps(
                {
                    "installed": {
                        "client_id": "test-client-id.apps.googleusercontent.com",
                        "client_secret": "SUPER_SECRET_VALUE_DO_NOT_LEAK",
                        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                        "token_uri": "https://oauth2.googleapis.com/token",
                    }
                }
            ),
            encoding="utf-8",
        )
        reg = client.post(
            "/api/v1/integrations/google-sheets/credentials",
            json={"file_path": str(dummy_secret), "use_native_dialog": False},
        )
        assert reg.status_code == 200
        assert reg.json()["status"]["has_client_secret"] is True
        assert reg.json()["status"]["readonly_only"] is True
        assert "SUPER_SECRET_VALUE_DO_NOT_LEAK" not in reg.text

        # Settings export MUST NOT contain client_secret or OAuth token
        exported_settings = client.get("/api/v1/system/settings/export").text
        assert "SUPER_SECRET_VALUE_DO_NOT_LEAK" not in exported_settings
        assert "google_oauth" not in exported_settings

        # Mock _sheets_get so no real network call occurs
        def _fake_sheets_get(url: str, params: dict[str, str]):
            if "/values/" in url:
                return {
                    "range": "'台本シート'!A1:F3",
                    "values": [
                        ["id", "category", "text", "speaker_a_caption（声の生成用のプロンプト）"],
                        ["0100", "OP", "シートから取り込んだセリフです！", "明るくハキハキと"],
                    ],
                }
            return {
                "spreadsheetId": sid,
                "properties": {"title": "テスト台本スプレッドシート"},
                "sheets": [
                    {"properties": {"sheetId": 0, "title": "表紙", "index": 0, "gridProperties": {"rowCount": 20, "columnCount": 5}}},
                    {"properties": {"sheetId": 987654, "title": "台本シート", "index": 1, "gridProperties": {"rowCount": 100, "columnCount": 16}}},
                ],
            }

        monkeypatch.setattr(gs_service, "_sheets_get", _fake_sheets_get)

        insp = client.post(
            "/api/v1/integrations/google-sheets/inspect",
            json={
                "url_or_id": f"https://docs.google.com/spreadsheets/d/{sid}/edit#gid=987654"
            },
        )
        assert insp.status_code == 200
        ib = insp.json()
        assert ib["title"] == "テスト台本スプレッドシート"
        assert ib["default_sheet_name"] == "台本シート"
        assert ib["default_sheet_gid"] == 987654

        fetched = client.post(
            "/api/v1/integrations/google-sheets/fetch",
            json={
                "url_or_id": sid,
                "sheet_name": "台本シート",
                "cell_range": "A1:P50",
                "project_id": proj["id"],
            },
        )
        assert fetched.status_code == 200
        fb = fetched.json()
        assert fb["row_count"] == 2

        # History recorded in import_sources
        sources = client.get(f"/api/v1/projects/{proj['id']}/import-sources").json()
        assert len(sources) == 1
        assert sources[0]["source_type"] == "google_sheets"
        assert sources[0]["sheet_name"] == "台本シート"

        # Feed fetched rows straight into common commit endpoint
        committed = client.post(
            f"/api/v1/projects/{proj['id']}/import/commit",
            json={"rows": fb["rows"]},
        )
        assert committed.status_code == 201
        assert committed.json()["created_dialogues"] == 1


def test_spa_index_html_cache_control_header(tmp_path: Path) -> None:
    """Verify SPA index.html always sends Cache-Control: no-cache, no-store, must-revalidate."""
    fake_repo = tmp_path / "repo"
    dist_dir = fake_repo / "frontend" / "dist"
    dist_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<!doctype html><html><body>ok</body></html>", encoding="utf-8")

    paths = AppPaths(repo_root=fake_repo, user_data_dir=tmp_path / "user-data")
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=False)
    with TestClient(app) as client:
        resp = client.get("/")
        assert resp.status_code == 200
        cc = resp.headers.get("cache-control", "")
        assert "no-cache" in cc
        assert "no-store" in cc


def test_export_csv_native_dialog_has_no_double_crlf_blank_lines(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify native-dialog CSV export writes clean single CRLF with no blank rows between entries."""
    with _make_client(tmp_path) as client:
        proj, _, _, _ = _setup_project_and_chars(client)
        client.post(
            f"/api/v1/projects/{proj['id']}/import/commit",
            json={
                "raw_text": "id,text,speaker_a_caption\n0001,こんにちは,明るく\n0002,おやすみ,静かに\n",
            },
        )
        for fmt in ("wide", "long"):
            dest_file = tmp_path / f"exported_{fmt}.csv"
            monkeypatch.setattr(
                "app.api.routes.open_native_picker",
                lambda _dest=dest_file, **_kw: {"cancelled": False, "paths": [str(_dest)]},
            )
            res = client.post(
                f"/api/v1/projects/{proj['id']}/export-csv",
                json={"format_type": fmt, "use_native_dialog": True},
            )
            assert res.status_code == 200
            assert dest_file.is_file()
            raw_bytes = dest_file.read_bytes()
            assert raw_bytes.startswith(b"\xef\xbb\xbf")
            assert b"\r\r\n" not in raw_bytes
            parsed = list(csv.reader(io.StringIO(raw_bytes.decode("utf-8-sig"), newline="")))
            assert len(parsed) == 3  # header + 2 rows, zero blank rows


def test_numeric_external_id_zero_padding_duplicate_matching(tmp_path: Path) -> None:
    """Verify pure-digit IDs like '0001' and '1' match as duplicates while preserving existing zero padding."""
    with _make_client(tmp_path) as client:
        proj, _, _, _ = _setup_project_and_chars(client)
        client.post(
            f"/api/v1/projects/{proj['id']}/import/commit",
            json={
                "raw_text": "id,text,speaker_a_caption\n0001,初期テキスト1,元気\n0002,初期テキスト2,優しめ\nA001,英字ID,普通\n",
            },
        )

        # Spreadsheet-copied TSV where '0001' became '1', '0002' became '2', and 'A1' != 'A001'
        tsv = "id\ttext\tspeaker_a_caption\n1\t更新テキスト1\tしっとり\n2\t更新テキスト2\tゆっくり\nA1\t別英字ID\t高め\n"

        # 1. skip_existing -> '1' and '2' skipped, 'A1' created
        r_skip = client.post(
            f"/api/v1/projects/{proj['id']}/import/commit",
            json={"raw_text": tsv, "delimiter": "tsv", "duplicate_policy": "skip_existing"},
        )
        assert r_skip.status_code == 201
        sb = r_skip.json()
        assert sb["skipped_dialogues"] == 2
        assert sb["created_dialogues"] == 1

        # 2. update_existing -> '1' and '2' update existing '0001' and '0002' WITHOUT losing zero padding
        r_upd = client.post(
            f"/api/v1/projects/{proj['id']}/import/commit",
            json={"raw_text": tsv, "delimiter": "tsv", "duplicate_policy": "update_existing"},
        )
        assert r_upd.status_code == 201
        assert r_upd.json()["updated_dialogues"] == 3
        dlgs = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        by_ext = {d["external_id"]: d for d in dlgs}
        assert "0001" in by_ext
        assert "1" not in by_ext
        assert by_ext["0001"]["text"] == "更新テキスト1"
        assert by_ext["0002"]["text"] == "更新テキスト2"
        assert "A001" in by_ext and "A1" in by_ext


def test_preview_returns_all_rows_beyond_50(tmp_path: Path) -> None:
    """Verify validation preview returns all rows (e.g. 130 rows) instead of truncating at 50."""
    with _make_client(tmp_path) as client:
        proj, _, _, _ = _setup_project_and_chars(client)
        lines = ["id,text,speaker_a_caption"] + [f"{i:04d},セリフ{i},元気" for i in range(1, 131)]
        prev = client.post(
            f"/api/v1/projects/{proj['id']}/import/preview",
            json={"raw_text": "\n".join(lines)},
        )
        assert prev.status_code == 200
        pb = prev.json()
        assert len(pb["preview_rows"]) == 130
        assert pb["total_preview_rows"] == 130
        assert pb["preview_truncated"] is False


def test_numeric_external_id_zero_pad_formatting_option(tmp_path: Path) -> None:
    """Verify pure-digit IDs default to 4-digit zero-padding (5 -> 0005) while preserving 5+ digits and alphanumeric IDs."""
    with _make_client(tmp_path) as client:
        proj, _, _, _ = _setup_project_and_chars(client)
        csv_data = "id,text,speaker_a_caption\n5,五番目,元気\n125,百二十五番目,優しめ\n10000,五桁ID,普通\nA1,英字ID,高め\n"

        # Default (zero_pad_numeric_ids=True)
        prev = client.post(
            f"/api/v1/projects/{proj['id']}/import/preview",
            json={"raw_text": csv_data},
        ).json()
        assert [r["external_id"] for r in prev["preview_rows"]] == ["0005", "0125", "10000", "A1"]

        client.post(
            f"/api/v1/projects/{proj['id']}/import/commit",
            json={"raw_text": csv_data},
        )
        dlgs = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        assert [d["external_id"] for d in dlgs] == ["0005", "0125", "10000", "A1"]

        # Explicit zero_pad_numeric_ids=False keeps raw '7'
        prev_raw = client.post(
            f"/api/v1/projects/{proj['id']}/import/preview",
            json={"raw_text": "id,text,speaker_a_caption\n7,そのまま,元気\n", "zero_pad_numeric_ids": False},
        ).json()
        assert prev_raw["preview_rows"][0]["external_id"] == "7"
