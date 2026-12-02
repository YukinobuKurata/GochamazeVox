# Changelog

All notable public releases of **GochamazeVox** will be documented in this file.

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
