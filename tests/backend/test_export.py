from __future__ import annotations

import csv
import json
import struct
import wave
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db.database import dumps_json
from app.domain.filenames import NameContext
from app.domain.pcm import PcmFormat, _convert
from app.domain.subtitles import caption_text, render_srt, timeline
from app.services import repo
from app.services.export_service import _audio_name
from app.services.script_export import _result_values
from app.services.take_files import insert_take


def test_subtitle_timing_and_text() -> None:
    assert timeline([2500, 500, 3000], 500) == [(0, 2500), (3000, 3500), (4000, 7000)]
    text = caption_text("[laugh]｜漢字《かんじ》\r\n<whisper>ここ</whisper>", "話者")
    assert render_srt([(0, 2501, text), (2500, 3000, "次"), (3000, 3200, "")], 2000) == (
        "1\r\n00:00:00,000 --> 00:00:01,251\r\n話者：漢字\r\nここ\r\n\r\n"
        "2\r\n00:00:01,251 --> 00:00:01,500\r\n次\r\n\r\n"
    ).encode()
    assert caption_text(" [laugh]\r\n<whisper></whisper>", "話者") == ""


def test_convert_samples_averages_channels_and_interpolates() -> None:
    stereo = struct.pack("<4h", 0, 200, 400, 600)
    assert _convert(stereo, PcmFormat(2, 2, 8000), PcmFormat(1, 2, 16000), 4) == struct.pack(
        "<4h", 100, 300, 500, 500,
    )
    assert _convert(struct.pack("<3h", -32768, 0, 32767), PcmFormat(1, 2, 8000), PcmFormat(2, 1, 8000), 3) == (
        b"\x00\x00\x80\x80\xff\xff"
    )


def test_audio_name_collision_and_path_budget(tmp_path: Path) -> None:
    used: set[str] = set()
    ctx = NameContext(datetime(2026, 12, 11), "p001", "作品", 10, "0009", "aki", 2, "", "", False, False, "長" * 60)
    name = _audio_name(tmp_path, "{order}_Test", ctx, used)
    again = _audio_name(tmp_path, "{order}_test", ctx, used)
    assert name == "0010_Test.wav"
    assert again == "0010_test_2.wav"
    long_folder = tmp_path / ("x" * (214 - len(str(tmp_path))))
    assert len(str(long_folder / _audio_name(long_folder, "{order}_{text:60}", ctx, used))) <= 240


def _add_take(conn, paths, project, line, *, channels: int = 1, rate: int = 48000, frames: int = 4800) -> Path:
    path = paths.projects_dir / project["folder_name"] / "takes" / f'{line["source_id_text"]}.wav'
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as output:
        output.setparams((channels, 2, rate, 0, "NONE", "not compressed"))
        output.writeframes(struct.pack("<h", 100) * channels * frames)
    take_id = insert_take(
        conn, line_id=line["id"], take_no=7, file_rel_path=path.relative_to(paths.data_dir).as_posix(),
        duration_sec=frames / rate, sample_rate=rate, seed=1, base_seed=1, candidate_index=0,
        fingerprint="before", fingerprint_parts={}, conditions={"voice": {"lora_sha256": "known"}}, job_id=None,
        created_at="2026-11-01T12:00:00+00:00", location="local", gpu_name=None, task_id=None,
    )
    conn.execute("UPDATE lines SET adopted_take_id = ? WHERE id = ?", (take_id, line["id"]))
    conn.execute("UPDATE takes SET rating = 5 WHERE id = ?", (take_id,))
    return path


