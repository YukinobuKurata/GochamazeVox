[English](../API.md) | **日本語**

# ローカル REST API ＆ SSE 仕様書

本ドキュメントは、**外部の動画制作システム**および **AI エージェント（Antigravity CLI / Claude Code / Codex / MCP クライアント）** から GochamazeVox（`v0.8.5`）を安全に自動操作するためのローカル API 仕様書です。

---

## 1. 接続前提・セキュリティ要件

| 項目 | 仕様 |
|---|---|
| ベース URL | `http://127.0.0.1:8765`（既定ポート `8765`、`scripts\start.ps1 -Port <番号>` で変更できます） |
| API プレフィックス | `/api/v1` |
| OpenAPI 定義（自動生成） | `GET /openapi.json` / Swagger UI: `GET /docs` / ReDoc: `GET /redoc` |
| バインド制限 | `127.0.0.1` のみにバインド（外部ネットワーク非公開） |
| `Host` / `Origin` 制限 | `127.0.0.1`・`localhost`・`::1` 以外の `Host` / `Origin` ヘッダーは `403 Forbidden` で拒否します（DNS リバインディング・CSRF 対策） |
| 認証 | ローカル専用のためトークン不要です（CLI やスクリプトから直接 `http://127.0.0.1:8765/api/v1/...` を呼び出せます） |
| 文字コード | リクエスト・レスポンスともに UTF-8 JSON（`Content-Type: application/json`） |

> [!IMPORTANT]
> - すべての内部 ID（`project_id`, `dialogue_id`, `dialogue_character_id`, `character_id`, `preset_id`, `take_id`, `variant_id`, `dictionary_id` 等）は並び替えや名称変更で変化しない不変の UUID 文字列です。外部連携ではファイル名ではなく ID をキーとして扱ってください。
> - 音声生成・リテイクは非同期キュー（`/api/v1/jobs/*`）で順次実行されます。完了待機は SSE（`GET /api/v1/events`）または `GET /api/v1/jobs` のポーリングをご利用ください。

---

## 2. 主要エンドポイント一覧（全 137 パス / 157 オペレーション）

### 2-0. クイック生成（プリセットなし単発生成・履歴・昇格）

| Method | Path | 用途 |
|---|---|---|
| `POST` | `/api/v1/quick/synthesize` | `text`（＋任意 `caption`）のみで単発 WAV を `user-data/outputs/quick/` へ生成・履歴記録 |
| `GET` | `/api/v1/quick/history` | 直近のクイック生成履歴一覧と保存先 `quick_dir` パスを取得 |
| `POST` | `/api/v1/quick/{quick_id}/promote-to-project` | クイック生成音声をプロジェクトの新規セリフ＆Take 1 として非破壊コピー取込 |
| `POST` | `/api/v1/quick/{quick_id}/promote-to-reference` | クイック生成音声を管理対象参照音声へ登録（任意で新キャラ作成 or 既存プリセット適用） |

### 2-1. システム・環境診断・設定・保守

| Method | Path | 用途 |
|---|---|---|
| `GET` | `/api/v1/system/health` | 稼働確認（アプリ名・版数・エンジン状態） |
| `GET` | `/api/v1/system/diagnostics` | 環境診断（`?probe_worker=true` で実 GPU/VRAM・Irodori 機能プローブを実行） |
| `GET` | `/api/v1/system/settings` | アプリ全体設定を取得 |
| `PUT` | `/api/v1/system/settings` | アプリ全体設定を部分更新 |
| `GET` | `/api/v1/system/settings/export` | 設定を JSON エクスポート（OAuth 認証情報は除外） |
| `POST` | `/api/v1/system/settings/import` | 設定 JSON を選択インポート（命名／エンジン／パス） |
| `POST` | `/api/v1/system/unload-model` | VRAM 上の TTS モデルを即時解放 |
| `POST` | `/api/v1/system/restart` | ローカルサーバー＆GPU ワーカーを安全再起動 |
| `POST` | `/api/v1/system/bootstrap-local-defaults` | ローカル既定キャラ資産の初期登録 |
| `POST` | `/api/v1/system/browse-files` | 許可ルート配下のファイル一覧取得 |
| `POST` | `/api/v1/system/native-pick` | Windows 標準ファイル／フォルダ選択ダイアログ起動 |
| `POST` | `/api/v1/system/save-json-dialog` | Windows 保存ダイアログ経由で JSON 保存 |
| `POST` | `/api/v1/system/open-json-dialog` | Windows 開くダイアログ経由で JSON 読込 |
| `POST` | `/api/v1/system/open-folder` | 対象ファイル／フォルダを Windows エクスプローラーで表示 |
| `GET` | `/api/v1/system/integrity` | SQLite 整合性（`integrity_check`/`foreign_key_check`）・不完全 WAV・空き容量診断（`?sync_incomplete=true` で不完全フラグ同期） |
| `POST` | `/api/v1/system/cleanup-cache` | 試し読み／波形キャッシュ・孤立 `.tmp` ファイルのみ安全整理 |
| `GET` | `/api/v1/system/logs` | 直近の `backend.log` を秘密情報マスク済みで取得（`?lines=120&level=ERROR`） |
| `POST` | `/api/v1/system/diagnostics-bundle` | OAuth・台本本文非含有のトラブル調査用診断 JSON 出力 |
| `GET` | `/api/v1/files/media` | 許可ルート配下の画像・参照音声ファイルを配信（`?path=...`） |

