from __future__ import annotations

import math
import struct
import wave
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.domain.audio_io import (
    AudioCodecError,
    FakeMp3Codec,
    as_wav_path,
    audio_ext,
    audio_media_type,
    decode_to_wav,
    encode_wav_to_mp3,
    ensure_ffmpeg,
    estimate_mp3_bytes,
    find_ffmpeg,
    is_mp3_bytes,
    is_wav_bytes,
    probe_ffmpeg,
    use_codec_for_tests,
)
from app.domain.filenames import (
    DEFAULT_TAKE_TEMPLATE,
    NameContext,
    fit_to_folder,
    render,
    with_suffix,
)


def _sine_wav(path: Path, *, seconds: float = 0.8, rate: int = 48000, freq: float = 440.0) -> Path:
    total = int(rate * seconds)
    samples = bytearray()
    for i in range(total):
        samples += struct.pack("<h", int(10000 * math.sin(2 * math.pi * freq * i / rate)))
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(bytes(samples))
    return path


def _ctx() -> NameContext:
    return NameContext(
        created=datetime(2026, 12, 13),
        project_code="p001",
        project_name="朝の公園",
        order_position=3,
        line_id="12",
        character="akari",
        take_no=7,
        scene_id="",
        cut_id="",
        used_speaker_inversion=False,
        used_lora=False,
        text="おはよう",
    )


def test_audio_helpers_and_filename_extensions() -> None:
    assert audio_ext("wav") == ".wav" and audio_ext("mp3") == ".mp3"
    with pytest.raises(ValueError):
        audio_ext("ogg")
    assert audio_media_type("a.wav") == "audio/wav"
    assert audio_media_type(Path("a.MP3")) == "audio/mpeg"
    assert estimate_mp3_bytes(5.0, 192) > estimate_mp3_bytes(5.0, 128)

    ctx = _ctx()
    assert render(DEFAULT_TAKE_TEMPLATE, ctx, ext=".mp3").endswith("_おはよう.mp3")
    assert render("{take}_{text}", ctx, ext="mp3") == "take007_おはよう.mp3"
    assert render("{take}_{text}.mp3", ctx, ext=".wav") == "take007_おはよう.wav"
    short = fit_to_folder("{take}_{text:60}.wav", _ctx(), folder_length=220, max_path=240, ext=".mp3")
    assert short.endswith(".mp3") and 220 + 1 + len(short) <= 240
    assert with_suffix("sample.mp3", 2) == "sample_2.mp3"
    assert with_suffix("sample.wav", 3) == "sample_3.wav"


def test_mp3_settings_defaults_and_validation(client: TestClient) -> None:
    defaults = client.get("/api/v1/settings").json()
    assert defaults["take_audio_format"] == "wav"
    assert defaults["take_mp3_bitrate_kbps"] == 192
    assert defaults["ffmpeg_path"] == ""

    updated = client.patch(
        "/api/v1/settings",
        json={"take_audio_format": "mp3", "take_mp3_bitrate_kbps": 128, "ffmpeg_path": "C:\\ffmpeg\\ffmpeg.exe"},
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["take_audio_format"] == "mp3"
    assert body["take_mp3_bitrate_kbps"] == 128

    for bad in (
        {"take_audio_format": "flac"},
        {"take_mp3_bitrate_kbps": 64},
        {"take_mp3_bitrate_kbps": True},
        {"ffmpeg_path": "bad\npath"},
    ):
        resp = client.patch("/api/v1/settings", json=bad)
        assert resp.status_code == 422


def test_fake_mp3_codec_round_trip_and_errors(tmp_path: Path) -> None:
    wav_in = _sine_wav(tmp_path / "in.wav", seconds=0.5)
    mp3_out = tmp_path / "out.mp3"
    wav_out = tmp_path / "decoded.wav"

    with use_codec_for_tests(FakeMp3Codec(available=False)):
        assert probe_ffmpeg()["available"] is False
        with pytest.raises(AudioCodecError) as err:
            ensure_ffmpeg()
        assert err.value.code == "ffmpeg_not_found"
        with pytest.raises(AudioCodecError) as err2:
            encode_wav_to_mp3(wav_in, mp3_out)
        assert err2.value.code == "ffmpeg_not_found"
        assert not mp3_out.exists()

    with use_codec_for_tests(FakeMp3Codec()):
        assert probe_ffmpeg()["available"] is True
        encode_wav_to_mp3(wav_in, mp3_out, bitrate_kbps=128)
        assert mp3_out.is_file() and is_mp3_bytes(mp3_out.read_bytes()[:16])
        assert mp3_out.stat().st_size < wav_in.stat().st_size

        with pytest.raises(FileExistsError):
            encode_wav_to_mp3(wav_in, mp3_out, bitrate_kbps=128)

        decode_to_wav(mp3_out, wav_out)
        assert wav_out.is_file() and is_wav_bytes(wav_out.read_bytes()[:16])
        assert wav_out.read_bytes() == wav_in.read_bytes()

        with as_wav_path(wav_in) as direct:
            assert direct == wav_in
        with as_wav_path(mp3_out) as temp_decoded:
            assert temp_decoded != mp3_out and temp_decoded.is_file()
            temp_copy = temp_decoded
        assert not temp_copy.exists()


def test_real_ffmpeg_encode_and_decode_round_trip(tmp_path: Path) -> None:
    if find_ffmpeg() is None:
        pytest.skip("ffmpeg binary not installed on this machine")
    wav_in = _sine_wav(tmp_path / "real_in.wav", seconds=1.0, rate=48000)
    mp3_192 = tmp_path / "real_192.mp3"
    mp3_128 = tmp_path / "real_128.mp3"
    decoded = tmp_path / "real_decoded.wav"

    encode_wav_to_mp3(wav_in, mp3_192, bitrate_kbps=192)
    encode_wav_to_mp3(wav_in, mp3_128, bitrate_kbps=128)
    assert is_mp3_bytes(mp3_192.read_bytes()[:16])
    assert mp3_128.stat().st_size < mp3_192.stat().st_size < wav_in.stat().st_size

    decode_to_wav(mp3_192, decoded)
    with wave.open(str(decoded), "rb") as wav:
        assert wav.getnchannels() == 1
        assert wav.getsampwidth() == 2
        assert wav.getframerate() == 48000
        assert abs(wav.getnframes() / 48000 - 1.0) < 0.1