@pytest.fixture
def export_setup(client: TestClient):
    c = client.app.state.container
    with c.db.transaction() as conn:
        project = repo.create_project(conn, "作品")
        speaker = repo.create_character(conn, "aki", "アキ")
        first = repo.create_line(
            conn, project["id"], source_id_text="0001", speaker="アキ", text="｜漢字《かんじ》\n[smile]つづき",
            order_value=10, passthrough_json=dumps_json([["シーン", "公園"], ["text", "衝突する列名"]]),
        )
        skipped = repo.create_line(conn, project["id"], source_id_text="SE", generate=0, order_value=20)
        unadopted = repo.create_line(conn, project["id"], source_id_text="0003", text="あとで録る", order_value=30)
        last = repo.create_line(
            conn, project["id"], source_id_text="0004", speaker="ナレーター", text="<soft>おしまい</soft>", order_value=40,
        )
        original = _add_take(conn, c.paths, project, first)
        _add_take(conn, c.paths, project, skipped)
        _add_take(conn, c.paths, project, last, channels=2, rate=24000, frames=1200)
        other = repo.create_project(conn, "別の作品")
    return {
        "container": c, "project": project, "speaker": speaker, "first": first, "last": last, "unadopted": unadopted,
        "other": other, "original": original, "url": f"/api/v1/projects/{project['id']}/exports/audio",
    }


def test_export_folder_manifest_audio_subtitles_and_writeback(client: TestClient, export_setup) -> None:
    url = export_setup["url"]
    c = export_setup["container"]
    original = export_setup["original"]
    original_bytes = original.read_bytes()
    c.settings.update({"export_filename_template": "{order}_{take}_{YYMMDD}_{character}{LoRA}_{scene_id}"})
    preview = client.post(url + "/preview", json={})
    assert preview.status_code == 200, preview.text
    assert preview.json()["audio_count"] == 2
    assert preview.json()["unadopted_count"] == 1
    assert preview.json()["stale_count"] == 2
    assert preview.json()["examples"][0] == "0001_take007_261101_aki_LoRA_公園.wav"
    assert not Path(preview.json()["folder"]).exists()

    response = client.post(url, json={"per_line_srt": True, "speaker_names": True})
    assert response.status_code == 200, response.text
    body = response.json()
    folder = Path(body["folder"])
    assert folder.parent == c.paths.exports_dir
    assert folder.name.startswith("作品_")
    assert body["audio_count"] == 2
    assert {f.name for f in folder.iterdir()} == set(body["files"])
    assert len(body["files"]) == 8
    data = json.loads((folder / "manifest.json").read_bytes())
    assert list(data)[0] == "format"
    assert data["format"] == 1
    assert data["gap_sec"] == 0.5
    first, unadopted, last = data["lines"]
    assert [r["line_id"] for r in data["lines"]] == ["0001", "0003", "0004"]
    assert last["speaker_id"] is None
    assert first["speaker_id"] == export_setup["speaker"]["slug"]
    assert first["rating"] == 5
    assert first["passthrough"] == {"シーン": "公園", "text": "衝突する列名"}
    assert (first["order"], last["order"]) == (1, 4)
    assert first["file"] == preview.json()["examples"][0]
    assert first["srt_file"] == Path(first["file"]).with_suffix(".srt").name
    assert unadopted["file"] == unadopted["srt_file"] == unadopted["combined_start_sec"] is None
    assert (first["combined_start_sec"], first["combined_end_sec"]) == (0, 0.1)
    assert (last["combined_start_sec"], last["combined_end_sec"]) == (0.6, 0.65)
    assert (folder / first["file"]).read_bytes() == original.read_bytes() == original_bytes
    assert (folder / first["srt_file"]).read_bytes() == (
        "1\r\n00:00:00,000 --> 00:00:00,100\r\nアキ：漢字\r\nつづき\r\n\r\n"
    ).encode()
    assert (folder / data["combined_srt"]).read_bytes().endswith(
        "2\r\n00:00:00,600 --> 00:00:00,650\r\nナレーター：おしまい\r\n\r\n".encode(),
    )
    with wave.open(str(folder / data["combined_wav"]), "rb") as combined:
        assert (combined.getframerate(), combined.getnchannels(), combined.getsampwidth()) == (48000, 1, 2)
        assert combined.getnframes() == 31200
        combined.setpos(4800)
        assert combined.readframes(24000) == bytes(48000)
        assert combined.readframes(2400) == struct.pack("<h", 100) * 2400
    with (folder / "manifest.csv").open(encoding="utf-8-sig", newline="") as csv_file:
        head, first_csv, empty_csv, last_csv = list(csv.reader(csv_file))
        assert head[-2:] == ["シーン", "text"]
        assert first_csv[-2:] == ["公園", "衝突する列名"]
        assert empty_csv[head.index("file")] == ""
        assert last_csv[head.index("combined_end_sec")] == "0.65"
    with c.db.readonly() as conn:
        saved = _result_values(conn, c.paths, [dict(conn.execute(
            "SELECT * FROM lines WHERE id = ?", (export_setup["first"]["id"],),
        ).fetchone())])
        assert saved[export_setup["first"]["id"]]["result_exported"] == str(folder / first["file"])


