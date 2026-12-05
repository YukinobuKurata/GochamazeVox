[English](../TESTING.md) | **日本語**

# テスト・検証ガイド

本プロジェクトでは、**GPU 不要の自動テスト**と**実機 GPU を用いた検証**を明確に分けて運用しています。モックエンジンによるテスト成功を、実際の Irodori-TTS による音声生成成功と混同しないようにご注意ください。

---

## 1. バックエンド自動テスト（GPU 不要）

テスト専用の `MockTTSEngineAdapter` と `tmp_path` 一時ディレクトリを使用するため、本番の `user-data/` や既存の `Irodori-TTS` 環境には一切影響しません。

```powershell
cd backend
uv run ruff check app worker ../tests
uv run pytest -v -m "not gpu"
```

主な検証スイート：
- **基本・設定継承・辞書**：`test_api_and_queue.py`, `test_config_resolver.py`, `test_dictionary.py`, `test_lora_compat.py`, `test_native_dialog.py`, `test_open_folder.py`, `test_ux_improvements.py`
- **一括書き出し・インポート・マトリックス・話速加工・複数辞書**：`test_phase2a_audio_export.py`, `test_phase2b_tabular_import.py`, `test_phase2c_matrix_selection.py`, `test_phase3a_speed_and_variants.py`, `test_phase3b_multi_dictionary.py`, `test_phase3c_dict_impact_and_tabular.py`
- **総合差分管理・素材ライブラリ・波形／比較／統合加工・一括編集＆性能**：`test_phase4a_staleness_and_reimport.py`, `test_phase4b_audio_library.py`, `test_phase4c_compare_waveform_process.py`, `test_phase4d_bulk_queue_perf.py`
- **バックアップ・セキュリティ監査・負荷・API 契約**：
  - `test_phase5a_backup_restore.py`：全体／プロジェクト ZIP バックアップ＆復元、OAuth 強制除外、Zip Slip・チェックサム改ざん・未来スキーマ拒否、自動バックアップ
  - `test_phase5b_security_audit.py`：全 Python ファイル AST 監査（`shell=False` / `os.system` 禁止）、OAuth・台本本文のログ非混入、Host/Origin ガード＆パストラバーサル網羅、CSV 数式エスケープ
  - `test_phase5b_recovery_and_load.py`：破損 WAV 検出＆キャッシュ安全整理、ディスク容量不足 `DISK_FULL` / HTTP 507 ガード、1,000 行×3 キャラ＝3,000 割当スケール負荷検証
  - `test_phase5c_api_contract.py`：OpenAPI と英語版 `docs/API.md` のバッククォート付きの具体的な API パスを照合し、必須文書とスクリプトの存在を確認します。
- **Agent・単発生成・FFmpeg 検出**：`test_agent_interface.py`、`test_unassigned_and_quick_generation.py`、`test_ffmpeg_resolution.py`。MCP の検証前に `backend/` で `uv sync --extra mcp` を実行します。

---

## 2. フロントエンド型チェック・単体テスト・ビルド

リポジトリルートで以下を実行します：

```powershell
corepack pnpm typecheck:frontend
corepack pnpm test:frontend
corepack pnpm build:frontend
```

Vitest では実 DOM レンダリングによる回帰テスト（`WorkspaceView`, `DictionaryView`, `LibraryView`, `WaveformScrubber`, `AudioCompareModal`, `BulkEditModal`, `QueueView`, `BackupRestoreCard`, `MaintenanceCard` など）を実行します。

---

## 3. 実機 RTX GPU 結合テスト（Irodori-TTS 実動作検証）

既存の `Irodori-TTS` `.venv` を読み取り専用で起動し、FastAPI バックエンド・常駐ワーカー・永続キュー・辞書適用・既存 Speaker Inversion / LoRA・リテイク・FFmpeg 加工・採用エクスポート・プロジェクト ZIP バックアップ＆復元・VRAM 解放までを隔離一時領域上で実測検証します。

```powershell
cd backend
uv run pytest -v -m gpu
```

また、モデル切替・複数候補・FFmpeg `atempo` を含む単体ランタイム検証は以下で実行できます（パスはご自身の環境に合わせて置き換えてください）：

```powershell
& "<Irodori-TTS-dir>\.venv\Scripts\python.exe" ".\scripts\verify_irodori_runtime.py" `
  --irodori-dir "<Irodori-TTS-dir>" `
  --out-dir "..\user-data\cache\runtime-verification"
```

---

## 4. 環境診断

- 配布 ZIP のルートにある `diagnose.bat` をダブルクリックするか、PowerShell で `.\scripts\diagnose.ps1` を実行します。ツール・GPU・DB 整合性・空き容量・ポート状態を確認できます。

※ 声質・発音・アクセント・演技の自然さについては、生成された WAV を試聴して人間がご確認ください。
