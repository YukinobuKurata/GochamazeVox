**日本語** | [English](../PRODUCTION_SETUP.md)

# 制作用 MCP で初期設定を補い、中断後に再開する

画面で設定する場合は[導入手順](GETTING_STARTED.md)に進んでください。v0.12.0（DB 9）の通常起動でも[制作用 MCP](MCP.md) で静的診断ができます。次の専用起動は、未設定の通常版エンジンや新規話者を、本人の確認を経てまとめて登録する場合にだけ必要です。既存の話者や設定を置き換えることはできません。

## 専用起動

本人が実行環境と読み取り範囲を選ぶ。信頼できる専用のローカルディレクトリを使い、ネットワーク、リンク、同期フォルダを避ける。アプリと同じOS利用者、ローカルHTTPクライアントと実行環境は信頼境界の内側。MCPの確認はstdioアダプターが担当する。ローカルAPIを他人に開放しない。パスは確認を表示するホストにも届く。

1. [導入手順](GETTING_STARTED.md)に従い、専用の `C:\VoxSetup\app` にアプリを別途セットアップし、停止します。Irodori-TTS v5 の通常版と補助モデルを準備します。初回は空の `C:\VoxSetup\data` と `C:\VoxSetup\wav` を作り、後者の直下に許可する参照音声 `narrator.wav` のコピーを置きます。再開時はデータ、復元予約、出力先と外部接続を確認します。
2. `C:\VoxSetup\app\backend` で PowerShell を開きます。下の例では、本人が信頼するソースのフォルダー、エンジン用 Python と通常版の重みの絶対パスを引用符なしで入力します。既にエンジンを設定済みなら、3行の `Read-Host` と末尾の `--normal $source $python $model` を省きます。

```powershell
$port = 18877
$data = 'C:\VoxSetup\data'
$wavFolder = 'C:\VoxSetup\wav'
if ([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port -contains $port) { throw 'Port in use' }
$source = Read-Host 'Irodori-TTS v5 source directory'
$python = Read-Host 'Irodori-TTS v5 python.exe'
$model = Read-Host 'Standard model file'
.\.venv\Scripts\python.exe -B -m app.setup_server --port $port --data $data --inbox $wavFolder --normal $source $python $model
```

- 任意の追加引数 `--asset narrator-ref $narratorWav` で個別の許可IDも使える。複数回指定可。新しいWAVは許可済み置き場の直下に追加し、ファイル名を指定する。再起動、MCP再登録、GUIでの入力は不要。個別指定のみの場合は置き場を省略できる。
- エンジン補完が不要なら `--normal` を省く。指定時は対応コミット、ローカルのトークナイザー、Pythonと重みのSHA-256等を起動時に確認する。以後はファイル識別情報、更新日時等の変化を検出すると停止。信頼するディレクトリを起動中に更新しない。全依存物の真正性やGPUでの実行可能性は保証しない。

3. [MCP 登録手順](MCP.md)で専用の接続名を使います。1行目がコマンド、2行目が引数です。確認フォームに対応したクライアントで、ポートと保存先を起動時の値に合わせます。

```text
C:\VoxSetup\app\backend\.venv\Scripts\python.exe
-B C:\VoxSetup\app\backend\mcp_server.py --production --url http://127.0.0.1:18877 --expect-data-dir C:\VoxSetup\data
```

## 診断と登録

[接続の照合](MCP.md)を済ませます。以下は `prepare_production_setup` の引数例です。エンジンの補完を省く場合は `engine` も省きます。依頼ごとに新しい ID を使い、送信前に記録します。

```json
{
  "setup_request_id": "scene01-setup1",
  "engine": {"candidate_id": "normal-local", "policy": "fill_missing"},
  "speakers": [
    {"display_name": "案内役", "voice_mode": "reference", "default_ref_set": "通常",
     "ref_sets": [{"name": "通常", "assets": ["narrator.wav"]}]}
  ],
  "existing": "reuse_exact_or_stop"
}
```

1. `get_app_info` で指定ポート、DB 9、production、client_confirmation、data_dir_verified と実ツールを照合。automation に production_readiness_v1、変更には production_setup_v1 も必要。
2. `check_production_readiness` に filename と必須話者の speakers 配列を渡す。CSVはデータ直下の production-inbox にあるコピー。生成対象外の話者も登録が必要なら名前を明示する。script.importable はCSVの静的検査。prepared は指定項目の静的準備、ready は取り込み後に project_id と line_ids を指定して見積もりへ進める状態。通常版・ローカル・WAV向け。100セリフまで。異常は blocking_issues と suggested_action を確認。空き容量と書込可否は参考値。ワーカーの状態と過去のGPU情報のみを読み、VRAM空きは未計測。外部実行、モデルロード、試し書きをしない。
   `engine.auxiliary_cache` が `not_checked` のときは、設定の「GPU・ワーカーも含めて確かめる」で補助モデルを確認する。
