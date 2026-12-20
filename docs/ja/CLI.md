**日本語** | [English](../CLI.md)

# コマンドで生成と書き出しを行う（CLI）

Codex に自然文で追加本数を聞くには、[Agent Skill の導入](AGENT_SKILL.md)をご覧ください。

CLI は、コマンドを入力してアプリを操作する方法です。`gochamazevox.cmd` は PowerShell 専用ではなく、コマンドプロンプトや Git Bash からも実行できます。コマンドプロンプトでは `.\gochamazevox.cmd`、Git Bash では `./gochamazevox.cmd` と入力します。このページの例は、Windows 11 に最初から入っている PowerShell の書き方です。ほかのシェルで使う場合は、`$data` や `@target` などの変数の書き方と、`ConvertFrom-Json` などの PowerShell のコマンドを読み替えてください。

この手順では、同じ PC で起動している GochamazeVox 0.9 系、0.10 系、0.11 系または 0.12 系のうち、DB 9 に対応した版に接続します。GUI で話者とセリフを準備し、生成後は GUI で聞き比べて採用します。[AI アプリから操作する場合](MCP.md)も同じプロジェクトを使います。

制作用 [MCP](MCP.md) の確認画面は CLI には適用されません。承認待ち、拒否、接続エラー時に CLI から変更を代行しないでください。診断では同じ URL と保存先を明示します。

高速版（PDD）はローカルGUIまたは対応する制作用MCPで利用できます。CLIで生成するときは、先に設定で通常版を選んでください。

## 通常版を照合する

通常版を起動済みの場合は、アプリのルートで次の例を使います。通常の保存先が異なる場合は、事前に確認した実際の絶対パスを指定します。照合に失敗したら操作を止めてください。

```powershell
$data = Join-Path (Split-Path -Parent $PWD.Path) 'user-data'
$target = @('--url', 'http://127.0.0.1:8766', '--expect-data-dir', $data)
.\gochamazevox.cmd health @target --json
if ($LASTEXITCODE -ne 0) { throw 'Wrong server or data' }
.\gochamazevox.cmd project list @target --json
```

`port` が 8766、`data_dir_verified` が true、DB 9 であることを確認します。照合はコマンド単位です。後続のコマンドでも `--url` と `--expect-data-dir` の両方を指定してください。MCP の照会専用設定は CLI には及びません。制限された操作を CLI で代行しないでください。

## 試験用の独立コピーを起動する

