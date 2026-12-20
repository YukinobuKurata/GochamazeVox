**English** | [日本語](CHANGELOG.ja.md)

# Changelog

All notable public releases of **GochamazeVox** will be documented in this file.

## [0.12.0]

- Estimate variants with different speeds and acting directions for each line using [production MCP](docs/MCP.md). Approve generation, check progress and saved takes by request, then listen and adopt in the GUI.
- [Production setup and recovery](docs/PRODUCTION_SETUP.md) adds static checks and import receipts. A dedicated, explicitly authorized launch lets you fill missing Standard engine settings and add new speakers together.
- Fixed change warnings for variants and progress when replacing missing takes. Diagnostics distinguish missing auxiliary models from missing reference audio. Improved cleanup of child processes when interrupting the CLI on Windows.
- [Back up audio before upgrading](docs/GETTING_STARTED.md#update-from-v011x). Schema 9 is unchanged from v0.11.x. For AI integration, restart MCP and update the separate [Skill](docs/AGENT_SKILL.md) to `0.12-automation.1`.

## [0.11.1]

- Request PDD 4-step takes for selected lines over [production MCP](docs/MCP.md). The confirmation form shows the model and additional take count. Your GUI model selection still applies to other jobs.
- Set up the [dedicated runtime](docs/PDD4.md), use a client with confirmation forms and update the separate [Agent Skill](docs/AGENT_SKILL.md) to 0.11-automation.2. CLI generation does not support PDD.

## [0.11.0]

- Added optional DeNA PDD 4-step generation for auditioning takes locally. [Set up the separate runtime and weights](docs/PDD4.md). Standard (40 steps) is the default.
- Export selected adopted lines as individual WAV files via production MCP or CLI. Refresh your connection and use the separate Agent Skill 0.11-automation.1 for automation.
- v0.10.x data stays at schema 9. Create a full backup with audio before updating.

## [0.10.1]

- MP3 generation uses a separate directory for temporary WAV files on each run. Existing temporary files with the same name are preserved.
- The app reports a new take after the database commit succeeds.
- Local takes, trial audio and imported results share the same audio-saving logic. Job preparation is separated from queue management.
- v0.10.0 data stays at schema 9. Create a full backup that includes audio before updating.

## [0.10.0]

**Create a full backup that includes audio before updating from 0.9.** The first launch upgrades schema 8 to schema 9. See [Getting Started](docs/GETTING_STARTED.md) and [Troubleshooting](docs/TROUBLESHOOTING.md) for recovery steps with a version that supports schema 8.

- Save, play and export WAV and MP3 takes. The existing WAV conversion tool shows its scope before converting and preserves adopted WAV takes by default. FFmpeg is required for saving, converting and exporting MP3 audio.
- Play through the script, play only adopted takes in the current view, and adopt takes across selected lines. Open the saved reference audio folder from Speakers.
- Use the command line (CLI) and MCP to query projects, preview generation, check request progress and export adopted audio. Production MCP actions require a client's confirmation form and a human response.
- Improved handling of unsaved edits, stale sync confirmations and generation cancelled before a job starts.

## [0.9.1] - 2026-12-12

- Added a folder button next to each reference recording in Speakers. It selects the saved copy in File Explorer.
- Fixed automatic playback stopping after the first take when switching lines.
- Generation now waits for edits to save and skips jobs canceled before they start.
- Sync now rejects stale confirmations and preserves edits saved during write-back.
- The main README is now in Japanese, so the repository's top page shows the Japanese README. The English README is `README.en.md`.
- The README now shows eight screenshots of the app (Japanese and English).
- The import preview now shows the last sync time in your PC's local time.
- The Google Sheets setup link in the app now opens the setup guide directly.

## [0.9.0] - 2026-12-11

**GochamazeVox 0.9 is a rebuild that works only with Irodori-TTS v5.** Data from 0.8 (Irodori-TTS v4 series) cannot be carried over; 0.9 saves its data anew in the `user-data` folder next to the 0.9 app folder (extract the app into `GochamazeVox\app`, and the data goes into `GochamazeVox\user-data`; if that `user-data` is a 0.8 data folder, 0.9 does not use it and stops). You can keep using 0.8 in its own folder.

- Irodori-TTS v5 support: the standard model (v5-Small) and the low-memory INT8 model, with an environment check in Settings that only reports and never changes your v5 folder.
- Script workflow: import from Google Sheets, Excel, Calc, CSV, or pasted text; review changes before importing; write edits back to the source script, with conflict handling.
- Voices per speaker: reference audio groups, Voice Caption, Speaker Inversion, or none; LoRA (standard model); speaker groups; test generation.
- Dictionaries: project, speaker, and common dictionaries, with a preview of the lines whose pronunciation changes and test reading.
- Takes: compare with waveforms, rate, mark ✕, adopt, and undo or redo actions with Ctrl+Z / Ctrl+Shift+Z.
- Generate on this PC or on Google Colab (with consent, GPU order, wait limit, and compute unit limit).
- Export adopted audio with a manifest (JSON and CSV), one combined WAV, combined subtitles (SRT), and per-line subtitles.
- Daily automatic backups, full backup and scheduled restore, project duplicate and ZIP.
- Completion notices (sound and Windows notifications), and diagnostics and cleanup.
- An MCP server for AI apps such as Claude Code.
- New guides in English and Japanese. The 0.8 guides remain available with the 0.8 releases.

## [0.8.5] - 2026-12-09

- Since 2026-12-08 the `main` branch of the official Irodori-TTS repository is v5-only and cannot load v4.1 models. The README, Getting Started guide and Troubleshooting guide now state that GochamazeVox 0.8.x supports the Irodori-TTS v4 line only.
- Added guidance not to update the connected Irodori-TTS folder, to use the official `v4` tag for new setups, and to rebuild a v4 environment in a separate folder if generation stopped after an update.

## [0.8.4] - 2026-12-07

- The project actions menu now opens below its button and stays within the window at narrow widths.
- Added videos demonstrating the use of character voices to both READMEs.

## [0.8.3] - 2026-12-06

- Windows updates preserve optional MCP and development dependencies. Startup detects and recreates a broken Python environment, and diagnostics report its status.
- Audio library searches run faster. The generated audio and external audio views wait briefly for typing to settle and keep older responses from overwriting current results.
- The audio reuse dialog keeps notes when you change the search term or filters.
- Added a video example of storytelling with character voices to the Japanese README.

## [0.8.2] - 2026-12-06

- Clarified Windows ZIP startup, diagnostics, and which features require FFmpeg.
- Documented how to back up standalone Quick Gen WAVs and what happens to the database and audio files if a full restore fails.
- Updated the API polling example, CLI exit-code reference, and bilingual guides.

## [0.8.1]

### Windows setup and startup

- Extract the Windows distribution ZIP from GitHub Releases and run `start.bat` in the extracted folder. The interface is prebuilt, so Node.js is optional for users of the ZIP.
- On first launch, setup uses WinGet to install uv and FFmpeg when needed. uv prepares Python 3.12 and the backend dependencies. Setup logs are saved to `../user-data/logs/setup.log`.
- The app opens in a dedicated Edge or Chrome app window when available. Run `scripts\start_browser.bat` to open a regular browser tab.
- On startup after an update, the app syncs backend dependencies if the lockfile changed. When replacing the app folder, keep the adjacent `user-data` folder to carry over scripts, audio, and settings.

## [0.8.0] - 2026-12-05

### Added: Built-In AI Agent Interface (CLI, stdio MCP Server, Agent Skill & Job Tracking API)

- **Thin AI-Agent Interface Layer (`backend/app/agent/`)**:
  - Built directly on top of the local REST API (`/api/v1/*`), exposing **13 safe core operations** (`health`, `diagnostics`, `list_characters`, `quick_synthesize`, `list_projects`, `create_project`, `add_dialogues`, `generate_and_wait`, `list_takes`, `adopt_take`, `export_audio`, `preview_dictionary`, `add_dictionary_entry`) while excluding blocking Windows GUI dialog endpoints and high-risk destructive restore endpoints.
  - Supports character `slug` resolution, automatic fallback to the built-in unassigned slot when no character is specified, and structured `SERVER_NOT_RUNNING` guidance without silently auto-starting background processes.
- **Non-Interactive JSON CLI (`gochamazevox-cli`)**:
  - Zero extra dependencies. Command results use UTF-8 JSON.
- **stdio MCP Server (`gochamazevox-mcp`)**:
  - Optional dependency (`cd backend && uv sync --extra mcp`) exposing all 13 core tools to MCP-compatible AI agents.
- **Official Agent Skill (`skills/gochamazevox/SKILL.md`)**:
  - Included in the repository with setup snippets, safety rules, ruby notation, and standard synthesis/export workflows.
- **Job Lookup & Filter API (Backward-Compatible)**:
  - Added `GET /api/v1/jobs/{job_id}` and optional query filters (`job_ids`, `project_id`, `status`) to `GET /api/v1/jobs` for tracking specific batch jobs cleanly.

### Fixed
- Corrected the Python automation snippet in `docs/API.md` and `docs/ja/API.md` (`bulk["items"]` → `bulk["created"]`).

## [0.7.1] - 2026-12-03

### Fixed
- Fixed Take filename generation when promoting a Quick Generation clip into a project (`Add to Project as Take`) so templates containing optional placeholders (`{Speaker Inversion}`, `{LoRA}`, `{variant}`, `{target_seconds}`) and `{text}` render cleanly instead of falling back to the generic filename format.

## [0.7.0] - 2026-12-03

### Added: Preset-Free Synthesis (Workspace & Quick Generation), Character Editing, and Responsive Topbar

- **Preset-Free / Unassigned Synthesis in Workspace**:
  - Added SQLite schema migration `v6` (`006_unassigned_and_quick_generation`) with a built-in `"No Character (Free)"` system slot (`speaker_mode="no_ref"`, `base_caption=""`, protected from accidental editing/deletion and hidden from the regular character preset list).
  - You can now register and batch-generate lines from `text` (+ optional `caption`) without creating any character presets first—via the bottom quick-add bar, the **Add Dialogue** modal (automatically assigns the unassigned slot when 0 characters are checked, and supports combining regular characters with the unassigned slot), bulk script paste, and first-launch onboarding.
- **Standalone Quick Generation Modal (`Quick Gen`)**:
  - Added a topbar **Quick Gen** button and modal accessible from any tab (even before creating a project or character) to synthesize standalone audio directly into `user-data/outputs/quick/` (kept safe from Cache Cleanup).
  - Includes a persistent **Open Output Folder** button, recent generation history (`quick_generations`), one-click file reveal in Windows Explorer, seed/parameter reuse, and two non-destructive promotion flows:
    1. **Add to Project as Take** (copies WAV into `outputs/takes/` as Take 1 with immutable generation snapshot).
    2. **Register as Reference / New Character** (copies WAV into managed reference assets and optionally creates a new character preset or attaches to an existing preset).
- **Presets View Enhancements**:
  - Added an **Edit Character Info** modal to rename a character's display name and ID (`slug`) safely after creation, with format/duplicate validation and guidance for existing CSV/Sheets mappings.
  - Added the preview output folder path (`user-data/cache/previews/`) and an **Open Folder** button to the **Audition Test Generation** card.
- **Responsive Topbar & Narrow-Window Improvements**:
  - Consolidated secondary project actions into a compact **`⋯` Project Actions** dropdown menu (keeping `+ New` directly accessible), auto-compacted narrow-width labels/VRAM metrics, and enabled safe wrapping below `1080px` so controls never clip off-screen.

### Fixed
- Ensured the top-left app display name and diagnostics API always report `GochamazeVox`, even when upgrading an existing database whose `app_settings` still contains an older name.

## [0.6.0] - 2026-12-02

### Added: Bilingual Web UI (English / Japanese) & `Accept-Language` Backend Support

- **English / Japanese Web UI Switching (`JA / EN`)**:
  - Added a lightweight, zero-dependency, type-safe i18n architecture (`frontend/src/i18n/`) with full English and Japanese coverage across all 6 main tabs (Dialogues, Library, Presets, Dictionary, Queue, Settings), modals, tooltips, toast notifications, onboarding, official 45 style emojis (searchable in both English and Japanese), filename placeholders, and error boundaries.
  - Automatically detects your browser language (`navigator.language`) on first launch, persists manual overrides in `localStorage` with automatic cross-tab synchronization, and updates `<html lang>` dynamically.
  - Added a quick **`JA / EN`** toggle button in the top bar next to the theme toggle, plus a 3-state selector (**Browser Auto / 日本語 / English**) in **Settings → Appearance & Language**.
- **Backend `Accept-Language` Localization**:
  - Frontend API requests automatically send `Accept-Language`, enabling bilingual validation warnings, LoRA / Speaker Inversion compatibility errors, staleness diff details, diagnostics notes, and API error messages from the backend while keeping full backward compatibility (`ja` default when no header is sent) and unchanged OpenAPI contracts.
- **Tests & Documentation**:
  - Added automated frontend & backend i18n tests (key parity, placeholder consistency, browser language auto-detection, live toggling, cross-tab sync, and `Accept-Language` API verification).
  - Updated English and Japanese documentation (`README`, `GETTING_STARTED`, `USER_GUIDE`, `ARCHITECTURE`, `API`, `MAINTENANCE`) for `v0.6.0`.

## [0.5.1] - 2026-12-02

### Initial Public Release (MIT License)

- **Core Voice Production Workbench for Irodori-TTS**:
  - Read-only, non-destructive reuse of your existing `Irodori-TTS` `.venv` via a persistent VRAM-resident worker process (`LocalIrodoriWorkerAdapter`).
  - Support for base model switching, dynamic PEFT LoRA, Speaker Inversion (`.speaker.safetensors`), Reference Latent, single/multi reference audio, Caption modes, and startup capability probing.
  - Video Script Mode and Voice Asset Library Mode with List View and Character Matrix View (including virtual scrolling for large scripts).
- **Script Import & Export**:
  - Unified 3-step import wizard for CSV (UTF-8 / BOM / CP932), TSV copy-paste, and read-only Google Sheets OAuth2 (`spreadsheets.readonly`).
  - Re-import diff preview preserving existing Takes, plus Wide/Long CSV export with optional CSV formula escaping.
- **Non-Destructive Take Management, Comparison & FFmpeg Post-Processing**:
  - Sequential atomic Take saving with immutable generation snapshots and cached Canvas waveforms.
  - Parallel candidate comparison & quality review modal (13 issue tags, notes, instant adoption).
  - Non-destructive FFmpeg `AudioVariant` processing (speed `atempo`, gain, loudness normalization, silence trim/padding, sample rate conversion) and A/B auditioning.
  - Batch adopted audio export with customizable filename templates and verified `manifest.csv` / `manifest.json`.
- **User Dictionaries & Staleness Diff Management**:
  - Engine-independent 6-tier priority multi-dictionary system, inline ruby notation, 45 official Irodori-TTS style emojis, conflict detection, and dictionary impact diff scanning.
- **Cross-Project Audio Library, Backups & Maintenance**:
  - Cross-project generated audio search, confirmed reference-link audio reuse, and external/reference audio registry with SHA-256 deduplication.
  - SQLite Online Backup API full & per-project ZIP backup/restore with dry-run verification, automatic daily backups, and one-click environment diagnostics (`scripts/diagnose.bat`).
- **Bilingual Documentation (English Default + Japanese)**:
  - Three-tier documentation: comprehensive `README.md` / `README.ja.md`, beginner-friendly `docs/GETTING_STARTED.md` / `docs/ja/GETTING_STARTED.md`, and full technical & user manuals in `docs/` and `docs/ja/`.
