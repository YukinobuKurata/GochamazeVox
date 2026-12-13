"""Read and join uncompressed integer PCM WAV files without an audio dependency."""
from __future__ import annotations

import itertools
import wave
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from app.domain.audio_io import as_wav_path
from app.domain.subtitles import round_half_up


@dataclass(frozen=True)
class PcmFormat:
    channels: int
    width: int
    rate: int

    @property
    def frame_bytes(self) -> int:
        return self.width * self.channels


@dataclass(frozen=True)
class WavInfo:
    format: PcmFormat
    frames: int

    @classmethod
    def read(cls, path: Path, *, ffmpeg_path: str = "") -> WavInfo:
        if path.suffix.lower() == ".wav":
            with wave.open(str(path), "rb") as source:
                fmt = PcmFormat(source.getnchannels(), source.getsampwidth(), source.getframerate())
                return cls(fmt, source.getnframes())
        with as_wav_path(path, ffmpeg_path=ffmpeg_path) as wav_path, wave.open(str(wav_path), "rb") as source:
            fmt = PcmFormat(source.getnchannels(), source.getsampwidth(), source.getframerate())
            return cls(fmt, source.getnframes())

    def frames_at(self, rate: int) -> int:
        return round_half_up(Fraction(self.frames * rate, self.format.rate))


def common_format(infos: list[WavInfo]) -> PcmFormat:
    # On a tie, retain the format encountered first in the script.
    return Counter(info.format for info in infos).most_common(1)[0][0]


def _convert(raw: bytes, source: PcmFormat, target: PcmFormat, frame_count: int) -> bytes:
    # WAV's 8-bit samples are unsigned. Scale other widths about zero.
    if source.width == 1:
        values = (byte - 128 for byte in raw)
    else:
        values = (
            int.from_bytes(raw[i:i + source.width], "little", signed=True)
            for i in range(0, len(raw), source.width)
        )
    frames = list(itertools.batched(values, source.channels))
    if source.channels != target.channels:
        frames = [(sum(frame) / len(frame),) * target.channels for frame in frames]
    scale = 2 ** (8 * (target.width - source.width))
    limit = 1 << (target.width * 8 - 1)
    result = bytearray()
    for index in range(frame_count):
        position, remainder = divmod(index * source.rate, target.rate)
        next_position = min(position + 1, len(frames) - 1)
        fraction = remainder / target.rate
        for left, right in zip(frames[position], frames[next_position], strict=True):
            sample = min(limit - 1, max(-limit, round((left + (right - left) * fraction) * scale)))
            if target.width == 1:
                result.append(sample + 128)
            else:
                result.extend(sample.to_bytes(target.width, "little", signed=True))
    return bytes(result)


def write_combined_wav(
    path: Path,
    sources: list[tuple[Path, WavInfo]],
    fmt: PcmFormat,
    spans: list[tuple[int, int]],
    *,
    ffmpeg_path: str = "",
) -> None:
    silence = (b"\x80" if fmt.width == 1 else b"\0" * fmt.width) * fmt.channels
    with path.open("xb") as output, wave.open(output, "wb") as target:
        target.setparams((fmt.channels, fmt.width, fmt.rate, spans[-1][1], "NONE", "not compressed"))
        cursor = 0
        for (source_path, info), (start, end) in zip(sources, spans, strict=True):
            while cursor < start:
                count = min(start - cursor, 65536)
                target.writeframesraw(silence * count)
                cursor += count
            with as_wav_path(source_path, ffmpeg_path=ffmpeg_path) as wav_path, wave.open(str(wav_path), "rb") as source:
                if info.format == fmt:
                    remaining = info.frames
                    while remaining:
                        count = min(remaining, 65536)
                        chunk = source.readframes(count)
                        if len(chunk) != count * fmt.frame_bytes:
                            raise wave.Error("truncated WAV")
                        target.writeframesraw(chunk)
                        remaining -= count
                else:
                    raw = source.readframes(info.frames)
                    if len(raw) != info.frames * info.format.frame_bytes:
                        raise wave.Error("truncated WAV")
                    target.writeframesraw(_convert(raw, info.format, fmt, end - start))
            cursor = end
