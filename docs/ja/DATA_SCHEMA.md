[English](../DATA_SCHEMA.md) | **日本語**

# データベース設計

SQLite 3（WAL モード、`PRAGMA foreign_keys = ON`、`PRAGMA busy_timeout = 10000`）で `../user-data/database/irodori_studio.db` へ永続化しています。すべての内部 ID は編集・並べ替え・名称変更で変化しない UUID 文字列とし、外部 CSV ID（先頭ゼロ付き等）や表示名・ファイル名と分離しています。

現行スキーマ版数：**`v6`**（マイグレーション `001`〜`006` 適用済み）。新規マイグレーション適用直前には `user-data/backups/pre-migrate_*.db` へ SQLite Online Backup API で自動退避されます。

---

## 1. マイグレーション履歴

| 版数 | 名称 | 主な追加内容 |
|---:|---|---|
| 1 | `001_initial_schema` | 全基本テーブル（プロジェクト・キャラ・プリセット・セリフ・割当・キュー・Take・派生音声・辞書・インポート元・マッピング） |
| 2 | `002_preset_lora_enabled` | `character_presets.lora_enabled`（LoRA パス保持のまま独立 ON/OFF） |
| 3 | `003_character_sort_order` | `characters.sort_order`（キャラクター並び替え永続化＆マトリックス列順連動） |
| 4 | `004_phase3_variants_and_staleness` | `audio_variants.variant_number`, `issue_tags_json`、`dialogue_characters.staleness_ack_json` |
| 5 | `005_phase4_library_and_processing` | `audio_assets` 拡張カラム、`audio_reuse_links`、`generation_jobs.queue_order`、検索・差分スキャン高速化インデックス |
| 6 | `006_unassigned_and_quick_generation` | `characters.is_system`（組み込み「キャラクター指定なし」枠）、`quick_generations`（単発クイック生成履歴） |

---

## 2. 主要テーブル構成

