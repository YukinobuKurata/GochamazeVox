**English** | [日本語](ja/TESTING.md)

# Testing & Verification Guide

GochamazeVox separates **GPU-free automated tests** from **real-GPU integration tests**. Mock-engine test passes are strictly distinguished from real Irodori-TTS synthesis verification.

---

## 1. Backend Automated Tests (GPU-Free)

Uses `MockTTSEngineAdapter` and pytest's `tmp_path`, leaving your real `user-data/` and `Irodori-TTS` environment completely untouched.

```powershell
cd backend
uv run ruff check app worker ../tests
uv run pytest -v -m "not gpu"
```

Key test suites:
- **Core, config inheritance & dictionaries**: `test_api_and_queue.py`, `test_config_resolver.py`, `test_dictionary.py`, `test_lora_compat.py`, `test_native_dialog.py`, `test_open_folder.py`, `test_ux_improvements.py`
- **Export, import, matrix, post-speed & multi-dictionary**: `test_phase2a_audio_export.py`, `test_phase2b_tabular_import.py`, `test_phase2c_matrix_selection.py`, `test_phase3a_speed_and_variants.py`, `test_phase3b_multi_dictionary.py`, `test_phase3c_dict_impact_and_tabular.py`
- **Staleness, library, waveform/compare/FFmpeg & bulk perf**: `test_phase4a_staleness_and_reimport.py`, `test_phase4b_audio_library.py`, `test_phase4c_compare_waveform_process.py`, `test_phase4d_bulk_queue_perf.py`
- **Backups, security audit, load & API contract**:
  - `test_phase5a_backup_restore.py`: Full/project ZIP backup & restore, OAuth exclusion, Zip Slip / checksum / future-schema rejection, auto-backups
  - `test_phase5b_security_audit.py`: AST `shell=False` audit across all Python files, secret/dialogue log redaction, Host/Origin & path traversal coverage, CSV formula escaping
  - `test_phase5b_recovery_and_load.py`: Corrupted WAV detection, safe cache cleanup, `DISK_FULL` / HTTP 507 guard, 1,000-line × 3-character (3,000 assignments) load test
  - `test_phase5c_api_contract.py`: Checks OpenAPI, verifies the concrete paths enclosed in backticks in English `docs/API.md`, and checks that required docs and scripts exist.
- **Agent, standalone generation & FFmpeg lookup**: `test_agent_interface.py`, `test_unassigned_and_quick_generation.py`, and `test_ffmpeg_resolution.py`. Before running the MCP test, use `uv sync --extra mcp` from `backend/`.

---

## 2. Frontend Typecheck, Unit Tests & Build

Run from the repository root:

```powershell
corepack pnpm typecheck:frontend
corepack pnpm test:frontend
corepack pnpm build:frontend
```

Vitest executes real-DOM regression tests covering `WorkspaceView`, `DictionaryView`, `LibraryView`, `WaveformScrubber`, `AudioCompareModal`, `BulkEditModal`, `QueueView`, `BackupRestoreCard`, `MaintenanceCard`, and more.

---

## 3. Real-GPU Integration Tests

Launches your existing `Irodori-TTS` `.venv` read-only and verifies the full pipeline (FastAPI, persistent worker, queue, dictionary, Speaker Inversion / LoRA, retake, FFmpeg post-processing, adopted export, project ZIP backup/restore, and VRAM unload) inside an isolated temp directory:

```powershell
cd backend
uv run pytest -v -m gpu
```

For standalone runtime verification (model switching, multi-candidate synthesis, FFmpeg `atempo`), replace `<Irodori-TTS-dir>` with your local path:

```powershell
& "<Irodori-TTS-dir>\.venv\Scripts\python.exe" ".\scripts\verify_irodori_runtime.py" `
  --irodori-dir "<Irodori-TTS-dir>" `
  --out-dir "..\user-data\cache\runtime-verification"
```

---

## 4. Environment Diagnostics

- Double-click `diagnose.bat` at the root of the extracted ZIP or run `.\scripts\diagnose.ps1` from PowerShell to check tools, GPU, DB integrity, free disk space, and port status.

*Note: Voice quality, pronunciation, accent, and acting naturalness should always be evaluated by listening to the generated WAV files.*
