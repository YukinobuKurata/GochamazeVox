"""Phase 4C tests: waveform peak extraction & caching, extended FFmpeg processing, multi-candidate generation & variant review."""
from __future__ import annotations

import math
import shutil
import struct
import time
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import AppPaths
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app
from app.services.audio_service import format_process_tag, validate_audio_process_params


def _make_client(tmp_path: Path) -> TestClient:
    paths = AppPaths(repo_root=Path(__file__).resolve().parents[2], user_data_dir=tmp_path / "ud")
    paths.ensure_directories()
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=True)
    return TestClient(app)


def _wait_idle(client: TestClient, timeout: float = 10.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        s = client.get("/api/v1/jobs").json()["summary"]
        if s["queued"] == 0 and s["running"] == 0:
            return
        time.sleep(0.05)


def _write_tone_wav(path: Path, *, sample_rate: int = 24000, duration_sec: float = 0.8, amp: float = 0.5) -> None:
    n_frames = int(sample_rate * duration_sec)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_frames):
            val = int(round(32767.0 * amp * math.sin(2.0 * math.pi * 440.0 * i / sample_rate)))
            frames.extend(struct.pack("<h", max(-32768, min(32767, val))))
        wf.writeframes(bytes(frames))


def test_validate_audio_process_params_and_tags() -> None:
    params, warns = validate_audio_process_params(
        post_speed=1.15,
        normalize_lufs=-16.0,
        trim_silence=True,
        pad_start_ms=100,
        pad_end_ms=200,
        target_sample_rate=48000,
    )
    assert params["post_speed"] == 1.15
    assert params["normalize_lufs"] == -16.0
    assert params["trim_silence"] is True
    assert params["pad_start_ms"] == 100
    assert params["pad_end_ms"] == 200
    assert params["target_sample_rate"] == 48000
    assert warns == []
    tag = format_process_tag(params)
    assert "speed115" in tag
    assert "lufs16" in tag
    assert "trim" in tag
    assert "48k" in tag

    # Conflicting gain_db and normalize_lufs rejected
    with pytest.raises(ValueError):
        validate_audio_process_params(gain_db=3.0, normalize_lufs=-16.0)

    # Empty no-op rejected
    with pytest.raises(ValueError):
        validate_audio_process_params()


def test_waveform_extraction_caching_and_invalidation(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        ch = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        proj = client.post("/api/v1/projects", json={"name": "波形検証"}).json()
        dlg = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"text": "波形のテスト音声です。", "character_ids": [ch["id"]]},
        ).json()
        dc_id = dlg["assignments"][0]["id"]

        # Multi-candidate enqueue (num_candidates=3)
        enq = client.post(
            "/api/v1/jobs/enqueue",
            json={"dialogue_character_ids": [dc_id], "num_candidates": 3},
        )
        assert enq.status_code == 201
        _wait_idle(client)

        takes = client.get(f"/api/v1/dialogue-characters/{dc_id}/takes").json()
        assert len(takes) == 3
        t1 = takes[0]

        # First call computes & caches
        wf1 = client.get(f"/api/v1/takes/{t1['id']}/waveform?points=120")
        assert wf1.status_code == 200
        d1 = wf1.json()
        assert d1["points"] == 120
        assert len(d1["peaks"]) == 120
        assert d1["cached"] is False
        assert max(d1["peaks"]) > 0.0

        # Second call hits disk cache
        wf2 = client.get(f"/api/v1/takes/{t1['id']}/waveform?points=120")
        assert wf2.status_code == 200
        assert wf2.json()["cached"] is True

        # External audio asset waveform also works & invalidates on file change
        ext_wav = tmp_path / "ext_tone.wav"
        _write_tone_wav(ext_wav, amp=0.2)
        asset = client.post(
            "/api/v1/audio-assets",
            json={"file_path": str(ext_wav), "asset_type": "reference"},
        ).json()["asset"]
        aw1 = client.get(f"/api/v1/audio-assets/{asset['id']}/waveform?points=64").json()
        assert aw1["cached"] is False
        low_max = max(aw1["peaks"])

        time.sleep(0.05)
        _write_tone_wav(ext_wav, amp=0.9, duration_sec=1.0)
        aw2 = client.get(f"/api/v1/audio-assets/{asset['id']}/waveform?points=64").json()
        assert aw2["cached"] is False
        assert max(aw2["peaks"]) > low_max


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_extended_ffmpeg_processing_non_destructive_and_variant_review(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        ch = client.post("/api/v1/characters", json={"slug": "nar", "name": "ナレーター"}).json()
        proj = client.post("/api/v1/projects", json={"name": "追加加工検証"}).json()
        dlg = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"text": "音量と無音とサンプリングレートを非破壊加工します。", "character_ids": [ch["id"]]},
        ).json()
        dc_id = dlg["assignments"][0]["id"]

        client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc_id], "num_candidates": 1})
        _wait_idle(client)
        t = client.get(f"/api/v1/dialogue-characters/{dc_id}/takes").json()[0]
        orig_path = Path(t["file_path"])
        orig_bytes = orig_path.read_bytes()

        # Process with gain + padding + 48kHz resample (without changing speed)
        proc_res = client.post(
            f"/api/v1/takes/{t['id']}/variants/process",
            json={
                "gain_db": 2.5,
                "pad_start_ms": 150,
                "pad_end_ms": 200,
                "target_sample_rate": 48000,
                "adopt_after": True,
                "notes": "48kHz＋前後余白追加",
            },
        )
        assert proc_res.status_code == 201, proc_res.text
        body = proc_res.json()
        v = body["variant"]
        assert v["variant_type"] == "processed"
        assert v["sample_rate"] == 48000
        assert v["duration_ms"] >= t["duration_ms"] + 250
        assert body["adopted"] is True

        # Original Take WAV must remain completely untouched
        assert orig_path.read_bytes() == orig_bytes

        # Waveform endpoint for variant works
        vwf = client.get(f"/api/v1/variants/{v['id']}/waveform?points=80")
        assert vwf.status_code == 200
        assert len(vwf.json()["peaks"]) == 80

        # Review status + issue tags + notes on variant
        rev = client.patch(
            f"/api/v1/variants/{v['id']}/review",
            json={
                "review_status": "hold",
                "issue_tags": ["音量が小さい", "その他: 要微調整"],
                "notes": "比較後に確定予定",
            },
        )
        assert rev.status_code == 200
        assert rev.json()["review_status"] == "hold"
        assert "その他: 要微調整" in rev.json()["issue_tags"]

        # Batch process endpoint
        batch_res = client.post(
            f"/api/v1/projects/{proj['id']}/variants/process-batch",
            json={
                "dialogue_character_ids": [dc_id],
                "normalize_lufs": -16.0,
                "trim_silence": True,
                "target_sample_rate": 44100,
                "adopt_after": False,
            },
        )
        assert batch_res.status_code == 201, batch_res.text
        assert batch_res.json()["created_count"] == 1
