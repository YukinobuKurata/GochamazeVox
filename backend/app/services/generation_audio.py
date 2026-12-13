"""Storage rules shared by local generation and imported worker results."""
from __future__ import annotations

import shutil
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from app.core.errors import AppError
from app.db.database import loads_json
from app.domain.audio_io import (
    DEFAULT_MP3_BITRATE_KBPS,
    audio_ext,
    encode_wav_to_mp3,
    ensure_ffmpeg,
)
from app.domain.task import TaskError
from app.engine.runner import Runner


@dataclass(frozen=True)
class GenerationAudio:
    fmt: str
    bitrate: int
    ffmpeg_path: str

    @classmethod
    def from_settings(cls, settings: dict[str, Any]) -> GenerationAudio:
        return cls(settings.get("take_audio_format", "wav"),
                   int(settings.get("take_mp3_bitrate_kbps", DEFAULT_MP3_BITRATE_KBPS)),
                   settings.get("ffmpeg_path", ""))

    @property
    def extension(self) -> str:
        return audio_ext(self.fmt)

    def conditions(self) -> dict[str, Any]:
        result: dict[str, Any] = {"audio_format": self.fmt}
        if self.fmt == "mp3":
            result["mp3_bitrate_kbps"] = self.bitrate
        return result

    def check_codec(self) -> None:
        if self.fmt == "mp3":
            ensure_ffmpeg(self.ffmpeg_path)

    def worker_names(self, names: list[str]) -> list[str]:
        # Short names inside a private directory keep long project paths usable.
        return [f".{i}.raw.wav" for i in range(len(names))] if self.fmt == "mp3" else names

    def save_wav(self, source: Path, target: Path) -> None:
        """Create one new file. The input belongs to the caller and is never removed."""
        if target.exists():
            raise AppError("take_file_exists", status=409)
        if self.fmt == "mp3":
            encode_wav_to_mp3(source, target, bitrate_kbps=self.bitrate, ffmpeg_path=self.ffmpeg_path)
            return
        dest = target.open("xb")
        try:
            with dest, source.open("rb") as src:
                shutil.copyfileobj(src, dest)
            shutil.copystat(source, target)
        except Exception:
            target.unlink(missing_ok=True)
            raise

    def run_local(
        self, runner: Runner, task: dict[str, Any], settings: dict[str, Any], folder: Path,
        names: list[str], canceled: Callable[[], bool],
    ) -> dict[str, Any]:
        """The worker writes WAV directly or to a private MP3 conversion directory."""
        with TemporaryDirectory(dir=folder, prefix=".gv-") if self.fmt == "mp3" else nullcontext(folder) as work:
            result = runner.run(task, settings, Path(work), canceled=canceled)
            takes = result.get("takes", [])
            expected = [Path(work) / n for n in task["out_names"]]
            if len(takes) != len(names) or len(expected) != len(names):
                raise TaskError("bad_task", "take count")
            for take, path in zip(takes, expected, strict=True):
                if Path(take["path"]).resolve() != path.resolve() or path.is_symlink() or not path.is_file():
                    raise TaskError("bad_task", "output path")
            if self.fmt == "mp3":
                created: list[Path] = []
                try:
                    for take, src, name in zip(takes, expected, names, strict=True):
                        target = folder / name
                        self.save_wav(src, target)
                        created.append(target)
                        take["path"] = str(target)
                except Exception:
                    for target in created:
                        target.unlink(missing_ok=True)
                    raise
            return result


def line_detail(line: dict[str, Any]) -> dict[str, Any]:
    """Settings needed to restore a line from a take, identical for all runners."""
    return {
        "reading": line["reading"], "style_caption": line["style_caption"],
        "ref_set_name": line["ref_set_name"], "voice_caption": line["voice_caption"],
        "speed": line["speed"], "seed": line["seed"],
        "cfg_override": loads_json(line["cfg_override_json"], {}),
    }
