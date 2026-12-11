from __future__ import annotations

import os
import wave

import pytest

from app.services import waveform_service
from app.services.repo import create_line, create_project
from app.services.waveform_service import PEAK_COUNT

RATE = 48_000


@pytest.fixture
def audio(client, data_dir):
    with client.app.state.container.db.transaction() as conn:
        project = create_project(conn, "Waveform")
        line = create_line(conn, project["id"], source_id_text="1", order_value=1, text="Test")
        relative = f'projects/{project["folder_name"]}/takes/t1.wav'
        conn.execute(
            "INSERT INTO takes (id, line_id, take_no, file_rel_path, duration_sec, sample_rate, "
            "seed, base_seed, candidate_index, fingerprint, fingerprint_parts_json, conditions_json, created_at) "
            "VALUES ('take', ?, 1, ?, 1, 48000, 1, 1, 0, '', '{}', '{}', '')",
            (line["id"], relative),
        )
    path = data_dir / relative
    path.parent.mkdir(parents=True)
    return path


def write_pcm(path, frames, width=2, channels=1):
    with wave.open(str(path), "wb") as wav:
        wav.setparams((channels, width, RATE, 0, "NONE", "not compressed"))
        wav.writeframes(b"".join(
            (value + 128).to_bytes(1) if width == 1 else value.to_bytes(width, "little", signed=True)
            for frame in frames for value in frame
        ))


def waveform(client):
    response = client.get("/api/v1/takes/take/waveform")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    return response.json()


@pytest.mark.parametrize("width", [1, 2, 3, 4])
def test_pcm_depths_and_fixed_scale(client, audio, width):
    full_scale = (1 << (8 * width - 1)) - 1
    # Two frames per bin, with the largest absolute sample in the second channel.
    frames = [(0, 0), (0, full_scale // 2), (1, full_scale), (-full_scale - 1, 0)]
    write_pcm(audio, frames + [(0, 0)] * (2 * PEAK_COUNT - len(frames)), width, channels=2)
    result = waveform(client)
    assert result["duration_sec"] == 2 * PEAK_COUNT / RATE
    assert result["peaks"] == [pytest.approx((full_scale // 2) / full_scale), 1.0] + [0.0] * (PEAK_COUNT - 2)


@pytest.mark.parametrize("frames", [[], [(32767,)]])
def test_short_and_empty_pcm(client, audio, frames):
    write_pcm(audio, frames)
    result = waveform(client)
    assert result["duration_sec"] == len(frames) / RATE
    assert len(result["peaks"]) == PEAK_COUNT
    assert sum(result["peaks"]) == len(frames)


def test_cache_hit_invalidation_and_repair(client, audio, data_dir, monkeypatch):
    read = waveform_service._read_waveform
    decoded = []

    def count_reads(path):
        decoded.append(path)
        return read(path)

    monkeypatch.setattr(waveform_service, "_read_waveform", count_reads)
    write_pcm(audio, [(0,)] * PEAK_COUNT)
    original = audio.read_bytes()
    first = waveform(client)
    assert waveform(client) == first
    assert decoded == [audio]
    assert audio.read_bytes() == original

    cache = data_dir / "cache" / "waveforms" / "take.json"
    assert list(cache.parent.iterdir()) == [cache]
    before = audio.stat()
    write_pcm(audio, [(500,)] * PEAK_COUNT)
    os.utime(audio, ns=(before.st_atime_ns, before.st_mtime_ns + 1_000_000_000))
    assert audio.stat().st_size == before.st_size
    second = waveform(client)
    assert second["peaks"][0] == pytest.approx(500 / 32767)

    before = audio.stat()
    write_pcm(audio, [(500,)] * (PEAK_COUNT + 1))
    os.utime(audio, ns=(before.st_atime_ns, before.st_mtime_ns))
    third = waveform(client)
    assert third["duration_sec"] == (PEAK_COUNT + 1) / RATE

    cache.write_bytes(b"{broken}")
    assert waveform(client) == third
    cache.unlink()
    assert waveform(client) == third
    assert waveform(client) == third
    assert decoded == [audio] * 5


@pytest.mark.parametrize("kind", ["float", "truncated"])
def test_unsupported_waveform(client, audio, kind):
    write_pcm(audio, [(1200,)] * PEAK_COUNT, width=4)
    pcm = bytearray(audio.read_bytes())
    if kind == "float":
        pcm[20:22] = b"\x03\x00"  # WAVE_FORMAT_IEEE_FLOAT
    else:
        del pcm[-4:]
    audio.write_bytes(pcm)
    response = client.get("/api/v1/takes/take/waveform")
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "waveform_unsupported"


@pytest.mark.parametrize("state", ["missing", "deleted", "outside"])
def test_waveform_checks_the_same_source_as_audio(client, audio, data_dir, state):
    if state != "missing":
        write_pcm(audio, [(0,)])
        waveform(client)  # A cache entry cannot make an unavailable take readable.
        with client.app.state.container.db.transaction() as conn:
            if state == "deleted":
                conn.execute("UPDATE takes SET file_deleted_at = 'deleted' WHERE id = 'take'")
            else:
                write_pcm(data_dir.parent / "outside.wav", [(0,)])
                conn.execute("UPDATE takes SET file_rel_path = '../outside.wav' WHERE id = 'take'")
    for endpoint in ("waveform", "audio"):
        assert client.get(f"/api/v1/takes/take/{endpoint}").status_code == 404
