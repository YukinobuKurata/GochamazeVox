"""Validation for speaker assets and archives, without loading a model or an image library."""
from __future__ import annotations

import hashlib
import io
import json
import stat
import struct
import wave
import zlib
from pathlib import PureWindowsPath
from zipfile import BadZipFile, ZipFile

from app.core.errors import AppError
from app.core.security import is_safe_name

MAX_ARCHIVE_BYTES = 256 * 1024 * 1024
MAX_AUDIO_BYTES = 64 * 1024 * 1024
MAX_IMAGE_BYTES = 1024 * 1024
BASE_MODEL = "Irodori-TTS-v5-Small"
LORA_FILES = {"adapter_config.json", "adapter_model.safetensors", "irodori_lora_metadata.json"}
AUDIO_SUFFIXES = {".wav", ".flac", ".mp3", ".ogg", ".opus", ".m4a", ".aac", ".webm"}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check_image(data: bytes) -> None:
    if (
        len(data) > MAX_IMAGE_BYTES
        or not data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR")
        or data[16:24] != struct.pack(">II", 256, 256)
    ):
        raise AppError("character_image_invalid", status=422)


def audio_duration(name: str, data: bytes, duration: float | None) -> float:
    suffix = PureWindowsPath(name).suffix.lower()
    if suffix == ".wav":
        try:
            with wave.open(io.BytesIO(data), "rb") as wav:
                count = wav.getnframes()
                if len(wav.readframes(count)) != count * wav.getnchannels() * wav.getsampwidth():
                    raise ValueError("incomplete WAV")
                duration = count / wav.getframerate()
        except wave.Error:
            # Browser decoding also supports IEEE float WAV and other audio formats.
            if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
                duration = None
        except (EOFError, ValueError, OverflowError):
            duration = None
    elif not _audio_signature(suffix, data):
        duration = None
    if not is_safe_name(name) or suffix not in AUDIO_SUFFIXES or not 0 < len(data) <= MAX_AUDIO_BYTES or not duration or not 0 < duration <= 86400:
        raise AppError("character_audio_invalid", status=422)
    return duration


def _audio_signature(suffix: str, data: bytes) -> bool:
    if suffix == ".flac":
        return data.startswith(b"fLaC")
    if suffix in {".ogg", ".opus"}:
        return data.startswith(b"OggS")
    if suffix == ".webm":
        return data.startswith(b"\x1aE\xdf\xa3")
    if suffix == ".m4a":
        return data[4:8] == b"ftyp"
    return data.startswith(b"ID3") or (len(data) >= 2 and data[0] == 255 and data[1] & 224 == 224)


def _tensor_header(data: bytes) -> dict:
    length = int.from_bytes(data[:8], "little")
    if not 2 <= length <= min(len(data) - 8, 8 * 1024 * 1024):
        raise ValueError("invalid safetensors header size")
    header = json.loads(data[8:8 + length])
    if not isinstance(header, dict):
        raise ValueError("invalid safetensors header")
    return header


def check_inversion(name: str, data: bytes, model: str) -> None:
    try:
        if model == BASE_MODEL and is_safe_name(name) and name.lower().endswith(".speaker.safetensors"):
            entry = _tensor_header(data).get("speaker_embedding")
            if isinstance(entry, dict) and entry.get("dtype") in {"F32", "F16", "BF16"}:
                start, end = entry["data_offsets"]
                if start == 0 and end == len(data) - 8 - int.from_bytes(data[:8], "little") and end > 0:
                    return
    except (KeyError, TypeError, ValueError):
        pass
    raise AppError("character_inversion_invalid", status=422)


def check_lora(files: dict[str, bytes]) -> dict[str, bytes]:
    try:
        if set(files) != LORA_FILES:
            raise ValueError("incomplete adapter")
        config = json.loads(files["adapter_config.json"])
        metadata = json.loads(files["irodori_lora_metadata.json"])
        origin = metadata["base_init"]
        source = origin["checkpoint_path"]
        parts = PureWindowsPath(source).parts
        recorded_v5 = any(part.lower() == BASE_MODEL.lower() for part in parts) and parts[-1].lower() == "model.safetensors"
        weights = _tensor_header(files["adapter_model.safetensors"])
        if origin["mode"] != "checkpoint" or not recorded_v5 or config.get("peft_type") != "LORA" or not any(k != "__metadata__" for k in weights):
            raise ValueError("incompatible adapter")
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
        raise AppError("character_lora_invalid", status=422) from exc
    # Only the model identity travels with a speaker archive, never the trainer's local path.
    config["base_model_name_or_path"] = BASE_MODEL
    return {
        "adapter_config.json": json.dumps(config, ensure_ascii=False).encode(),
        "adapter_model.safetensors": files["adapter_model.safetensors"],
        "irodori_lora_metadata.json": json.dumps({
            "base_init": {"mode": "checkpoint", "checkpoint_path": f"{BASE_MODEL}/model.safetensors"},
        }).encode(),
    }


def read_zip(data: bytes) -> dict[str, bytes]:
    """Read members by name. ZIP paths are never used as filesystem destinations."""
    try:
        with ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) > 1000 or sum(member.file_size for member in members) > MAX_ARCHIVE_BYTES:
                raise ValueError("archive too large")
            files = {}
            for member in members:
                name = member.filename
                if name in files or not all(is_safe_name(part) for part in name.split("/")):
                    raise ValueError("unsafe archive member")
                if member.is_dir() or stat.S_ISLNK(member.external_attr >> 16):
                    raise ValueError("unsupported archive member")
                files[name] = archive.read(member)
            return files
    except (BadZipFile, ValueError, RuntimeError, NotImplementedError, OSError, zlib.error) as exc:
        raise AppError("character_archive_invalid", status=422) from exc
