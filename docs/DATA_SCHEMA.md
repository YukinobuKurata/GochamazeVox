# データの作り（GochamazeVox 0.10）

## DB 9 条件別生成（v0.12.0）

DDL変更・一括移行なし。新規依頼だけ generation_requests.result_json の variants_version=1 に対象と案・ジョブの対応、generation_jobs.options_json に variant（version=1、確定した基準シード、開始番号、補充元など）、variant_metadata と条件の照合値を保持。補充の受付時は元ジョブに replaced_by を記録。takes.conditions_json の variant に案ID、生成時の元の話速・演技と原文・読み・話者の比較値を保持する。テイクの候補番号はジョブ内の0始まり。依頼照会は開始番号を加算する。複製後のテイクは別IDで、採用表示用の条件は残るが元の依頼として再開できない。旧版で新方式の未完了ジョブを動かさない。

作成：2026-12-09（段階0）。0.8 系の同名の文書は `main` ブランチにあります。
関連文書は [全体の作り](ARCHITECTURE.md) と [使い方](ja/USER_GUIDE.md) です。

---

## 1. データフォルダ（`..\user-data`）

```text
user-data\
├ gochamazevox.sqlite3                  データベース（WAL。開発中の名前 gochamazevox-itts-v5.sqlite3 は起動時にこの名前に変える）
├ projects\<プロジェクトのフォルダ名>\
│   ├ takes\                             テイクの音声（WAV または MP3。作ったら上書きしない。決定 3-2h、3-2l、D-54）
│   └ source-backups\                    CSV・Excel の書き戻し前の控え（決定 3-2d、27-3）
├ characters\<キャラクターID>\
│   ├ image.<拡張子>                      キャラクターの画像
│   ├ refs\                               参照音声のコピー（決定 6-10）
│   ├ lora\                               LoRA のフォルダのコピー
│   └ speaker-inversion\                  Speaker Inversion のファイルのコピー
├ trials\                                 試し生成と辞書の試し読みの音声（キャッシュの整理で消せる。決定 25-6）
├ exports\<プロジェクト名>_YYYYMMDD_HHMMSS\ 採用した音声・manifest・選んだ字幕と通しの音声
├ backups\
│   ├ daily\                              毎日の DB の控え（決定 12-5）
│   ├ pre-migrate\                        データの作りを更新する前の控え（12-3）
│   └ pre-restore\                        復元の前の控え（12-3）
├ secrets\                                Google の OAuth のトークンと client_secret のコピー
├ logs\
├ cache\
│   └ waveforms\<テイクID>.json            テイクの波形（バックアップの対象外）
└ run\                                    サーバーの PID（起動・停止のスクリプトが使う）
```

