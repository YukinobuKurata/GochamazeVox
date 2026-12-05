[English](../IMPORT_EXPORT.md) | **日本語**

# インポート・エクスポート・バックアップ仕様

本ドキュメントでは、GochamazeVox が対応する全データ交換フォーマット（台本・辞書・プリセット・プロジェクト・採用音声マニフェスト・バックアップ ZIP）の仕様をまとめています。

---

## 1. 台本インポート ＆ CSV エクスポート

### 1-1. 対応入力ソース（共通パイプライン）
1. **CSV ファイル**：UTF-8 / UTF-8 BOM 付き / CP932（Shift_JIS）を自動判定します（手動文字コード選択も可能です）。セル内改行・引用符・先頭ゼロ付き ID（`"0001"`）を厳密に保持します。
2. **TSV コピー＆ペースト**：Google スプレッドシートや Excel の範囲コピーをそのまま貼り付けできます（ヘッダー有無の両方に対応しています）。
3. **Google スプレッドシート（読み取り専用 OAuth2）**：URL / `gid` 自動解析・シート一覧取得・セル範囲指定に対応しています。詳細は [GOOGLE_SHEETS_SETUP.md](GOOGLE_SHEETS_SETUP.md) をご覧ください。

> [!IMPORTANT]
> インポート完了時に自動で音声生成を開始することはありません。内容と差分をご確認いただき、生成対象を選んでからキューへ投入する設計です。

### 1-2. 横持ち形式（Wide）と縦持ち形式（Long）
- **横持ち形式（Wide）**：1 行＝1 セリフで、キャラクター別設定を列で管理します。標準スプレッドシート（A〜P 列：`id`, `category`, `original_text`, `text`, `発言者`, `<slug>_caption`, 動作プロンプト、引用元など）を自動認識するビルトインプリセットを標準搭載しています。任意の登録済みキャラクター `<slug>` に対し `<slug>_caption` / `<slug>_tts_text` / `<slug>_speed` / `<slug>_post_speed` / `<slug>_target_seconds` / `<slug>_seed` / `<slug>_enabled` 列を動的に認識します。
- **縦持ち形式（Long）**：1 行＝1 セリフ×1 キャラクター（`id`, `character_id`, `text`, `caption`, `speed`, ...）の形式です。同一 ID 内の本文競合も事前に検証します。
- **未知列の保持**：標準項目にマップされない追加列は `dialogues.extra_metadata_json` に保持され、CSV 再エクスポート時に復元されます。
- **数値 ID 統一オプション**：既定 ON で純粋な数値 ID を 4 桁ゼロ埋め（`5` → `0005`）へ揃えます。重複判定では `0001` と `1` を同一 ID とみなします。

### 1-3. 再インポート差分管理
- `import_sources` テーブルで元ファイル／元スプレッドシート＋`gid` を識別し、別ソースの同一 ID を誤上書きしない保護モード（`prefer_same_source` / `strict_source` / `any_in_project`）を備えています。
- 再インポートプレビューで行単位・キャラ単位の差分（新規／本文変更／設定変更／キャラ追加／メタデータのみ／変更なし／元データから削除された既存行）を表示し、既存 Take を保持したまま安全に更新できます。

### 1-4. CSV 数式インジェクション対策
- 台本 CSV・辞書 CSV・採用音声 `manifest.csv` のエクスポートでは、**既定は「元データ厳密保持（文字を変更しない）」** としています。オプション `escape_csv_formulas: true` を有効化した場合のみ、先頭が `=` / `+` / `-` / `@` / `\t` / `\r` のセルへ先頭 `'` を付与し、Excel での意図しない数式実行を防止します。

---

## 2. 採用音声一括エクスポート ＆ マニフェスト（`schema_version: 1`）

### 2-1. 出力構成
既定出力先：`user-data/exports/audio/<YYMMDD_HHMMSS>_<project_id先頭8文字>_<プロジェクト名>/`
- 採用済み音声 WAV（元 Take / 派生音声 `AudioVariant` / 再利用リンク音声を非破壊コピーし、コピー後に全ファイルの実在とバイトサイズ一致を自動検証します）
- `manifest.json`（外部動画制作システム・AI エージェント向けの構造化 JSON）
- `manifest.csv`（UTF-8 BOM 付き・Excel 互換）

既定では両方が有効です。書き出し画面では形式を個別に選べます。API では `include_json_manifest` と `include_csv_manifest` を個別に指定でき、既定値は両方とも `true` です。

