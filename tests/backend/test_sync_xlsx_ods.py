from __future__ import annotations

import zipfile
from pathlib import Path

import openpyxl
from fastapi.testclient import TestClient
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Font, PatternFill
from test_sync_csv import HEADER, ROWS, c, connect, do_import, do_writeback, edit_line, lines_by_id

from app.services import repo

YELLOW = "FFFFF2CC"
BLUE = "FFDDEBF7"


def make_xlsx(path: Path) -> None:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "第1話"
    workbook.create_sheet("古い版")
    sheet.append(HEADER)
    for row in ROWS:
        sheet.append([int(v) if v.isdigit() else (float(v) if v.replace(".", "", 1).isdigit() else v) for v in row])
    sheet["I4"] = '="驚いて"&"、テンポよく"'  # a formula in the delivery column of ID 3
    for col in range(1, len(HEADER) + 1):
        sheet.cell(3, col).fill = PatternFill("solid", fgColor=YELLOW)  # ID 2's row is yellow
        sheet.cell(1, col).font = Font(bold=True)
        sheet.cell(1, col).fill = PatternFill("solid", fgColor=BLUE)
    sheet.column_dimensions["F"].width = 42
    sheet.row_dimensions[3].height = 30
    sheet.conditional_formatting.add("J2:J100", CellIsRule(operator="greaterThan", formula=["1"], fill=PatternFill("solid", fgColor="FFFFC7CE")))
    workbook.save(path)


def test_xlsx_import_and_writeback_keep_formatting(client: TestClient, tmp_path: Path) -> None:
    path = tmp_path / "台本.xlsx"
    make_xlsx(path)
    tabs = client.post("/api/v1/sources/inspect", json={"kind": "xlsx", "locator": str(path)}).json()["tabs"]
    assert [t["name"] for t in tabs] == ["第1話", "古い版"]
    project_id = connect(client, path, kind="xlsx", tab="第1話")
    preview, _ = do_import(client, project_id)
    lines = lines_by_id(client, project_id)
    assert set(lines) == {"1", "2", "3", "4"}  # numbers stored as numbers are read as "1", not "1.0"
    # A file saved by openpyxl has no cached formula values (Excel would store "驚いて、テンポよく").
    assert lines["2"]["speed"] == 0.9 and lines["3"]["style_caption"] == ""
    edit_line(client, lines["2"]["id"], text="ねえねえ")
    edit_line(client, lines["4"]["id"], order_value=45, order_text="45")
    edit_line(client, lines["3"]["id"], style_caption="アプリで直した")  # formula cell: not written
    edit_line(client, lines["1"]["id"], reading="=1+1")
    with c(client).db.transaction() as conn:
        repo.create_line(conn, project_id, source_id_text="5", order_value=25, speaker="うき", text="足した", origin="app")
    preview, applied = do_writeback(client, project_id)
    assert [(u["id"], u["key"]) for u in preview["unwritable"]] == [("3", "style_caption")]
    assert preview["reorder"]["guide"] == "excel_sort_by_order"
    backup = Path(applied["backup"])
    assert backup.is_file() and backup.parent.name == "source-backups" and ".backup-" in backup.name
    workbook = openpyxl.load_workbook(path)
    sheet = workbook["第1話"]
    assert sheet["F3"].value == "ねえねえ" and sheet["B5"].value == 45
    assert sheet["G2"].value == "=1+1" and sheet["G2"].data_type == "s"  # text, not a formula
    assert sheet["I4"].value == '="驚いて"&"、テンポよく"'  # formula kept
    assert sheet["F3"].fill.fgColor.rgb == YELLOW and sheet.row_dimensions[3].height == 30  # formatting kept
    assert sheet.column_dimensions["F"].width == 42 and sheet["A1"].font.bold
    assert len(sheet.conditional_formatting) == 1
    assert [sheet.cell(6, i).value for i in range(1, 7)] == [5, 25, None, "うき", None, "足した"]
    assert sheet["A6"].fill.fgColor.rgb == YELLOW  # copied from the row before it in script order (ID 2, order 20)
    assert workbook.sheetnames == ["第1話", "古い版"]
    assert not list(tmp_path.glob("~gochamazevox-*"))  # the temporary file is gone


