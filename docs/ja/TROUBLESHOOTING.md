[English](../TROUBLESHOOTING.md) | **日本語**

# トラブルシューティングガイド

GochamazeVox のセットアップ・起動・音声生成・インポート・バックアップ復元時によくある問題と対処法をまとめています。まずは `diagnose.bat`（または `.\scripts\diagnose.ps1`）を実行して環境全体を確認してみてください。

---

## 1. 起動・ポート・接続トラブル

### ZIP を開いたまま起動した／Windows の警告が出た

公式 GitHub Releases の配布 ZIP を右クリックして **すべて展開** し、OneDrive の外（例：`C:\Tools\GochamazeVox`）に置きます。展開したフォルダーの `start.bat` をダブルクリックしてください。

「Windows によって PC が保護されました」と表示されたら、公式 Releases から取得した ZIP であることを確認し、選択できる場合は **詳細情報 → 実行** を押します。展開前に ZIP を右クリックし、**プロパティ → 全般 → ブロックの解除（または許可する）→ 適用** を選ぶ方法もあります。

### 初回セットアップで止まる

まず `diagnose.bat` と `../user-data/logs/setup.log` の末尾を確認します。インターネット接続と空き容量を確認し、uv の導入に失敗したときは [Windows 向け公式案内](https://docs.astral.sh/uv/getting-started/installation/)に従って導入してから `start.bat` を開き直してください。

### 画面が開かない／ポートが使用中

通常タブで開くには `scripts\start_browser.bat` または `.\start.bat -Browser` を使います。他のアプリがポート 8765 を使っている場合は `.\start.bat -Port 8766` で起動できます。画面が真っ白な場合は通常タブで `Ctrl + Shift + R` を試し、配布版なら完全な ZIP を再展開してください。ソースからの開発では `.\scripts\setup.ps1 -Dev` で画面を再ビルドできます。

---

## 2. GPU・Irodori-TTS・生成エラー

### Irodori-TTS を v5 に更新したら生成できなくなった
- **原因**：GochamazeVox 0.8.x が対応しているのは Irodori-TTS の v4 系だけです。公式リポジトリの `main` ブランチは 2026-12-08 から v5 専用になり、Python 3.12 以上が必要で、推論 API も異なり、v4.1 のモデルを読み込めません。つないでいる Irodori-TTS のフォルダで `git pull` や `uv sync` を実行すると、ワーカーが起動できない、または生成できなくなります（例：「Failed to import Irodori-TTS」や、`compile_model` など想定外の引数のエラー）。
- **対処**（更新したフォルダはそのままにして、別に v4 の環境を作ります）：
  1. 新しいフォルダで `git clone https://github.com/Aratako/Irodori-TTS.git Irodori-TTS-v4` を実行し、`cd Irodori-TTS-v4`、`git checkout v4`、`uv sync --extra cu128` の順に実行します。
  2. 「設定・診断」タブで **「Irodori-TTS フォルダ」** を新しいフォルダに、**「Python パス」** をその中の `.venv\Scripts\python.exe` に変更し、**「保存」** と **「ワーカー＆GPU実測診断」** を押します。
  3. Hugging Face のキャッシュにあるモデルは再利用されるので、もう一度ダウンロードする必要はありません。
- **予防**：GochamazeVox につないでいるフォルダでは、`git pull` や `uv sync` を実行しないでください。プリセットや Take は `../user-data/` にあるので、この問題の影響は受けません。
- Irodori-TTS v5 への対応は、今後のリリースで検討しています。

### GPU メモリ不足（`CUDA_OOM`）が発生する
- **原因**：`v4-Large`（FP32 約 14.6 GiB）使用時や、他アプリ（動画生成 AI・ゲーム・ブラウザなど）が VRAM を大量消費しています。
- **対処**：
  1. 「設定・診断」タブの **「VRAM モデル解放」** をクリックして解放します。
  2. プリセットのベースモデルを `v4.1-Small` や INT8 量子化版（`v4.1-Small-Quantized/int8-weight-only` / `v4-Large-Quantized/int8-weight-only`）へ切り替えてください。
  3. 複数キャラを一括生成するときは、ツールバーの実行順を **「モデル/LoRA 最適化」** にするとモデル切替回数を最小化できます。

### LoRA または Speaker Inversion の互換性エラー（`LORA_MODEL_MISMATCH` / `SI_MODEL_MISMATCH`）
- **原因**：`Small` 用に学習された LoRA（`model_dim=1280`）や Speaker Inversion（`speaker_dim=768`）を `Large` モデルで使う（またはその逆）とサイズ不一致が起きます。
- **対処**：
  - 本アプリは生成前に `.safetensors` ヘッダーを検査して自動ブロックします。警告バナーから **「対応モデルへ切替」**、**「LoRA をオフ」**、または **「今回だけ LoRA なしで生成」** をお選びください。

### 参照音声・LoRA・Speaker Inversion が「未発見」になる
- **原因**：元ファイルが移動・リネームされたか、別ドライブへ移されています。
- **対処**：
  - プリセット画面または「素材ライブラリ」→「外部音声・参照音声台帳」の「欠損チェック」から、対象ファイルのパスを再設定してください（既存 Take 自体は保持されます）。

### 音声が途中で切れる・読み飛ばす・繰り返す
- **原因**：目標音声長（`seconds`）が発話文字数に対して極端に短すぎる／長すぎる、またはテキストに難読語が含まれています。
- **対処**：
  - 話速モードを「自動」または「話速倍率（0.8〜1.4x）」へ変更してリテイクするか、通常の長さで生成してから **「音声加工」（FFmpeg `atempo`）** で目標尺に調整してください。
  - 読み間違いの場合は試聴画面の「読み修正＆即リテイク」から辞書登録してください。

---

## 3. FFmpeg・音声加工エラー

FFmpeg が見つからなくても音声は生成できます。話速や音量を加工する場合は `setup.bat` で WinGet による導入を再試行してください。WinGet が使えない場合は [Gyan の FFmpeg 配布ページ](https://www.gyan.dev/ffmpeg/builds/)から **release essentials ZIP** をダウンロードして展開し、`ffmpeg.exe` を `../user-data/tools/ffmpeg/bin/` に置くか、展開した `bin` を Windows の `PATH` に追加します。`diagnose.bat` で認識を確認してください。

---

## 4. CSV / TSV / Google Sheets 連携エラー

### CSV 取り込みで日本語が文字化けする
- **原因**：短いファイルなどで Shift_JIS（CP932）と UTF-8 の自動判定が稀に曖昧になることがあります。
- **対処**：インポートウィザードの文字コード選択欄で `CP932` または `UTF-8` を明示指定してください。

### Google Sheets で認証エラー／権限エラーが出る
- **原因**：Google Cloud Console の OAuth 同意画面で自分の Google アカウントがテストユーザーに追加されていないか、トークンが失効しています。
- **対処**：
  1. [GOOGLE_SHEETS_SETUP.md](GOOGLE_SHEETS_SETUP.md) の手順をご確認ください。
  2. 「設定・診断」→ Google Sheets カードで一度 **「連携を解除」** してから再度 **「Google でログイン（読み取り専用）」** を実行してください。

---

## 5. 異常終了・ディスク容量不足・破損ファイル・復元

### PC 強制終了やアプリ異常終了後にジョブが止まった
- **動作と対処**：
  - 次回起動時に未完了だった `running` ジョブは自動的に **`interrupted`（中断）** 状態へ復旧されます。完了済みの正常な Take はすべて保持されています。
  - 「キュー」タブから中断ジョブの **「再試行」** を実行してください。
  - 「設定・診断」→「整合性チェックを実行」で不完全な WAV や孤立 `.tmp` ファイルがないか確認し、必要に応じて「キャッシュ整理」を行ってください。

### ディスク容量不足（`DISK_FULL` / HTTP 507）が出る
- **対処**：「設定・診断」→「ストレージ・整合性診断」で空き容量を確認し、「キャッシュ整理」や不要なエクスポート・古い手動バックアップの整理を行ってから再実行してください。

### バックアップ復元に失敗した／復元前の状態に戻したい
- **対処**：
  - 全体復元に失敗すると、アプリは `user-data/backups/pre-restore_<日時>/irodori_studio.db` から DB の復旧を試みます。展開済みの音声は残ることがあります。上書き前の音声は退避先の `overwritten_files/` にあります。
  - DB のみを手動で戻す場合は、アプリを停止してから退避した DB を `user-data/database/irodori_studio.db` へ戻します。音声は別途確認してください。[復元手順](MAINTENANCE.md)

---

## 6. ログの確認と調査用情報の出力

- アプリ内確認：「設定・診断」タブ下部 → **「バックエンド直近ログ」**（`WARNING` / `ERROR` で絞り込みでき、秘密情報は自動マスクされています）。
- ログファイル実体：`user-data/logs/backend.log`（5 MB×5 世代ローテーション）。
- 調査用にログを共有したい場合：「設定・診断」→ **「診断情報を出力」** を押すと、OAuth 認証情報や台本本文を含まない安全な診断 JSON（`user-data/exports/diagnostics/`）を出力できます。
