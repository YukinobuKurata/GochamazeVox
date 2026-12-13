"""Fixed-scale peaks from PCM takes and their disposable disk cache."""
from __future__ import annotations

import struct
import wave
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated

from pydantic import BaseModel, Field, ValidationError

from app.core.errors import AppError
from app.core.security import is_safe_name, is_within
from app.domain.audio_io import AudioCodecError, as_wav_path

PEAK_COUNT = 400


class Waveform(BaseModel):
    duration_sec: float = Field(ge=0, allow_inf_nan=False)
    peaks: list[Annotated[float, Field(ge=0, le=1)]] = Field(min_length=PEAK_COUNT, max_length=PEAK_COUNT)


class CachedWaveform(BaseModel):
    size: int
    mtime_ns: int
    waveform: Waveform


def _max_amplitude(data: bytes, width: int) -> int:
    if width == 1:
        # 8-bit WAV PCM is unsigned, with silence at 128.
        return max(128 - min(data), max(data) - 128)
    if width == 3:
        return max(abs(int.from_bytes(data[i:i + 3], "little", signed=True)) for i in range(0, len(data), 3))
    return max(abs(sample) for (sample,) in struct.iter_unpack("<h" if width == 2 else "<i", data))


def _read_waveform(path: Path, *, ffmpeg_path: str = "") -> Waveform:
    try:
        with as_wav_path(path, ffmpeg_path=ffmpeg_path) as wav_path, wave.open(str(wav_path), "rb") as wav:
            width = wav.getsampwidth()
            rate = wav.getframerate()
            if width not in (1, 2, 3, 4) or rate <= 0 or wav.getcomptype() != "NONE":
                raise wave.Error("unsupported sample format")
            frame_count = wav.getnframes()
            frame_size = width * wav.getnchannels()
            full_scale = (1 << (8 * width - 1)) - 1
            peaks = []
            start = 0
            for index in range(PEAK_COUNT):
                # A frame belongs to the interval containing its start time.
                end = ((index + 1) * frame_count + PEAK_COUNT - 1) // PEAK_COUNT
                count = end - start
                data = wav.readframes(count) if count else b""
                if len(data) != count * frame_size:
                    raise wave.Error("truncated PCM data")
                peak = _max_amplitude(data, width) if data else 0
                peaks.append(min(1.0, peak / full_scale))
                start = end
            return Waveform(duration_sec=frame_count / rate, peaks=peaks)
    except FileNotFoundError as exc:
        raise AppError("not_found", status=404, params={"what": "take_file"}) from exc
    except AudioCodecError as exc:
        if exc.code == "ffmpeg_not_found":
            raise AppError("ffmpeg_not_found", status=409) from exc
        raise AppError("waveform_unsupported", status=415) from exc
    except (wave.Error, EOFError, OSError, RuntimeError) as exc:
        raise AppError("waveform_unsupported", status=415) from exc


def _write_cache(path: Path, entry: CachedWaveform) -> None:
    temp_path = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as temp:
            temp_path = Path(temp.name)
            temp.write(entry.model_dump_json().encode("utf-8"))
        temp_path.replace(path)
    except OSError:
        # A concurrent cleanup or an unwritable cache must not block playback.
        pass
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass


def take_waveform(path: Path, data_dir: Path, cache_dir: Path, take_id: str, *, ffmpeg_path: str = "") -> Waveform:
    cache_path = cache_dir / "waveforms" / f"{take_id}.json"
    if not is_safe_name(take_id) or not is_within(cache_path, data_dir):
        return _read_waveform(path, ffmpeg_path=ffmpeg_path) if ffmpeg_path else _read_waveform(path)
    try:
        stamp = path.stat()
    except FileNotFoundError as exc:
        raise AppError("not_found", status=404, params={"what": "take_file"}) from exc
    try:
        cached = CachedWaveform.model_validate_json(cache_path.read_bytes())
        if (cached.size, cached.mtime_ns) == (stamp.st_size, stamp.st_mtime_ns):
            return cached.waveform
    except (OSError, ValidationError):
        pass

    result = _read_waveform(path, ffmpeg_path=ffmpeg_path) if ffmpeg_path else _read_waveform(path)
    _write_cache(cache_path, CachedWaveform(size=stamp.st_size, mtime_ns=stamp.st_mtime_ns, waveform=result))
    return result
