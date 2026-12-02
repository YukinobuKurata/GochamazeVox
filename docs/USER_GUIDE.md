**English** | [日本語](ja/USER_GUIDE.md)

# User Guide (Full Feature Manual)

This guide covers all features of **GochamazeVox** — from character presets and batch voice generation to waveform auditioning, parallel candidate comparison, FFmpeg post-processing, multi-dictionary management, cross-project asset reuse, batch export, and backups.

> New to GochamazeVox or IT tools? Start with the beginner-friendly **[Getting Started Guide](GETTING_STARTED.md)** first.

---

## 1. Setup, Launch, Stop & Diagnostics

| Action | Double-Click | PowerShell |
|---|---|---|
| First-time setup (or after updates) | `scripts\setup.bat` | `.\scripts\setup.ps1` |
| Launch app (`http://127.0.0.1:8765`) | `scripts\start.bat` | `.\scripts\start.ps1` |
| Stop app | `scripts\stop.bat` | `.\scripts\stop.ps1` |
| One-click environment & DB diagnostics | `scripts\diagnose.bat` | `.\scripts\diagnose.ps1` |

- Your existing `Irodori-TTS` environment, `.venv`, and pretrained/fine-tuned models (Speaker Inversion / LoRA) are used **read-only** and are never modified.
- You can also restart the server safely from the **Settings** tab using the **Restart App** button.
- **UI Language & Theme**: Click **`JA / EN`** in the top-right bar to switch between Japanese and English (browser language is auto-detected on first visit and synced across tabs), or pick **Browser Auto / 日本語 / English** and **System / Light / Dark** under **Settings → Appearance & Language**.

---

## 2. Characters & Voice Presets ("Presets" Tab)

1. **Register Characters**: Click **`+ Add`** in the top-left sidebar to register a Character ID (e.g., `speaker_a`) and Display Name (e.g., `Character A`). If a machine-local `local_defaults.json` is configured, you can also use the **Bootstrap Local Defaults** button.
2. **Reorder Characters**: Drag and drop or click `↑` / `↓` in the left sidebar to reorder characters; the order automatically syncs to the Matrix view columns and dropdown menus.
3. **Speaker Mode (Mutually Exclusive)**: Choose exactly one of Reference Audio (single/multi), Speaker Inversion (`.speaker.safetensors`), Reference Latent, or No Reference (Caption only).
4. **Independent LoRA Toggle & Compatibility Check**: Toggle LoRA ON/OFF without losing the saved adapter path. Model/LoRA/Speaker Inversion size mismatches are automatically detected before generation with a 1-click fix banner.
5. **Audition & Reference Comparison Bench**: Compare reference audio against instant test generations in the right pane; speed multiplier and target duration (`seconds`) can be saved to presets.
6. **Preset-Scoped Dictionaries**: Assign character-specific dialect or pronunciation dictionaries directly to a preset.

---

## 3. Dialogue Scripts, List / Matrix Views & Batch Generation ("Dialogues" Tab)

### 3-1. Four Ways to Add Scripts
1. **Inline Quick Add / `+ Add Dialogue`**: Rapidly add lines from the bottom bar by pressing `Enter`. Supports inline ruby (`|赤い花《レッドフラワー》`) and all 45 official style emojis.
2. **Bulk Paste**: Paste multi-line scripts (e.g., `speaker_a: Hello!`) to auto-assign characters.
3. **Unified Script Import Wizard (CSV / TSV Copy-Paste / Read-Only Google Sheets)**:
   - Supports both Wide (standard A–P compatible + dynamic `<slug>_caption`) and Long formats.
   - Re-import shows a detailed per-row / per-character diff preview (new, text changed, settings changed, metadata only, removed) while preserving existing Takes.
4. **Project Duplicate / JSON Import**: Duplicate, export/import JSON, or create project ZIP backups from the top project bar.

### 3-2. List View & Character Matrix View
- Switch between **List** and **Matrix** views in 1 click (remembered per project; Voice Library mode defaults to Matrix).
- In Matrix view, rows = lines and columns = characters, showing generation/adoption status and Take counts, with 1-click cell/column assignment, row/column bulk selection, and per-character summaries.
- Lightweight virtual scrolling automatically activates above 80 rows for smooth editing at 500–1,000+ lines.

