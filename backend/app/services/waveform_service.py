"""Fast, lazy-generated, disk-cached waveform peak extraction (Phase 4C).

Design notes:
- Uses Python standard library (`wave` + `array` / `struct`) for WAV files (zero extra dependencies).
- Falls back to FFmpeg mono s16le pipe for non-WAV formats (FLAC/MP3/M4A/OGG).
- Caches normalized peaks [0.0 .. 1.0] in `user-data/cache/waveforms/` keyed by
  `(sha1(resolved_path), file_size, mtime_ns, points)` so repeated fetches are instant
  and any on-disk file update invalidates the cache automatically.
"""
from __future__ import annotations

import array
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path
from typing import Any

from app.core.config import AppPaths


def _extract_peaks_from_pcm16_bytes(raw: bytes, channels: int, points: int) -> list[float]:
    if not raw or points <= 0:
        return [0.0] * max(1, points)
    samples = array.array("h")
    usable_len = (len(raw) // 2) * 2
    samples.frombytes(raw[:usable_len])
    if sys.byteorder == "big":
        samples.byteswap()
    total_samples = len(samples)
    if total_samples == 0:
        return [0.0] * points
    ch = max(1, channels)
    total_frames = total_samples // ch
    if total_frames <= 0:
        return [0.0] * points

    peaks: list[float] = []
    # Stride sampling if a bucket has huge numbers of frames so even long WAVs stay sub-20ms
    for i in range(points):
        f_start = (i * total_frames) // points
        f_end = ((i + 1) * total_frames) // points
        if f_end <= f_start:
            f_end = min(total_frames, f_start + 1)
        s_start = f_start * ch
        s_end = min(total_samples, f_end * ch)
        bucket_len = s_end - s_start
        step = max(1, bucket_len // 256)
        max_abs = 0
        for idx in range(s_start, s_end, step):
            v = abs(samples[idx])
            if v > max_abs:
                max_abs = v
        peaks.append(round(min(1.0, max_abs / 32768.0), 4))
    return peaks


def _extract_peaks_wav(wav_path: Path, points: int) -> dict[str, Any]:
    with wave.open(str(wav_path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        rate = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)

    duration_ms = int(round((nframes / float(rate)) * 1000.0)) if rate > 0 else 0
    if nframes == 0 or not raw:
        return {
            "points": points,
            "peaks": [0.0] * points,
            "duration_ms": duration_ms,
            "sample_rate": rate,
            "channels": channels,
        }

    if sampwidth == 2:
        peaks = _extract_peaks_from_pcm16_bytes(raw, channels, points)
    elif sampwidth == 1:
        # 8-bit unsigned PCM (0..255, centered at 128)
        total = len(raw)
        ch = max(1, channels)
        total_frames = total // ch
        peaks = []
        for i in range(points):
            f_start = (i * total_frames) // points
            f_end = max(f_start + 1, ((i + 1) * total_frames) // points)
            s_start = f_start * ch
            s_end = min(total, f_end * ch)
            step = max(1, (s_end - s_start) // 256)
            max_abs = 0
            for idx in range(s_start, s_end, step):
                v = abs(raw[idx] - 128)
                if v > max_abs:
                    max_abs = v
            peaks.append(round(min(1.0, max_abs / 128.0), 4))
    elif sampwidth == 3:
        # 24-bit signed little-endian PCM
        ch = max(1, channels)
        frame_bytes = 3 * ch
        total_frames = len(raw) // frame_bytes
        peaks = []
        for i in range(points):
            f_start = (i * total_frames) // points
            f_end = max(f_start + 1, ((i + 1) * total_frames) // points)
            step = max(1, (f_end - f_start) // 128)
            max_abs = 0
            for fr in range(f_start, min(total_frames, f_end), step):
                off = fr * frame_bytes
                b0, b1, b2 = raw[off], raw[off + 1], raw[off + 2]
                val = b0 | (b1 << 8) | (b2 << 16)
                if val & 0x800000:
                    val -= 0x1000000
                v = abs(val)
                if v > max_abs:
                    max_abs = v
            peaks.append(round(min(1.0, max_abs / 8388608.0), 4))
    elif sampwidth == 4:
        # 32-bit signed PCM
        ch = max(1, channels)
        frame_bytes = 4 * ch
        total_frames = len(raw) // frame_bytes
        peaks = []
        for i in range(points):
            f_start = (i * total_frames) // points
            f_end = max(f_start + 1, ((i + 1) * total_frames) // points)
            step = max(1, (f_end - f_start) // 128)
            max_abs = 0
            for fr in range(f_start, min(total_frames, f_end), step):
                off = fr * frame_bytes
                (val,) = struct.unpack_from("<i", raw, off)
                v = abs(val)
                if v > max_abs:
                    max_abs = v
            peaks.append(round(min(1.0, max_abs / 2147483648.0), 4))
    else:
        peaks = [0.0] * points

    return {
        "points": points,
        "peaks": peaks,
        "duration_ms": duration_ms,
        "sample_rate": rate,
        "channels": channels,
    }


def _extract_peaks_ffmpeg_fallback(audio_path: Path, points: int) -> dict[str, Any]:
    exe = shutil.which("ffmpeg")
    if not exe:
        return {
            "points": points,
            "peaks": [0.0] * points,
            "duration_ms": 0,
            "sample_rate": 16000,
            "channels": 1,
        }
    proc = subprocess.run(
        [
            exe,
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(audio_path),
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "s16le",
            "pipe:1",
        ],
        capture_output=True,
        timeout=30,
        shell=False,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout:
        return {
            "points": points,
            "peaks": [0.0] * points,
            "duration_ms": 0,
            "sample_rate": 16000,
            "channels": 1,
        }
    raw = proc.stdout
    nframes = len(raw) // 2
    duration_ms = int(round((nframes / 16000.0) * 1000.0))
    peaks = _extract_peaks_from_pcm16_bytes(raw, 1, points)
    return {
        "points": points,
        "peaks": peaks,
        "duration_ms": duration_ms,
        "sample_rate": 16000,
        "channels": 1,
    }


def get_or_compute_waveform(
    paths: AppPaths,
    audio_path: Path,
    *,
    points: int = 160,
) -> dict[str, Any]:
    """Return cached or freshly computed waveform peaks for an audio file."""
    p = Path(audio_path).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"音声ファイルが見つかりません: {p}")

    clamped_points = max(24, min(400, int(points)))
    st = p.stat()
    key_hash = hashlib.sha1(str(p).lower().encode("utf-8")).hexdigest()[:16]
    cache_dir = paths.cache_dir / "waveforms"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / f"{key_hash}_{st.st_size}_{st.st_mtime_ns}_{clamped_points}.json"

    if cache_file.is_file():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            cached["cached"] = True
            return cached
        except Exception:
            pass

    if p.suffix.lower() == ".wav":
        try:
            data = _extract_peaks_wav(p, clamped_points)
        except Exception:
            data = _extract_peaks_ffmpeg_fallback(p, clamped_points)
    else:
        data = _extract_peaks_ffmpeg_fallback(p, clamped_points)

    # Atomic write to cache
    tmp = cache_file.with_name(f".{cache_file.name}.tmp.{os.getpid()}")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, cache_file)
    except OSError:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass

    data["cached"] = False
    return data