### 2-2. バックアップ ＆ 復元

| Method | Path | 用途 |
|---|---|---|
| `GET` | `/api/v1/backups` | 管理下バックアップ一覧・概算サイズ・自動バックアップ設定取得 |
| `POST` | `/api/v1/backups/full` | アプリ全体バックアップ ZIP 作成（SQLite Online Backup API。`include_audio: false` が既定・OAuth 強制除外） |
| `POST` | `/api/v1/backups/projects/{project_id}` | プロジェクト単位バックアップ ZIP 作成（メタデータ＋任意で WAV 同梱） |
| `POST` | `/api/v1/backups/inspect` | バックアップ ZIP の復元前ドライラン検証（Zip Slip・ZIP 爆弾・スキーマ版数・SHA-256） |
| `POST` | `/api/v1/backups/restore/full` | 全体バックアップ復元（`confirm: true` 必須。現行 DB を `pre-restore_<日時>` へ自動退避、失敗時自動ロールバック） |
| `POST` | `/api/v1/backups/restore/project` | プロジェクト単位 ZIP を新規プロジェクト（別 ID）として非破壊復元 |
| `POST` | `/api/v1/backups/auto-run` | 日次自動バックアップ判定＆世代整理を手動実行 |
| `DELETE` | `/api/v1/backups/{filename}` | `user-data/backups/` 配下の管理ファイル削除 |

### 2-3. プロジェクト管理・台本インポート／エクスポート・Google Sheets

| Method | Path | 用途 |
|---|---|---|
| `GET` / `POST` | `/api/v1/projects` | プロジェクト一覧取得・新規作成 |
| `GET` / `PATCH` / `DELETE` | `/api/v1/projects/{project_id}` | プロジェクト取得・編集・削除（DB のみ削除、生成 WAV 保持） |
| `POST` | `/api/v1/projects/{project_id}/duplicate` | プロジェクト複製（Take 非複製） |
| `GET` | `/api/v1/projects/{project_id}/export` | プロジェクト構成を可搬 JSON 出力 |
| `POST` | `/api/v1/projects/import` | プロジェクト JSON を新規プロジェクトとしてインポート |
| `POST` | `/api/v1/projects/{project_id}/open-output-folder` | プロジェクト音声出力フォルダをエクスプローラーで開く |
| `POST` | `/api/v1/projects/{project_id}/export-audio/preview` | 採用音声一括書き出しプレビュー |
| `POST` | `/api/v1/projects/{project_id}/export-audio` | 採用音声一括コピー＋`manifest.csv` / `manifest.json` 出力＆整合性検証（`escape_csv_formulas` 対応） |
| `POST` | `/api/v1/projects/{project_id}/import/preview` | CSV / TSV / Google Sheets 台本インポートの列マッピング＆差分プレビュー |
| `POST` | `/api/v1/projects/{project_id}/import/commit` | 台本インポート確定（自動音声生成は行いません） |
| `POST` | `/api/v1/projects/{project_id}/export-csv` | 横持ち／縦持ち CSV エクスポート（`escape_csv_formulas` 対応） |
| `GET` | `/api/v1/import/csv-template` | 標準台本 CSV テンプレート取得（`?format=wide\|long`） |
| `GET` / `POST` / `DELETE` | `/api/v1/import-mappings`, `/api/v1/import-mappings/{mapping_id}` | 列マッピングプリセット CRUD |
| `GET` | `/api/v1/projects/{project_id}/import-sources` | 再インポート元履歴一覧 |
| `GET` / `POST` | `/api/v1/integrations/google-sheets/{status\|credentials\|auth-start\|disconnect\|inspect\|fetch}` | Google Sheets 読み取り専用 OAuth2（`spreadsheets.readonly` のみ） |

