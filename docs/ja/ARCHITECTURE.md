[English](../ARCHITECTURE.md) | **日本語**

# アーキテクチャ設計

## 1. 設計方針
- **個人運用・高保守性**：ローカル完結（`127.0.0.1` のみ）で動作し、不要なクラウド依存や過剰なマイクロサービス化を避け、ソースコードとユーザーデータ（`../user-data/`）を完全に分離しています。
- **既存 Irodori-TTS 環境の完全保護**：アプリ本体の Python 3.12（`uv`）環境と既存の `Irodori-TTS` 環境（Python 3.10 + PyTorch CUDA）をプロセス境界で分離し、既存コード・`.venv`・学習済みモデルを一切改変しません。
- **UI と業務ロジックの分離**：主要操作をローカル REST API（`/api/v1/*`）と SSE（`/api/v1/events`）で提供します。CLI と stdio MCP サーバーは共通 HTTP クライアントを介して REST API を呼び出します。エンドポイントの一覧は [API 仕様書](API.md) を参照してください。

---

## 2. レイヤー構成

```mermaid
flowchart TB
    UI["Frontend (React + TypeScript + Vite / pnpm)\nワークスペース(一覧/マトリックス) / 素材ライブラリ / プリセット / 辞書 / キュー / 設定・バックアップ・診断"]
    CLI["非対話 JSON CLI"]
    MCP["stdio MCP サーバー"]
    CLIENT["共通 HTTP クライアント (backend/app/agent/)"]
    API["FastAPI REST + SSE (/api/v1/*)\nLocalSecurityMiddleware (Host/Origin Guard)"]
    SVC["Domain & Services\n設定継承 / 辞書(6階層+ルビ) / 総合差分 / 表形式入出力 / 音声加工(FFmpeg) /\n波形キャッシュ / ライブラリ再利用 / 永続キュー / オンラインバックアップ / 整合性保守"]
    DB[("SQLite 3 (WAL + FK ON)\nuser-data/database/irodori_studio.db")]
    ENG["TTSEngineAdapter 層\nLocalIrodoriWorkerAdapter / MockTTSEngineAdapter"]
    WRK["常駐推論ワーカー (backend/worker/irodori_worker.py)\n既存 Irodori-TTS .venv (読み取り専用・VRAM常駐・UTF-8 JSON Lines)"]

    UI <-->|"REST + SSE (127.0.0.1)"| API
    CLI --> CLIENT
    MCP --> CLIENT
    CLIENT -->|"REST (127.0.0.1)"| API
    API --> SVC
    SVC <--> DB
    SVC --> ENG
    ENG <-->|"stdin/stdout JSON Lines"| WRK
```

### 2-1. Frontend（`frontend/src/`）
- React 19 + TypeScript + Vite（`pnpm`・`trustPolicy: no-downgrade`）で構築しています。
- 6 画面構成です：セリフ・音声生成（一覧／マトリックス・仮想スクロール・並列比較・波形・一括編集）／素材ライブラリ／キャラクタープリセット／読み上げ辞書／生成キュー／設定・診断（バックアップ＆復元・整合性保守・Google Sheets OAuth2）。
- 英語／日本語 UI 切替（`frontend/src/i18n/`：外部依存ゼロの型安全辞書 `ja.ts` / `en.ts`・`I18nProvider` / `useI18n()`・ブラウザ言語自動判定・`localStorage` タブ同期・`api/http.ts` からの `Accept-Language` 自動送信）、ダーク／ライト両テーマ（スタジオ・オレンジ配色、`light-dark()` + `localStorage` タブ同期）、ネイティブ `<dialog>` モーダル、`ErrorBoundary` によるクラッシュ保護を備えています。
- 主なモジュール構成：
  - `i18n/`：ロケール制御（`locale.ts`）・`I18nContext.tsx`・ドメイン別日英辞書（`locales/{ja,en}/` → `ja.ts` / `en.ts`）
  - `types/api/`：ドメイン別 API 型定義（`projects`, `characters`, `audio`, `dictionaries`, `dialogues`, `jobs`, `system`, `imports`, `library`, `backups` + `index.ts` バレル）
  - `api/`：共通 HTTP/URL ヘルパー（`http.ts`, `urls.ts`）＋ドメイン別 API クライアント＋互換ファサード `client.ts`
  - `hooks/`：画面状態・データ取得・イベント購読・操作カスタムフック群
  - `components/`：`app/`、`workspace/`、`presets/`、`ui/`、`ui/scriptImport/` にドメイン分割
  - `styles/`：`tokens.css` / `base.css` / `layout.css` および `components.css`（`styles/components/` 配下の 6 ドメイン別 CSS を順序保証 `@import`）