| テーブル | 主なカラム・役割 |
|---|---|
| `schema_migrations` | `version` (PK), `name`, `applied_at` |
| `app_settings` | `key` (PK), `value_json`, `updated_at`（エンジン接続先、保存先パス、命名規則、自動バックアップ設定、`min_free_disk_mb` 等） |
| `projects` | `id`, `name`, `description`, `project_type` (`video_script` / `voice_library`), `thumbnail_path`, `tags_json`, `default_settings_json`, `output_dir`, `archived`, `notes`, `created_at`, `updated_at` |
| `characters` | `id`, `slug` (UNIQUE, 例: `speaker_a`), `name`, `thumbnail_path`, `description`, `tags_json`, `notes`, `sort_order`, `archived`, `is_system` (組み込みの「キャラクター指定なし」枠), `created_at`, `updated_at` |
| `character_presets` | `id`, `character_id` (FK), `name`, `is_default`, `base_model`, `model_precision`, `speaker_mode` (`no_ref`/`ref_wav`/`ref_wavs`/`ref_latent`/`ref_latents`/`ref_embed`), `ref_audio_paths_json`, `ref_latent_paths_json`, `speaker_inversion_path`, `lora_adapter_path`, `lora_enabled`, `base_caption`, `duration_mode`, `default_speed`, `target_seconds`, `seed_mode`, `fixed_seed`, `inference_params_json`, `dictionary_ids_json`, `notes`, `archived`, `version`, `created_at`, `updated_at` |
| `audio_assets` | 既存音声・参照音声台帳（`id`, `character_id`, `asset_type`, `storage_mode` [`reference`/`managed`], `filename`, `file_path`, `sha256`, `duration_ms`, `sample_rate`, `channels`, `file_size`, `content_text`, `category`, `emotion`, `acting_instruction`, `source_info`, `source_project_id`, `source_take_id`, `source_variant_id`, `is_missing`, `tags_json`, `notes`, `created_at`, `updated_at`） |
| `audio_reuse_links` | ユーザー確認済み音声再利用リンク（`id`, `dialogue_character_id` (FK), `source_type` [`take`/`variant`/`asset`], `source_id`, `source_project_id`, `source_project_name`, `source_character_name`, `source_text`, `file_path_snapshot`, `duration_ms`, `sample_rate`, `channels`, `metadata_snapshot_json`, `notes`, `created_at`） |
| `dialogues` | セリフ基本情報（`id`, `project_id` (FK), `external_id`, `category`, `original_text`, `text`, `tts_text`, `original_speaker`, `scene_id`, `cut_id`, `sort_order`, `common_caption`, `common_speed`, `source`, `source_url`, `citation_display_required`, `reference_notes`, `motion_prompt`, `motion_prompt_ja`, `extended_motion_prompt`, `extended_motion_prompt_ja`, `extra_metadata_json`, `tags_json`, `notes`, `import_source_id`, `created_at`, `updated_at`） |
| `dialogue_characters` | **セリフ×キャラクター多対多の中心**（`id`, `dialogue_id` (FK), `character_id` (FK), `preset_id`, `tts_text`, `apply_dictionary_to_manual_tts`, `dictionary_enabled`, `caption_mode`, `caption`, `emotion`, `acting_instruction`, `duration_mode`, `speed`, `target_seconds`, `post_speed`, `seed`, `inference_params_json`, `enabled`, `output_filename`, `generation_status`, `review_status`, `staleness_flags_json`, `staleness_ack_json`, `selected_audio_type` [`take`/`variant`/`reuse`], `selected_audio_id`, `created_at`, `updated_at`）。`UNIQUE(dialogue_id, character_id)` |
| `generation_jobs` | 永続化キュー（`id`, `batch_id`, `project_id`, `dialogue_character_id`, `status` [`queued`/`running`/`completed`/`failed`/`interrupted`/`cancelled`], `priority`, `queue_order`, `num_candidates`, `snapshot_json` [キュー投入時確定], `effective_generation_hash`, `error_code`, `error_message`, `error_detail`, `started_at`, `finished_at`, `created_at`） |
| `audio_takes` | 生成結果 Take（`id`, `dialogue_character_id` (FK), `job_id`, `take_number`, `file_path`, `file_size`, `duration_ms`, `sample_rate`, `channels`, `used_seed`, `snapshot_json` [不変], `effective_generation_hash`, `review_status`, `issue_tags_json`, `notes`, `is_incomplete`, `created_at`）。`UNIQUE(dialogue_character_id, take_number)` |
| `quick_generations` | 単発クイック生成履歴（`id`、`text`、`resolved_tts_text`、`caption`、`base_model`、`model_precision`、`used_seed`、`snapshot_json`、`created_at`）。WAV は `outputs/quick/` に保存され、`file_path` が参照先。`file_size`、`duration_ms`、`sample_rate`、`channels` も記録する。 |
| `audio_variants` | 非破壊 FFmpeg 加工派生音声（`id`, `source_take_id` (FK), `dialogue_character_id` (FK), `variant_number`, `variant_type`, `post_speed`, `params_json`, `file_path`, `file_size`, `duration_ms`, `sample_rate`, `channels`, `review_status`, `issue_tags_json`, `notes`, `created_at`） |
| `dictionaries` | ユーザー辞書（`id`, `name`, `scope` [`global`/`domain`/`character`/`project`], `description`, `enabled`, `priority`, `version`, `archived`, `created_at`, `updated_at`） |
| `dictionary_entries` | 辞書項目（`id`, `dictionary_id` (FK), `surface`, `reading`, `category`, `tags_json`, `priority`, `match_type` [`exact`/`word_boundary`/`case_insensitive`], `enabled`, `notes`, `source`, `source_url`, `created_at`, `updated_at`） |
| `dictionary_assignments` | 辞書の割当（`id`, `dictionary_id` (FK), `target_type` [`app`/`project`/`preset`], `target_id`, `priority`, `enabled`） |
| `reading_overrides` | セリフ・組合せ固有の読み指定 / 除外（`id`, `target_type` [`dialogue`/`dialogue_character`], `target_id`, `override_type` [`replace`/`exclude_entry`], `surface`, `reading`, `excluded_entry_id`, `enabled`, `created_at`） |
| `import_sources` | インポート元履歴（CSV / TSV / Google Sheets の識別情報・`sheet_gid`・範囲・最終取込日時） |
| `import_mappings` | 保存済み列マッピングプリセット（横持ち/縦持ち・標準 A〜P 列ビルトイン含む） |

---

## 3. 設定継承とハッシュ差分設計
- 優先順位：`Job 固有 > DialogueCharacter > Dialogue 共通 > CharacterPreset > Project 既定 > App 既定`
- `NULL`（上位継承）と明示的無効化（例：`caption_mode = 'none'`, `lora_enabled = 0`）を分離しています。
- `effective_generation_hash` は実際にエンジンへ渡される確定条件（ベースモデル、精度、話者モード、参照素材パス/ハッシュ、LoRA パス/ハッシュ、`resolved_tts_text`、最終 `caption`、`duration_scale`/`seconds`、主要推論パラメーター）を正規化 JSON 化して SHA-256 を算出します。字幕 `text` のみ・サムネイル・表示名・辞書メモ・別キャラ変更ではハッシュが変わらず、不要な再生成警告を防ぎます。
