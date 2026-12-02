"""Direct unit tests for tabular_import_service public functions and edge-case branches."""
from __future__ import annotations

import base64
from pathlib import Path

import pytest

from app.core.config import AppPaths
from app.db.database import Database
from app.db.migrations import run_migrations
from app.services import tabular_import_service as tis
from app.services.repository import StudioRepository


def _make_repo(tmp_path: Path) -> StudioRepository:
    repo_root = Path(__file__).resolve().parents[2]
    paths = AppPaths(repo_root=repo_root, user_data_dir=tmp_path / "ud")
    paths.ensure_directories()
    db = Database(paths.db_path)
    run_migrations(db)
    return StudioRepository(db=db, paths=paths)


def test_decode_parse_normalize_and_resolve_input_rows() -> None:
    # decode_csv_bytes explicit modes & invalid bytes replacement
    bom_bytes = "id,text\n0001,こんにちは".encode("utf-8-sig")
    assert tis.decode_csv_bytes(bom_bytes, encoding="utf-8-sig") == ("id,text\n0001,こんにちは", "utf-8-sig")
    assert tis.decode_csv_bytes(bom_bytes, encoding="utf-8") == ("id,text\n0001,こんにちは", "utf-8-sig")
    cp932_bytes = "id,text\n0001,能舞台".encode("cp932")
    assert tis.decode_csv_bytes(cp932_bytes, encoding="cp932") == ("id,text\n0001,能舞台", "cp932")
    bad_text, bad_enc = tis.decode_csv_bytes(b"\xff\xfe\x80\x81", encoding="auto")
    assert bad_enc == "utf-8"
    assert "\ufffd" in bad_text

    # parse_tabular_text explicit delimiter, trailing empty rows & ragged padding
    rows_tab, delim = tis.parse_tabular_text("\ufeffa\tb\n1\t2\t3\n\t\t\n", delimiter="tab")
    assert delim == "\t"
    assert rows_tab == [["a", "b", ""], ["1", "2", "3"]]

    rows_csv, delim2 = tis.parse_tabular_text("a,b\n1\n,\n", delimiter="comma")
    assert delim2 == ","
    assert rows_csv == [["a", "b"], ["1", ""]]

    # normalize_raw_rows with None & ragged rows
    assert tis.normalize_raw_rows([[None, 1], ["x", "y", "z"], [None, ""]]) == [
        ["", "1", ""],
        ["x", "y", "z"],
    ]

    # resolve_input_rows errors & base64 path
    with pytest.raises(ValueError, match="Base64"):
        tis.resolve_input_rows(file_content_base64="!!!not-base64!!!")
    with pytest.raises(ValueError, match="指定されていません"):
        tis.resolve_input_rows()

    b64 = base64.b64encode("id,text\n0001,テスト".encode()).decode("ascii")
    matrix, enc, d = tis.resolve_input_rows(file_content_base64=b64)
    assert enc == "utf-8"
    assert d == ","
    assert matrix == [["id", "text"], ["0001", "テスト"]]


def test_detect_format_and_mapping_headerless_preset_and_japanese_char_name() -> None:
    chars = [{"id": "c1", "slug": "speaker_a", "name": "キャラクターA"}]

    # Japanese character name prefix "<name>_<field>"
    fmt, mappings, headers = tis.detect_format_and_mapping(
        [["id", "本文", "キャラクターA_caption"], ["0001", "テスト", "明るく"]],
        chars,
    )
    assert fmt == "wide"
    assert headers == ["id", "本文", "キャラクターA_caption"]
    assert mappings[2]["target"] == "character_field"
    assert mappings[2]["character_slug"] == "speaker_a"
    assert mappings[2]["character_field"] == "caption"

    # Headerless positional defaults
    fmt_nh, mappings_nh, headers_nh = tis.detect_format_and_mapping(
        [["0001", "導入", "本文テスト"]],
        chars,
        format_type="wide",
        header_row_index=None,
    )
    assert fmt_nh == "wide"
    assert headers_nh == ["列1", "列2", "列3"]
    assert [m["target"] for m in mappings_nh] == ["text", "extra_metadata", "extra_metadata"]

    # Saved preset_mapping (header match + column_index fallback)
    preset_mapping = {
        "format_type": "wide",
        "column_mappings": [
            {"header": "カスタム本文", "column_index": 99, "target": "text"},
            {"header": "存在しない列", "column_index": 0, "target": "external_id"},
        ],
    }
    fmt_p, mappings_p, _ = tis.detect_format_and_mapping(
        [["番号", "カスタム本文"], ["0001", "プリセット適用"]],
        chars,
        preset_mapping=preset_mapping,
    )
    assert fmt_p == "wide"
    assert mappings_p[0]["target"] == "external_id"
    assert mappings_p[1]["target"] == "text"