### 2-2. Backend API & Services（`backend/app/`）
- `api/`：`deps.py`、`routers/`（ドメイン別 14 ルーターを `/api/v1` 配下に統合登録）、`schemas.py`、`routes.py`（互換ファサード）
- `core/`：`config.py`（パス・モデル一覧・45 種公式絵文字・プレースホルダー・既定設定）、`i18n.py`（`Accept-Language` をリクエスト単位 `ContextVar` へバインドする `RequestLanguageMiddleware`、ヘッダ未指定時は後方互換のため `ja` 既定）、`security.py`（Host/Origin ミドルウェア、パス許可ルート検証、Windows 予約名サニタイズ、ログ秘密情報マスク、ZIP セキュリティ検証、CSV 数式安全エスケープ、ディスク空き容量ガード）
- `db/`：`database.py`（WAL + `foreign_keys=ON`・トランザクション・SQLite Online Backup API）、`migrations.py`（前方互換マイグレーション `001〜006`・マイグレーション前自動バックアップ）
- `domain/`：`config_resolver.py`（6 段階設定継承・Caption 5 モード・排他バリデーション・正規化ハッシュ）、`lora_compat.py`（Safetensors ヘッダー解析による LoRA/SI モデル互換性チェック）
- `services/`：`repositories/`（集約別 SQLite 永続化）、`tabular/`（CSV/TSV/Google Sheets 共通入出力・差分）、辞書・影響範囲・差分管理・永続キュー・FFmpeg 音声加工・波形キャッシュ・素材ライブラリ・採用書き出し・バックアップ・保守診断・Windows ネイティブダイアログ連携

### 2-3. TTS Engine Adapter ＆ 常駐ワーカー（`backend/app/engines/`, `backend/worker/`）
- `LocalIrodoriWorkerAdapter`（既定）：既存 `Irodori-TTS\.venv\Scripts\python.exe` 上で `irodori_worker.py` を常駐起動し、ASCII エスケープ UTF-8 JSON Lines で通信します（Windows CP932 文字化け防止）。RPC ロックと状態ロックを分離しているため、推論中でもキュー状態取得がブロックされません。
- `MockTTSEngineAdapter`（自動テスト専用）：GPU 不要の高速テストダブルです（UI・スナップショットで `is_mock: true` を明示区別します）。

---

## 3. セキュリティ境界
- FastAPI は `127.0.0.1` のみにバインドし、`LocalSecurityMiddleware` が許可外の `Host` / `Origin` を REST・SSE ともに `403` で拒否します。
- ファイル閲覧・配信・エクスプローラー表示・バックアップ検証は許可ルート配下（または直近エクスポート先）に厳格に制限しています。
- すべての外部プロセス（常駐ワーカー・FFmpeg・ダイアログ）は `shell=False` の引数リストで起動します（AST 静的監査テストで保証しています）。
- Google OAuth 認証情報（`user-data/config/google_oauth/`）は `spreadsheets.readonly` のみ使用し、Git・通常設定出力・バックアップ ZIP・診断バンドル・ログのすべてから完全に隔離しています。
