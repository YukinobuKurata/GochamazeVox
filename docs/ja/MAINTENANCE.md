[English](../MAINTENANCE.md) | **日本語**

# 保守・運用ガイド

本ドキュメントは、GochamazeVox の長期的な運用、バックアップ＆復元、データベース更新、バージョンアップ時のロールバック手順、および定期保守のチェック項目をまとめたものです。

---

## 1. ディレクトリ分離と保護すべきユーザーデータ

ソースコードとユーザーデータ（`../user-data/`）は完全に分離されています。

| パス | 内容 | Git 管理 | バックアップ対象 |
|---|---|---|---|
| `user-data/database/irodori_studio.db` | 台本・設定・辞書・履歴・採用情報 | 除外 | **必須** |
| `user-data/outputs/takes/`, `user-data/outputs/variants/` | 生成済み WAV・FFmpeg 加工済み WAV | 除外 | 選択式（`include_audio`） |
| `user-data/outputs/quick/` | 単発クイック生成の WAV。履歴は DB に保存 | 除外 | 別途保管 |
| `user-data/assets/` | 管理下コピー音声素材・サムネイル | 除外 | 選択式（`include_audio`） |
| `user-data/config/google_oauth/` | Google OAuth 認証情報・トークン | 除外 | **絶対除外（漏えい防止）** |
| `user-data/config/local_defaults.json` | ローカル環境パス既定値 | 除外 | 秘密キー除外のうえ参考同梱 |
| `user-data/backups/` | 手動／日次自動／移行前／復元前退避 | 除外 | — |
| `user-data/cache/`, `logs/` | 波形・試し読みキャッシュ、ログ | 除外 | 除外（整理可能） |

> [!CAUTION]
> 既存の `Irodori-TTS` リポジトリ・`.venv`・学習済み Speaker Inversion / LoRA・参照音声は読み取り専用で利用しています。アプリ更新時に既存の `Irodori-TTS` 環境を無断で更新・変更しないでください。

---

## 2. 日常のバックアップ ＆ 復元運用

### 2-1. 自動バックアップ
- **日次自動バックアップ**：アプリ起動時に当日分がまだ無ければ 1 日 1 回、軽量 DB バックアップ（`user-data/backups/auto_YYYYMMDD_HHMMSS.zip`）を SQLite Online Backup API で自動作成します。既定で最新 **10 世代** を保持し、古い自動バックアップのみ自動削除します（手動バックアップ・移行前・復元前退避は自動削除しません）。
- **マイグレーション前自動バックアップ**：新しい DB スキーマ更新を適用する直前に、`user-data/backups/pre-migrate_v<旧>_to_v<新>_<日時>.db` を自動作成します。

### 2-2. 手動バックアップのおすすめタイミング
- 大規模な台本インポートの前やプロジェクト完成時は、「設定・診断」→「バックアップ＆復元」から作成します。長期保管や PC 移行時は「生成済み音声 WAV も含める」を選ぶと、Take・加工音声・管理対象素材が同梱されます。残したい単発 WAV は `user-data/outputs/quick/` から別途コピーします。
- 特定作品だけを独立保管したいとき：画面上部プロジェクト欄の 📦（ZIP バックアップ）ボタンからプロジェクト単位 ZIP を作成できます。

### 2-3. 安全な復元手順
1. 「設定・診断」→「バックアップ＆復元」から対象 ZIP の **「検証・復元」**（または「ZIP を選んで復元...」）を実行します。
2. ドライラン検証結果（スキーマ版数・SHA-256 全件一致・件数）を確認します。
3. 全体復元時は生成キューが停止していることを確認して同意チェックを入れて実行します。
   - 実行直前に現行 DB が `user-data/backups/pre-restore_<日時>/irodori_studio.db` へ自動退避されます。
   - 全体復元に失敗した場合、アプリは退避した DB を戻す処理を試みます。上書き前の音声は `pre-restore_<日時>/overwritten_files/` に退避されます。すでに展開された音声は失敗後も残ることがあります。
   - DB を手動で戻す場合は、アプリを停止してから退避した DB を `user-data/database/irodori_studio.db` へ戻します。この操作で戻るのは DB の内容です。音声は展開先と `overwritten_files/` の退避内容を個別に確認してください。