### 3-3. Bulk Edit, Filtering & Shortcuts
- **Advanced Filters, Sort & Column Visibility**: Filter by category, scene ID, tags, review status, dictionary application, and staleness flags; 6 sort modes and saved column visibility preferences.
- **Bulk Edit Modal**: Apply preset, Caption (overwrite/append/clear), speed/target seconds, dictionary ON/OFF, category, scene ID, and tags across selected rows.
- **Batch Generation & Model/LoRA Grouping**: Choose candidate count (1–4) and execution order (Script Order / **Model & LoRA Grouped** / By Character) to minimize VRAM reloads.

### 3-4. Keyboard Shortcuts (Press `?` to view)
| Key | Action |
|---|---|
| `Space` | Play / Pause |
| `↑` / `↓` or `J` / `K` | Previous / Next dialogue line |
| `[` / `]` | Switch Take on selected line |
| `A` | Adopt current Take |
| `R` | Retake (new Seed) |
| `C` | Open Parallel Candidate Comparison Modal |
| `1` / `2` / `3` / `4` | Set review status (Adopted / Pending / Needs Retake / Rejected) |
| `?` | Show Keyboard Shortcuts modal |

---

## 4. Auditioning, Waveform Scrubbing, Parallel Comparison & FFmpeg Post-Processing

- **Bottom Transport Dock & Lazy-Loaded Waveforms**: Continuous playback, non-destructive playback speed, Canvas waveform click/drag seek, open folder, and copy file path.
- **Parallel Candidate Comparison & Quality Review (`C`)**: View all Takes and AudioVariants side by side (A/B/C cards) with instant waveform switching, parameter diffs, 13 issue tags, notes, and adoption.
- **FFmpeg Non-Destructive Audio Processing**:
  - Always derives a new `AudioVariant` from the original Take — original WAVs are never overwritten or degraded.
  - Supports **speed (`atempo`), gain (dB), loudness normalization (LUFS), silence trim, silence padding (ms), and sample rate conversion (48kHz / 44.1kHz / 24kHz)** in a single pass, with A/B auditioning and batch processing.

---

## 5. User Dictionaries, Ruby Notation & Staleness Diff Management ("Dictionaries" Tab)

- Manage global, domain, character-preset, and project dictionaries under strict 6-tier priority (plus inline ruby Tier 0). See [DICTIONARY.md](DICTIONARY.md).
- Fix misreadings directly from the audition dock via **Fix Reading & Retake**.
- Use **Staleness Report** to inspect exactly which generated Takes were affected by script, dictionary, setting, or reference asset changes, and either regenerate only affected lines or acknowledge and keep current takes.

---

## 6. Cross-Project Audio Library & Reuse ("Library" Tab)

- **Search Across All Projects**: Filter and audition adopted/all Takes and Variants from past projects, or promote any generated audio into a character's reference audio.
- **Confirmed Reuse**: Reuse existing audio in another project as a reference link without duplicating WAV files (automatically reflected in export manifests).
- **External / Reference Audio Registry**: Register single files or scan folders (`reference` / `managed`) with SHA-256 deduplication and missing-file detection/relinking.

---

## 7. Batch Adopted Audio Export & Script CSV Export

- **Batch Export Audio**: Non-destructively copies adopted Takes/Variants (adopted-only or adopted-preferred + latest fallback) and outputs verified `manifest.csv` (UTF-8 BOM, optional CSV formula escaping) and `manifest.json` (`duration_ms`, ruby-stripped `subtitle_text`, etc.).
- **Export CSV**: Export edited scripts in Wide or Long CSV format and open the destination folder directly from the completion toast.

---

## 8. Backup, Restore & Maintenance ("Settings & Diagnostics" Tab)

1. **Full Backup ZIP**: Built with SQLite Online Backup API for consistency even during writes. Defaults to **DB + settings only (lightweight)** with an option to include generated WAVs (Google OAuth credentials and external large models are always excluded).
2. **Project Backup ZIP**: Export an individual project ZIP (with optional WAVs) from the project toolbar.
3. **Safe Restore**: Runs dry-run validation (SHA-256, schema compatibility, item counts) before applying. Full restore automatically saves a `pre-restore_<timestamp>/` snapshot and rolls back on failure; project restore creates a new project non-destructively.
4. **Automatic Backups**: Creates daily lightweight DB backups on startup (default retention: 10) and automatic pre-migration backups.
5. **Diagnostics, Cache Cleanup & Logs**: Check DB integrity and corrupted WAVs, clean preview/waveform caches safely, inspect secret-masked logs, and export a diagnostic JSON bundle.