### 2-2. マニフェスト主要フィールド
`order_index`, `external_id`, `dialogue_id`, `scene_id`, `cut_id`, `category`, `character_slug`, `character_name`, `character_id`, `preset_id`, `relative_audio_path`, `duration_ms`, `sample_rate`, `channels`, `selected_audio_type` (`take` / `variant` / `reuse`), `take_id`, `take_number`, `audio_variant_id`, `reuse_link_id`, `reused_source_project`, `is_adopted`, `generated_at`, `original_text`, `text`, `subtitle_text`（ルビ除去済み字幕）, `tts_text`, `resolved_tts_text`, `caption`, `emotion`, `acting_instruction`, `duration_mode`, `speed`, `target_seconds`, `post_speed`, `source`, `source_url`, `citation_display_required`, `reference_notes`, `motion_prompt`, `motion_prompt_ja`, `extended_motion_prompt`, `extended_motion_prompt_ja`, `extra_metadata_json`

---

## 3. JSON エクスポート ＆ インポート（既定フォルダ統一）

すべての JSON 入出力は `user-data/exports/<種別>/` を既定フォルダとし、ファイル名に実行時点のローカル日時 `YYMMDD_HHMMSS` を自動付与します。

| 対象 | 拡張子・種別 | 既定フォルダ | 含まれる内容と秘密情報の扱い |
|---|---|---|---|
| プロジェクト構成 | `*.irodori-project.json` | `exports/projects/` | セリフ・ルビ・割当・辞書割当（Take WAV は含みません） |
| キャラクタープリセット | `*.irodori-presets.json` | `exports/presets/` | 単一／全プリセット（大容量モデル実体は参照パスのみ） |
| 読み上げ辞書 | `*.irodori-dictionary.json` / `.csv` / `.tsv` | `exports/dictionaries/` | 単一／全辞書・カテゴリー別・選択項目のみ |
| アプリ設定 | `*.irodori-settings.json` | `exports/settings/` | **Google OAuth 認証情報は完全除外します** |

---

## 4. バックアップ ZIP ＆ 復元仕様

### 4-1. 2 種類のバックアップ形式
1. **アプリ全体バックアップ ZIP（`irodori_backup_{db_only|full_with_audio}_<ts>.zip` / 自動日次 `auto_<YYYYMMDD_HHMMSS>.zip`）**
   - **SQLite Online Backup API**（`sqlite3.Connection.backup()`）により、書き込み中でも整合性のある DB スナップショットを取得し、`PRAGMA integrity_check` に合格したうえで格納します。
   - 既定は **DB＋設定のみ（軽量）** です。`include_audio: true` を指定すると、管理対象の `outputs/takes/`・`outputs/variants/`・`assets/` が同梱されます。クイック生成の履歴は DB に含まれます。`outputs/quick/` の単発 WAV は別途保管してください。
   - 同梱ファイル一覧・SHA-256 チェックサム・スキーマ版数を `backup_manifest.json` へ記録します。
2. **プロジェクト単位バックアップ ZIP（`project_<id8>_<name>_{meta_only|with_audio}_<ts>.irodori-project-backup.zip`）**
   - 特定プロジェクトの台本・設定・辞書割当・全 Take/Variant メタデータ＆スナップショット・採用状態（＋任意で該当プロジェクトの生成 WAV）を 1 ファイルに格納します。
   - 復元時は既存プロジェクトを上書きせず、**新しいプロジェクト ID で非破壊追加復元**します。

### 4-2. 絶対除外対象（セキュリティ＆容量保護）
以下のデータはいかなるバックアップ ZIP・診断バンドルにも含めません（コードレベルで除外しています）：
- `user-data/config/google_oauth/`（`client_secret.json`・`token.json`）および `.env` / `.pem` / `.key` などの秘密情報
- `user-data/logs/`・`user-data/cache/`・`user-data/backups/`
- 外部フォルダに保存されている大容量モデル・LoRA・Speaker Inversion・参照音声

### 4-3. 復元時の安全ガード
- **Zip Slip・シンボリックリンク・ZIP 爆弾防御**：展開前に絶対パス・`..`・ドライブ指定・展開上限を厳格に検証します。
- **ドライラン検証**：復元前にスキーマ互換（未来スキーマ拒否）と全ファイルの SHA-256 を検証します。
- **全体復元前の退避とロールバック**：復元前の DB は `user-data/backups/pre-restore_<YYMMDD_HHMMSS>/` に、上書き前の音声は配下の `overwritten_files/` に保存します。失敗時にアプリが復旧を試みるのは DB です。復元中に上書き・追加された音声は残ることがあります。[保守・運用ガイド](MAINTENANCE.md)
