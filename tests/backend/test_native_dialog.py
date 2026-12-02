"""Tests for Windows Explorer reveal_in_explorer helper."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from app.services import native_dialog


def test_reveal_in_explorer_uses_win32_shell_for_file(tmp_path: Path, monkeypatch) -> None:
    target = tmp_path / "261201_0001_take002_speaker_a_こんにちは、今日は良い天気ですね。_speed135.wav"
    target.write_bytes(b"RIFF")

    monkeypatch.setattr(native_dialog.os, "name", "nt")
    monkeypatch.setattr(native_dialog, "_list_explorer_hwnds", lambda: {101})
    win32_mock = MagicMock(return_value=True)
    popen_mock = MagicMock()
    front_mock = MagicMock(return_value=True)
    monkeypatch.setattr(native_dialog, "_select_file_via_win32_shell", win32_mock)
    monkeypatch.setattr(native_dialog, "_bring_explorer_window_to_front", front_mock)
    monkeypatch.setattr(native_dialog.subprocess, "Popen", popen_mock)

    native_dialog.reveal_in_explorer(target)

    win32_mock.assert_called_once_with(target.resolve())
    popen_mock.assert_not_called()
    front_mock.assert_called_once_with(tmp_path.resolve(), before_hwnds={101})


def test_reveal_in_explorer_falls_back_to_explorer_select_when_win32_fails(
    tmp_path: Path, monkeypatch
) -> None:
    target = tmp_path / "sample file_speed135.wav"
    target.write_bytes(b"RIFF")

    monkeypatch.setattr(native_dialog.os, "name", "nt")
    monkeypatch.setattr(native_dialog, "_list_explorer_hwnds", lambda: set())
    monkeypatch.setattr(native_dialog, "_select_file_via_win32_shell", MagicMock(return_value=False))
    front_mock = MagicMock(return_value=True)
    monkeypatch.setattr(native_dialog, "_bring_explorer_window_to_front", front_mock)
    popen_mock = MagicMock()
    monkeypatch.setattr(native_dialog.subprocess, "Popen", popen_mock)

    native_dialog.reveal_in_explorer(target)

    popen_mock.assert_called_once_with(f'explorer.exe /select,"{target.resolve()}"', shell=False)
    front_mock.assert_called_once_with(tmp_path.resolve(), before_hwnds=set())


def test_reveal_in_explorer_opens_directory_directly(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(native_dialog.os, "name", "nt")
    monkeypatch.setattr(native_dialog, "_list_explorer_hwnds", lambda: {202})
    win32_mock = MagicMock()
    popen_mock = MagicMock()
    front_mock = MagicMock(return_value=True)
    monkeypatch.setattr(native_dialog, "_select_file_via_win32_shell", win32_mock)
    monkeypatch.setattr(native_dialog, "_bring_explorer_window_to_front", front_mock)
    monkeypatch.setattr(native_dialog.subprocess, "Popen", popen_mock)

    native_dialog.reveal_in_explorer(tmp_path)

    win32_mock.assert_not_called()
    popen_mock.assert_called_once_with(["explorer.exe", str(tmp_path.resolve())], shell=False)
    front_mock.assert_called_once_with(tmp_path.resolve(), before_hwnds={202})


def test_bring_explorer_window_prefers_newly_created_hwnd(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(native_dialog.os, "name", "nt")
    monkeypatch.setattr(native_dialog, "_list_explorer_hwnds", lambda: {100, 999})
    raise_mock = MagicMock()
    exact_mock = MagicMock(return_value=100)
    monkeypatch.setattr(native_dialog, "_raise_hwnd_to_front", raise_mock)
    monkeypatch.setattr(native_dialog, "_find_explorer_hwnd_by_exact_path", exact_mock)

    assert native_dialog._bring_explorer_window_to_front(tmp_path, before_hwnds={100}, retries=1) is True
    raise_mock.assert_called_once_with(999)
    exact_mock.assert_not_called()


def test_bring_explorer_window_uses_exact_path_when_reusing_existing_window(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(native_dialog.os, "name", "nt")
    monkeypatch.setattr(native_dialog, "_list_explorer_hwnds", lambda: {100, 200})
    raise_mock = MagicMock()
    exact_mock = MagicMock(return_value=200)
    monkeypatch.setattr(native_dialog, "_raise_hwnd_to_front", raise_mock)
    monkeypatch.setattr(native_dialog, "_find_explorer_hwnd_by_exact_path", exact_mock)

    assert native_dialog._bring_explorer_window_to_front(tmp_path, before_hwnds={100, 200}, retries=1) is True
    exact_mock.assert_called_once_with(tmp_path)
    raise_mock.assert_called_once_with(200)


def test_title_matches_folder_name_is_strict() -> None:
    assert native_dialog._title_matches_folder_name("projects - エクスプローラー", "projects") is True
    assert native_dialog._title_matches_folder_name("projects 他 2 個のタブ - エクスプローラー", "projects") is True
    assert native_dialog._title_matches_folder_name("my_projects - エクスプローラー", "projects") is False
    assert native_dialog._title_matches_folder_name("exports - エクスプローラー", "projects") is False
