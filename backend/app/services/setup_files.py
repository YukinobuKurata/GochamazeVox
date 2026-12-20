"""Trusted at launch only. No executable or arbitrary path supplied by MCP."""

import hashlib
import io
import os
import stat
import struct
import unicodedata
import wave
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath

from app.core.security import is_safe_name
from app.services.character_assets import MAX_AUDIO_BYTES
from app.services.env_service import bundled_tokenizer, runtime_items


def plain(value):
    return all(unicodedata.category(ch)[0] != "C" and ch not in "\u2028\u2029" for ch in value)


def local(path: Path):
    if (
        not (path.is_absolute() and plain(str(path)))
        or ".." in path.parts
        or path.drive.startswith("\\")
    ):
        raise ValueError("local absolute path required")
    if os.name == "nt":
        import ctypes

        if ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor)) not in (2, 3, 6):
            raise ValueError("local volume required")
    for part in [*reversed(path.parents), path]:
        info = part.lstat()
        if (
            stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValueError("links are not allowed")
    return path


def identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def checked(path, *, audio=False):
    info = local(path).stat()
    if not stat.S_ISREG(info.st_mode) or (not info.st_size and path.suffix != ".py"):
        raise ValueError("missing file")
    if audio and (info.st_nlink != 1 or info.st_size > MAX_AUDIO_BYTES):
        raise ValueError("invalid input")
    return identity(info)


def read_wav(path, remaining=MAX_AUDIO_BYTES):
    if path.suffix.lower() != ".wav" or not is_safe_name(path.name):
        raise ValueError("invalid WAV name")
    expected = checked(path, audio=True)
    if expected[2] > remaining:
        raise ValueError("WAV limit")
    with path.open("rb") as stream:
        # Windows stat and fstat can report different ctime for the same file.
        if (
            identity(os.fstat(stream.fileno()))[:4] != expected[:4]
            or checked(path, audio=True) != expected
        ):
            raise ValueError("source changed")
        data = stream.read(expected[2] + 1)
        if len(data) != expected[2] or checked(path, audio=True) != expected:
            raise ValueError("source changed")
    try:
        with wave.open(io.BytesIO(data)) as wav:
            frames = wav.getnframes()
            size = frames * wav.getnchannels() * wav.getsampwidth()
            if (
                not frames
                or not wav.getframerate()
                or size > len(data)
                or len(wav.readframes(frames)) != size
            ):
                raise ValueError("incomplete PCM")
            duration = frames / wav.getframerate()
    except (wave.Error, EOFError, ZeroDivisionError, struct.error) as exc:
        raise ValueError("invalid WAV") from exc
    if not 0 < duration <= 86400:
        raise ValueError("unsupported duration")
    return data, {"sha256": hashlib.sha256(data).hexdigest(), "seconds": duration}


def engine_identity(settings):
    for value in ("itts_v5_dir", "itts_v5_python", "model_normal_path"):
        local(Path(settings[value]))
    if not all(i["ok"] for i in runtime_items(settings)):
        raise ValueError("unsupported runtime")
    root = Path(settings["itts_v5_dir"])
    model = Path(settings["model_normal_path"])
    tokenizer = bundled_tokenizer(model)
    paths = [
        Path(settings["itts_v5_python"]),
        model,
        tokenizer / "tokenizer_config.json",
        *sorted((root / "irodori_tts").rglob("*.py")),
        *sorted(p for p in tokenizer.glob("*.json") if p.name != "tokenizer_config.json"),
    ]
    return [(str(path), checked(path)) for path in paths]


@dataclass(frozen=True)
class Profile:
    inbox: Path | None = None
    files: dict[str, Path] = field(default_factory=dict)
    engine: dict[str, str] = field(default_factory=dict)
    stamp: list = field(init=False)
    hashes: dict = field(init=False)
    folder_id: tuple = field(init=False)

    def __post_init__(self):
        if self.inbox and not local(self.inbox).is_dir():
            raise ValueError("inbox directory required")
        object.__setattr__(self, "folder_id", identity(self.inbox.stat())[:2] if self.inbox else ())
        if self.inbox and self.engine:
            for value in self.engine.values():
                if Path(value).is_relative_to(self.inbox) or self.inbox.is_relative_to(Path(value)):
                    raise ValueError("separate runtime and input folders required")
        for key, path in self.files.items():
            if not is_safe_name(key) or "." in key or not plain(key):
                raise ValueError("invalid asset id")
            if path.suffix.lower() != ".wav":
                raise ValueError("WAV required")
            checked(path, audio=True)
        hashes = {}
        if self.engine:
            if set(self.engine) != {"itts_v5_dir", "itts_v5_python", "model_normal_path"}:
                raise ValueError("incomplete runtime")
            for value in self.engine.values():
                if not value.strip() or value != value.strip():
                    raise ValueError("invalid runtime path")
                local(Path(value))
            stamp = engine_identity(self.engine | {"model_kind": "normal"})
            for key in ("itts_v5_python", "model_normal_path"):
                with Path(self.engine[key]).open("rb") as stream:
                    hashes[key] = hashlib.file_digest(stream, "sha256").hexdigest()
            object.__setattr__(self, "stamp", stamp)
            self.verify()
        object.__setattr__(self, "hashes", hashes)

    def verify(self):
        if self.engine and self.stamp != engine_identity(self.engine | {"model_kind": "normal"}):
            raise ValueError("runtime changed")

    def source(self, key):
        if key in self.files:
            return self.files[key]
        if (
            not self.inbox
            or not is_safe_name(key)
            or not plain(key)
            or not key.lower().endswith(".wav")
            or PureWindowsPath(key).is_reserved()
            or identity(local(self.inbox).stat())[:2] != self.folder_id
        ):
            raise ValueError("unknown asset")
        return self.inbox / key