3. `prepare_production_setup` に上記のように必要な項目だけ渡す。変更不要なら changes.no_change と既存IDを返し、確認番号は発行しない。競合時は changes.blocking_issues を確認。準備中の失敗や source_changed では元ファイル、形式、許可範囲、実行環境を照合。セット内の重複は停止、グループをまたぐ同一音声は警告。1依頼10話者・20ファイル、非圧縮PCM WAV各64 MiB、合計256 MiB。明示した声質の説明は voice_mode=voice_caption と voice_caption を使い、参照指定から自動切替しない。
4. 差分ありの場合のみ同じ接続で `apply_production` に review_id を渡す。本人が保存先、全パス、声の割り当て、秒数、照合値と最終行を確認。6,000文字超は分割が必要。15分、1回限り。取消・不明・拒否・期限切れは停止。代行や自動再送をしない。承認直後も素材・設定・待機や試し読み・既存作品への影響を検査する。
5. 再診断後に `prepare_csv` をやり直す。filename、name、固有の import_request_id を推奨。本人確認後に内部IDを照合し、対象セリフの診断で spoken、mode、group、sha256 を依頼と比較する。参照不一致、代替音声、印象の違う同名話者は停止。次に `prepare_variants` と別の本人確認へ進む。新規環境で準備・CSV・生成の計3回。初回の信頼先選択、ホストとOSの操作は別。採用、評価、試聴は本人が行う。

## 再開と保全

### 別のチャットに引き継ぐとき

旧担当は発注を終了し、次の記録をGit管理外の専用フォルダで新担当だけに渡す。各依頼IDは発注前に記録する。画面に出た確認番号やプレビュー用トークンは保存しない。

```text
時刻・担当・最終地点（未発注／応答不明／受付済み／完了照合済み）
接続名・ポート・期待保存先の識別子・DB版・必要な機能
setup_request_id / import_request_id / request_id
参照とCSVの照合値・作品ID・台本IDと内部行IDの対応・判明したジョブID
次の照会・停止理由・本人の判断待ちの有無
```

1. 新担当は毎回 get_app_info から始める。登録の期待保存先と記録を照合し、ポート・DB 9・data_dir_verified・production・client_confirmation・対応機能と実ツールを確認する。照合できなければ停止する。
2. 準備後は check_production_readiness に setup_request_id を渡す。receipts.setup.current と話者・参照を確認。同じ入力の再見積もりが changes.no_change=true なら適用しない。取り込みは別途本人確認する。
3. 取り込み後は同じ診断に import_request_id も渡す。両方の current と作品の内部IDを確認。list_lines で内部行ID・読み・生成対象を照合した後、project_id と生成対象の line_ids をセットで診断する。作品IDだけでは422になる。履歴の一致は追加生成の許可を意味しない。
4. 条件別生成の受付後は[依頼単位の照会](MCP.md)で進捗を確認。実行中と、交代中に完了していた場合を区別して記録する。新機能のない版では get_request と対象行の list_takes を使う。応答不明・記録なし・不一致・拒否・失効時は送信せず、確認番号を引き継がない。新しい依頼IDでやり直さない。

### 記録の扱い

- receipts の完了記録と current を別々に確認する。CSVは台本の列や採用などの変更も不一致として保守的に扱う。記録なし、変更あり、保存後の saved_check_worker は再送せず手動照合。見積もり後に処理が止まった場合、適用呼び出しが0回で本人の拒否もないことを確認できた場合だけ、同じ担当と依頼IDで見積もりを更新する。確認番号は見積もりを出した接続内だけで使う。
- 既存DB 9の activity に production_setup、production_csv の完了IDと版付き details を記録。入力と結果の照合値、関連IDを保存し、許可、素材本体、確認番号は保存しない。BEGIN IMMEDIATE 内で二重確定を防ぎ、同じIDの異なる依頼は停止する。更新しない場合は完了記録を新設しない。専用起動の許可は再起動で失効する。
- 元WAVを変更せず、確認後に再読込して照合したバイト列を話者ID別の管理領域に新規保存する。通常例外は今回の新規ファイルだけ巻き戻す。強制終了時は setup.pending が残る未登録UUIDをその場に隔離し、incomplete_setup_files で報告。管理者がDB・フォルダ・バックアップを照合するまで新しい準備は止める。自動削除や自動復旧はしない。

## 専用起動を終える

処理の終了を確認し、専用接続を閉じてサーバーの画面で Ctrl+C を押します。登録したデータは残ります。引き続き同じデータを通常起動で使うには、同じ PowerShell で `C:\VoxSetup\app` に移動して次を実行します。

```powershell
$env:GOCHAMAZEVOX_ITTS_V5_DATA_DIR = $data
$env:GOCHAMAZEVOX_URL = "http://127.0.0.1:$port"
.\start.bat -Background -NoBrowser -NoAutoSetup -Port $port
if ($LASTEXITCODE -ne 0) { throw 'Startup failed' }
.\gochamazevox.cmd health --url $env:GOCHAMAZEVOX_URL --expect-data-dir $data --json
```

照合に失敗したら操作を止めます。成功したら指定 URL を開き、必要なら MCP を接続し直して `get_app_info` から照合します。終了は同じ環境で `.\stop.bat` を実行してから PowerShell を閉じます。別のウィンドウで通常のショートカットを開くと保存先が変わることがあります。