### 2-4. キャラクター ＆ プリセット

| Method | Path | 用途 |
|---|---|---|
| `GET` / `POST` | `/api/v1/characters` | キャラクター一覧（プリセット含む）・新規作成 |
| `PATCH` | `/api/v1/characters/{character_id}` | キャラクター情報更新 |
| `POST` | `/api/v1/characters/reorder` | キャラクター並び順変更（マトリックス列順へ連動） |
| `POST` | `/api/v1/characters/{character_id}/presets` | プリセット新規作成 |
| `PATCH` / `DELETE` | `/api/v1/presets/{preset_id}` | プリセット更新・削除 |
| `POST` | `/api/v1/presets/{preset_id}/duplicate` | プリセット複製 |
| `GET` | `/api/v1/presets/{preset_id}/export` | 単一プリセット JSON 出力 |
| `GET` / `POST` | `/api/v1/characters/{character_id}/presets/{export\|import}` | キャラ全プリセット JSON 出力／インポート |
| `POST` | `/api/v1/preview/synthesize` | プリセット／辞書プレビュー用の単発試し読み生成 |

### 2-5. セリフ・多対多割当・一括編集・差分管理

| Method | Path | 用途 |
|---|---|---|
| `GET` / `POST` | `/api/v1/projects/{project_id}/dialogues` | セリフ一覧（全割当＋再生可能音声情報付き）・単件追加 |
| `POST` | `/api/v1/projects/{project_id}/dialogues/bulk` | 複数セリフ一括追加（最大 500 件/回） |
| `POST` | `/api/v1/projects/{project_id}/dialogues/reorder` | セリフ並び替え |
| `POST` | `/api/v1/projects/{project_id}/dialogues/normalize-ids` | プロジェクト内の数値 `external_id` を 4 桁ゼロ埋め統一 |
| `POST` | `/api/v1/projects/{project_id}/categories/rename` | カテゴリー名の一括リネーム／統合／解除 |
| `POST` | `/api/v1/projects/{project_id}/bulk-edit` | 複数セリフ×キャラの一括部分編集（単一トランザクション＋差分自動連動） |
| `PATCH` / `DELETE` | `/api/v1/dialogues/{dialogue_id}` | セリフ更新・削除 |
| `POST` | `/api/v1/dialogues/{dialogue_id}/assignments` | セリフへキャラクター割当を追加 |
| `POST` | `/api/v1/projects/{project_id}/assignments/bulk` | 複数 `(dialogue, character)` ペアの一括冪等割当 |
| `PATCH` / `DELETE` | `/api/v1/dialogue-characters/{dc_id}` | 個別割当の設定更新・解除 |
| `GET` | `/api/v1/dialogue-characters/{dc_id}/effective-config` | 6 段階継承後の実効生成条件・最終読み上げ文・最終 Caption・バリデーション取得 |
| `POST` / `GET` | `/api/v1/projects/{project_id}/staleness/scan`, `/api/v1/projects/{project_id}/staleness` | 正規化ハッシュによる総合差分スキャン＆一覧取得 |
| `POST` | `/api/v1/dialogue-characters/{dc_id}/acknowledge-staleness` | 差分警告を「確認済み・現採用維持」として記録 |

### 2-6. 音声生成キュー・リテイク・Take・派生音声・波形・SSE

