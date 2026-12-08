**English** | [日本語](ja/TROUBLESHOOTING.md)

# Troubleshooting Guide

Common issues and solutions for setup, startup, GPU voice synthesis, imports, and backup restoration. Start by running `diagnose.bat` (or `.\scripts\diagnose.ps1`) to inspect your environment.

---

## 1. Startup, Port & Browser Issues

### The ZIP is still open or Windows shows a warning

Right-click the official release ZIP and choose **Extract All…**. Use a short path outside OneDrive, such as `C:\Tools\GochamazeVox`, then double-click `start.bat` in the extracted folder.

If **Windows protected your PC** appears, verify the ZIP came from the official Releases page. Then choose **More info → Run anyway** if Windows offers it. You can also right-click the downloaded ZIP before extracting it, open **Properties → General**, tick **Unblock** if shown, and click **Apply**.

### First-time setup stops

Run `diagnose.bat` and check the end of `../user-data/logs/setup.log`. Check your internet connection and disk space. If uv could not be installed, follow the [official Windows instructions](https://docs.astral.sh/uv/getting-started/installation/) and reopen `start.bat`.

### The app window does not open or the port is in use

Use `scripts\start_browser.bat` or `.\start.bat -Browser` to open a normal browser tab. If another app uses port 8765, run `.\start.bat -Port 8766`. For a blank page, try `Ctrl + Shift + R` in a regular tab and re-extract the full ZIP if necessary. For a source checkout, rebuild with `.\scripts\setup.ps1 -Dev`.

---

## 2. GPU, Irodori-TTS & Generation Errors

### Irodori-TTS was updated to v5 and generation stopped working
- **Cause**: GochamazeVox 0.8.x supports the Irodori-TTS v4 line only. Since 2026-12-08 the `main` branch of the official Irodori-TTS repository is v5-only: it needs Python 3.12 or later, uses a different inference API, and cannot load v4.1 models. If you ran `git pull` or `uv sync` in the connected Irodori-TTS folder, the worker can no longer start or generate (for example "Failed to import Irodori-TTS" or an error about an unexpected argument such as `compile_model`).
- **Fix** (leave the updated folder as it is and build a separate v4 environment):
  1. In a new folder, run `git clone https://github.com/Aratako/Irodori-TTS.git Irodori-TTS-v4`, then `cd Irodori-TTS-v4`, `git checkout v4` and `uv sync --extra cu128`.
  2. In the **Settings & Diagnostics** tab, set **Irodori-TTS Folder** to the new folder and **Python Path** to its `.venv\Scripts\python.exe`, then click **Save** and **Probe Worker & GPU**.
  3. Models already in the Hugging Face cache are reused, so they are not downloaded again.
- **Prevention**: Do not run `git pull` or `uv sync` on the folder connected to GochamazeVox. Your presets and Takes are not affected, because they live in `../user-data/`.
- Support for Irodori-TTS v5 is under consideration for a future release.

### Out of GPU memory (`CUDA_OOM`)
- **Cause**: Using `v4-Large` (FP32 ~14.6 GiB) or other GPU-heavy apps consuming VRAM.
- **Fix**:
  1. Click **Unload VRAM Model** in the **Settings & Diagnostics** tab.
  2. Switch the preset base model to `v4.1-Small` or an INT8 quantized variant (`v4.1-Small-Quantized/int8-weight-only` or `v4-Large-Quantized/int8-weight-only`).
  3. Use **Model/LoRA Grouped** queue ordering during multi-character batch generation to minimize model swaps.

### LoRA or Speaker Inversion mismatch (`LORA_MODEL_MISMATCH` / `SI_MODEL_MISMATCH`)
- **Cause**: Mixing `Small` adapters (`model_dim=1280`, `speaker_dim=768`) with a `Large` base model (or vice versa).
- **Fix**: GochamazeVox inspects `.safetensors` headers before generation and blocks incompatible pairs. Use the warning banner to switch base model, turn LoRA off, or generate without LoRA for this run.

### Missing Reference Audio / LoRA / Speaker Inversion
- **Cause**: The source file was moved or renamed.
- **Fix**: Re-link the file path from the **Presets** tab or **Library → External/Reference Audio Registry** (existing Takes remain intact).

### Cut-off, skipped, or repeated speech
- **Cause**: Target duration (`seconds`) is too short/long for the text length, or the text contains ambiguous readings.
- **Fix**: Switch speed mode to **Auto** or **Speed Multiplier (0.8–1.4x)** and retake, or generate at normal speed and adjust duration via **FFmpeg Audio Processing (`atempo`)**. For misreadings, use **Fix Reading & Retake**.

---

## 3. FFmpeg Errors

Voice generation works without FFmpeg. For speed or volume processing, rerun `setup.bat` to retry installation with WinGet. If WinGet is unavailable, extract the **release essentials ZIP** from [Gyan's FFmpeg builds](https://www.gyan.dev/ffmpeg/builds/). Put `ffmpeg.exe` in `../user-data/tools/ffmpeg/bin/` or add the extracted `bin` folder to Windows `PATH`. Run `diagnose.bat` to confirm detection.

---

## 4. CSV / TSV / Google Sheets Issues

### Garbled Japanese text on CSV import
- **Cause**: Encoding auto-detection between Shift_JIS (`CP932`) and `UTF-8` can occasionally be ambiguous on very short files.
- **Fix**: Explicitly select `CP932` or `UTF-8` in the import wizard.

### Google Sheets auth / permission error
- **Cause**: Your Google account is not added as a Test User on the OAuth consent screen, or the testing-mode token expired (~7 days).
- **Fix**: Review [GOOGLE_SHEETS_SETUP.md](GOOGLE_SHEETS_SETUP.md), disconnect in Settings, and sign in again.

---

## 5. Crash Recovery, Disk Full & Restore Rollback

### Jobs stopped after a crash or forced shutdown
- On next startup, incomplete `running` jobs are automatically marked `interrupted` while completed Takes remain intact.
- Retry interrupted jobs from the **Queue** tab, and run **Integrity Check** under **Settings & Diagnostics** to inspect for incomplete WAVs or `.tmp` files.

### Disk full (`DISK_FULL` / HTTP 507)
- Check free space under **Settings & Diagnostics → Storage & Integrity**, run **Cache Cleanup**, or remove unneeded old exports/backups.

### Rolling back a full restore
- If a full restore fails, GochamazeVox attempts to restore the DB from `user-data/backups/pre-restore_<timestamp>/irodori_studio.db`. Already extracted audio can remain. Copies of overwritten audio are under the snapshot's `overwritten_files/` directory.
- To restore just the previous DB, stop the app before copying that snapshot back to `user-data/database/irodori_studio.db`. Check audio separately. See [the full restore procedure](MAINTENANCE.md#2-3-safe-restore-procedure).

---

## 6. Logs & Diagnostic Bundles

- In-app viewer: **Settings & Diagnostics → Recent Backend Logs** (filterable by `WARNING`/`ERROR`, secrets auto-masked).
- Log file: `user-data/logs/backend.log` (5 MB × 5 rotating files).
- Safe diagnostic export: Click **Export Diagnostics** to write a sanitized JSON report (no OAuth tokens or dialogue text) to `user-data/exports/diagnostics/`.
