**English** | [日本語](ja/DATA_SCHEMA.md)

# Database Schema

GochamazeVox persists state in SQLite 3 (WAL mode, `PRAGMA foreign_keys = ON`, `PRAGMA busy_timeout = 10000`) at `../user-data/database/irodori_studio.db`. All internal primary keys are immutable UUID strings separated from external CSV IDs, display names, and filenames.

Current schema version: **`v6`** (migrations `001`–`006`). Before applying any new migration, a snapshot is automatically written to `user-data/backups/pre-migrate_*.db` via the SQLite Online Backup API.

---

## 1. Migration History

| Version | Name | Summary |
|---:|---|---|
| 1 | `001_initial_schema` | Core tables (projects, characters, presets, dialogues, assignments, jobs, takes, variants, dictionaries, import sources & mappings) |
| 2 | `002_preset_lora_enabled` | `character_presets.lora_enabled` (independent LoRA toggle while preserving path) |
| 3 | `003_character_sort_order` | `characters.sort_order` (persistent character ordering synced to Matrix columns) |
| 4 | `004_phase3_variants_and_staleness` | `audio_variants.variant_number`, `issue_tags_json`, `dialogue_characters.staleness_ack_json` |
| 5 | `005_phase4_library_and_processing` | Extended `audio_assets`, `audio_reuse_links`, `generation_jobs.queue_order`, search & diff indexes |
| 6 | `006_unassigned_and_quick_generation` | `characters.is_system` (built-in preset-free unassigned slot), `quick_generations` (standalone quick synthesis history) |

---

## 2. Main Tables

| Table | Key Columns & Role |
|---|---|
| `schema_migrations` | `version` (PK), `name`, `applied_at` |
| `app_settings` | `key` (PK), `value_json`, `updated_at` (engine paths, naming templates, auto-backup, `min_free_disk_mb`, etc.) |
| `projects` | `id`, `name`, `description`, `project_type` (`video_script`/`voice_library`), `thumbnail_path`, `tags_json`, `default_settings_json`, `output_dir`, `archived`, `notes`, timestamps |
| `characters` | `id`, `slug` (UNIQUE, e.g. `speaker_a`), `name`, `thumbnail_path`, `description`, `tags_json`, `notes`, `sort_order`, `archived`, `is_system` (built-in unassigned character slot), timestamps |
| `character_presets` | `id`, `character_id` (FK), `name`, `is_default`, `base_model`, `model_precision`, `speaker_mode`, `ref_audio_paths_json`, `ref_latent_paths_json`, `speaker_inversion_path`, `lora_adapter_path`, `lora_enabled`, `base_caption`, `duration_mode`, `default_speed`, `target_seconds`, `seed_mode`, `fixed_seed`, `inference_params_json`, `dictionary_ids_json`, `version`, timestamps |
| `audio_assets` | External/reference audio registry (`id`, `character_id`, `asset_type`, `storage_mode` [`reference`/`managed`], `filename`, `file_path`, `sha256`, `duration_ms`, `sample_rate`, `channels`, `file_size`, `content_text`, `is_missing`, etc.) |
| `audio_reuse_links` | Confirmed cross-project audio reuse links (`id`, `dialogue_character_id` (FK), `source_type` [`take`/`variant`/`asset`], `source_id`, `file_path_snapshot`, `duration_ms`, etc.) |
| `dialogues` | Dialogue metadata (`id`, `project_id` (FK), `external_id`, `category`, `original_text`, `text`, `tts_text`, `scene_id`, `cut_id`, `sort_order`, `common_caption`, `common_speed`, `extra_metadata_json`, `import_source_id`, etc.) |
| `dialogue_characters` | **M:N junction for dialogue × character** (`id`, `dialogue_id` (FK), `character_id` (FK), `preset_id`, `tts_text`, `dictionary_enabled`, `caption_mode`, `caption`, `duration_mode`, `speed`, `target_seconds`, `seed`, `generation_status`, `review_status`, `staleness_flags_json`, `staleness_ack_json`, `selected_audio_type`, `selected_audio_id`). `UNIQUE(dialogue_id, character_id)` |
| `generation_jobs` | Persistent queue (`id`, `batch_id`, `project_id`, `dialogue_character_id`, `status`, `priority`, `queue_order`, `num_candidates`, `snapshot_json`, `effective_generation_hash`, `error_code`, `error_message`, `error_detail`, timestamps) |
| `audio_takes` | Generated Takes (`id`, `dialogue_character_id` (FK), `job_id`, `take_number`, `file_path`, `file_size`, `duration_ms`, `sample_rate`, `channels`, `used_seed`, immutable `snapshot_json`, `effective_generation_hash`, `review_status`, `issue_tags_json`, `is_incomplete`, `created_at`). `UNIQUE(dialogue_character_id, take_number)` |
| `quick_generations` | Standalone quick-generation history (`id`, `text`, `resolved_tts_text`, `caption`, `base_model`, `model_precision`, `used_seed`, `snapshot_json`, `created_at`). `file_path` points to the WAV under `outputs/quick/`. Records `file_size`, `duration_ms`, `sample_rate`, and `channels`. |
| `audio_variants` | Non-destructive FFmpeg processed variants (`id`, `source_take_id` (FK), `dialogue_character_id` (FK), `variant_number`, `variant_type`, `post_speed`, `params_json`, `file_path`, `duration_ms`, `review_status`, `issue_tags_json`, `created_at`) |
| `dictionaries`, `dictionary_entries`, `dictionary_assignments`, `reading_overrides` | 6-tier multi-dictionary system, entry exclusions, and per-dialogue/per-assignment overrides |
| `import_sources`, `import_mappings` | Re-import source history and saved column mapping presets |

---

## 3. Configuration Inheritance & Normalized Hash
- Priority: `Job Override > DialogueCharacter > Dialogue Common > CharacterPreset > Project Default > App Default`.
- Distinguishes `NULL` (inherit) from explicit disable (`caption_mode = 'none'`, `lora_enabled = 0`).
- `effective_generation_hash` computes a SHA-256 over the normalized final engine inputs, preventing false staleness warnings on subtitle-only, thumbnail, display-name, or note changes.
