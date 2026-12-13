"""Audio format conversion and FFmpeg boundary (D-54).

The Irodori-TTS v5 worker always writes uncompressed PCM WAV. When MP3 storage or
export is chosen, the backend converts through this boundary with ``shell=False``,
``-nostdin`` and atomic temporary-file replacement. Automated tests can swap the
codec backend via :func:`use_codec_for_tests`; production never exposes a fake codec.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import wave
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory, mkstemp
from typing import Any, Literal, Protocol

AudioFormat = Literal["wav", "mp3"]
AUDIO_FORMATS: tuple[AudioFormat, ...] = ("wav", "mp3")
MP3_BITRATES_KBPS: tuple[int, ...] = (128, 192)
DEFAULT_MP3_BITRATE_KBPS = 192
_FAKE_MAGIC = b"ID3\x04\x00\x00\x00\x00\x00\x00GVMP3\x00"


class AudioCodecError(Exception):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(detail or code)
        self.code = code
        self.detail = detail


def audio_ext(fmt: str) -> str:
    if fmt == "mp3":
        return ".mp3"
    if fmt == "wav":
        return ".wav"
    raise ValueError(f"unsupported audio format: {fmt!r}")


def audio_media_type(path: Path | str) -> str:
    return "audio/mpeg" if Path(path).suffix.lower() == ".mp3" else "audio/wav"


def is_mp3_bytes(data: bytes) -> bool:
    return data.startswith(b"ID3") or (len(data) >= 2 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0)


def is_wav_bytes(data: bytes) -> bool:
    return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE"


def estimate_mp3_bytes(duration_sec: float, bitrate_kbps: int = DEFAULT_MP3_BITRATE_KBPS) -> int:
    seconds = max(0.0, float(duration_sec))
    return max(512, round(seconds * int(bitrate_kbps) * 1000 / 8) + 512)


def _temp_part(target: Path, ext: str) -> Path:
    # Reserve a short unique name. A part left by an earlier run is never ours to delete.
    fd, path = mkstemp(dir=target.parent, prefix=".gv-", suffix=f".part{ext}")
    os.close(fd)
    return Path(path)


def _commit_part(part: Path, target: Path, *, overwrite: bool) -> None:
    if overwrite:
        os.replace(part, target)
        return
    # Reserve the target exclusively first so an existing file is never clobbered.
    with target.open("xb"):
        pass
    try:
        os.replace(part, target)
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def _winget_ffmpeg() -> Path | None:
    local_app = os.environ.get("LOCALAPPDATA")
    if not local_app:
        return None
    root = Path(local_app) / "Microsoft" / "WinGet"
    link = root / "Links" / "ffmpeg.exe"
    if link.is_file():
        return link.resolve()
    packages = root / "Packages"
    if not packages.is_dir():
        return None
    for pkg in sorted(packages.glob("Gyan.FFmpeg*")):
        for exe in sorted(pkg.rglob("ffmpeg.exe")):
            if exe.is_file():
                return exe.resolve()
    return None


def find_ffmpeg(configured: str = "") -> Path | None:
    explicit = configured.strip()
    if explicit:
        candidate = Path(explicit)
        return candidate.resolve() if candidate.is_file() else None
    found = shutil.which("ffmpeg")
    if found:
        path = Path(found)
        if path.is_file():
            return path.resolve()
    winget = _winget_ffmpeg()
    if winget is not None:
        return winget
    if os.name == "nt":
        for raw in (r"C:\Program Files\ffmpeg\bin\ffmpeg.exe", r"C:\ffmpeg\bin\ffmpeg.exe"):
            candidate = Path(raw)
            if candidate.is_file():
                return candidate.resolve()
    return None


class CodecBackend(Protocol):
    def probe(self, configured: str = "") -> dict[str, Any]: ...
    def encode_wav_to_mp3(self, wav_path: Path, part_mp3: Path, bitrate_kbps: int, configured: str = "") -> None: ...
    def decode_mp3_to_wav(self, mp3_path: Path, part_wav: Path, configured: str = "") -> None: ...


class FfmpegCodec:
    """Production codec backed by external ``ffmpeg`` invoked with ``shell=False``."""

    def probe(self, configured: str = "") -> dict[str, Any]:
        binary = find_ffmpeg(configured)
        return {"available": binary is not None, "path": str(binary) if binary else None}

    def _binary(self, configured: str) -> Path:
        binary = find_ffmpeg(configured)
        if binary is None:
            raise AudioCodecError("ffmpeg_not_found", configured or "ffmpeg")
        return binary

    def encode_wav_to_mp3(self, wav_path: Path, part_mp3: Path, bitrate_kbps: int, configured: str = "") -> None:
        ffmpeg = self._binary(configured)
        cmd = [
            str(ffmpeg), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-i", str(wav_path), "-vn", "-c:a", "libmp3lame", "-b:a", f"{int(bitrate_kbps)}k",
            "-f", "mp3", str(part_mp3),
        ]
        try:
            proc = subprocess.run(
                cmd, shell=False, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
            )
        except FileNotFoundError as exc:
            raise AudioCodecError("ffmpeg_not_found", str(ffmpeg)) from exc
        except (OSError, subprocess.SubprocessError) as exc:
            raise AudioCodecError("audio_encode_failed", str(exc)) from exc
        if proc.returncode != 0:
            raise AudioCodecError("audio_encode_failed", (proc.stderr or "").strip()[:500])

    def decode_mp3_to_wav(self, mp3_path: Path, part_wav: Path, configured: str = "") -> None:
        ffmpeg = self._binary(configured)
        cmd = [
            str(ffmpeg), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-i", str(mp3_path), "-vn", "-acodec", "pcm_s16le", "-f", "wav", str(part_wav),
        ]
        try:
            proc = subprocess.run(
                cmd, shell=False, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
            )
        except FileNotFoundError as exc:
            raise AudioCodecError("ffmpeg_not_found", str(ffmpeg)) from exc
        except (OSError, subprocess.SubprocessError) as exc:
            raise AudioCodecError("audio_decode_failed", str(exc)) from exc
        if proc.returncode != 0:
            raise AudioCodecError("audio_decode_failed", (proc.stderr or "").strip()[:500])


class FakeMp3Codec:
    """Deterministic in-memory test double for unit tests only (never used in production)."""

    def __init__(self, *, available: bool = True, path: str = "fake-ffmpeg") -> None:
        self.available = available
        self.path = path

    def probe(self, configured: str = "") -> dict[str, Any]:
        if not self.available:
            return {"available": False, "path": None}
        return {"available": True, "path": configured.strip() or self.path}

    def encode_wav_to_mp3(self, wav_path: Path, part_mp3: Path, bitrate_kbps: int, configured: str = "") -> None:
        if not self.available:
            raise AudioCodecError("ffmpeg_not_found", configured or "ffmpeg")
        try:
            with wave.open(str(wav_path), "rb") as src:
                channels, width, rate, nframes = (
                    src.getnchannels(), src.getsampwidth(), src.getframerate(), src.getnframes(),
                )
                pcm = src.readframes(nframes)
        except (OSError, EOFError, wave.Error) as exc:
            raise AudioCodecError("audio_encode_failed", str(exc)) from exc
        header = f"{channels},{width},{rate},{bitrate_kbps}\n".encode("ascii")
        compressed = zlib.compress(pcm, level=9)
        target_len = estimate_mp3_bytes(nframes / rate if rate else 0.0, bitrate_kbps)
        body = _FAKE_MAGIC + len(header).to_bytes(2, "big") + header + len(compressed).to_bytes(4, "big") + compressed
        if len(body) < target_len:
            body += b"\x00" * (target_len - len(body))
        part_mp3.write_bytes(body)

    def decode_mp3_to_wav(self, mp3_path: Path, part_wav: Path, configured: str = "") -> None:
        if not self.available:
            raise AudioCodecError("ffmpeg_not_found", configured or "ffmpeg")
        raw = mp3_path.read_bytes()
        if not raw.startswith(_FAKE_MAGIC):
            raise AudioCodecError("audio_decode_failed", "not a FakeMp3Codec payload")
        try:
            pos = len(_FAKE_MAGIC)
            hlen = int.from_bytes(raw[pos:pos + 2], "big")
            pos += 2
            channels, width, rate, _ = (int(x) for x in raw[pos:pos + hlen].decode("ascii").strip().split(","))
            pos += hlen
            clen = int.from_bytes(raw[pos:pos + 4], "big")
            pos += 4
            pcm = zlib.decompress(raw[pos:pos + clen])
            with wave.open(str(part_wav), "wb") as out:
                out.setnchannels(channels)
                out.setsampwidth(width)
                out.setframerate(rate)
                out.writeframes(pcm)
        except Exception as exc:  # noqa: BLE001
            raise AudioCodecError("audio_decode_failed", str(exc)) from exc


_codec: CodecBackend = FfmpegCodec()


@contextmanager
def use_codec_for_tests(codec: CodecBackend) -> Iterator[CodecBackend]:
    global _codec
    previous = _codec
    _codec = codec
    try:
        yield codec
    finally:
        _codec = previous


def probe_ffmpeg(configured: str = "") -> dict[str, Any]:
    return _codec.probe(configured)


def ensure_ffmpeg(configured: str = "") -> str:
    info = _codec.probe(configured)
    if not info.get("available") or not info.get("path"):
        raise AudioCodecError("ffmpeg_not_found", configured or "ffmpeg")
    return str(info["path"])


def encode_wav_to_mp3(
    wav_path: Path,
    mp3_path: Path,
    *,
    bitrate_kbps: int = DEFAULT_MP3_BITRATE_KBPS,
    ffmpeg_path: str = "",
    overwrite: bool = False,
) -> Path:
    if bitrate_kbps not in MP3_BITRATES_KBPS:
        raise ValueError(f"unsupported MP3 bitrate: {bitrate_kbps}")
    if not wav_path.is_file():
        raise FileNotFoundError(str(wav_path))
    if not overwrite and mp3_path.exists():
        raise FileExistsError(str(mp3_path))
    mp3_path.parent.mkdir(parents=True, exist_ok=True)
    part = _temp_part(mp3_path, ".mp3")
    try:
        _codec.encode_wav_to_mp3(wav_path, part, bitrate_kbps, ffmpeg_path)
        if not part.is_file() or part.stat().st_size == 0:
            raise AudioCodecError("audio_encode_failed", "empty MP3 output")
        with part.open("rb") as f:
            head = f.read(16)
        if not is_mp3_bytes(head):
            raise AudioCodecError("audio_encode_failed", "invalid MP3 header")
        _commit_part(part, mp3_path, overwrite=overwrite)
    finally:
        part.unlink(missing_ok=True)
    return mp3_path


def decode_to_wav(
    source_path: Path,
    wav_path: Path,
    *,
    ffmpeg_path: str = "",
    overwrite: bool = False,
) -> Path:
    if not source_path.is_file():
        raise FileNotFoundError(str(source_path))
    if not overwrite and wav_path.exists():
        raise FileExistsError(str(wav_path))
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    part = _temp_part(wav_path, ".wav")
    try:
        if source_path.suffix.lower() == ".wav":
            shutil.copyfile(source_path, part)
        else:
            _codec.decode_mp3_to_wav(source_path, part, ffmpeg_path)
        if not part.is_file() or part.stat().st_size < 44:
            raise AudioCodecError("audio_decode_failed", "empty WAV output")
        with part.open("rb") as f:
            head = f.read(12)
        if not is_wav_bytes(head):
            raise AudioCodecError("audio_decode_failed", "invalid WAV header")
        _commit_part(part, wav_path, overwrite=overwrite)
    finally:
        part.unlink(missing_ok=True)
    return wav_path


@contextmanager
def as_wav_path(source_path: Path, *, ffmpeg_path: str = "") -> Iterator[Path]:
    """Yield ``source_path`` directly for WAV, or a decoded temporary WAV for MP3."""
    if not source_path.is_file():
        raise FileNotFoundError(str(source_path))
    if source_path.suffix.lower() == ".wav":
        yield source_path
        return
    with TemporaryDirectory(prefix="gv-wav-") as temp_dir:
        decoded = Path(temp_dir) / "decoded.wav"
        decode_to_wav(source_path, decoded, ffmpeg_path=ffmpeg_path, overwrite=True)
        yield decoded