- 全体のバックアップ（決定 12-2）は、利用者が選んだ保存先に ZIP で作る。既定は、データフォルダと同じ階層の `<データフォルダの名前>-backups\`（ふだんは `user-data-itts-v5-backups\`。確認用データ `user-data-itts-v5-check` なら `user-data-itts-v5-check-backups\` になり、混ざらない）。ZIP の形と復元は [5章](#5-バックアップのファイル) を参照。
- 採用した音声は既定で `exports\` に書き出す。保存先を変更した場合も、選んだフォルダに日時付きの新しいフォルダを作る。[書き出しの説明](ja/USER_GUIDE.md#11-書き出し)を参照。
- 波形のキャッシュには元の音声ファイル（WAV／MP3）のサイズと更新時刻を記録する。ファイルが変わった時や、「診断と整理」でキャッシュを消した後は、次に波形を表示する時に作り直す。

---

## 2. データベースの基本

- データの作りの更新：1 番 `app_settings`（段階1）、2 番 生成に使う表（段階2）、3 番 `sources`・`line_baseline`・`exports`・`export_items`（段階3。書き出しの表は、結果の列「書き出しファイル」の計算に使うため先に作った）。

- SQLite 3、WAL、`foreign_keys = ON`、`busy_timeout = 10000`。
- 主キーは、UUID の文字列（プロジェクト単位の ZIP を別の PC で読み込んでも重ならないように）。元の台本の ID・表示名・ファイル名とは分ける。
- データの作りの版は `PRAGMA user_version`。更新は `backend/app/db/migrations.py` に番号付きで足し、適用の直前に `backups\pre-migrate\` に控えを作る。
- 更新 8（段階6）は `projects.export_prefs_json` を追加する。既存のプロジェクトは `{}` から始める。
- 時刻は UTC の ISO 8601 文字列。
- JSON の列は、中身の形を [ARCHITECTURE.md](ARCHITECTURE.md) と下の説明で決め、自由に使わない。

---

## 3. 表

### 3-1. 設定
**`app_settings`**：`key`（主キー）、`value_json`。
例：表示言語、カラーモード、お知らせ、v5 のフォルダ、Python の場所、使うモデル（`normal`／`int8`）、テイクの保存形式（`take_audio_format`：`wav`／`mp3`）、MP3 の音質（`take_mp3_bitrate_kbps`：`192`／`128`）、FFmpeg の場所（`ffmpeg_path`）、テイクと書き出しのファイル名の形式、書き戻しのオン・オフ、全体のバックアップの保存先、毎日のバックアップの日数、前回の生成の本数。

### 3-2. プロジェクト
**`projects`**

| 列 | 内容 |
|---|---|
| `id` | UUID |
| `name` | 表示名（`{project}`） |
| `folder_name` | 保存フォルダの名前。作った時の名前で固定（決定 3-2l）。重なりなし |
| `project_code` | `{project_id}` に使う短い番号（例：`p001`）。作った時に振る |
| `description` | 説明メモ（B10） |
| `export_prefs_json` | 採用した音声の前回の書き出し設定。保存先 `folder`、音声の形式 `audio_format`（`wav`／`mp3`、既定 `wav`）、通しの字幕 `combined_srt`、通しの音声 `combined_wav`、セリフの間 `gap_sec`、字幕に話者名を付ける `speaker_names`、セリフごとの字幕 `per_line_srt` |
| `created_at`、`updated_at`、`last_opened_at` | 最近開いた順（決定 25-24）に使う |
| `deleted_at` | 削除の印（テイクのファイルは消さない。決定 B04） |

**`project_dictionaries`**：`project_id`、`dictionary_id`、`sort_order`（使う共通辞書。決定 10-2、25-20）。

### 3-3. 元の台本とのつながり
**`sources`**（1つのプロジェクトに 0 か 1）

| 列 | 内容 |
|---|---|
| `id`、`project_id` | |
| `kind` | `google`／`xlsx`／`ods`／`csv` |
| `locator` | Google はスプレッドシートの ID、ファイルはフルパス |
| `tab_name`、`tab_id` | タブの名前と、Google のシートの ID（`gid`。名前が変わっても追えるように） |
| `display_name` | 画面に出す名前（例：「台本」の「第1話」タブ） |
| `id_prefix` | ID の頭に付ける文字（決定 4-5）。なければ空 |
| `header_json` | 前回読んだ時の列の並び（列名と位置） |
| `csv_encoding`、`csv_newline` | CSV の文字コードと改行（書き戻しで元に合わせる。決定 3-2d） |
| `last_imported_at`、`last_written_at` | |

### 3-4. セリフ
**`lines`**

| 列 | 内容 | 元の台本の列 |
|---|---|---|
| `id` | UUID | |
| `project_id` | | |
| `source_id_text` | 元の台本に書いてある ID の文字そのまま（決定 4-7。頭の文字は付けない形） | ID |
| `match_key` | 照合用の鍵：頭の文字＋（数字だけなら数値にした文字、それ以外はそのまま）（決定 4-5、4-8） | |
| `order_value` | 並び順（小数も可。文字は元の台本の書き方を `order_text` に保つ） | 並び順 |
| `order_text` | 並び順の元の文字（書き戻しで形を変えないため） | |
| `generate` | 生成する（1）／しない（0） | 生成 |
| `speaker` | 話者の名前 | 話者 |
| `voice_caption` | 声質 | 声質 |
| `text` | セリフ（字幕用。辞書で書き換えない） | セリフ |
| `reading` | 読み上げ（空なら `text` を使う） | 読み上げ |
| `ref_set_name` | 参照の組の名前（空なら既定の組） | 参照の組 |
| `style_caption` | 演技指示 | 演技指示 |
| `speed` | 話速（空なら標準） | 話速 |
| `seed` | シード（空なら乱数） | シード |
| `cfg_override_json` | 強さの上書き（決定 23-6。元の台本の列にはしない） | |
| `dict_enabled`、`dict_on_reading` | 辞書の ON／OFF、読み上げにもかける（D06） | |
| `dict_excludes_json` | このセリフだけ外す辞書の項目の ID（D10） | |
| `passthrough_json` | 引き継ぐ列の中身：`[[列名, 値], ...]`（元の台本の並びのまま） | 引き継ぐ列 |
| `origin` | `source`（元の台本から）／`app`（このアプリで足した） | |
| `in_source` | 元の台本にある（1）／消えた（0）（決定 5-5） | |
| `deleted_at` | このアプリで消した印（元の台本からは消さない。決定 3-2d） | |
| `adopted_take_id` | 採用中のテイク（1つ。決定 8-7） | |
| `stale_ack_fingerprint` | 「作り直さずに印を消す」をした時の指紋（決定 9-5、25-8） | |
| `sheet_row_hint` | 前回読んだ時の元の台本の行の番号（書き戻しの目安。照合は `match_key` で行う） | |
| `created_at`、`updated_at` | | |

- 一意：(`project_id`, `match_key`)。
- 結果の3列（採用ファイル、書き出しファイル、長さ）は `lines` に持たず、採用と書き出しの記録から計算する（決定 3-2f〜3-2j）。

**`line_baseline`**（前回そろえた時の値。衝突の判定に使う。決定 3-2d）

| 列 | 内容 |
|---|---|
| `line_id`、`column_key` | 主キー。`column_key` は `order`、`generate`、`speaker`、`voice_caption`、`text`、`reading`、`ref_set_name`、`style_caption`、`speed`、`seed`、`result_adopted`、`result_exported`、`result_duration`、`id` |
| `value` | そろえた時の値（元の台本の書き方の文字） |

### 3-5. テイク
**`takes`**

| 列 | 内容 |
|---|---|
| `id` | UUID |
| `line_id` | |
| `take_no` | セリフの中の通し番号（1 から。続きから振る。決定 7-2）。画面の `t007` は 3 桁の表示 |
| `file_rel_path` | データフォルダからの場所（フルパスは表示と書き戻しの時に作る） |
| `duration_sec`、`sample_rate` | |
| `seed`、`base_seed`、`candidate_index` | 実際のシード、基本のシード、何本目か（[ARCHITECTURE.md](ARCHITECTURE.md) 3-5） |
| `fingerprint`、`fingerprint_parts_json` | 指紋と、部分ごとの値（理由の表示に使う。決定 9 章） |
| `conditions_json` | 生成条件の記録：モデル、送った読み上げ文、演技指示、声の決め方と中身（参照音声のファイルと SHA-256）、LoRA、強さ、話速、`num_steps`、v5 の版、v5 の警告。**後から書き換えない** |
| `rating` | 未評価は NULL、1〜5（決定 8-7） |
| `rejected` | ✕（ボツ） |
| `job_id` | どの生成の仕事で作ったか |
| `created_at` | |
| `file_deleted_at` | ✕ のテイクを利用者がまとめて削除した時（決定 7-8）。行は残す |
| `location` | どこで作ったか：`local`（この PC）／`colab`／`external`（書き出した仕事を外で動かして取り込んだもの）。データの作りの更新 4（D-43） |
| `gpu_name` | 作った GPU の名前（分かる時） |
| `task_id` | 生成の仕事（D-41）の ID。`task_id` と `candidate_index` の組は重ならない（同じ結果の二重の取り込みを防ぐ） |

### 3-6. 生成の仕事
**`generation_jobs`**

| 列 | 内容 |
|---|---|
| `id`、`project_id`（試しは NULL） | |
| `kind` | `line`（セリフ）／`trial`（試し生成）／`try_read`（辞書の試し読み） |
| `line_id`、`requested_count`、`done_count` | |
| `options_json` | 今回だけ LoRA なし、同じシードで作り直す（基本のシード）など |
| `status` | `queued`／`running`／`done`／`failed`／`canceled`／`paused` |
| `error_code`、`error_detail` | |
| `queue_order` | 並び（台本順。割り込みは小さい値） |
| `created_at`、`started_at`、`finished_at` | |

### 3-6-2. 書き出した生成の仕事
**`external_tasks`**（データの作りの更新 4。D-44）

| 列 | 内容 |
|---|---|
| `id` | 生成の仕事の ID（`task_id`） |
| `package_id` | 書き出したパッケージの ID（結果の `results.json` と照らし合わせる） |
| `project_id`、`line_id` | |
| `task_json` | 書き出した時の仕事の全体（指紋、シード、入力のファイルの SHA-256） |
| `fingerprint`、`take_count`、`imported_count` | |
| `created_at`、`last_imported_at` | |

### 3-7. キャラクター
**`characters`**

| 列 | 内容 |
|---|---|
| `id` | UUID |
| `slug` | ID（英数字。`{character}`。一意。G03） |
| `display_name` | 表示名。**セリフの「話者」と照合する名前** |
| `sort_order` | 並び（決定 25-14） |
| `image_rel_path` | 画像 |
| `voice_mode` | `reference`／`speaker_inversion`／`voice_caption`／`none`（決定 6-1） |
| `voice_caption` | 声の決め方が Voice Caption の時の声質 |
| `default_style_caption`、`default_speed` | 既定の演技指示・話速（G07、G08） |
| `seed_mode`、`fixed_seed` | 毎回変える／固定（G09） |
| `cfg_json` | 5つの強さ（決定 23 章） |
| `si_rel_path`、`si_base_model`、`si_sha256` | Speaker Inversion（決定 6-7） |
| `lora_rel_path`、`lora_base_model`、`lora_sha256` | LoRA（決定 6-6） |
| `speaker_group_id` | 話者グループ（`speaker_groups.id`）。NULL は「話者グループなし」（更新 7） |
| `created_at`、`updated_at`、`deleted_at` | |

**`speaker_groups`**：`id`、`name`（一意）、`sort_order`、`created_at`。話者をまとめる箱。1人の話者は1つにだけ入る。消すと、中の話者は話者グループなしに移る（更新 7）。参照音声グループ（`ref_sets`）とは別のもの。

**`ref_sets`**：`id`、`character_id`、`name`（キャラクターの中で一意）、`is_default`、`sort_order`（決定 6-12〜6-15）。
**`ref_clips`**：`id`、`ref_set_id`、`file_rel_path`、`original_name`、`sha256`、`duration_sec`、`sort_order`（決定 6-13、25-15）。

### 3-8. 辞書
**`dictionaries`**：`id`、`kind`（`common`／`character`／`project`）、`owner_id`（キャラクターかプロジェクト。共通は NULL）、`name`、`sort_order`、`use_for_new_projects`（決定 25-20）。
**`dictionary_entries`**：`id`、`dictionary_id`、`surface`（言葉）、`reading`（読み方）、`match_mode`（`exact`／`word_boundary`／`case_insensitive`）、`enabled`、`memo`、`sort_order`。

- 効く順番：プロジェクト → キャラクター → 共通辞書（プロジェクトで選んだ順）。同じ言葉は先の辞書が勝つ（決定 10-2）。

### 3-9. 試し生成・試し読み
**`trial_audios`**：`id`、`kind`（`trial`／`try_read`）、`character_id`、`file_rel_path`、`duration_sec`、`seed`、`conditions_json`、`created_at`。

### 3-10. 書き出し
**`exports`**：`id`、`project_id`、`kind`（`audio`／`csv`）、`folder`（フルパス）、`filename_template`、`created_at`。
**`export_items`**：`export_id`、`line_id`、`take_id`、`file_path`（フルパス）。

- 「書き出しファイル」の列は、そのセリフの**最新の書き出し**の `take_id` が今の採用と同じで、ファイルがまだある時だけ埋める（決定 3-2j）。
- `manifest.json` は先頭に `format: 1`、`project`、`created_at`、`audio_format`（`wav`／`mp3`）、`gap_sec`、`combined_wav`（つないだ音声のファイル名。MP3 書き出し時は `.mp3`）、`combined_srt` を置き、`lines` に書き出し対象のセリフを台本順に並べる。`line_id` は台本での ID、`order` は台本全体での並び順（1 始まり）、`speaker_id` は登録済み話者の UUID。引き継ぐ列の名前はそのまま `passthrough` に置き、`manifest.csv` では末尾に並べる。音声の長さは個別の音声ファイル、通しの時刻は形式をそろえた後のフレーム数から求める。

### 3-11. 自動化機能の依頼記録と操作履歴（DB 9）

既存の `gochamazevox.sqlite3` に次の2表と履歴用のトリガーを追加する。定義は `backend/app/db/activity.py`。DB 8 までの移行手順や以前の記録は変更しない。

| 表 | 主な列と役割 |
|---|---|
| `generation_requests` | `id` は全プロジェクトを通じて一意な依頼ID。`project_id`、引数の要約値 `signature`、受付結果 `result_json`（対象、除外、発行済みジョブID、本数、モードなど）、`created_at` をジョブと同一トランザクションで保存する |
| `activity` | `seq` は連番。`at` は UTC。プロジェクト、対象、セリフ、依頼の各ID、操作元 `origin`、操作名 `action`、結果 `result`、補足 `details` を格納する。プロジェクトと対象に連番を組み合わせて索引を張る |

- 同じ依頼ID・同じ指定なら既存の受付結果を返し、異なる指定なら競合で止める。再接続では結果からジョブの現在の状態を別途照会する。生成条件の要約値は対象ジョブの `options_json` に保持し、実行時にも照合する。依頼IDなしの従来の呼び出しには再送時の重複防止を保証しない。
- アプリの DB 接続で登録した `gv_origin()` は GUI・CLI・MCP・不明を返す。処理完了時に操作元が不明なら該当ジョブの履歴を参照する。公開前の過去データに操作元を補わない。操作元は表示専用。
- プロジェクト作成、接続・取り込み、セリフ追加と変更、辞書登録、評価・ボツ・採用、生成の状態変化を対象の更新と同時に記録する。履歴には変更した項目名、評価や採用の前後、件数、エラーコードなどを保存し、本文・認証情報・音声・個人のパスは複製しない。音声書き出しは `started` を先に記録し、完了時は `done`、失敗時は `failed` にする。途中終了で残った `started` を成功とみなさず、出力を自動で上書きしない。
- 旧版は DB 9 を開けない。更新前の控えを作れない場合は移行せず、移行中の失敗はロールバックする。旧版での照合はアプリを停止して現状を保全し、別フォルダに `backups/pre-migrate/` の控えと対応する素材をそろえて行う。DB の控えに WAV は含まれない。更新後に追加したテイクは別途保全し、復元の判断を人に委ねる。

---

## 4. 計算で出す値（DB に持たない）

| 値 | 出し方 |
|---|---|
| 採用ファイル | `adopted_take_id` のテイクのフルパス |
| 長さ（秒） | 採用中のテイクの `duration_sec`（小数第2位まで） |
| 書き出しファイル | 3-10 の規則 |
| 作り直しの印と理由 | [ARCHITECTURE.md](ARCHITECTURE.md) 5 章 |
| セリフの状態 | 未生成、生成中、テイクの数、未評価の数、★の最高、採用済み、未反映（`line_baseline` と今の値が違う）、声質だけ、声の指定なし、参照の組が見つからない、生成しない |

---

## 5. バックアップのファイル

### 全体のバックアップ

- `GochamazeVox-backup_YYYYMMDD_HHMMSS.zip` の中に、SQLite のバックアップ機能で作った DB と、`projects/`、`characters/`、`dictionaries/`、`config/` の中身を入れる。辞書とアプリの設定は DB にも含まれる。
- `backup.json` に `format: 1`、`app_version`、`db_version`、`created_at`（UTC）、`projects`（削除済みを除くプロジェクト数）、`takes`（テイク記録数）を記録する。秘密情報、ログ、キャッシュ、試し生成、書き出し、ほかのバックアップ、一時ファイルは含めない。
- 復元の予約は `run/restore-request.json` に保存する。次の起動時に ZIP を検査してから、対象の DB とフォルダを `backups/pre-restore/日時/` に控えて置き換える。中断時には `run/restore-transaction.json` をもとに元の状態へ戻す。成功・失敗は `run/restore-result.json` に記録する。
- 毎日の自動バックアップは `backups/daily/GochamazeVox-daily_YYYYMMDD.sqlite3`。日付は PC の現地時刻を使い、設定で選んだ最新の日数分を残す。

### プロジェクトの ZIP

- `<プロジェクト名>_YYYYMMDD_HHMMSS.zip` の `project.json` に `format: 1`、`app_version`、`db_version`、`project`、`lines`、`takes`、`dictionaries`、`entries`、`speakers`、`source` を記録する。話者は表示名と ID の控えだけ。元の台本の場所は `source` に控える。
- 音声は `takes/` に入れる。利用者がファイルを削除済みのテイクは記録だけを入れる。読み込み時は新しいプロジェクトとセリフ・テイクを作り、採用テイクとプロジェクトの辞書の参照を新しい ID に付け替える。元の台本は読み込み後に接続できる。
