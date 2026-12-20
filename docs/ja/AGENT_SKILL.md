**日本語** | [English](../AGENT_SKILL.md)

# Codex で追加テイク数を見積もる

「未生成のセリフを各3本にそろえるには、あと何本必要？」と聞いてみましょう。**Agent Skill** は AI が読む操作手順です。**MCP** が起動中のアプリに接続します。**CLI** は自分でコマンドを入力して操作するときに使えます。

この手順では、Windows 11、GochamazeVox v0.12.0（DB 9）、Skill `0.12-automation.1` を使います。フォルダー名の `v09` は従来からの識別子です。

対応する制作用MCPでは「PDD版で1本追加」と依頼できます。専用環境を設定し、接続の `production_pdd4` を確認してください。生成見積もりの `model_kind` に `pdd4` を指定すると、GUIの選択を保ったまま、本人確認後にPDD 4ステップで生成します。CLIと直接生成MCPは従来のモデルを使用します。

## 1. 試す台本と接続先を決める

[アプリの導入手順](GETTING_STARTED.md)に沿ってセットアップし、`app\start.bat` で起動します。画面の URL と、使うデータフォルダーを手元で確認してください。標準配置では `app` と `user-data` が隣にあり、データフォルダー直下に `gochamazevox.sqlite3` があります。以下の例のルート `C:\Tools\GochamazeVox` とポート `8766` は実際の値に置き換えます。

照会した台本、話者名、パスなどが AI サービスに渡る場合があります。契約の料金とデータの扱いを確認し、最初は架空の台本を使ってください。次の例を UTF-8 の CSV に保存し、画面の「元の台本から作る」で取り込めます。プロジェクト名を「朝の駅・隔離試験」とし、[話者の設定](USER_GUIDE.md)で「案内役」に使える声を割り当ててください。

```csv
ID,並び順,話者,セリフ,読み上げ,生成
A,10,案内役,今日は晴れです。,きょうははれです。,
B,20,案内役,朝の電車です。,あさのでんしゃです。,
C,30,案内役,場面転換。,ばめんてんかん。,しない
```

## 2. 作業フォルダーにスキルを置く