def test_selected_export_persists_options_per_project(client: TestClient, export_setup, tmp_path: Path) -> None:
    url = export_setup["url"]
    c = export_setup["container"]
    destination = tmp_path / "chosen"
    destination.mkdir()
    c.settings.update({"take_filename_template": "{take}_{text}", "export_filename_template": ""})
    options = {
        "scope": "selected", "line_ids": [export_setup["last"]["id"]],
        "folder": str(destination), "combined_srt": True, "combined_wav": False, "gap_sec": 0.25,
        "speaker_names": True, "per_line_srt": False,
    }
    response = client.post(url, json=options)
    assert response.status_code == 200, response.text
    folder = Path(response.json()["folder"])
    manifest = json.loads((folder / "manifest.json").read_bytes())
    assert folder.parent == destination
    assert manifest["combined_wav"] is None
    assert manifest["combined_srt"]
    assert manifest["lines"][0]["file"] == "0004_take007_おしまい.wav"
    assert manifest["lines"][0]["combined_end_sec"] == 0.05
    remembered = client.post(url + "/preview", json={}).json()["preferences"]
    assert remembered == {
        "audio_format": "wav",
        **{key: value for key, value in options.items() if key not in {"scope", "line_ids"}},
    }
    second = client.post(url, json=options)
    assert second.status_code == 200, second.text
    assert second.json()["folder"] != str(folder)
    other = client.post(f"/api/v1/projects/{export_setup['other']['id']}/exports/audio/preview", json={})
    assert other.json()["preferences"] == {
        "folder": "", "audio_format": "wav", "combined_srt": True, "combined_wav": True, "gap_sec": 0.5,
        "speaker_names": False, "per_line_srt": False,
    }


def test_invalid_destination_and_empty_selection(client: TestClient, export_setup) -> None:
    url = export_setup["url"]
    c = export_setup["container"]
    for path in ("relative", str(c.paths.projects_dir), str(c.paths.exports_dir / ".." / "exports")):
        response = client.post(url, json={"folder": path})
        assert response.json()["error"]["code"] == "export_path_invalid"
    response = client.post(url, json={"scope": "selected", "line_ids": [export_setup["unadopted"]["id"]]})
    assert response.json()["error"]["code"] == "export_no_audio"
    assert not list(c.paths.exports_dir.iterdir())


def test_failed_export_leaves_no_files_or_history(client: TestClient, export_setup, monkeypatch) -> None:
    from app.services import export_service

    def failed_copy(source, target):
        target.write(b"partial")
        raise OSError("disk full")

    monkeypatch.setattr(export_service.shutil, "copyfileobj", failed_copy)
    response = client.post(export_setup["url"], json={"per_line_srt": True})
    assert response.json()["error"]["code"] == "export_io_error"
    c = export_setup["container"]
    assert not list(c.paths.exports_dir.iterdir())
    with c.db.readonly() as conn:
        assert conn.execute("SELECT COUNT(*) FROM exports").fetchone()[0] == 0
        assert conn.execute("SELECT export_prefs_json FROM projects WHERE id = ?", (export_setup["project"]["id"],)).fetchone()[0] == "{}"