def test_xlsx_open_in_excel_is_refused(client: TestClient, tmp_path: Path) -> None:
    path = tmp_path / "open.xlsx"
    make_xlsx(path)
    project_id = connect(client, path, kind="xlsx", tab="第1話")
    do_import(client, project_id)
    edit_line(client, lines_by_id(client, project_id)["1"]["id"], text="x")
    lock = tmp_path / "~$open.xlsx"
    lock.write_bytes(b"lock")
    preview = client.post(f"/api/v1/projects/{project_id}/writeback/preview", json={}).json()
    assert "source_open_in_excel" in preview["warnings"]
    r = client.post(f"/api/v1/projects/{project_id}/writeback/apply", json={"preview_id": preview["preview_id"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "source_open_in_excel"
    assert not list((c(client).paths.projects_dir).rglob("*.backup-*"))  # no backup, nothing written
    lock.unlink()
    preview = client.post(f"/api/v1/projects/{project_id}/writeback/preview", json={}).json()
    assert client.post(f"/api/v1/projects/{project_id}/writeback/apply", json={"preview_id": preview["preview_id"]}).status_code == 200


ODS_CONTENT = """<?xml version="1.0" encoding="UTF-8"?>
<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
 xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" office:version="1.3">
<office:body><office:spreadsheet>
<table:table table:name="第1話">
<table:table-row>
 <table:table-cell office:value-type="string"><text:p>ID</text:p></table:table-cell>
 <table:table-cell office:value-type="string"><text:p>並び順</text:p></table:table-cell>
 <table:table-cell office:value-type="string"><text:p>話者</text:p></table:table-cell>
 <table:table-cell office:value-type="string"><text:p>セリフ</text:p></table:table-cell>
 <table:table-cell office:value-type="string"><text:p>メモ</text:p></table:table-cell>
</table:table-row>
<table:table-row>
 <table:table-cell office:value-type="float" office:value="1"><text:p>1</text:p></table:table-cell>
 <table:table-cell office:value-type="float" office:value="10"><text:p>10</text:p></table:table-cell>
 <table:table-cell office:value-type="string"><text:p>あかり</text:p></table:table-cell>
 <table:table-cell office:value-type="string"><text:p>一行目</text:p><text:p>二行目<text:s text:c="2"/>空白</text:p></table:table-cell>
 <table:table-cell table:number-columns-repeated="2"/>
</table:table-row>
<table:table-row table:number-rows-repeated="3"><table:table-cell table:number-columns-repeated="1024"/></table:table-row>
<table:table-row>
 <table:table-cell office:value-type="float" office:value="2" table:formula="of:=1+1"><text:p>2</text:p></table:table-cell>
 <table:table-cell office:value-type="float" office:value="20.5"><text:p>20.5</text:p></table:table-cell>
 <table:table-cell office:value-type="string"><text:p>うき</text:p></table:table-cell>
 <table:table-cell office:value-type="string"><text:p>ねえ</text:p></table:table-cell>
 <table:table-cell office:value-type="string"><text:p>引き継ぐ</text:p></table:table-cell>
</table:table-row>
<table:table-row table:number-rows-repeated="1048000"><table:table-cell table:number-columns-repeated="1024"/></table:table-row>
</table:table>
<table:table table:name="古い版"/>
</office:spreadsheet></office:body></office:document-content>"""


def test_ods_is_read_only(client: TestClient, tmp_path: Path) -> None:
    path = tmp_path / "台本.ods"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        archive.writestr("content.xml", ODS_CONTENT)
    tabs = client.post("/api/v1/sources/inspect", json={"kind": "ods", "locator": str(path)}).json()["tabs"]
    assert [t["name"] for t in tabs] == ["第1話", "古い版"]
    project_id = connect(client, path, kind="ods", tab="第1話")
    preview, _ = do_import(client, project_id)
    assert ("id_formula", 6) in {(i["code"], i["row"]) for i in preview["issues"]}  # empty rows keep the row numbers
    lines = lines_by_id(client, project_id)
    assert lines["1"]["text"] == "一行目\n二行目  空白" and lines["2"]["order_value"] == 20.5
    assert client.get(f"/api/v1/projects/{project_id}").json()["source"]["write_blocker"] == "ods_read_only"
    r = client.post(f"/api/v1/projects/{project_id}/writeback/preview", json={})
    assert r.status_code == 400 and r.json()["error"]["params"]["reason"] == "ods_read_only"  # decision 27-4
