**English** | [日本語](ja/MAINTENANCE.md)

# Maintenance & Operations Guide

This guide covers long-term operation, backups & restores, database migrations, upgrade/rollback workflows, and periodic maintenance checks for GochamazeVox.

---

## 1. Directory Separation & Protected User Data

Source code and user data (`../user-data/`) are strictly separated.

| Path | Contents | Git Tracked | Included in Backup |
|---|---|---|---|
| `user-data/database/irodori_studio.db` | Scripts, settings, dictionaries, history, adoption state | Excluded | **Required** |
| `user-data/outputs/takes/`, `variants/` | Generated WAVs & FFmpeg processed WAVs | Excluded | Optional (`include_audio`) |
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
- Before large script imports or upon finishing a project, create a backup under **Settings & Diagnostics → Backup & Restore** (enable **Include generated WAVs** for archival or PC migration).
- To archive a single project independently, use the project toolbar's ZIP backup button.

### 2-3. Safe Restore Procedure
1. Under **Settings & Diagnostics → Backup & Restore**, click **Verify & Restore** on a backup ZIP.
2. Review the dry-run verification results (schema version, SHA-256 checksums, item counts).
3. For a full restore, ensure the generation queue is idle, confirm, and run.
   - Before overwriting, the current DB is automatically backed up to `user-data/backups/pre-restore_<timestamp>/irodori_studio.db`.
   - If you ever need to roll back manually after a restore, stop the server and copy `pre-restore_<timestamp>/irodori_studio.db` back to `user-data/database/irodori_studio.db`.

---

## 3. Upgrades & Rollback

1. Stop the running app via `scripts\stop.bat` (or `scripts\stop.ps1`).
2. Take a quick DB backup (or run `scripts\diagnose.bat` to verify integrity).
3. Update the source code (`git pull`) and run `scripts\setup.bat` to sync dependencies and rebuild the frontend.
4. Run GPU-free automated tests:
   ```powershell
   cd backend
   uv run ruff check app worker ../tests
   uv run pytest -m "not gpu"
   cd ..
   corepack pnpm typecheck:frontend
   corepack pnpm test:frontend
   ```
5. Start the app with `scripts\start.bat`, run GPU/worker diagnostics, and audition a quick test generation.
6. **Rollback**: Stop the app, revert to the previous stable version, and restore the DB from `pre-migrate_*.db` or your last backup.

---

## 4. Verified Environment

| Component | Verified Version / Notes |
|---|---|
| GochamazeVox | `v0.5.1` (DB schema `v5`) |
| OS | Windows 11 |
| GPU | NVIDIA GeForce RTX 4090 (24,564 MiB VRAM) |
| Existing `Irodori-TTS` | commit `f728820` (read-only reuse, Python 3.10.18, PyTorch `2.10.0+cu128`, CUDA 12.8) |
| Backend Python | Python `3.12` (`uv` + `backend/uv.lock`) |
| Frontend | Node.js `22+` / `pnpm@11.2.2` (`trustPolicy: no-downgrade` enforced in `pnpm-workspace.yaml`) |
| FFmpeg | `ffmpeg` on `PATH` (`atempo`, `loudnorm`, `silenceremove`, `aresample` verified) |

---

## 5. Periodic Maintenance Checklist

1. Run `.\scripts\diagnose.ps1` and confirm all checks pass (`PRAGMA integrity_check = ok`, `fk=0`).
2. Clean preview/waveform caches and orphaned `.tmp` files via **Settings & Diagnostics → Cache Cleanup**.
3. Confirm recent backups exist under `user-data/backups/`.
4. Run automated tests (`ruff`, `pytest -m "not gpu"`, `pnpm typecheck:frontend`, `pnpm test:frontend`).
5. Confirm `trustPolicy: no-downgrade` remains intact in `pnpm-workspace.yaml` and no user data or OAuth files are tracked in Git.
