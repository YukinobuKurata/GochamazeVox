"""Test FFmpeg lookup without running an external executable."""
from pathlib import Path

from app.services import audio_service


def test_ffmpeg_resolution_order(tmp_path, monkeypatch):
    monkeypatch.setenv("GOCHAMAZEVOX_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(audio_service, "WINDOWS", True)

    winget = tmp_path / "Microsoft" / "WinGet"
    package = winget / "Packages" / "Gyan.FFmpeg.Essentials_test" / "build" / "bin"
    data = tmp_path / "data" / "tools" / "ffmpeg"
    candidates = [
        tmp_path / "override" / "ffmpeg.exe",
        data / "bin" / "ffmpeg.exe",
        data / "ffmpeg.exe",
        tmp_path / "path" / "ffmpeg.exe",
        winget / "Links" / "ffmpeg.exe",
        package / "ffmpeg.exe",
    ]
    monkeypatch.setenv("GOCHAMAZEVOX_FFMPEG_PATH", str(candidates[0]))
    path_exe = candidates[3]
    monkeypatch.setattr(
        audio_service.shutil, "which", lambda name: str(path_exe) if path_exe.is_file() else None
    )
    for candidate in candidates:
        candidate.parent.mkdir(parents=True, exist_ok=True)
        candidate.touch()

    for candidate in candidates:
        assert Path(audio_service.resolve_ffmpeg_executable()) == candidate
        candidate.unlink()
    assert audio_service.resolve_ffmpeg_executable() is None


def test_winget_is_windows_only(tmp_path, monkeypatch):
    monkeypatch.setenv("GOCHAMAZEVOX_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.delenv("GOCHAMAZEVOX_FFMPEG_PATH", raising=False)
    monkeypatch.setattr(audio_service, "WINDOWS", False)
    monkeypatch.setattr(audio_service.shutil, "which", lambda name: None)
    link = tmp_path / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe"
    link.parent.mkdir(parents=True)
    link.touch()

    assert audio_service.resolve_ffmpeg_executable() is None
