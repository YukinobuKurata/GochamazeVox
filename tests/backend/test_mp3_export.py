from __future__ import annotations

import csv
import hashlib
import json
import runpy
import struct
import wave
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.domain.audio_io import (
    AudioCodecError,
    FakeMp3Codec,
    decode_to_wav,
    encode_wav_to_mp3,
    estimate_mp3_bytes,
    is_mp3_bytes,
    is_wav_bytes,
    use_codec_for_tests,
)
from app.domain.filenames import NameContext
from app.services import repo
from app.services.export_service import _audio_name
from app.services.take_files import insert_take


def _write_pcm_wav(path: Path, sample: int, *, channels: int = 1, rate: int = 48000, frames: int = 4800) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as out:
        out.setparams((channels, 2, rate, 0, "NONE", "not compressed"))
        out.writeframes(struct.pack("<h", sample) * channels * frames)
    return path.read_bytes()


def _insert_adopted_take(
    conn,
    paths,
    project: dict,
    line: dict,
    *,
    fmt: str = "wav",
    sample: int = 120,
    channels: int = 1,
    rate: int = 48000,
    frames: int = 4800,
    take_no: int = 1,
    bitrate_kbps: int = 192,
) -> tuple[str, Path]:
    takes_dir = paths.projects_dir / project["folder_name"] / "takes"
    takes_dir.mkdir(parents=True, exist_ok=True)
    if fmt == "wav":
        target = takes_dir / f"{line['source_id_text']}_t{take_no:03d}.wav"
        _write_pcm_wav(target, sample, channels=channels, rate=rate, frames=frames)
    else:
        raw_wav = takes_dir / f".tmp_{line['source_id_text']}_t{take_no:03d}.wav"
        target = takes_dir / f"{line['source_id_text']}_t{take_no:03d}.mp3"
        _write_pcm_wav(raw_wav, sample, channels=channels, rate=rate, frames=frames)
        encode_wav_to_mp3(raw_wav, target, bitrate_kbps=bitrate_kbps)
        raw_wav.unlink()
    take_id = insert_take(
        conn,
        line_id=line["id"],
        take_no=take_no,
        file_rel_path=target.relative_to(paths.data_dir).as_posix(),
        duration_sec=frames / rate,
        sample_rate=rate,
        seed=42 + take_no,
        base_seed=42,
        candidate_index=0,
        fingerprint=f"fp-{line['source_id_text']}-{take_no}",
        fingerprint_parts={},
        conditions={"audio_format": fmt},
        job_id=None,
        created_at="2026-12-13T09:00:00+00:00",
        location="local",
        gpu_name=None,
        task_id=None,
    )
    conn.execute("UPDATE lines SET adopted_take_id = ? WHERE id = ?", (take_id, line["id"]))
    conn.execute("UPDATE takes SET rating = 4 WHERE id = ?", (take_id,))
    return take_id, target


def _run_verifier(receipt: dict, lines: list[dict] | None = None) -> dict:
    verifier = Path(__file__).resolve().parents[2] / "skills/gochamazevox-operation-guide/scripts/verify_export.py"
    if not verifier.is_file():
        pytest.skip("Private-only export verifier")
    verify = runpy.run_path(str(verifier))["verify"]
    return verify(receipt, lines=lines)


def test_audio_name_supports_mp3_extension_and_keeps_default_wav(tmp_path: Path) -> None:
    used: set[str] = set()
    ctx = NameContext(datetime(2026, 12, 13), "p001", "作品", 5, "005", "aki", 1, "", "", False, False, "長" * 60)
    assert _audio_name(tmp_path, "{order}_Clip", ctx, used) == "0005_Clip.wav"
    assert _audio_name(tmp_path, "{order}_Clip.wav", ctx, used, ext=".mp3") == "0005_Clip.mp3"
    assert _audio_name(tmp_path, "{order}_clip.wav", ctx, used, ext=".mp3") == "0005_clip_2.mp3"
    long_folder = tmp_path / ("x" * (214 - len(str(tmp_path))))
    short_mp3 = _audio_name(long_folder, "{order}_{text:60}.wav", ctx, used, ext=".mp3")
    assert short_mp3.endswith(".mp3")
    assert len(str(long_folder / short_mp3)) <= 240