| Method | Path | 用途 |
|---|---|---|
| `POST` | `/api/v1/jobs/validate` | キュー投入前の実効生成条件一括バリデーション |
| `POST` | `/api/v1/jobs/enqueue` | 一括生成ジョブ投入（`num_candidates: 1..4`, `order_strategy: script_order\|optimize_model_lora\|by_character`） |
| `POST` | `/api/v1/dialogue-characters/{dc_id}/retake` | リテイク投入（新 Seed / 同 Seed / パラメーター上書き / 複数候補） |
| `GET` | `/api/v1/jobs` | 生成キュー一覧＋進捗サマリー・推定残時間（任意絞り込み：`?job_ids=...&project_id=...&status=...`） |
| `GET` | `/api/v1/jobs/{job_id}` | 単一ジョブの状態・結果・エラー詳細を取得 |
| `POST` | `/api/v1/jobs/pause`, `/api/v1/jobs/resume` | キュー一時停止・再開 |
| `PATCH` | `/api/v1/jobs/{job_id}` | 待機中ジョブの優先度変更 |
| `POST` | `/api/v1/jobs/reorder` | 待機中ジョブの実行順序変更 |
| `POST` | `/api/v1/jobs/{job_id}/cancel`, `/api/v1/jobs/{job_id}/retry` | ジョブ取消・再試行（`failed` / `interrupted` / `cancelled`） |
| `GET` | `/api/v1/dialogue-characters/{dc_id}/takes` | Take 一覧（不変スナップショット付き） |
| `GET` | `/api/v1/takes/{take_id}/audio`, `/api/v1/takes/{take_id}/waveform` | Take 音声配信・キャッシュ付き 160 点ピーク波形取得 |
| `PATCH` | `/api/v1/takes/{take_id}/review` | Take 品質評価・問題タグ・メモ保存 |
| `POST` | `/api/v1/dialogue-characters/{dc_id}/adopt/{take_id}` | Take を採用音声として設定 |
| `GET` | `/api/v1/dialogue-characters/{dc_id}/variants` | 派生音声（`AudioVariant`）一覧 |
| `POST` | `/api/v1/takes/{take_id}/variants/speed`, `/api/v1/takes/{take_id}/variants/process` | 単一 Take への非破壊話速加工／FFmpeg 統合加工（話速・ゲイン・LUFS・無音トリム／余白・SR） |
| `POST` | `/api/v1/projects/{project_id}/variants/speed-batch`, `/api/v1/projects/{project_id}/variants/process-batch` | 複数割当への一括非破壊加工 |
| `GET` / `PATCH` / `DELETE` | `/api/v1/variants/{variant_id}`, `/audio`, `/waveform`, `/review` | 派生音声の取得・評価・削除（採用中削除時は元 Take へ安全復帰） |
| `POST` | `/api/v1/dialogue-characters/{dc_id}/adopt-variant/{variant_id}` | 派生音声を採用音声として設定 |
| `GET` | `/api/v1/events` | SSE リアルタイムイベント配信（`queue_state` / `job_started` / `job_completed` / `job_failed` / `queue_updated`） |

### 2-7. ユーザー辞書 ＆ 影響範囲検出

| Method | Path | 用途 |
|---|---|---|
| `GET` / `POST` | `/api/v1/dictionaries` | 辞書一覧・新規作成（`global`/`domain`/`character`/`project`） |
| `PATCH` / `DELETE` / `POST` | `/api/v1/dictionaries/{dictionary_id}`, `/duplicate` | 辞書編集・削除・複製 |
| `GET` | `/api/v1/dictionaries/conflicts` | 辞書間・辞書内の表記競合／重複一覧 |
| `GET` / `PUT` | `/api/v1/projects/{project_id}/dictionaries`, `/api/v1/presets/{preset_id}/dictionaries` | プロジェクト／プリセットへの辞書割当管理 |
| `GET` / `POST` | `/api/v1/dictionaries/{dictionary_id}/entries`, `/entries/bulk` | 辞書項目一覧・追加・一括操作 |
| `PATCH` / `DELETE` / `POST` | `/api/v1/dictionary-entries/{entry_id}`, `/duplicate` | 辞書項目の更新・削除・複製 |
| `GET` / `POST` / `DELETE` | `/api/v1/dialogue-characters/{dc_id}/reading-overrides`, `/reading-override`, `/api/v1/reading-overrides/{override_id}` | セリフ／キャラ固有の読み上書き・特定辞書項目除外 |
| `POST` | `/api/v1/dictionaries/preview` | テキストへの辞書＋ルビ変換プレビュー（変換ハイライト付き） |
| `POST` / `GET` | `/api/v1/dictionaries/impact-scan`, `/api/v1/projects/{project_id}/dictionary-impact` | 辞書変更による実変換テキスト変化の影響範囲抽出 |
| `GET` / `POST` | `/api/v1/dictionaries/export`, `/api/v1/dictionaries/{dictionary_id}/export`, `/api/v1/dictionaries/import`, `/csv-template`, `/import-tabular/{preview\|commit}`, `/export-tabular` | 辞書の JSON / CSV / TSV / Google Sheets 入出力 |

### 2-8. 音声素材ライブラリ ＆ 参照リンク再利用 ＆ 外部音声台帳