次は、セットアップ済みの独立コピーを、空の保存先と試験用ポートで起動する例です。新しい PowerShell を開いて実行します。既存データを移行する場合は、[全体バックアップと更新手順](GETTING_STARTED.md#09系から更新する)を参照してください。

```powershell
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$port = 18877
$data = Join-Path (Split-Path -Parent $PWD.Path) ('user-data-test-' + [guid]::NewGuid())
if (Test-Path -LiteralPath $data) { throw 'Data folder exists' }
if ([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port -contains $port) { throw 'Port in use' }
$env:GOCHAMAZEVOX_ITTS_V5_DATA_DIR = $data
$env:GOCHAMAZEVOX_URL = "http://127.0.0.1:$port"
.\start.bat -Background -NoBrowser -NoAutoSetup -Port $port
if ($LASTEXITCODE -ne 0) { throw 'Startup failed' }
$target = @('--url', $env:GOCHAMAZEVOX_URL, '--expect-data-dir', $data)
.\gochamazevox.cmd health @target --json
if ($LASTEXITCODE -ne 0) { throw 'Wrong server or data' }
.\gochamazevox.cmd project list @target --json
```

接続先は `--url`、環境変数 `GOCHAMAZEVOX_URL`、既定の `http://127.0.0.1:8766` の順に決まります。使用できるのは HTTP の 127.0.0.1 とポート番号です。PATH の登録は不要です。Python で直接使う場合は backend で `.\.venv\Scripts\python.exe -m app.cli --help` を実行します。

## 未生成のセリフを合計 3 本ずつにそろえる

PROJECT_ID を一覧の id に置き換えます。台本上の番号とは別の値です。設定しただけの段階では生成されません。

```powershell
$projectId = 'PROJECT_ID'
.\gochamazevox.cmd line list --project-id $projectId --filter ungenerated @target --json
$options = @('generate','--project-id',$projectId,'--filter','ungenerated','--takes','3','--mode','total')
$preview = .\gochamazevox.cmd @options --dry-run @target --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Check the preview' }
$preview.lines | Format-Table line_id,speaker,existing,rejected,adoptable,pending,add,skip,error
$preview.total
```

- `ungenerated` は生成対象で未削除テイクが 0 本のセリフです。未採用は `unadopted`、作り直しの印は `stale`、全件は `all` です。生成対象外は作りません。一覧では `--offset` と `--limit`（1〜500）で分けて取得できます。
- 目的ごとにフィルターとモードを区別します（既存 2 本のセリフに対する追加本数は順に 0・1・3 本です）：
  - 未生成だけ合計 3 本：`--filter ungenerated --takes 3 --mode total`
  - 全対象を合計 3 本：`--filter all --takes 3 --mode total`
  - 3 本追加：`--mode add --takes 3`（`--filter all` または `--line-id`）
- 個別に選ぶにはフィルターを外し、`--line-id` を必要な数だけ指定します。一度に最大 5,000 セリフ、各 1〜20 本です。`--dry-run` の見積もりではジョブを作成しません。
- `--mode total` は既存（`existing`）と待機・実行中の残り（`pending`）を二重計上せずに差し引きます（待機 2 本で `--takes 3 --mode total` なら追加 1 本）。`--mode add`（既定）は指定数を追加します。必要なら `--base-seed` も見積もりから指定します。
- **ファイル未削除のボツテイク**：既存仕様では未削除のボツも保存テイク（`existing`）に含まれるため、未削除ボツ 2 本のセリフは `ungenerated` から外れ、`--mode total` でも保存 2 本として数えますが、採用候補（`adoptable`）は 0 本（`rejected = 2`）です。削除済みボツは `existing` に含めません。見積もりの `rejected`・`adoptable`（または `line list` の `takes`・`rejected`）を確認し、必要に応じて GUI でボツを削除するか `--mode add` で追加してください。
- この CLI での生成はこの PC に限定します。警告、除外、対象と本数を確認してください。問題があれば進まず、話者や参照音声などを直して見積もりをやり直します。

実行前に依頼IDを記録してください。同じプレビューを使う場合は `--preview-token` を渡します。台本・読み・素材・設定が変わっていたら `preview_changed`（終了コード 3）で止まります。その場合は `--dry-run` で見積もりをやり直し、新しい `preview_token` と新しい依頼IDで実行してください。

```powershell
$requestId = [guid]::NewGuid().ToString()
$requestId
.\gochamazevox.cmd @options --preview-token $preview.preview_token --request-id $requestId --wait --timeout 1800 @target --json
```

## 接続が切れたとき

まず記録した依頼IDで確認します。下の 2・3 行目は、結果内のジョブIDを `$jobId` に設定したときだけ使います。再試行は一時的な障害で失敗した場合に限ります。

```powershell
.\gochamazevox.cmd job status --request-id $requestId --wait @target --json
.\gochamazevox.cmd job status --job-id $jobId @target --json
.\gochamazevox.cmd job retry --job-id $jobId --wait @target --json
```

同じ依頼IDと同じ指定で生成コマンドを再実行すると、既存の依頼を先に探します。未生成の一覧を選び直しません。意図して追加する場合は、新しい依頼IDを使います。依頼IDを省略した場合は自動で発行します。失敗したジョブの再試行は `can_retry` が true の一時障害ローカルジョブに限り、完了した音声を残して残りだけを作ります。`preview_changed` で失敗したジョブや見積もり後に台本・読み・素材・設定が変わったジョブは `can_retry = false` となり再試行できません。`generate --dry-run` で再見積もりして新しく実行してください。停止したジョブを自動再開しません。

## 採用した音声を書き出す

1 行目でオプションを設定し、2 行目で見積もりを確認します。件数、未採用、作り直しの印、保存先、前回から引き継ぐ設定を確認してから 3 行目を実行してください。

```powershell
$export = @('export','--project-id',$projectId,'--per-line-srt','--combined-srt','--no-combined-wav','--no-speaker-names','--gap-sec','0.5')
.\gochamazevox.cmd @export --dry-run @target --json
.\gochamazevox.cmd @export @target --json
```

指定したセリフだけなら `--line-id` を繰り返します。毎回、新しいフォルダに保存します。応答にはフォルダ、ファイル一覧と、対応版では照合用の `verification` が含まれます。保存した結果はローカルで扱ってください。前回 GUI で指定した保存先フォルダが削除・移動などで見つからない場合、見積もりも書き出しも `export_path_invalid` で止まり、既定フォルダへの自動保存や設定変更は行いません。GUI の「書き出し」→「採用した音声」で「変更する…」から有効なフォルダを選び直して見込みを確認・書き出しして保存先を更新したあと、CLI で `--dry-run` による再見積もりからやり直してください。

「プロジェクトの操作」から「操作履歴を開く…」を選ぶと、日時・操作元・結果を確認できます。生成の項目を開くと、依頼IDで受付と完了を絞り込めます。自分で起動した独立コピーを終了するときは、起動したのと同じ PowerShell で `.\stop.bat` を実行します。

## 終了コード

`--json` は標準出力に UTF-8 の JSON を 1 件返します。進捗とエラーは標準エラーへ出します。`--quiet` で進捗を抑えられます。`--wait` の待機上限は既定で 3,600 秒です。

| コード | 意味 |
|---|---|
| 0 | 成功。accepted は受付済み、queued・running は処理中、done は完了、skipped は追加なし、preview は見積もり |
| 1 | 引数・ID・選択などの不備 |
| 2 | 未起動・通信断など接続の問題 |
| 3 | 条件変更・版の不一致・再開待ち・競合など、確認が必要 |
| 4 | 失敗・部分失敗・停止 |
| 5 | 待機時間超過。生成は続く |
| 130 | Ctrl+C で監視を中断。生成の停止依頼は送らない |

コマンドの詳細は `.\gochamazevox.cmd --help`、版は `.\gochamazevox.cmd --version` で確認できます。
