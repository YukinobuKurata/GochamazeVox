**English** | [日本語](ja/TROUBLESHOOTING.md)

# Troubleshooting Guide

Common issues and solutions for setup, startup, GPU voice synthesis, imports, and backup restoration. Start by running `scripts\diagnose.bat` (or `.\scripts\diagnose.ps1`) to inspect your environment.

---

## 1. Startup, Port & Browser Issues

### Port 8765 is already in use
- **Cause**: GochamazeVox is already running in another window, or another local app is using port `8765`.
- **Fix**:
  1. If GochamazeVox is already running, `scripts\start.bat` opens your browser automatically. Run `scripts\stop.bat` to stop it.
  2. If another app uses `8765`, launch on another port: `.\scripts\start.ps1 -Port 8766`.

### Blank page or outdated UI
- **Cause**: `frontend/dist` has not been built yet, or your browser cached an older bundle.
- **Fix**:
  1. Run `scripts\setup.bat` (or `corepack pnpm build:frontend`) and restart.
  2. Hard-refresh your browser (`Ctrl + Shift + R`).

---

## 2. GPU, Irodori-TTS & Generation Errors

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

### FFmpeg not detected
- **Cause**: `ffmpeg.exe` is not on your Windows `PATH`.
- **Fix**: Install FFmpeg, add its `bin` folder to `PATH` so `ffmpeg -version` succeeds in PowerShell, and restart GochamazeVox.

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
- If a full restore fails mid-way, GochamazeVox automatically rolls back using `user-data/backups/pre-restore_<timestamp>/irodori_studio.db`.
- To manually revert after a successful restore, stop the app and copy that snapshot back to `user-data/database/irodori_studio.db`.

---

## 6. Logs & Diagnostic Bundles

- In-app viewer: **Settings & Diagnostics → Recent Backend Logs** (filterable by `WARNING`/`ERROR`, secrets auto-masked).
- Log file: `user-data/logs/backend.log` (5 MB × 5 rotating files).
- Safe diagnostic export: Click **Export Diagnostics** to write a sanitized JSON report (no OAuth tokens or dialogue text) to `user-data/exports/diagnostics/`.