| Method | Path | 用途 |
|---|---|---|
| `GET` | `/api/v1/library/audio` | 全プロジェクト横断の生成音声・派生音声複合検索 |
| `GET` | `/api/v1/library/audio/candidates` | 特定割当に対する再利用候補検索（自動採用せず候補提示のみ） |
| `GET` / `POST` / `DELETE` | `/api/v1/dialogue-characters/{dc_id}/reuse-links`, `/reuse-audio` | ユーザー確認付き参照リンク再利用の適用・解除 |
| `GET` | `/api/v1/reused-audio/{link_id}/audio`, `/waveform` | 再利用リンク音声の配信・波形 |
| `GET` / `POST` | `/api/v1/audio-assets` | 外部音声／参照音声台帳の一覧・単体登録（`reference`/`managed`） |
| `POST` | `/api/v1/audio-assets/scan-folder` | フォルダ一括スキャン登録（SHA-256 重複検出） |
| `POST` | `/api/v1/audio-assets/verify` | 全台帳アセットのファイル欠損・重複チェック |
| `POST` | `/api/v1/audio-assets/promote` | 生成済み Take/Variant を参照音声アセットへ転用（＋プリセット適用可） |
| `GET` / `PATCH` / `DELETE` | `/api/v1/audio-assets/{asset_id}`, `/audio`, `/waveform` | 台帳アセットの音声配信・波形・メタデータ／パス再設定・削除 |

---

## 3. AI エージェント連携ワークフロー例（Python `httpx`）

実行前にキャラクター ID が `speaker_a` のキャラクターを登録します。この例はプロジェクトを作成し、生成設定を検証してから、自分が投入したジョブを最大10分待ちます。すべて完了したら、そのジョブで生成した Take を採用・書き出しします。エラーやタイムアウトで止まった場合は、再実行前に投入済みジョブの状態をキューで確認してください。

```python
import time

import httpx

BASE = "http://127.0.0.1:8765/api/v1"
TERMINAL_FAILURES = {"failed", "cancelled", "interrupted"}


def wait_for_jobs(client, job_ids, timeout_seconds=600.0):
    deadline = time.monotonic() + timeout_seconds
    pending = set(job_ids)
    while pending:
        for job_id in sorted(pending):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"Still waiting for jobs: {sorted(pending)}")
            job = client.get(f"/jobs/{job_id}", timeout=min(30.0, remaining)).raise_for_status().json()
            if job["status"] in TERMINAL_FAILURES:
                detail = job.get("error_message") or job.get("error_code")
                raise RuntimeError(f"Job {job_id}: {job['status']} ({detail})")
            if job["status"] == "completed":
                pending.remove(job_id)
        if pending:
            time.sleep(min(0.5, max(0.0, deadline - time.monotonic())))


def generate_and_export(client):
    health = client.get("/system/health").raise_for_status().json()
    if health["status"] != "ok":
        raise RuntimeError(f"Unexpected health response: {health}")
    chars = client.get("/characters").raise_for_status().json()
    speaker = next((char for char in chars if char["slug"] == "speaker_a"), None)
    if speaker is None:
        raise RuntimeError("Register a character with slug speaker_a before running this example.")

    project = client.post(
        "/projects", json={"name": "Automation Demo", "project_type": "video_script"}
    ).raise_for_status().json()
    bulk = client.post(
        f"/projects/{project['id']}/dialogues/bulk",
        json={
            "items": [
                {"external_id": "0001", "text": "今日は音声制作の流れを解説します。", "character_ids": [speaker["id"]]},
                {"external_id": "0002", "text": "難読語は|鏡板《かがみいた》のようにルビで指定できます。", "character_ids": [speaker["id"]]},
            ]
        },
    ).raise_for_status().json()
    assignment_ids = [d["assignments"][0]["id"] for d in bulk["created"]]
    payload = {"dialogue_character_ids": assignment_ids, "num_candidates": 1, "order_strategy": "optimize_model_lora"}
    validation = client.post("/jobs/validate", json=payload).raise_for_status().json()
    if validation["invalid_count"]:
        raise RuntimeError(f"Generation validation failed: {validation}")

    queued = client.post("/jobs/enqueue", json=payload).raise_for_status().json()
    jobs = queued["enqueued"]
    if not jobs or queued["skipped"] or {job["dialogue_character_id"] for job in jobs} != set(assignment_ids):
        raise RuntimeError(f"Some or all assignments were not enqueued: {queued}")
    wait_for_jobs(client, [job["id"] for job in jobs])

    selections = []
    for job in jobs:
        assignment_id = job["dialogue_character_id"]
        takes = client.get(f"/dialogue-characters/{assignment_id}/takes").raise_for_status().json()
        take = next((t for t in takes if t["job_id"] == job["id"] and not t["is_incomplete"]), None)
        if take is None:
            raise RuntimeError(f"No complete Take found for job {job['id']}")
        selections.append((assignment_id, take["id"]))
    for assignment_id, take_id in selections:
        client.post(f"/dialogue-characters/{assignment_id}/adopt/{take_id}").raise_for_status()

    exported = client.post(
        f"/projects/{project['id']}/export-audio",
        json={"selection_mode": "adopted_only", "include_json_manifest": True, "include_csv_manifest": True},
    ).raise_for_status().json()
    if not exported["verified"]:
        raise RuntimeError(f"Could not verify exported files: {exported}")
    return exported


if __name__ == "__main__":
    with httpx.Client(base_url=BASE, timeout=30.0) as client:
        result = generate_and_export(client)
        print("Exported:", result["output_dir"])
```