v0.12.0 の配布ページから、[スキルの ZIP](https://github.com/YukinobuKurata/GochamazeVox/releases/download/v0.12.0/gochamazevox-v09-0.12-automation.1.zip)と[スキル用の SHA-256 チェックサム](https://github.com/YukinobuKurata/GochamazeVox/releases/download/v0.12.0/gochamazevox-v09-0.12-automation.1.sha256)をダウンロードします。両方を新しい作業場所の `candidate` に保存し、その親フォルダーで PowerShell を開きます。チェックサムのファイル名欄がスキルの ZIP と一致することを確認してください。アプリ用の ZIP とチェックサムは別の場所に保管します。

既に同名スキルを使っている場合は、末尾の更新手順を先に読んでください。次の例ではこの作業場所の `project` にだけ導入します。

```powershell
$skillZip = Join-Path $PWD.Path 'candidate\gochamazevox-v09-0.12-automation.1.zip'
$expected = ((Get-Content -LiteralPath (Join-Path (Split-Path $skillZip) 'gochamazevox-v09-0.12-automation.1.sha256') -Raw) -split '\s+')[0]
if ($expected -notmatch '^[0-9a-f]{64}$') { throw 'Invalid checksum' }
if ((Get-FileHash -LiteralPath $skillZip -Algorithm SHA256).Hash -ne $expected) { throw 'Checksum mismatch' }
$skills = Join-Path $PWD.Path 'project\.agents\skills'
if (Test-Path -LiteralPath (Join-Path $skills 'gochamazevox-v09')) { throw 'Already installed' }
Expand-Archive -LiteralPath $skillZip -DestinationPath $skills
Get-Item -LiteralPath (Join-Path $skills 'gochamazevox-v09\SKILL.md') | Select-Object FullName
```

`project\.agents\skills\gochamazevox-v09\SKILL.md` が見つかれば完了です。同名フォルダーが二重になった場合は、SKILL.md のある階層を直接 skills の下に置きます。照会だけなら同梱の Python スクリプトの実行は不要です。書き出し後の照合には、必要に応じて Python 3.11 以降で `scripts/verify_export.py` を使えます。対象は自分で保存した WAV の受領票と出力です。

## 3. 照会専用の接続を登録する

Codex を閉じ、使用中の設定ファイル（通常は `%USERPROFILE%\.codex\config.toml`）を別名で保存してから、次の節を追記します。同名の節がある場合は重複を避け、別名にするか既存設定を確認してください。2つのファイルと保存先は絶対パスで入力します。パス内の空白も引用符の中に入れます。

```toml
[mcp_servers.gv_skill_qa]
command = 'C:/Tools/GochamazeVox/app/backend/.venv/Scripts/python.exe'
args = ['C:/Tools/GochamazeVox/app/backend/mcp_server.py', '--url', 'http://127.0.0.1:8766', '--expect-data-dir', 'C:/Tools/GochamazeVox/user-data', '--read-only']
```

この設定はユーザー単位です。スキルを置いた `project` で `codex` を起動し、新しい会話を開きます。スキル一覧で `gochamazevox-v09` が1件、`/mcp` で `gv_skill_qa` が有効になっているか確認します。[Codex のスキル設定](https://developers.openai.com/codex/skills/)・[MCP 設定](https://developers.openai.com/codex/mcp/)

## 4. 追加本数を聞く

> GochamazeVox の「朝の駅・隔離試験」で、①未生成のセリフだけを各3テイクにそろえる場合、②生成対象の全セリフを各3テイクにそろえる場合、③台本ID B に3テイク追加する場合に、何本ずつ追加が必要ですか？ それぞれ今の状態から見積もり、対象と除外理由を教えてください。照会専用の接続だけを使い、生成や変更はしないでください。 作業フォルダーの操作手順を先に読み、アプリへの接続は指定したMCPだけに限定してください。

ツール使用の確認が出たら接続名と操作を読み、照会と見積もりだけを許可します。最初の `get_app_info` でポート、DB 9、`data_dir_verified: true`、`read_only: true` を照合します。違っていたら止めてください。生成対象の A と B に待機中のジョブがなく、C は対象外の場合の目安です。

| 現在のテイク数 | ① 未生成だけ各3本 | ② 全対象を各3本 | ③ B に3本追加 |
|---|---:|---:|---:|
| 取り込み直後（A 0本、B 0本） | 6本 | 6本 | 3本 |
| A 0本、B 2本 | 3本 | 4本 | 3本 |

各列は同じ開始状態からの見積もりです。B に2本あるとき、②では不足する1本、③では指定した3本が B の追加分です。警告が出た場合は話者やモデルの設定を確認します。

## Antigravity CLI で同じ見積もりを試す

手順 1・2 で台本とスキルを準備します。作業フォルダー `project` の中に `.agents/skills/gochamazevox-v09/SKILL.md` があることを確認します。手順 3 の代わりに、次の設定を `project/.agents/mcp_config.json` に保存します。既存のファイルがあれば控えを取り、`mcpServers` に未使用の名前で項目を追加します。3か所のパスとポートを自分の環境に合わせてください。

```json
{
  "mcpServers": {
    "gvread3": {
      "type": "stdio",
      "command": "C:/Tools/GochamazeVox/app/backend/.venv/Scripts/python.exe",
      "args": [
        "-B",
        "C:/Tools/GochamazeVox/app/backend/mcp_server.py",
        "--url",
        "http://127.0.0.1:8766",
        "--expect-data-dir",
        "C:/Tools/GochamazeVox/user-data",
        "--read-only"
      ]
    }
  }
}
```

1. `project` で `agy` を起動します。フォルダーの信頼を確認されたら、場所と内容を確認します。`/gochamazevox` と入力して候補に `/gochamazevox-v09` が出ることを確認し、入力を消します。`/mcp` で `gvread3` と `preview_generation` が表示されることを確認します。
2. 手順 4 の依頼文の先頭に「照会専用 MCP の `gvread3` だけを使い、最初に `get_app_info` で接続先を確認してください。各条件を `preview_generation` で見積もってください」と加えます。登録名を変えた場合は依頼文も合わせます。
3. [ツールの許可画面](https://antigravity.google/docs/cli-permissions/)では接続名と操作を確認し、照会・見積もりを1回ずつ許可するには `Yes, allow tool call` を選びます。手順 4 の接続情報を照合し、各条件の追加本数と除外理由を確認します。

スキルの読み込みは Ctrl+O で詳細を開いて確認できます。自動で選ばれない場合は、新しい会話で「この作業フォルダーの `.agents/skills/gochamazevox-v09/SKILL.md` を読み、版を示してください」と依頼に添えます。接続が見つからない場合は `/mcp` と設定ファイルの登録名を照合します。取り外すときは追加した接続とスキルだけを外します。

## 5. 制作を依頼する場合

上の台本で試す例です。「制作用の接続で『朝の駅・隔離試験』の A だけ、通常版で穏やかに1倍を2本、明るく1.1倍を1本追加したい。まず見積もりだけ。B と C は変更しないで」。合計3本と表示されても、実行を頼むまでは生成しません。生成後は「今の依頼で保存された本数を確認して。追加はしないで」と聞けます。

旧 Skill は 0.12 系を対象にしていません。新版でも旧アプリに条件別生成や一括準備を頼むときは、対応機能とツールがなければそこで中止します。登録済みの話者で試す場合、[専用の制作準備](PRODUCTION_SETUP.md)は不要です。

Orca で本人確認付き制作を試す場合は、[MCP の使い方](MCP.md)に沿って別の登録名で `--production` を指定します。ポート、DB 9、保存先一致、`production` と `client_confirmation` がともに true であることを確認します。

1. **Orcaの制作タブで生成を許可します。** ツールの使用許可に続き、制作を依頼したタブの末尾に実行内容の確認フォームが出ます。最新の依頼と同じポート・操作名の未回答フォームで、プロジェクト、台本ID、本数も確認してから、ご自身で回答します。
2. **ブラウザーで試聴・採用します。** 生成後、チャットの案内にあるリンクから対象のアプリを開きます。標準ポートの例は [GochamazeVoxをブラウザーで開く](http://127.0.0.1:8766/) です。別ポートでは照合済みの接続先のリンクを使ってください。対象のセリフを選び、画面下半分の「セリフの詳細」をスクロールすると「テイク」欄が見えます。番号（例 `t001`）の左の「▶」で試聴し、使うテイクの「採用する」を押します。「● 採用」で選択を確認できます。隣の「×」で採用を外せます。
3. **Orcaで書き出しを許可して、保存先を開きます。** 制作タブに出る別のフォームで、採用済み音声の対象、本数、保存先を照合して回答します。書き出し後は、チャットで案内されたフォルダーに行別WAVと管理ファイルがあります。フォルダーへのリンクが開かない場合は、案内されたパスをエクスプローラーのアドレス欄に貼り付けます。

拒否・切断・期限切れ・再起動時は処理を止め、生成は同じ依頼IDで状態を確認します。結果が分かるまで再送しません。

## 6. 自分で CLI を使う場合

アプリの `app` フォルダーで PowerShell を開きます。MCP の照会専用設定は CLI に引き継がれません。本人確認や権限の制限を CLI で代行しないでください。各例は順に実行し、エラーがあれば停止します。URL と照合するポートは両方書き換えてください。

```powershell
$target = @('--url', 'http://127.0.0.1:8766', '--expect-data-dir', 'C:\Tools\GochamazeVox\user-data')
$info = .\gochamazevox.cmd health @target --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $info.port -ne 8766 -or $info.schema_version -ne 9 -or $info.data_dir_verified -ne $true) { throw 'Check URL and data folder' }
.\gochamazevox.cmd project list @target --json
```

一覧から対象の ID を入力して見積もります。

```powershell
$projectId = Read-Host 'Project ID'
.\gochamazevox.cmd generate --project-id $projectId --filter ungenerated --takes 3 --mode total --dry-run @target --json
```

[CLI](CLI.md) で以前に生成を依頼し、結果が分からない場合だけ、記録した元の依頼 ID を使います。

```powershell
$requestId = Read-Host 'Original request ID'
.\gochamazevox.cmd job status --request-id $requestId @target --json
```

## 困ったとき・更新・取り外し

- 接続できない場合はアプリの起動、URL、Python とスクリプトのパス、保存先を確認し、新規会話で再確認します。別のポートに切り替えないでください。
- スキルが見えない場合は作業フォルダー、二重展開、同名スキルの重複を調べます。制作フォームが出ない場合はクライアントの対応と接続モードを確認し、照会までにとどめます。
- 更新前にクライアントを閉じ、同名の `gochamazevox-v09` を探します。Antigravity CLI では作業フォルダーの `.agents/skills/` に加え、`~/.agents/skills/` と `~/.gemini/config/skills/` も確認します。共通のスキルを移すと、ほかの作業にも影響します。
- 旧版の場所と `SKILL.md` の `metadata.version` を控えます。PowerShell で各フォルダーを `Get-Item -LiteralPath 'フォルダーの絶対パス' | Select-Object FullName, LinkType, Target` で調べます。`Junction` と表示されたら、リンク先も控えます。
- 旧版を検索範囲外へ退避してから、手順 2 で新版を展開します。同じフォルダーを指すジャンクションがある場合は先にリンクを退避し、実体は一度だけ移します。
- 元に戻すときはクライアントを閉じ、新版を検索範囲外へ退避し、旧版の実体、リンクの順に元の場所へ戻します。更新後も復旧後もクライアントを起動し直し、新しい会話で手順 4 の見積もりを試します。候補が1件でも、ツールの読み取り履歴で実際の `SKILL.md` のパスを確認し、そのファイルの版を照合してください。
- 取り外すにはこのスキルフォルダーを検索範囲外に移し、Codex では今回追加した TOML の節だけを取り除きます。新しい会話で一覧を確認してください。

## 確認した範囲

スキル `0.10-automation.4` では、Orca と別ポートの隔離アプリを使い、照合済みの試聴リンクと操作場所の案内を確認しました。保存先が一致しない場合はリンクの案内を保留しました。

公開版スキル `0.10-automation.3` とアプリ v0.10.1（DB 9）で、次の範囲を確認しました。Antigravity CLI 1.5.31 の対話試験では、同名の旧版がない環境で標準の権限設定を使い、依頼に接続名を明記しました。同じ CLI の `--print` での更新・復旧試験でもスキルの場所を指定しませんでした。共通の旧版 `0.10-automation.2` と作業フォルダーの公開版が併存したときは、対話画面の候補は1件で、`--print` は公開版を読み込みました。これは今回の配置での結果です。ほかの試験ではスキルの場所を明示しました。

| クライアント | スキルの読み込み | MCP 接続・見積もり | 本人確認付き制作 |
|---|---|---|---|
| Codex CLI 0.177.4（対話） | 作業フォルダーの公開版 | 照会専用で手順 4 の3条件が一致 | 未確認 |
| Antigravity CLI 1.5.31（対話） | 作業フォルダーの公開版を自動選択 | 照会専用で手順 4 の3条件が一致 | 未確認 |
| Antigravity CLI 1.5.31（`--print`） | 旧版 → 公開版 → 旧版をパスとハッシュで確認 | 更新後は3条件が一致。更新前と復旧後は未生成のみ追加3本 | 未確認 |
| Antigravity CLI 1.5.30（`--print`） | 作業フォルダーの公開版 | 照会専用で手順 4 の3条件が一致 | 未確認 |
| Orca 上の Codex（Orca CLI 1.4.310） | 公開版のファイルを直接指定 | 制作用で1セリフの見積もり | 拒否時は変更なし。許可後に1本生成し、本人が試聴・採用。別の許可で行別 WAV 2本を書き出し |

見積もりの比較には A 0本・B 2本・C 対象外の台本を使い、それぞれ追加3本・4本・3本でした。従来の検証では Claude Code は登録済み MCP サーバーの直接照合まで、Copilot CLI は初期化とツール一覧の取得まで確認しました。Gemini CLI は未確認です。