---

## 3. アップデート手順 ＆ ロールバック

### 配布 ZIP で使っている場合

1. `stop.bat` で停止し、必要に応じてデータベースをバックアップします。
2. 公式 GitHub Releases の新しい Windows 用 ZIP を入手します。旧アプリフォルダー（例：`C:\Tools\GochamazeVox`）を同じ親フォルダーで `GochamazeVox-old` などにリネームします。隣の `C:\Tools\user-data` はその場に残してください。
3. ZIP の **すべて展開** で旧フォルダーと同じ場所（例：`C:\Tools\GochamazeVox`）を指定します。ここに `start.bat` が直接入ります。OneDrive の外に展開します。
4. `start.bat` をダブルクリックします。依存関係が準備され、`../user-data/` の台本・生成音声・設定を引き続き使えます。

### 開発者向け

アプリを停止して `git pull` し、`.\scripts\setup.ps1 -Dev` で開発環境とフロントエンドを同期します。バックエンドの Ruff と GPU 不要 pytest、フロントエンドの型チェック・テストを実行してから `start.bat` で起動します。通常タブが必要なら `.\start.bat -Browser` を使ってください。

**戻すとき**はアプリを停止し、旧アプリフォルダーを元の名前に戻します。DB の互換性がない場合は、新しい作業内容を退避したうえで `pre-migrate_*.db` または更新前のバックアップから復元します。

---

## 4. 検証済み環境・依存関係・バージョン記録

現行リリースは **v0.8.2**、[DB スキーマは v6](DATA_SCHEMA.md) です。次の表は v0.6.0 時点の検証環境です。

| コンポーネント | 検証済みバージョン / 備考 |
|---|---|
| GochamazeVox | `v0.6.0`（DB スキーマ `v5`） |
| OS | Windows 11 |
| GPU | NVIDIA GeForce RTX 4090（24,564 MiB VRAM） |
| 既存 `Irodori-TTS` | commit `f728820`（読み取り専用再利用・Python 3.10.18・PyTorch `2.10.0+cu128`・CUDA 12.8） |
| アプリ Backend Python | Python `3.12`（`uv` + `backend/uv.lock` で固定管理） |
| 主要 Backend パッケージ | FastAPI / Uvicorn / Pydantic / httpx / google-auth |
| アプリ Frontend | Node.js `22+` / `pnpm@11.2.2`（`pnpm-workspace.yaml` にて `trustPolicy: no-downgrade` を設定） |
| 主要 Frontend パッケージ | React `19` / TypeScript / Vite `6` / Vitest `3` / lucide-react |
| FFmpeg | `ffmpeg`（PATH 上で利用可能、`atempo` / `loudnorm` / `silenceremove` / `aresample` 検証済み） |

---

## 5. 定期保守チェックリスト

月 1 回または大きな制作の区切りに、以下を点検していただくと安心です（依存ライブラリの無条件自動更新は行わず、影響確認後に判断します）：

1. `diagnose.bat` を実行し、DB 整合性（`PRAGMA integrity_check = ok`、`fk=0`）を確認します。音声生成には Irodori-TTS と GPU、音声加工には FFmpeg の状態を確認します。
2. **キャッシュ＆一時ファイル整理**：「設定・診断」→「キャッシュ整理」で古い試し読み／波形キャッシュ・孤立 `.tmp` を掃除します。
3. **バックアップ確認**：`user-data/backups/` に最新バックアップがあり、テスト領域で復元できることを定期的に確認します。
4. **自動テスト実行**：`uv run ruff check` / `uv run pytest -m "not gpu"` / `pnpm typecheck:frontend` / `pnpm test:frontend`（必要に応じて `uv run pytest -m gpu`）を実行します。
5. **セキュリティ・依存関係確認**：`pnpm-workspace.yaml` の `trustPolicy: no-downgrade` が維持されていること、Git 追跡対象に `user-data/` や OAuth 認証情報が含まれていないこと（`git status`）を確認します。
6. **ドキュメント整合確認**：新機能追加時に `CHANGELOG.md`・`docs/API.md`・`docs/DATA_SCHEMA.md` が同期されているか確認します。