def test_preview_validation_errors_default_chars_and_truncation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _make_repo(tmp_path)
    char = repo.create_character({"slug": "speaker_a", "name": "キャラクターA"})
    proj = repo.create_project({"name": "Validation Project"})

    # Missing text column
    p_no_text = tis.preview_tabular_import(
        repo, proj["id"], raw_text="id,category\n0001,導入"
    )
    assert p_no_text["can_commit"] is False
    assert any(e["code"] == "missing_text_column" for e in p_no_text["errors"])

    # Missing character column in long format
    p_no_char = tis.preview_tabular_import(
        repo, proj["id"], raw_text="id,text\n0001,テスト", format_type="long"
    )
    assert p_no_char["can_commit"] is False
    assert any(e["code"] == "missing_character_column" for e in p_no_char["errors"])

    # Empty text, invalid number, duplicate ID in same import
    p_errs = tis.preview_tabular_import(
        repo,
        proj["id"],
        raw_text="id,text,speaker_a_speed\n0001,,1.0\n0002,本文A,not_a_num\n0002,本文B,1.0",
    )
    codes = {e["code"] for e in p_errs["errors"]}
    warn_codes = {w["code"] for w in p_errs["warnings"]}
    assert {"empty_text", "invalid_number"}.issubset(codes)
    assert "duplicate_id_in_import" in warn_codes
    with pytest.raises(ValueError):
        tis.commit_tabular_import(
            repo,
            proj["id"],
            raw_text="id,text,speaker_a_speed\n0001,,1.0",
        )

    # default_character_ids fallback in wide mode + MAX_PREVIEW_ROWS truncation
    monkeypatch.setattr(tis, "MAX_PREVIEW_ROWS", 1)
    p_trunc = tis.preview_tabular_import(
        repo,
        proj["id"],
        raw_text="id,text\n0001,行1\n0002,行2",
        default_character_ids=[char["id"]],
    )
    assert p_trunc["can_commit"] is True
    assert p_trunc["preview_truncated"] is True
    assert len(p_trunc["preview_rows"]) == 1
    assert p_trunc["total_preview_rows"] == 2
    assert p_trunc["preview_rows"][0]["assignments"][0]["character_slug"] == "speaker_a"


def test_commit_preset_name_resolution_extra_dc_fields_and_empty_export_template(
    tmp_path: Path,
) -> None:
    repo = _make_repo(tmp_path)
    # Empty characters template falls back to default 3 slugs
    tpl = tis.build_csv_template(format_type="wide", characters=[])
    assert "speaker_a_caption" in tpl
    assert "speaker_b_caption" in tpl
    assert "speaker_c_caption" in tpl

    char = repo.create_character({"slug": "speaker_a", "name": "キャラクターA"})
    custom_preset = repo.create_preset(char["id"], {"name": "ナレーション用"})
    proj = repo.create_project({"name": "Commit & Export"})

    # Export empty project (0 dialogues / 0 assignments)
    wide_csv, wide_meta = tis.export_project_to_csv(repo, proj["id"], format_type="wide")
    assert wide_meta["row_count"] == 0
    assert "speaker_a_caption" in wide_csv

    # Commit with preset name, post_speed, output_filename in long format
    tsv = (
        "id\ttext\tcharacter_id\tpreset\tpost_speed\toutput_filename\n"
        "0001\tプリセット解決テスト\tspeaker_a\tナレーション用\t1.15\tcustom_out.wav"
    )
    res = tis.commit_tabular_import(repo, proj["id"], raw_text=tsv, format_type="long")
    assert res["created_dialogues"] == 1
    assert res["upserted_assignments"] == 1

    dlgs = repo.list_project_dialogues(proj["id"])
    dc = dlgs[0]["assignments"][0]
    assert dc["preset_id"] == custom_preset["id"]
    assert dc["post_speed"] == pytest.approx(1.15)
    assert dc["output_filename"] == "custom_out.wav"

    # Dialogue with 0 assignments exports cleanly in long mode too
    repo.create_dialogue(proj["id"], {"external_id": "0002", "text": "割当なし行", "character_ids": []})
    long_csv, long_meta = tis.export_project_to_csv(repo, proj["id"], format_type="long")
    assert long_meta["row_count"] == 2
    assert "割当なし行" in long_csv