def test_wav_takes_exported_as_mp3_and_persists_per_project(client: TestClient, tmp_path: Path) -> None:
    c = client.app.state.container
    c.settings.update({"take_mp3_bitrate_kbps": 128, "export_filename_template": "{order}_{take}_{character}_{text}"})
    with c.db.transaction() as conn:
        project = repo.create_project(conn, "MP3書き出し作品")
        other = repo.create_project(conn, "別プロジェクト")
        repo.create_character(conn, "aki", "アキ")
        l1 = repo.create_line(
            conn, project["id"], source_id_text="001", speaker="アキ", text="｜朝《あさ》の挨拶", order_value=10,
        )
        l2 = repo.create_line(
            conn, project["id"], source_id_text="002", speaker="アキ", text="[smile]またね", order_value=20,
        )
        _, wav1 = _insert_adopted_take(conn, c.paths, project, l1, fmt="wav", sample=250, frames=4800, take_no=2)
        _, wav2 = _insert_adopted_take(conn, c.paths, project, l2, fmt="wav", sample=-250, frames=9600, take_no=3)

    url = f"/api/v1/projects/{project['id']}/exports/audio"
    with use_codec_for_tests(FakeMp3Codec()):
        preview = client.post(url + "/preview", json={"audio_format": "mp3", "gap_sec": 0.5})
        assert preview.status_code == 200, preview.text
        pbody = preview.json()
        assert pbody["preferences"]["audio_format"] == "mp3"
        assert pbody["examples"] == [
            "0001_take002_aki_朝の挨拶.mp3",
            "0002_take003_aki_またね.mp3",
        ]
        expected_est = (
            estimate_mp3_bytes(0.1, 128)
            + estimate_mp3_bytes(0.2, 128)
            + estimate_mp3_bytes(0.8, 128)
        )
        assert pbody["estimated_bytes"] == expected_est

        resp = client.post(
            url,
            json={
                "audio_format": "mp3",
                "per_line_srt": True,
                "speaker_names": True,
                "gap_sec": 0.5,
                "include_verification": True,
            },
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        folder = Path(body["folder"])
        assert {p.name for p in folder.iterdir()} == set(body["files"])

        manifest = json.loads((folder / "manifest.json").read_bytes())
        assert list(manifest)[0] == "format"
        assert manifest["format"] == 1
        assert manifest["audio_format"] == "mp3"
        assert manifest["combined_wav"] is not None and manifest["combined_wav"].endswith(".mp3")
        assert manifest["combined_srt"] is not None and manifest["combined_srt"].endswith(".srt")

        m1, m2 = manifest["lines"]
        assert m1["file"] == "0001_take002_aki_朝の挨拶.mp3"
        assert m2["file"] == "0002_take003_aki_またね.mp3"
        assert m1["srt_file"] == "0001_take002_aki_朝の挨拶.srt"
        assert m2["srt_file"] == "0002_take003_aki_またね.srt"

        mp3_1 = folder / m1["file"]
        mp3_2 = folder / m2["file"]
        combined_mp3 = folder / manifest["combined_wav"]
        for mp3_file in (mp3_1, mp3_2, combined_mp3):
            assert is_mp3_bytes(mp3_file.read_bytes()[:16])

        # Verify verification SHA-256 matches exported MP3 files.
        items = body["verification"]["items"]
        assert [item["file"] for item in items] == [m1["file"], m2["file"]]
        assert items[0]["sha256"] == hashlib.sha256(mp3_1.read_bytes()).hexdigest()
        assert items[1]["sha256"] == hashlib.sha256(mp3_2.read_bytes()).hexdigest()

        # Decoded individual and combined MP3 match exact source PCM and frame counts.
        dec1 = decode_to_wav(mp3_1, tmp_path / "dec1.wav")
        dec2 = decode_to_wav(mp3_2, tmp_path / "dec2.wav")
        assert dec1.read_bytes() == wav1.read_bytes()
        assert dec2.read_bytes() == wav2.read_bytes()
        dec_comb = decode_to_wav(combined_mp3, tmp_path / "dec_comb.wav")
        with wave.open(str(dec_comb), "rb") as comb_wav:
            assert (comb_wav.getframerate(), comb_wav.getnchannels(), comb_wav.getsampwidth()) == (48000, 1, 2)
            assert comb_wav.getnframes() == 4800 + 24000 + 9600

        assert (folder / m1["srt_file"]).read_bytes() == (
            "1\r\n00:00:00,000 --> 00:00:00,100\r\nアキ：朝の挨拶\r\n\r\n"
        ).encode()
        assert (folder / manifest["combined_srt"]).read_bytes() == (
            "1\r\n00:00:00,000 --> 00:00:00,100\r\nアキ：朝の挨拶\r\n\r\n"
            "2\r\n00:00:00,600 --> 00:00:00,800\r\nアキ：またね\r\n\r\n"
        ).encode()

        with (folder / "manifest.csv").open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
            file_idx = rows[0].index("file")
            assert [rows[1][file_idx], rows[2][file_idx]] == [m1["file"], m2["file"]]

        # Remembered per project; other project retains default "wav".
        remembered = client.post(url + "/preview", json={})
        assert remembered.status_code == 200, remembered.text
        assert remembered.json()["preferences"]["audio_format"] == "mp3"
    other_preview = client.post(f"/api/v1/projects/{other['id']}/exports/audio/preview", json={})
    assert other_preview.status_code == 200
    assert other_preview.json()["preferences"]["audio_format"] == "wav"


def test_mp3_takes_byte_copied_to_mp3_and_decoded_to_wav(client: TestClient) -> None:
    c = client.app.state.container
    with use_codec_for_tests(FakeMp3Codec()):
        with c.db.transaction() as conn:
            project = repo.create_project(conn, "MP3テイク作品")
            l1 = repo.create_line(conn, project["id"], source_id_text="001", speaker="うき", text="テスト一", order_value=10)
            l2 = repo.create_line(conn, project["id"], source_id_text="002", speaker="うき", text="テスト二", order_value=20)
            _, mp3_src1 = _insert_adopted_take(
                conn, c.paths, project, l1, fmt="mp3", sample=333, frames=4800, bitrate_kbps=192,
            )
            _, mp3_src2 = _insert_adopted_take(
                conn, c.paths, project, l2, fmt="mp3", sample=-444, frames=2400, bitrate_kbps=192,
            )

        # Change app bitrate setting to 128 kbps to prove MP3->MP3 is an exact byte copy (not re-encoded at 128).
        c.settings.update({"take_mp3_bitrate_kbps": 128})
        url = f"/api/v1/projects/{project['id']}/exports/audio"

        prev_mp3 = client.post(url + "/preview", json={"audio_format": "mp3", "combined_wav": False}).json()
        assert prev_mp3["estimated_bytes"] == mp3_src1.stat().st_size + mp3_src2.stat().st_size

        res_mp3 = client.post(url, json={"audio_format": "mp3", "gap_sec": 0.25})
        assert res_mp3.status_code == 200, res_mp3.text
        folder_mp3 = Path(res_mp3.json()["folder"])
        manifest_mp3 = json.loads((folder_mp3 / "manifest.json").read_bytes())
        assert manifest_mp3["audio_format"] == "mp3"
        assert (folder_mp3 / manifest_mp3["lines"][0]["file"]).read_bytes() == mp3_src1.read_bytes()
        assert (folder_mp3 / manifest_mp3["lines"][1]["file"]).read_bytes() == mp3_src2.read_bytes()
        assert is_mp3_bytes((folder_mp3 / manifest_mp3["combined_wav"]).read_bytes()[:16])

        # MP3 -> WAV decodes to uncompressed PCM WAV and passes verify_export.py.
        prev_wav = client.post(url + "/preview", json={"audio_format": "wav", "gap_sec": 0.25}).json()
        expected_wav_bytes = (4800 * 2 + 44) + (2400 * 2 + 44) + ((4800 + 12000 + 2400) * 2 + 44)
        assert prev_wav["estimated_bytes"] == expected_wav_bytes

        lines = client.get(f"/api/v1/projects/{project['id']}/lines").json()["lines"]
        res_wav = client.post(
            url,
            json={"audio_format": "wav", "per_line_srt": True, "gap_sec": 0.25, "include_verification": True},
        )
        assert res_wav.status_code == 200, res_wav.text
        receipt = res_wav.json()
        folder_wav = Path(receipt["folder"])
        manifest_wav = json.loads((folder_wav / "manifest.json").read_bytes())
        assert manifest_wav["audio_format"] == "wav"
        assert manifest_wav["combined_wav"].endswith(".wav")
        w1 = folder_wav / manifest_wav["lines"][0]["file"]
        w2 = folder_wav / manifest_wav["lines"][1]["file"]
        wc = folder_wav / manifest_wav["combined_wav"]
        for wf in (w1, w2, wc):
            assert wf.suffix == ".wav" and is_wav_bytes(wf.read_bytes()[:16])
        with wave.open(str(w1), "rb") as wav_f:
            assert wav_f.getnframes() == 4800
            assert wav_f.readframes(4800) == struct.pack("<h", 333) * 4800
        with wave.open(str(wc), "rb") as wav_c:
            assert wav_c.getnframes() == 4800 + 12000 + 2400
        assert _run_verifier(receipt, lines=lines)["verified"] is True


def test_mixed_wav_and_mp3_takes_align_combined_audio_and_srt_exactly(
    client: TestClient, tmp_path: Path,
) -> None:
    c = client.app.state.container
    with use_codec_for_tests(FakeMp3Codec()):
        with c.db.transaction() as conn:
            project = repo.create_project(conn, "混在作品")
            l1 = repo.create_line(conn, project["id"], source_id_text="001", speaker="あかり", text="最初はWAV", order_value=10)
            l2 = repo.create_line(conn, project["id"], source_id_text="002", speaker="うき", text="次はステレオMP3", order_value=20)
            l3 = repo.create_line(conn, project["id"], source_id_text="003", speaker="あかり", text="最後はモノMP3", order_value=30)
            _, src_wav1 = _insert_adopted_take(
                conn, c.paths, project, l1, fmt="wav", sample=200, channels=1, rate=48000, frames=4800,
            )
            # 24 kHz stereo 3600 frames = 0.150 s -> converted to common 48 kHz mono = 7200 frames.
            _, src_mp3_2 = _insert_adopted_take(
                conn, c.paths, project, l2, fmt="mp3", sample=-300, channels=2, rate=24000, frames=3600,
            )
            _, src_mp3_3 = _insert_adopted_take(
                conn, c.paths, project, l3, fmt="mp3", sample=400, channels=1, rate=48000, frames=2400,
            )

        url = f"/api/v1/projects/{project['id']}/exports/audio"
        lines = client.get(f"/api/v1/projects/{project['id']}/lines").json()["lines"]
        expected_srt = (
            "1\r\n00:00:00,000 --> 00:00:00,100\r\n最初はWAV\r\n\r\n"
            "2\r\n00:00:00,350 --> 00:00:00,500\r\n次はステレオMP3\r\n\r\n"
            "3\r\n00:00:00,750 --> 00:00:00,800\r\n最後はモノMP3\r\n\r\n"
        ).encode()
        expected_total_frames = 4800 + 12000 + 7200 + 12000 + 2400  # 38400 frames at 48 kHz

        # 1. Mixed -> WAV export
        wav_res = client.post(
            url,
            json={"audio_format": "wav", "gap_sec": 0.25, "per_line_srt": True, "include_verification": True},
        )
        assert wav_res.status_code == 200, wav_res.text
        wav_receipt = wav_res.json()
        wav_folder = Path(wav_receipt["folder"])
        wav_manifest = json.loads((wav_folder / "manifest.json").read_bytes())
        assert (wav_folder / wav_manifest["lines"][0]["file"]).read_bytes() == src_wav1.read_bytes()
        assert (wav_folder / wav_manifest["combined_srt"]).read_bytes() == expected_srt
        with wave.open(str(wav_folder / wav_manifest["combined_wav"]), "rb") as comb_wav:
            assert (comb_wav.getframerate(), comb_wav.getnchannels(), comb_wav.getsampwidth()) == (48000, 1, 2)
            assert comb_wav.getnframes() == expected_total_frames
            comb_wav.setpos(4800)
            assert comb_wav.readframes(12000) == bytes(24000)  # gap 1 silence
            assert comb_wav.readframes(7200) == struct.pack("<h", -300) * 7200  # converted l2
            assert comb_wav.readframes(12000) == bytes(24000)  # gap 2 silence
            assert comb_wav.readframes(2400) == struct.pack("<h", 400) * 2400  # l3
        assert _run_verifier(wav_receipt, lines=lines)["verified"] is True

        # 2. Mixed -> MP3 export
        mp3_res = client.post(url, json={"audio_format": "mp3", "gap_sec": 0.25, "per_line_srt": True})
        assert mp3_res.status_code == 200, mp3_res.text
        mp3_folder = Path(mp3_res.json()["folder"])
        mp3_manifest = json.loads((mp3_folder / "manifest.json").read_bytes())
        assert is_mp3_bytes((mp3_folder / mp3_manifest["lines"][0]["file"]).read_bytes()[:16])
        assert (mp3_folder / mp3_manifest["lines"][1]["file"]).read_bytes() == src_mp3_2.read_bytes()
        assert (mp3_folder / mp3_manifest["lines"][2]["file"]).read_bytes() == src_mp3_3.read_bytes()
        assert (mp3_folder / mp3_manifest["combined_srt"]).read_bytes() == expected_srt
        decoded_comb = decode_to_wav(mp3_folder / mp3_manifest["combined_wav"], tmp_path / "mixed_comb.wav")
        with wave.open(str(decoded_comb), "rb") as comb_from_mp3:
            assert (comb_from_mp3.getframerate(), comb_from_mp3.getnchannels(), comb_from_mp3.getsampwidth()) == (
                48000, 1, 2,
            )
            assert comb_from_mp3.getnframes() == expected_total_frames


def test_production_mcp_forces_wav_without_overwriting_saved_mp3_preference(client: TestClient) -> None:
    c = client.app.state.container
    with use_codec_for_tests(FakeMp3Codec()):
        with c.db.transaction() as conn:
            project = repo.create_project(conn, "制作MCP検証")
            l1 = repo.create_line(conn, project["id"], source_id_text="001", speaker="あかり", text="WAV採用", order_value=10)
            l2 = repo.create_line(conn, project["id"], source_id_text="002", speaker="あかり", text="MP3採用", order_value=20)
            _insert_adopted_take(conn, c.paths, project, l1, fmt="wav", sample=150, frames=4800)
            _insert_adopted_take(conn, c.paths, project, l2, fmt="mp3", sample=250, frames=2400)

        pid = project["id"]
        gui_url = f"/api/v1/projects/{pid}/exports/audio"
        # Save MP3 preference via GUI export first.
        gui_exp = client.post(
            gui_url,
            json={"audio_format": "mp3", "combined_srt": True, "combined_wav": True, "per_line_srt": True, "gap_sec": 1.25},
        )
        assert gui_exp.status_code == 200, gui_exp.text
        with c.db.readonly() as conn:
            saved_before = conn.execute("SELECT export_prefs_json FROM projects WHERE id = ?", (pid,)).fetchone()[0]
        assert json.loads(saved_before)["audio_format"] == "mp3"

        # Production MCP endpoint (/api/v1/production/{instance}/export) must override to WAV and keep saved prefs.
        prod_url = f"/api/v1/production/{c.production_instance}/export"
        prep = client.post(prod_url, json={"project_id": pid})
        assert prep.status_code == 200, prep.text
        prep_body = prep.json()
        prep_prefs = prep_body["changes"]["preferences"]
        assert prep_prefs["audio_format"] == "wav"
        assert prep_prefs["combined_wav"] is False
        assert prep_prefs["combined_srt"] is False
        assert prep_prefs["per_line_srt"] is False

        lines = client.get(f"/api/v1/projects/{pid}/lines").json()["lines"]
        applied = client.post(prod_url, json={"project_id": pid, "preview_token": prep_body["preview_token"]})
        assert applied.status_code == 200, applied.text
        receipt = applied.json()
        prod_folder = Path(receipt["folder"])
        prod_manifest = json.loads((prod_folder / "manifest.json").read_bytes())
        assert prod_manifest["audio_format"] == "wav"
        assert prod_manifest["combined_wav"] is None
        assert prod_manifest["combined_srt"] is None
        for row in prod_manifest["lines"]:
            assert row["file"].endswith(".wav")
            assert is_wav_bytes((prod_folder / row["file"]).read_bytes()[:16])
        assert _run_verifier(receipt, lines=lines)["verified"] is True

        with c.db.readonly() as conn:
            saved_after = conn.execute("SELECT export_prefs_json FROM projects WHERE id = ?", (pid,)).fetchone()[0]
        assert saved_after == saved_before
        assert client.post(gui_url + "/preview", json={}).json()["preferences"]["audio_format"] == "mp3"


def test_ffmpeg_unavailable_allows_wav_to_wav_and_rejects_mp3_paths_cleanly(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services import export_service

    c = client.app.state.container
    with c.db.transaction() as conn:
        wav_proj = repo.create_project(conn, "WAVのみ作品")
        wl = repo.create_line(conn, wav_proj["id"], source_id_text="001", speaker="あかり", text="FFmpeg不要", order_value=10)
        _insert_adopted_take(conn, c.paths, wav_proj, wl, fmt="wav", sample=100, frames=4800)

    with use_codec_for_tests(FakeMp3Codec()):
        with c.db.transaction() as conn:
            mp3_proj = repo.create_project(conn, "MP3あり作品")
            ml = repo.create_line(conn, mp3_proj["id"], source_id_text="001", speaker="あかり", text="FFmpeg必要", order_value=10)
            _insert_adopted_take(conn, c.paths, mp3_proj, ml, fmt="mp3", sample=100, frames=4800)

    wav_url = f"/api/v1/projects/{wav_proj['id']}/exports/audio"
    mp3_url = f"/api/v1/projects/{mp3_proj['id']}/exports/audio"

    with use_codec_for_tests(FakeMp3Codec(available=False)):
        # 1. WAV take -> WAV preview & export work 100% without FFmpeg.
        ok_prev = client.post(wav_url + "/preview", json={"audio_format": "wav"})
        assert ok_prev.status_code == 200, ok_prev.text
        ok_exp = client.post(wav_url, json={"audio_format": "wav", "per_line_srt": True})
        assert ok_exp.status_code == 200, ok_exp.text
        assert Path(ok_exp.json()["folder"]).is_dir()

        folders_after_ok = set(c.paths.exports_dir.iterdir())
        with c.db.readonly() as conn:
            exports_after_ok = conn.execute("SELECT COUNT(*) FROM exports").fetchone()[0]

        # 2. WAV take -> MP3 preview & export fail with 409 ffmpeg_not_found and leave no folder/export row.
        for endpoint in (wav_url + "/preview", wav_url):
            denied = client.post(endpoint, json={"audio_format": "mp3"})
            assert denied.status_code == 409, denied.text
            assert denied.json()["error"]["code"] == "ffmpeg_not_found"

        # 3. MP3 take -> WAV or MP3 preview & export fail with 409 ffmpeg_not_found and leave no folder/export row.
        for fmt in ("wav", "mp3"):
            for endpoint in (mp3_url + "/preview", mp3_url):
                denied = client.post(endpoint, json={"audio_format": fmt})
                assert denied.status_code == 409, denied.text
                assert denied.json()["error"]["code"] == "ffmpeg_not_found"

        assert set(c.paths.exports_dir.iterdir()) == folders_after_ok
        with c.db.readonly() as conn:
            assert conn.execute("SELECT COUNT(*) FROM exports").fetchone()[0] == exports_after_ok

    # 4. Mid-write AudioCodecError cleans up export folder and records failed activity.
    def broken_encode(*args, **kwargs):
        raise AudioCodecError("audio_encode_failed", "simulated encoder failure")

    with use_codec_for_tests(FakeMp3Codec()):
        monkeypatch.setattr(export_service, "encode_wav_to_mp3", broken_encode)
        err = client.post(wav_url, json={"audio_format": "mp3"})
        assert err.status_code == 500
        assert err.json()["error"]["code"] == "audio_encode_failed"
        assert set(c.paths.exports_dir.iterdir()) == folders_after_ok
        with c.db.readonly() as conn:
            assert conn.execute("SELECT COUNT(*) FROM exports").fetchone()[0] == exports_after_ok
            last_act = conn.execute(
                "SELECT result, details FROM activity WHERE action = 'export' ORDER BY rowid DESC LIMIT 1",
            ).fetchone()
            assert last_act["result"] == "failed"
            assert json.loads(last_act["details"]) == {"error": "audio_encode_failed"}

    # 5. Corrupt MP3 take raises 400 export_take_unavailable with line source_id_text.
    with c.db.readonly() as conn:
        rel = conn.execute("SELECT file_rel_path FROM takes WHERE line_id = ?", (ml["id"],)).fetchone()[0]
    (c.paths.data_dir / rel).write_bytes(b"not-valid-mp3-data")
    with use_codec_for_tests(FakeMp3Codec()):
        for endpoint in (mp3_url + "/preview", mp3_url):
            corrupt = client.post(endpoint, json={"audio_format": "wav"})
            assert corrupt.status_code == 400
            assert corrupt.json()["error"] == {"code": "export_take_unavailable", "params": {"line": "001"}}


def test_production_selected_export_matches_cli_with_mixed_wav_and_mp3(client: TestClient) -> None:
    c = client.app.state.container
    with use_codec_for_tests(FakeMp3Codec()):
        with c.db.transaction() as conn:
            project = repo.create_project(conn, "混在選択比較")
            l1 = repo.create_line(conn, project["id"], source_id_text="001", speaker="あかり", text="WAV選択", order_value=10)
            l2 = repo.create_line(conn, project["id"], source_id_text="002", speaker="あかり", text="MP3選択", order_value=20)
            l3 = repo.create_line(conn, project["id"], source_id_text="003", speaker="あかり", text="WAV非選択", order_value=30)
            l4 = repo.create_line(conn, project["id"], source_id_text="004", speaker="あかり", text="未採用選択", order_value=40)
            l5 = repo.create_line(conn, project["id"], source_id_text="005", speaker="あかり", text="対象外選択", order_value=50, generate=False)
            _insert_adopted_take(conn, c.paths, project, l1, fmt="wav", sample=150, frames=4800)
            _insert_adopted_take(conn, c.paths, project, l2, fmt="mp3", sample=250, frames=2400)
            _insert_adopted_take(conn, c.paths, project, l3, fmt="wav", sample=350, frames=2400)

        pid = project["id"]
        gui_url = f"/api/v1/projects/{pid}/exports/audio"
        # Save MP3 + combined prefs first to ensure production selected export still forces WAV and preserves prefs.
        assert client.post(
            gui_url,
            json={"audio_format": "mp3", "combined_srt": True, "combined_wav": True, "per_line_srt": True},
        ).status_code == 200
        with c.db.readonly() as conn:
            saved_before = conn.execute("SELECT export_prefs_json FROM projects WHERE id = ?", (pid,)).fetchone()[0]

        requested = [l2["id"], l1["id"], l4["id"], l5["id"]]
        prod_url = f"/api/v1/production/{c.production_instance}/export"
        prep = client.post(prod_url, json={"project_id": pid, "line_ids": requested})
        assert prep.status_code == 200, prep.text
        prep_body = prep.json()
        assert prep_body["changes"]["scope"] == "selected"
        assert prep_body["changes"]["requested_count"] == 4
        assert prep_body["changes"]["skipped_count"] == 2
        assert [row["id"] for row in prep_body["changes"]["adopted"]] == ["001", "002"]

        prod_res = client.post(
            prod_url,
            json={"project_id": pid, "line_ids": requested, "preview_token": prep_body["preview_token"]},
        )
        assert prod_res.status_code == 200, prod_res.text
        prod_receipt = prod_res.json()

        # Verify GUI prefs unchanged before running CLI-equivalent WAV-only selected export.
        with c.db.readonly() as conn:
            assert conn.execute("SELECT export_prefs_json FROM projects WHERE id = ?", (pid,)).fetchone()[0] == saved_before

        cli_equiv = client.post(
            gui_url,
            json={
                "scope": "selected", "line_ids": requested, "audio_format": "wav",
                "combined_wav": False, "combined_srt": False, "per_line_srt": False,
                "include_verification": True,
            },
        )
        assert cli_equiv.status_code == 200, cli_equiv.text
        cli_receipt = cli_equiv.json()

        assert prod_receipt["audio_count"] == cli_receipt["audio_count"] == 2
        assert prod_receipt["verification"]["items"] == cli_receipt["verification"]["items"]
        prod_dir, cli_dir = Path(prod_receipt["folder"]), Path(cli_receipt["folder"])
        assert json.loads((prod_dir / "manifest.json").read_bytes())["lines"] == json.loads((cli_dir / "manifest.json").read_bytes())["lines"]
        assert (prod_dir / "manifest.csv").read_bytes() == (cli_dir / "manifest.csv").read_bytes()

        lines = client.get(f"/api/v1/projects/{pid}/lines").json()["lines"]
        assert _run_verifier(prod_receipt, lines=lines)["verified"] is True
        assert _run_verifier(cli_receipt, lines=lines)["verified"] is True
