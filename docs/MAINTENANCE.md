**English** | [日本語](ja/MAINTENANCE.md)

# Maintenance & Operations Guide

This guide covers long-term operation, backups & restores, database migrations, upgrade/rollback workflows, and periodic maintenance checks for GochamazeVox.

---

## 1. Directory Separation & Protected User Data

Source code and user data (`../user-data/`) are strictly separated.

| Path | Contents | Git Tracked | Included in Backup |
|---|---|---|---|
| `user-data/database/irodori_studio.db` | Scripts, settings, dictionaries, history, adoption state | Excluded | **Required** |
| `user-data/outputs/takes/`, `user-data/outputs/variants/` | Generated WAVs & FFmpeg processed WAVs | Excluded | Optional (`include_audio`) |
| `user-data/outputs/quick/` | Standalone quick-generation WAVs (history is stored in the DB) | Excluded | Back up separately |
| `user-data/assets/` | Managed audio assets & character thumbnails | Excluded | Optional (`include_audio`) |
| `user-data/config/google_oauth/` | Google OAuth credentials & tokens | Excluded | **Always Excluded** |
| `user-data/config/local_defaults.json` | Machine-local default paths | Excluded | Sanitized copy included |
| `user-data/backups/` | Manual, daily auto, pre-migrate & pre-restore snapshots | Excluded | — |
| `user-data/cache/`, `logs/` | Preview/waveform caches and rotating logs | Excluded | Excluded (safe to clean) |

> [!CAUTION]
> Your existing `Irodori-TTS` repository, `.venv`, Speaker Inversion / LoRA models, and reference audio are accessed **read-only**. Do not modify your `Irodori-TTS` environment when updating GochamazeVox.

---

## 2. Backups & Restores

### 2-1. Automatic Backups
- **Daily Automatic Backup**: Once per day on startup, GochamazeVox creates a lightweight DB backup (`user-data/backups/auto_YYYYMMDD_HHMMSS.zip`) via the SQLite Online Backup API. By default, the latest **10** daily backups are retained (manual, pre-migrate, and pre-restore backups are never auto-deleted).
- **Pre-Migration Backup**: Before applying any new schema migration, a snapshot is saved to `user-data/backups/pre-migrate_v<old>_to_v<new>_<timestamp>.db`.

### 2-2. Recommended Manual Backups
- Before large script imports or when archiving a project, create a backup under **Settings & Diagnostics → Backup & Restore**. For archiving or PC migration, select **Include generated WAVs** to include Takes, Variants, and managed assets. Copy any standalone WAVs you want to keep from `user-data/outputs/quick/` separately.
- To archive a single project independently, use the project toolbar's ZIP backup button.

### 2-3. Safe Restore Procedure
1. Under **Settings & Diagnostics → Backup & Restore**, click **Verify & Restore** on a backup ZIP.
2. Review the dry-run verification results (schema version, SHA-256 checksums, item counts).
3. For a full restore, ensure the generation queue is idle, confirm, and run.
   - Before overwriting, the current DB is automatically backed up to `user-data/backups/pre-restore_<timestamp>/irodori_studio.db`.
   - If a full restore fails, the app attempts to restore the database from that snapshot. It saves copies of overwritten audio under `pre-restore_<timestamp>/overwritten_files/`. Already extracted audio can remain after the failure.
   - To restore just the pre-restore database manually, stop the server before copying the snapshot back to `user-data/database/irodori_studio.db`. This changes the database only. Check the audio files and the `overwritten_files/` copies separately.

---

## 3. Upgrades & Rollback

### Update a ZIP installation

1. Stop the app with `stop.bat` and back up the database if needed.
2. Download the new Windows ZIP from the official GitHub Releases. Rename the old app folder (for example, `C:\Tools\GochamazeVox`) to `GochamazeVox-old` in the same parent folder. Leave the sibling `C:\Tools\user-data` in place.
3. Use **Extract All…** and enter the original application path, for example `C:\Tools\GochamazeVox`. The extracted folder should contain `start.bat` directly. Use a folder outside OneDrive.
4. Double-click `start.bat`. Setup prepares dependencies. Scripts, generated audio, and settings continue to load from `../user-data/`.

### Update a source checkout

Stop the app, run `git pull`, then run `.\scripts\setup.ps1 -Dev` to sync development dependencies and rebuild the UI. Run backend Ruff and GPU-free pytest, plus frontend type checking and tests, then launch with `start.bat`. Use `.\start.bat -Browser` for a regular tab.

**To roll back**, stop the app and restore the previous folder name. If the database schema is incompatible, back up newer work before restoring the pre-upgrade backup or `pre-migrate_*.db`.

---

## 4. Verified Environment

The current release is **v0.8.4** with [DB schema v6](DATA_SCHEMA.md). The table records the earlier v0.6.0 verification environment.

| Component | Verified Version / Notes |
|---|---|
| GochamazeVox | `v0.6.0` (DB schema `v5`) |
| OS | Windows 11 |
| GPU | NVIDIA GeForce RTX 4090 (24,564 MiB VRAM) |
| Existing `Irodori-TTS` | commit `f728820` (read-only reuse, Python 3.10.18, PyTorch `2.10.0+cu128`, CUDA 12.8) |
| Backend Python | Python `3.12` (`uv` + `backend/uv.lock`) |
| Frontend | Node.js `22+` / `pnpm@11.2.2` (`trustPolicy: no-downgrade` enforced in `pnpm-workspace.yaml`) |
| FFmpeg | `ffmpeg` on `PATH` (`atempo`, `loudnorm`, `silenceremove`, `aresample` verified) |

---

## 5. Periodic Maintenance Checklist

1. Run `diagnose.bat` and check DB integrity (`PRAGMA integrity_check = ok`, `fk=0`). Check Irodori-TTS and GPU status for synthesis and FFmpeg availability for audio processing.
2. Clean preview/waveform caches and orphaned `.tmp` files via **Settings & Diagnostics → Cache Cleanup**.
3. Confirm recent backups exist under `user-data/backups/`.
4. Run automated tests (`ruff`, `pytest -m "not gpu"`, `pnpm typecheck:frontend`, `pnpm test:frontend`).
5. Confirm `trustPolicy: no-downgrade` remains intact in `pnpm-workspace.yaml` and no user data or OAuth files are tracked in Git.
