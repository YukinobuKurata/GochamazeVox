**English** | [日本語](README.ja.md)

# GochamazeVox

A local Windows 11 web application for **batch-generating, managing, auditioning, comparing, retaking, post-processing, and exporting character voices** using [**Irodori-TTS**](https://github.com/Aratako/Irodori-TTS).

GochamazeVox reuses your existing `Irodori-TTS` environment **read-only without modifying it**, while cleanly separating source code from user data (database, generated WAV files, dictionaries, settings, and logs).

> [!NOTE]
> **New to PC setup or IT tools?** Start with the step-by-step **[Getting Started Guide](docs/GETTING_STARTED.md)** — it walks you through downloading, launching with double-clicks, registering your first character, generating voices, and exporting audio in plain language.
>
> **Bilingual Web UI (EN / JA)**: GochamazeVox supports both **English and Japanese** in the web UI. It automatically detects your browser language on first launch, and you can switch anytime via the **`JA / EN`** button in the top bar (or in **Settings → Appearance & Language**), with automatic cross-tab sync.

---

## Table of Contents

- [Why GochamazeVox?](#why-gochamazevox)
- [Key Features](#key-features)
- [Requirements](#requirements)
- [Quick Start (Download, Setup, Launch, Stop)](#quick-start-download-setup-launch-stop)
- [Directory Structure](#directory-structure)
- [Documentation (3-Tier Guide)](#documentation-3-tier-guide)
- [Architecture Overview](#architecture-overview)
- [Development & Testing](#development--testing)
- [Credits, License & Disclaimer](#credits-license--disclaimer)
- [Support & Contribution Policy](#support--contribution-policy)

---

## Why GochamazeVox?

When creating explainer videos, narration, or character voice libraries with Irodori-TTS, generating lines one by one quickly becomes painful:

- Managing dozens or hundreds of dialogue lines across multiple characters
- Keeping track of which Take you selected, which seed/caption/LoRA produced it, and which lines still need retakes
- Fixing misreadings without rewriting your subtitle text
- Adjusting speaking speed or loudness after generation without overwriting original WAV files
- Exporting adopted voices with clean filenames and a manifest CSV/JSON for video editors

**GochamazeVox** solves all of these in a single local browser-based workbench that runs entirely on your own Windows PC.

---

## Key Features

### 1. Safe, Non-Destructive Reuse of Your Existing Irodori-TTS Environment
- Runs its own isolated Python 3.12 backend while invoking your existing `Irodori-TTS` `.venv` (Python 3.10 + PyTorch CUDA) in a separate persistent worker process.
- Keeps the model loaded in VRAM across batch jobs to avoid repeated reload overhead.
- Supports base model switching (`v4.1-Small`, `v4-Large`, `v4.1-Anime`, INT8 quantized, etc.), dynamic PEFT LoRA, Speaker Inversion (`.speaker.safetensors`), Reference Latent, single/multi reference audio, and Caption prompts.
- Probes your local `Irodori-TTS` capabilities on startup and clearly disables unsupported options with reasons in the UI.

### 2. Two Modes & List / Character Matrix Views
- Supports both **Video Script Mode** and **Voice Asset Library Mode** on a unified data model, plus **preset-free synthesis** (built-in **"No Character (Free)"** workspace slot and topbar **Quick Gen** modal with Explorer folder access and one-click promotion to project Takes or new reference-audio characters).
- Assign multiple characters (M:N) to each dialogue line and switch between **List View** and **Character Matrix View** (rows = lines, columns = characters with sticky headers, 1-click assignment, row/column bulk selection, and per-character counts).
- Supports category filtering & bulk category rename/merge, drag-and-drop character ordering, and lightweight virtual scrolling for large scripts (500–1,000+ lines).

### 3. Unified Script Import & CSV Export (CSV / TSV / Google Sheets)
- 3-step import wizard supporting **CSV (UTF-8 / BOM / CP932 auto-detect)**, **TSV copy-paste** from Excel/Sheets, and **read-only Google Sheets OAuth2** (`spreadsheets.readonly` only).
- Supports Wide and Long formats, flexible column mapping presets, duplicate ID policies (skip / update while keeping existing Takes / insert new), and automatic 4-digit zero-padded numeric IDs (`0001`).
- Re-import diff preview highlights changed text, settings, and removed rows without losing existing Takes.

### 4. 6-Stage Configuration Inheritance & Validation
- Resolves generation parameters across 6 stages: App Defaults → Project → Character Preset → Dialogue → Per-Character Assignment → Runtime Override.
- Validates mutually exclusive speaker modes and speed/target-seconds settings before queuing, with an **Effective Parameters Preview** panel.

### 5. Non-Destructive Takes, Parallel Comparison, FFmpeg Post-Processing & Batch Export
- Every generated Take is atomically saved with sequential numbering and an immutable parameter/dictionary snapshot — original WAVs are never overwritten or auto-deleted.
- Supports **Target Duration (`seconds`) mode** and **FFmpeg non-destructive post-processing (`AudioVariant`)**: speaking speed (`atempo`), gain (dB), loudness normalization (LUFS), silence trim/padding, and sample rate conversion (48kHz / 44.1kHz / 24kHz), with A/B comparison against the original Take.
- **Parallel Candidate Comparison Modal** (`C` key) with cached Canvas waveforms, issue tags, notes, and instant adoption.
- **Batch Adopted Audio Export** copies adopted Takes/Variants non-destructively using customizable filename templates (`{YYMMDD}`, `{order}`, `{line_id}`, `{character}`, `{Speaker Inversion}`, `{LoRA}`, `{variant}`, `{target_seconds}`, `{text:N}`, etc.) and generates verified `manifest.csv` (UTF-8 BOM) and `manifest.json`.

### 6. Persistent Generation Queue & Crash Recovery
- Single background worker processes queued jobs sequentially with pause, resume, cancel, retry, priority ordering, and model/LoRA grouping to minimize VRAM swaps.
- Automatically recovers incomplete jobs as `interrupted` after unexpected shutdowns.

### 7. Engine-Independent Multi-Dictionary System, Ruby Notation & Official Emoji Palette
- Transforms only the TTS reading text (`resolved_tts_text`) without altering subtitle text (`text`) or original text (`original_text`).
- Deterministic longest-match, non-chaining replacement engine, inline ruby syntax (`|赤い花《レッドフラワー》`), and all 45 official Irodori-TTS style emojis.
- **6-tier dictionary priority** (assignment override > dialogue override > project dictionary > character preset dictionary > domain dictionary > global dictionary), conflict detection, per-entry exclusions, and **dictionary impact diff detection** so you only regenerate lines whose actual TTS text changed.

### 8. Local-First Privacy, Bilingual UI, Backups & Diagnostics
- Binds strictly to `127.0.0.1` with `Host`/`Origin` validation (DNS rebinding & CSRF protection), path traversal & Windows reserved-name guards, and `shell=False` subprocess execution.
- User data (`../user-data/`) stays completely outside the Git repository, with SQLite Online Backup ZIP export/restore (DB-only or with WAVs; Google OAuth credentials always excluded), automatic daily backups, and one-click environment diagnostics.
- Supports **English / Japanese UI switching** (`JA / EN` topbar toggle, browser language auto-detection, cross-tab sync, and `Accept-Language` backend validation/diagnostic messages) as well as **Light / Dark themes**.

---

## Requirements

- **OS**: Windows 11
- **GPU**: NVIDIA GPU with CUDA support (verified on RTX 4090)
- **Irodori-TTS**: An existing local `Irodori-TTS` installation (`.venv` + downloaded models)
- **Python**: 3.12 or 3.13 + [`uv`](https://docs.astral.sh/uv/)
- **Node.js**: 22+ with `corepack` (`pnpm`)
- **FFmpeg**: `ffmpeg` available on `PATH`

---

## Quick Start (Download, Setup, Launch, Stop)

> If you prefer a gentle, beginner-friendly walkthrough with explanations of every step, see **[docs/GETTING_STARTED.md](docs/GETTING_STARTED.md)**.

### 1. Get the Source Code
Clone the repository with Git (or download and extract the ZIP from GitHub **Code → Download ZIP**):

```powershell
git clone https://github.com/YukinobuKurata/GochamazeVox.git
cd GochamazeVox
```

> **Note on `user-data/` location**: By default, GochamazeVox creates a sibling `../user-data/` folder next to the repository folder (so your DB, generated WAVs, and settings stay outside the source folder). You can customize this location via the `GOCHAMAZEVOX_DATA_DIR` environment variable.

### 2. First-Time Setup
Double-click `scripts\setup.bat` or run in PowerShell:

```powershell
.\scripts\setup.ps1
```

This creates an isolated Python 3.12 virtual environment (`backend/.venv`) and builds the frontend (`frontend/dist`). Your existing `Irodori-TTS` folder is never modified.

### 3. Launch
Double-click `scripts\start.bat` or run:

```powershell
.\scripts\start.ps1
```

The local server starts at `http://127.0.0.1:8765` and opens in your default browser. On first launch, open the **Settings & Diagnostics** tab and set the path to your existing `Irodori-TTS` folder (and its `.venv\Scripts\python.exe`) if it was not auto-detected.

### 4. Stop / Diagnose
- **Stop safely**: Double-click `scripts\stop.bat` (or `.\scripts\stop.ps1`), or close the server console window.
- **One-click read-only diagnostics**: Double-click `scripts\diagnose.bat` (or `.\scripts\diagnose.ps1`).

---

## Directory Structure

```text
<parent-folder>/
├── GochamazeVox/          # Source code (Git repository; or main/ in worktree setups)
│   ├── backend/
│   │   ├── app/           # FastAPI + SQLite + domain services (Python 3.12 / uv)
│   │   └── worker/        # Persistent inference worker running inside Irodori-TTS .venv
│   ├── frontend/          # React + TypeScript + Vite (pnpm)
│   ├── scripts/           # Windows setup, start, stop, diagnose, and verification scripts
│   ├── tests/             # GPU-free automated tests & real-GPU E2E tests (pytest)
│   ├── docs/              # English documentation (docs/ja/ for Japanese)
│   ├── LICENSE            # MIT License
│   ├── README.md          # English README (default)
│   ├── README.ja.md       # Japanese README
│   └── CHANGELOG.md       # Release history
└── user-data/             # Auto-created outside Git (DB, WAVs, settings, logs, backups)
```

---

## Documentation (3-Tier Guide)

### Tier 1 & 2: Getting Started
- **[Getting Started Guide (Beginner-Friendly)](docs/GETTING_STARTED.md)** ([日本語](docs/ja/GETTING_STARTED.md)) — Step-by-step guide in plain language for users unfamiliar with IT tools.

### Tier 3: Full Manuals & Reference
- **[User Guide (Full Manual)](docs/USER_GUIDE.md)** ([日本語](docs/ja/USER_GUIDE.md))
- **[Import, Export & Backup Guide](docs/IMPORT_EXPORT.md)** ([日本語](docs/ja/IMPORT_EXPORT.md))
- **[User Dictionary & Reading Control](docs/DICTIONARY.md)** ([日本語](docs/ja/DICTIONARY.md))
- **[Google Sheets Read-Only OAuth2 Setup](docs/GOOGLE_SHEETS_SETUP.md)** ([日本語](docs/ja/GOOGLE_SHEETS_SETUP.md))
- **[Maintenance & Operations Guide](docs/MAINTENANCE.md)** ([日本語](docs/ja/MAINTENANCE.md))
- **[Troubleshooting](docs/TROUBLESHOOTING.md)** ([日本語](docs/ja/TROUBLESHOOTING.md))

### Technical & Developer Documentation
- **[Local REST API & SSE Specification](docs/API.md)** ([日本語](docs/ja/API.md))
- **[Architecture Design](docs/ARCHITECTURE.md)** ([日本語](docs/ja/ARCHITECTURE.md))
- **[Database Schema](docs/DATA_SCHEMA.md)** ([日本語](docs/ja/DATA_SCHEMA.md))
- **[Irodori-TTS Integration & Benchmarks](docs/IRODORI_INTEGRATION.md)** ([日本語](docs/ja/IRODORI_INTEGRATION.md))
- **[Testing & Verification Guide](docs/TESTING.md)** ([日本語](docs/ja/TESTING.md))
- **[Changelog](CHANGELOG.md)**

---

## Architecture Overview

- **Frontend**: React 19 + TypeScript + Vite (`pnpm`), communicating via REST (`/api/v1/*`) and Server-Sent Events (`/api/v1/events`).
- **Backend**: FastAPI + SQLite (WAL mode, forward-compatible migrations), exposing all core operations via local REST API for CLI / MCP / AI-agent automation.
- **TTS Engine Adapter Layer**:
  - `LocalIrodoriWorkerAdapter` (default): launches `backend/worker/irodori_worker.py` inside your existing `Irodori-TTS` `.venv` and communicates over JSON Lines stdin/stdout.
  - `MockTTSEngineAdapter` (test-only): GPU-free test double for automated tests.

---

## Development & Testing

```powershell
# Backend lint & GPU-free automated tests
cd backend
uv run ruff check app worker ../tests
uv run pytest -v -m "not gpu"

# Frontend typecheck, unit tests & production build
cd ..
corepack pnpm typecheck:frontend
corepack pnpm test:frontend
corepack pnpm build:frontend
```

See [Testing & Verification Guide](docs/TESTING.md) for real-GPU integration tests.

---

## Credits, License & Disclaimer

- **License**: GochamazeVox source code is released under the **[MIT License](LICENSE)** (`Copyright (c) 2026 Yukinobu Kurata`).
- **Unofficial Third-Party Tool & Credits**:
  - GochamazeVox is an **unofficial third-party tool** built for [**Aratako/Irodori-TTS**](https://github.com/Aratako/Irodori-TTS) (MIT License, `Copyright (c) 2026 Aratako`). We are grateful to the Irodori-TTS authors and community.
  - The 45 official style emoji definitions in `backend/app/core/config.py` (`IRODORI_STYLE_EMOJIS`) are referenced from `gradio_emoji_palette.py` in `Aratako/Irodori-TTS` (MIT License).
- **Models & Audio Rights Disclaimer**:
  - The MIT License applies **only to the GochamazeVox source code**.
  - Pretrained TTS model weights, LoRA adapters, Speaker Inversion files, reference audio, and generated audio are subject to their respective licenses, model terms, and voice rights. Please verify and comply with all applicable terms at your own responsibility.

---

## Support & Contribution Policy

- GochamazeVox is a **personal open-source project**.
- Bug reports and feature suggestions are welcome via **GitHub Issues**, though responses and fixes are provided on a best-effort, irregular schedule.
- **Pull Requests**: Because development is maintained privately and published per release, unsolicited Pull Requests are generally not expected. If you would like to propose a code change, please open an Issue to discuss it first.