---

## 4. エラーレスポンス形式と主な `error_code`

HTTP エラー時は FastAPI 標準形式で返却されます：

```json
{
  "detail": "エラー内容の説明"
}
```

| HTTP ステータス | 主な意味 |
|---|---|
| `400 Bad Request` | パラメーター競合・不正 JSON/CSV/ZIP・Zip Slip 検出・チェックサム不一致 |
| `403 Forbidden` | 許可外の `Host`/`Origin`、または許可ルート外のファイルパスアクセス |
| `404 Not Found` | 対象リソースまたは実ファイルが見つからない |
| `409 Conflict` | 生成ジョブ実行中の全体バックアップ復元など、競合する操作 |
| `507 Insufficient Storage` | ディスク空き容量不足（`min_free_disk_mb` 未満） |

生成ジョブ（`generation_jobs.error_code`）の主なエラーコード：
- `INTERRUPTED`：異常終了・再起動による中断（`POST /api/v1/jobs/{id}/retry` で再試行できます）
- `DISK_FULL`：ディスク空き容量不足
- `LORA_MODEL_MISMATCH` / `SI_MODEL_MISMATCH`：LoRA / Speaker Inversion とベースモデルのサイズ不一致
- `CUDA_OOM`：GPU VRAM 不足
- `GENERATION_ERROR`：その他の推論ランタイムエラー（詳細は `error_detail` をご覧ください）

---

## 5. AI エージェント連携インターフェース（CLI / stdio MCP サーバー / Skill）

本 REST API 層の上に、GUI ダイアログ系 API を除外して主要 13 機能に絞った薄いエージェント連携層（`backend/app/agent/`）を同梱しています：

- **非対話 JSON CLI（`gochamazevox-cli` / `python -m app.agent.cli`）**：引数解析を通過したコマンドは UTF-8 JSON（`{"ok": true, "data": ...}` または `{"ok": false, "error": ...}`）を返します。終了コードは成功が `0`、コマンド実行や API のエラーが `1`、サーバーに接続できない場合は `2` で、JSON の `error.code` は `SERVER_NOT_RUNNING` です。引数解析エラーも `2` で終了し、使い方を標準エラー出力に表示します。`--help` はヘルプをテキストで表示します。自動化では終了コードと JSON のエラー種別を合わせて確認してください。
- **stdio MCP サーバー（`gochamazevox-mcp` / `python -m app.agent.mcp_server`）**：`cd backend && uv sync --extra mcp` で導入でき、MCP 対応エージェントから 13 ツールを直接呼び出せます。Windows では `.\scripts\setup.ps1 -Mcp` でも導入でき、更新時も維持されます。バックエンドディレクトリからは `uv run --locked --extra mcp gochamazevox-mcp` で起動します。
- **Agent Skill**：セットアップ手順・禁止事項・定番フローは [`skills/gochamazevox/SKILL.md`](../../skills/gochamazevox/SKILL.md) をご覧ください。

公開 13 機能：`health`, `diagnostics`, `list_characters`, `quick_synthesize`, `list_projects`, `create_project`, `add_dialogues`, `generate_and_wait`, `list_takes`, `adopt_take`, `export_audio`, `preview_dictionary`, `add_dictionary_entry`。