def test_private_export_verifier(client, export_setup):
    import runpy

    skills = Path(__file__).resolve().parents[2] / "skills"
    if not skills.is_dir():
        pytest.skip("Private-only handoff scripts")
    verifier = skills / "gochamazevox-operation-guide/scripts/verify_export.py"
    verify = runpy.run_path(str(verifier))["verify"]
    response = client.post(export_setup["url"], json={
        "include_verification": True, "per_line_srt": True, "speaker_names": True, "gap_sec": .125,
    })
    response.raise_for_status()
    receipt = response.json()
    info = receipt["verification"]
    folder = Path(receipt["folder"])
    lines = client.get(f"/api/v1/projects/{info['project_id']}/lines").json()["lines"]
    assert verify(receipt, lines=lines) == {
        "verified": True, "lines": 3, "adopted": 2, "unadopted": 1, "wave_files": 3,
        "srt_files": 3, "snapshot_checked": True,
    }
    assert info["items"][0]["take_id"] == lines[0]["adopted_take_id"]
    wrong = [{**lines[0], "adopted_take_id": "wrong"}, *lines[1:]]
    with pytest.raises(ValueError, match="adoption_snapshot"):
        verify(receipt, lines=wrong)

    manifest = json.loads((folder / "manifest.json").read_bytes())
    first, _, _ = manifest["lines"]

    def corrupt(path, change, reason):
        initial = path.read_bytes()
        path.write_bytes(change(initial))
        with pytest.raises(ValueError, match=reason):
            verify(receipt)
        path.write_bytes(initial)

    corrupt(folder / "manifest.csv", lambda b: b.replace(b"0004", b"0005"), "csv_row")
    corrupt(folder / first["srt_file"], lambda b: b.replace(b",000", b",100"), "individual_cue")
    corrupt(folder / manifest["combined_srt"], lambda b: b + b"?", "combined_cues")
    wav = folder / first["file"]
    corrupt(wav, lambda b: b[:-1] + bytes([b[-1] ^ 1]), "wav_changed")
    corrupt(wav, lambda b: b[:-2], "truncated_wav")
    extra = folder / "unadopted.wav"
    extra.write_bytes(wav.read_bytes())
    with pytest.raises(ValueError, match="unexpected_or_missing_media"):
        verify(receipt)
    extra.rename(folder / "extra.bak")
    wav.rename(folder / "missing.bak")
    with pytest.raises(ValueError, match="unexpected_or_missing_media"):
        verify(receipt)


def test_equal_order_and_timestamp_matches_line_list_order_despite_reverse_uuids(client: TestClient) -> None:
    import runpy

    c = client.app.state.container
    same_ts = "2026-12-13T04:00:00.000+00:00"
    with c.db.transaction() as conn:
        project = repo.create_project(conn, "同順一致試験")
        first = repo.create_line(
            conn, project["id"], id="ffffffff-0000-4000-8000-000000000001", source_id_text="001",
            order_value=10.0, speaker="あかり", text="先に挿入", created_at=same_ts, updated_at=same_ts,
        )
        second = repo.create_line(
            conn, project["id"], id="00000000-0000-4000-8000-000000000002", source_id_text="002",
            order_value=10.0, speaker="うき", text="後に挿入", created_at=same_ts, updated_at=same_ts,
        )
        p1 = _add_take(conn, c.paths, project, first, frames=4800)
        p2 = _add_take(conn, c.paths, project, second, frames=2400)

    url = f"/api/v1/projects/{project['id']}/exports/audio"
    lines = client.get(f"/api/v1/projects/{project['id']}/lines").json()["lines"]
    assert [row["id"] for row in lines] == [first["id"], second["id"]]

    preview = client.post(url + "/preview", json={})
    assert preview.status_code == 200, preview.text
    assert [name.split("_")[0] for name in preview.json()["examples"]] == ["0001", "0002"]
    assert "先に挿入" in preview.json()["examples"][0]
    assert "後に挿入" in preview.json()["examples"][1]

    response = client.post(url, json={"include_verification": True, "per_line_srt": True})
    assert response.status_code == 200, response.text
    receipt = response.json()
    folder = Path(receipt["folder"])
    manifest = json.loads((folder / "manifest.json").read_bytes())
    assert [(row["order"], row["line_id"], row["text"]) for row in manifest["lines"]] == [
        (1, "001", "先に挿入"),
        (2, "002", "後に挿入"),
    ]
    assert [item["line_id"] for item in receipt["verification"]["items"]] == [first["id"], second["id"]]
    assert [item["take_id"] for item in receipt["verification"]["items"]] == [
        lines[0]["adopted_take_id"],
        lines[1]["adopted_take_id"],
    ]
    assert (folder / manifest["lines"][0]["file"]).read_bytes() == p1.read_bytes()
    assert (folder / manifest["lines"][1]["file"]).read_bytes() == p2.read_bytes()
    with (folder / "manifest.csv").open(encoding="utf-8-sig", newline="") as csv_file:
        rows = list(csv.reader(csv_file))
        assert [row[0] for row in rows[1:]] == ["001", "002"]
        assert [row[1] for row in rows[1:]] == ["1", "2"]
    combined_srt = (folder / manifest["combined_srt"]).read_text(encoding="utf-8")
    assert combined_srt.index("先に挿入") < combined_srt.index("後に挿入")

    verifier = Path(__file__).resolve().parents[2] / "skills/gochamazevox-operation-guide/scripts/verify_export.py"
    if verifier.is_file():
        verify = runpy.run_path(str(verifier))["verify"]
        assert verify(receipt, lines=lines)["verified"] is True


