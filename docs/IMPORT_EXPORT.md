**English** | [日本語](ja/IMPORT_EXPORT.md)

# Import, Export & Backup Specification

This document describes all data interchange formats supported by GochamazeVox: scripts, dictionaries, presets, projects, adopted audio manifests, and backup ZIP archives.

---

## 1. Script Import & CSV Export

### 1-1. Supported Input Sources (Unified Pipeline)
1. **CSV Files**: Auto-detects UTF-8, UTF-8 with BOM, and CP932 (Shift_JIS), with manual encoding override. Preserves multiline cells, quotes, and zero-padded IDs (`"0001"`).
2. **TSV Copy-Paste**: Paste ranges directly from Excel or Google Sheets (with or without headers).
3. **Google Sheets (Read-Only OAuth2)**: Parses URL/`gid`, fetches sheet lists, and supports custom cell ranges. See [GOOGLE_SHEETS_SETUP.md](GOOGLE_SHEETS_SETUP.md).

> [!IMPORTANT]
> Importing never starts voice synthesis automatically. You review the diff and explicitly enqueue lines for generation.

### 1-2. Wide & Long Formats
- **Wide Format**: One row per dialogue line, with per-character columns. Includes a built-in A–P column mapping preset and dynamically recognizes `<slug>_caption`, `<slug>_tts_text`, `<slug>_speed`, `<slug>_post_speed`, `<slug>_target_seconds`, `<slug>_seed`, and `<slug>_enabled` for any registered character `<slug>`.
- **Long Format**: One row per dialogue × character (`id`, `character_id`, `text`, `caption`, `speed`, ...), with pre-import conflict checks on shared IDs.
- **Extra Columns**: Unmapped columns are preserved in `dialogues.extra_metadata_json` and restored on CSV re-export.
- **Zero-Padded Numeric IDs**: Enabled by default (`5` → `0005`); `0001` and `1` are treated as the same ID during duplicate detection.

### 1-3. Re-Import Diff Management
- Tracks origin files / spreadsheet+`gid` in `import_sources` with source protection modes (`prefer_same_source`, `strict_source`, `any_in_project`).
- Previews per-row and per-character diffs (new, text changed, settings changed, character added, metadata only, unchanged, removed) while preserving existing Takes.

### 1-4. Optional CSV Formula Injection Escaping
- By default, exports preserve exact cell values without modification. Setting `escape_csv_formulas: true` prefixes cells starting with `=`, `+`, `-`, `@`, `\t`, or `\r` with `'`.

---

## 2. Batch Adopted Audio Export & Manifest (`schema_version: 1`)

Default destination: `user-data/exports/audio/<YYMMDD_HHMMSS>_<project_id8>_<project_name>/`
- Adopted WAV files (non-destructive copies of Takes, `AudioVariant`s, or reused audio, verified for existence and exact byte size)
- `manifest.json` (structured JSON for video production tools and AI agents)
- `manifest.csv` (UTF-8 with BOM, Excel-compatible)

Both formats are selected by default. In the export dialog, choose either format independently. API callers can set `include_json_manifest` and `include_csv_manifest` separately. Both default to `true`.

Key manifest fields: `order_index`, `external_id`, `dialogue_id`, `scene_id`, `cut_id`, `category`, `character_slug`, `character_name`, `character_id`, `preset_id`, `relative_audio_path`, `duration_ms`, `sample_rate`, `channels`, `selected_audio_type` (`take`/`variant`/`reuse`), `take_id`, `take_number`, `audio_variant_id`, `reuse_link_id`, `reused_source_project`, `is_adopted`, `generated_at`, `original_text`, `text`, `subtitle_text`, `tts_text`, `resolved_tts_text`, `caption`, `emotion`, `acting_instruction`, `duration_mode`, `speed`, `target_seconds`, `post_speed`, `source`, `source_url`, `citation_display_required`, `reference_notes`, `motion_prompt`, `motion_prompt_ja`, `extended_motion_prompt`, `extended_motion_prompt_ja`, `extra_metadata_json`.

---

## 3. JSON Exports & Imports

All JSON exports default to `user-data/exports/<type>/` with a local timestamp `YYMMDD_HHMMSS`.

| Type | Extension | Default Folder | Notes |
|---|---|---|---|
| Project | `*.irodori-project.json` | `exports/projects/` | Lines, ruby, assignments, dictionary links (no WAVs) |
| Character Presets | `*.irodori-presets.json` | `exports/presets/` | Single or all presets (paths only, no large models) |
| Dictionaries | `*.irodori-dictionary.json` / `.csv` / `.tsv` | `exports/dictionaries/` | Single/all dictionaries, by category, or selected entries |
| App Settings | `*.irodori-settings.json` | `exports/settings/` | **Google OAuth credentials strictly excluded** |

---

## 4. Backup ZIP & Restore Specification

### 4-1. Two Backup Formats
1. **Full App Backup ZIP (`irodori_backup_{db_only|full_with_audio}_<ts>.zip` / daily `auto_<YYYYMMDD_HHMMSS>.zip`)**
   - Uses **SQLite Online Backup API** (`sqlite3.Connection.backup()`) and verifies `PRAGMA integrity_check`.
   - Defaults to **DB + settings only**. Set `include_audio: true` to bundle managed files under `outputs/takes/`, `outputs/variants/`, and `assets/`. The DB includes quick-generation history. Back up standalone WAVs from `outputs/quick/` separately.
   - Stores file list, SHA-256 checksums, and schema version in `backup_manifest.json`.
2. **Project Backup ZIP (`project_<id8>_<name>_{meta_only|with_audio}_<ts>.irodori-project-backup.zip`)**
   - Bundles a single project's scripts, assignments, dictionary links, Take/Variant metadata & snapshots, and optional WAVs.
   - Restores non-destructively as a **new project ID** without overwriting existing projects.

### 4-2. Always Excluded
- `user-data/config/google_oauth/` (`client_secret.json`, `token.json`) and secret files (`.env`, `.pem`, `.key`)
- `user-data/logs/`, `user-data/cache/`, `user-data/backups/`
- External large models, LoRAs, Speaker Inversions, and external reference audio

### 4-3. Restore Safety Guards
- **Zip Slip / Symlink / ZIP Bomb defense** before extraction
- **Dry-run verification** (rejects future schemas, verifies all SHA-256 hashes)
- **Full restore backup and rollback**: The app saves the existing DB under `user-data/backups/pre-restore_<YYMMDD_HHMMSS>/` and copies overwritten audio to that snapshot's `overwritten_files/` subfolder. On failure it attempts to roll back the DB. Already extracted audio can remain, including files added during the restore. See [Maintenance](MAINTENANCE.md#2-3-safe-restore-procedure).