def test_vanished_remembered_destination_stops_without_fallback_or_partial_output(
    client: TestClient, export_setup, tmp_path: Path,
) -> None:
    url = export_setup["url"]
    c = export_setup["container"]
    project_id = export_setup["project"]["id"]
    chosen = tmp_path / "gui-chosen"
    chosen.mkdir()
    sentinel = chosen / "keep.txt"
    sentinel.write_text("original", encoding="utf-8")

    # Initial export remembers the GUI-chosen destination without overwriting existing files.
    first = client.post(url, json={"folder": str(chosen)})
    assert first.status_code == 200, first.text
    assert sentinel.read_text(encoding="utf-8") == "original"
    with c.db.readonly() as conn:
        before_prefs = json.loads(
            conn.execute("SELECT export_prefs_json FROM projects WHERE id = ?", (project_id,)).fetchone()[0]
        )
    assert before_prefs["folder"] == str(chosen)

    # Simulate the remembered folder disappearing outside the app.
    import shutil

    shutil.rmtree(chosen)
    assert not chosen.exists()
    existing_default = list(c.paths.exports_dir.iterdir())
    with c.db.readonly() as conn:
        exports_before = conn.execute("SELECT COUNT(*) FROM exports").fetchone()[0]
        items_before = conn.execute("SELECT COUNT(*) FROM export_items").fetchone()[0]
        activity_before = conn.execute("SELECT COUNT(*) FROM activity").fetchone()[0]

    for endpoint in (url + "/preview", url):
        resp = client.post(endpoint, json={})
        assert resp.status_code == 400
        assert resp.json()["error"]["code"] == "export_path_invalid"

    assert not chosen.exists()
    assert list(c.paths.exports_dir.iterdir()) == existing_default
    with c.db.readonly() as conn:
        assert conn.execute("SELECT COUNT(*) FROM exports").fetchone()[0] == exports_before
        assert conn.execute("SELECT COUNT(*) FROM export_items").fetchone()[0] == items_before
        assert conn.execute("SELECT COUNT(*) FROM activity").fetchone()[0] == activity_before
        after_prefs = json.loads(
            conn.execute("SELECT export_prefs_json FROM projects WHERE id = ?", (project_id,)).fetchone()[0]
        )
        assert after_prefs == before_prefs

    # Choosing a new valid folder in the GUI lets preview and export succeed and updates the saved destination.
    replacement = tmp_path / "gui-rechosen"
    replacement.mkdir()
    repreview = client.post(url + "/preview", json={"folder": str(replacement)})
    assert repreview.status_code == 200, repreview.text
    assert Path(repreview.json()["folder"]).parent == replacement
    reexport = client.post(url, json={"folder": str(replacement)})
    assert reexport.status_code == 200, reexport.text
    assert Path(reexport.json()["folder"]).parent == replacement
    with c.db.readonly() as conn:
        updated_prefs = json.loads(
            conn.execute("SELECT export_prefs_json FROM projects WHERE id = ?", (project_id,)).fetchone()[0]
        )
        assert updated_prefs["folder"] == str(replacement)
