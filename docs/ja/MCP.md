**日本語** | [English](../MCP.md)

# MCP の使い方（AI アプリから、このアプリを操作する）

初めて使う場合は、まず下の接続手順で照会専用の登録を試します。条件別生成には、確認フォームに対応したクライアントと別の `--production` 登録が必要です。アプリ更新後は旧MCPを終了し、新しいファイルで接続し直します。以下は v0.12.0 の手順です。必要な機能やツールが欠けたら、その操作は中止してください。

[制作準備と中断復旧](PRODUCTION_SETUP.md)で、専用起動と本人確認付きの一括登録を説明します。

## 条件別にテイクを追加する

1. 本人確認付き制作の接続で、下記の接続照合に加え、`get_app_info` の `production`、`data_dir_verified`、`client_confirmation` がすべて true、`automation` に `production_variants_v1`、複数セリフなら `production_variants_multi`、PDDなら `production_pdd4` があることを確認。版番号だけでは判定できません。ツール一覧に `prepare_variants` がなければ停止します。
2. 作品・セリフの内部IDを照合し、依頼ごとに新しい `request_id` を記録。ローカル、LoRAなし、1作品につき1回の依頼で1モデル（通常版 normal または明示した pdd4）、合計20案・50本まで。話速0.25〜4倍、演技指示必須、各案1〜20本を追加します。セリフIDは重複不可、案IDはセリフ内で一意。次は1セリフに5本追加する `prepare_variants` の例です。

```json
{"project_id":"PROJECT","request_id":"sample-001","model_kind":"normal","lines":[{"line_id":"LINE","variants":[{"variant_id":"A","speed":1.1,"style_caption":"穏やかに","count":2},{"variant_id":"B","speed":1.15,"style_caption":"声を弾ませる","count":3,"base_seed":12345}]}]}
```

3. 見積もりを確認後、同じ接続の `apply_production` に `review_id` だけを渡し、本人が全明細を確認して回答します（15分以内、1回限り）。確認文が6,000文字を超えると `split_variant_review` で停止。途中で見切れる場合も承認せず、分割は本人が選びます。拒否された操作は代行しません。
4. 再接続時も接続先を照合し、下記の依頼単位の照会を使います。非対応版では `get_request` と対象行の `list_takes` でIDを照合します。条件不一致・未確認値、ボツ・削除・欠落・アクセス拒否の候補は使いません。仮選択は映像側で記録し、正式採用は本人が行います。
5. 結果不明・処理中は再送しません。失敗・中止確定後、後続の `replaced_by` がない場合だけ、同条件・同じ案IDで `resume_job_id` に元のジョブID、`count` に不足本数を指定。シード指定を外し、新しい依頼IDで本人が再確認します。別演技の追加では `resume_job_id` を付けません。詳しくは、導入済みの `gochamazevox-v09/SKILL.md` の「条件別生成・未採用の比較」を参照してください。

### 依頼単位の照会

本人確認付き制作MCPの `get_request_summary` と `production_request_summary_v1` の両方がある場合に使用します。条件別生成専用で、照会による確認や追加発注はありません。例は上から順に進捗、保存済みの全件、指定2件の取得です。

```json
{"project_id":"PROJECT","request_id":"sample-001","view":"progress"}
```
```json
{"project_id":"PROJECT","request_id":"sample-001","view":"takes"}
```
```json
{"project_id":"PROJECT","request_id":"sample-001","view":"takes","take_ids":["TAKE_1","TAKE_3"]}
```

- `finished` は待機・実行・一時停止がすべてなくなったことを示します。失敗や中止も含むため `status`、`jobs`、`issues` を確認します。`saved` と `remaining` は絞り込み前の依頼全体の件数です。保存済みでも利用できない場合があります。
- `take_ids` は同じ依頼の異なる1〜50件だけ。混在・不明時は全体がエラーになり、別経路で取得しません。順序は案・候補順です。`seed` は桁落ち防止のため10進文字列、`duration` は秒。実行条件 `runtime` は共通なら最上位、異なる場合は各案にあります。
- `unavailable` には理由が入り、該当する `path` は返りません。`mismatch` や想定外の条件があれば利用を止めます。利用前に許可された音声を再照合・復号します。再試行の判断には従来の `get_request` で案別の残数と後続を確認します。

Codex に自然文で追加本数を聞くには、[Agent Skill の導入](AGENT_SKILL.md)をご覧ください。

GochamazeVox 0.9・0.10・0.11・0.12 には、Claude Code などの AI アプリから、このアプリを操作するための **MCP サーバー**が入っています。

**このガイドで使う言葉**
- **MCP**（Model Context Protocol）：AI アプリが、ほかのアプリの機能を呼び出すための決まりのことです。
- **MCP サーバー**：このアプリの機能を、AI アプリに渡すための、小さなプログラムのことです。AI アプリが、必要な時に起動します。

---

対応する制作用MCPでは「PDD版で1本追加」と依頼できます。専用環境を設定し、接続の `production_pdd4` を確認してください。生成見積もりの `model_kind` に `pdd4` を指定すると、GUIの選択を保ったまま、本人確認後にPDD 4ステップで生成します。CLIと直接生成MCPは従来のモデルを使用します。

## 1. 仕組みと、安全のための決まり

- MCP サーバーは、起動しているこのアプリ（`http://127.0.0.1:8766`）に、操作を頼むだけです。画面で操作した時と同じ決まりと確かめが、そのまま働きます。
- **このアプリが起動している時だけ使えます。**
- 追加の部品は必要ありません。このアプリの準備（`start.bat`）の時に入る Python で動きます。
- **消す・復元するなど、取り返しのつかない操作は、AI に任せることはできません。** そのための道具が、MCP サーバーに入っていないからです（下の表をご覧ください）。
- AI から行った操作は、取り消し（Ctrl キー＋Z キー）の対象になりません。

---

## 2. AI に任せられること

以下の表は全機能を許可した検証用の接続です。照会専用では変更できません。制作用では、試聴・採用・評価は本人が画面で行います。

| 道具の名前 | すること |
|---|---|
| `list_projects` | プロジェクトの一覧を表示します |
| `list_lines` | セリフの一覧を表示します（すべて／採用していない／作り直しの印がある／テイクがない、から選べます） |
| `list_takes` | セリフのテイクの一覧を表示します |
| `preview_update_from_source` | 元の台本から取り込む前に、変わる所の一覧を表示します。この時点では、まだ何も変わりません |
| `apply_update_from_source` | 人が了承した内容で、元の台本から取り込みます |
| `generate` | テイクを作る仕事を頼みます。仕事の番号が返ってきます |
| `generation_status` | 生成全体の状況を確認します。個別の完了は list_jobs を使います |
| `rate_take` | テイクに評価（★）を付けます |
| `adopt_take` | テイクを採用します |
| `preview_export_audio`・`export_audio` | 採用した音声を書き出す前の見込みを表示します。また、実際に書き出します。指定を省いた項目は、そのプロジェクトで前回選んだ値を使います |

削除、復元、バックアップ、データの整理、既存設定の上書き、元の台本への反映は本人が行います。[制作用の静的診断と一括準備](PRODUCTION_SETUP.md)は別の接続を使います。未設定項目の補完と新規話者の登録には専用起動と確認が必要です。

元の台本から取り込む時は、AI がまず `preview_update_from_source` の結果をあなたに見せて、あなたの了承を得てから `apply_update_from_source` を呼ぶように、MCP サーバーから AI に伝えています。

---

### 追加した20ツールと接続先の確認

この表は、独立した検証環境で使う全機能登録の例です。全機能登録は31ツール、照会専用登録は11ツールです。普段は照会専用から始め、本人の確認を経て制作する場合は別名で制作用を登録します。最初に `tools/list` と `get_app_info` を照合してください。照会専用と制作用の保存先照合には、対応版と DB 9 が必要です。試用時は[別のデータフォルダで起動](CLI.md#試験用の独立コピーを起動する)します。

アプリを 0.9〜0.11 系から 0.12 系に更新したら、更新済みのファイルで MCP 接続を起動し直します。ポート、DB、保存先を照合してから見積もりを取り直してください。制作用 MCP は、MP3 のテイクを採用している場合も行別 WAV と管理ファイルを書き出します。

| ツール | できること |
|---|---|
| `get_app_info` | アプリ名、版、DBの版、対応機能 |
| `get_project` | 指定プロジェクトの生成・採用状況 |
| `list_speakers`、`get_speaker` | 話者一覧と参照音声グループの確認 |
| `get_line`、`get_take` | セリフやテイクの詳細・生成条件 |
| `preview_generation` | このPCでの生成本数、除外、警告と確認用の値 |
| `get_request`、`list_jobs`、`get_job` | 依頼IDからジョブを取得し、完了本数、残りと失敗理由を追跡 |
| `retry_job`、`cancel_job` | 指定したローカルジョブの失敗分を再試行、または対象を停止 |
| `create_project`、`set_source` | 空のプロジェクト作成と元の台本の接続 |
| `add_lines`、`update_lines` | セリフを追加、または対象と変更欄を指定して一括編集 |
| `preview_reading`、`list_dictionary_entries`、`add_dictionary_entry` | 読み上げと既存登録の確認、辞書への単語追加 |
| `reject_take` | ボツ指定と解除。採用中のテイクをボツにすると採用も解除 |

### 生成時の手順

1. 名前からプロジェクトIDを確認します。未生成は `filter=ungenerated`（生成対象で未削除テイクが 0 本）、全件は `filter=all` で取得し、処理中のセリフ、生成対象外、ボツの内訳を確認します。台本の表示番号を内部IDの代わりには使えません。対象 0 件なら `generate` を呼ばずに報告します。
2. 対応機能に `generation_preview` と `request_id` があれば、`preview_generation` に `project_id`・`line_ids`・`count`（各 1〜20 本）・`mode` を指定します。見積もりではジョブを作成しません。未生成だけ合計 3 本（`filter=ungenerated` + `mode=total`）、全対象を合計 3 本（`filter=all` + `mode=total`）、3 本追加（`mode=add`）を区別します（既存 2 本なら追加は順に 0・1・3 本）。`mode=total` は保存済み（`existing`）と待機・実行中の残り（`pending`）を二重計上せずに差し引きます（待機 2 本で合計 3 本なら追加 1 本）。未削除ボツ 2 本は既存仕様で `existing` 2 本に含まれ `ungenerated` から外れますが、`rejected = 2`・`adoptable = 0` で採用候補 0 本を確認できます（削除済みボツは `existing` に含まれません）。対象外・警告・生成条件を確認します。
3. 新しい依頼ID（UUID推奨）を先に記録します。同じ内容に `request_id` と `preview_token` を足して `generate` に渡します。新機能での生成先はこのPCです。台本・読み・素材・設定の変更で `preview_changed` が返った場合は古い条件で実行せず、`preview_generation` で再見積もりして新しい `preview_token` と依頼IDを使います。旧来の3引数だけを使う場合はアプリの生成場所が適用されるため、Google Colab の利用を伴う可能性があります。利用の了承がなければ実行しません。
4. 通信断時は `get_request` を最初に使います。依頼IDを変えて送ると別の生成になります。対象の `job_ids` と `project_id` で `list_jobs` または `get_job` を呼び、`can_retry` と `error_code` を確認します。1件だけ止める場合は `cancel_job`、一時的な障害（`can_retry = true`）で失敗した残りだけを作る場合は `retry_job` を使います。いずれも `project_id` と `job_id` が必要です。`preview_changed` や見積もり後の条件変更で `can_retry = false` になったジョブは再試行できないため、`preview_generation` で再見積もりして新しく生成します。停止済みの仕事は自動再開しません。

### 編集・書き出しと履歴

プロジェクト作成・接続・セリフ追加と編集・辞書登録・ボツ指定は、まず preview_token を省略して変更予定を取得します。人の了承を得てから、同じ引数と返された preview_token を送ります。15分後、再起動後、対象に変更があったときは確認し直します。取り込みは従来の preview_id を使い、衝突した項目ごとに source または app を選びます。確認用の値は提示内容の照合に使います。実際の了承は利用者とAIの間で行います。

書き出しは前回の保存先とオプションを引き継ぐことがあります。見込みを確認するときと実行時に同じ指定をします。対応版の応答には出力した採用テイクのIDと照合用の SHA-256 が含まれます。台本や個人パスを含む結果の管理に注意してください。前回 GUI で指定した保存先フォルダが失われている場合、見積もり・書き出しは `export_path_invalid` で停止し、別フォルダへの自動保存や設定の自動変更は行いません。MCP から保存先は変更できないため、GUI の「書き出し」→「採用した音声」で「変更する…」から有効なフォルダを選び直して見込みを確認・書き出しして保存先を更新したあと、`preview_export_audio` で再見積もりしてから実行してください。

画面の「プロジェクトの操作」から「操作履歴を開く…」を選択します。日時・操作元・結果で絞り込めます。操作元は表示のための情報です。履歴から過去の状態には戻せません。

---

## 3. AI アプリにつなぐ方法

### 通常版を照会専用で登録する

ローカルの `stdio` 接続に対応するクライアントで登録します。次は Orca の Codex で使う TOML 設定の例です。実際のアプリとデータの絶対パスに置き換え、試用版を使う場合は試用用のポートと保存先を別名で登録します。

```toml
[mcp_servers.gochamazevox-main]
command = 'C:/Tools/GochamazeVox/app/backend/.venv/Scripts/python.exe'
args = ['C:/Tools/GochamazeVox/app/backend/mcp_server.py', '--url', 'http://127.0.0.1:8766', '--expect-data-dir', 'C:/Tools/GochamazeVox/user-data', '--read-only']
```

再読み込み後、最初に `get_app_info` で `version`、`port`、`schema_version=9`、`data_dir_verified=true`、`read_only=true` を確認します。`wrong_data_directory` が返る場合は、ポートに加え、起動中の版・DB・保存先と、登録に指定した絶対パスを見直してください。照会専用では一覧、詳細、読みと見積もりを使えます。別登録や CLI による操作には、それぞれの接続の設定が適用されます。

### 本人が内容を確認してから制作する

照会用の登録を残し、別名（例 `gochamazevox-production`）で同じ起動コマンド、URL、保存先を指定し、最後の `--read-only` を `--production` に変更します。確認画面に対応した MCP クライアントが必要です。最初に `get_app_info` のポート、DB 9 と、`data_dir_verified`・`production`・`client_confirmation` の3項目がすべて true であることを確かめます。接続先が違う場合は止めてください。

| やりたいこと | 見積もりで確認すること |
|---|---|
| 新規取り込み | データフォルダ直下の `production-inbox` に CSV のコピーを置き、`prepare_csv` にファイル名と新規プロジェクト名を渡す。生成対象外は「しない」か「skip」で指定。空欄は生成対象 |
| 読みの修正 | `prepare_reading` でプロジェクト ID、行 ID、修正後の読みを指定。原文は保持 |
| 音声生成 | `prepare_generation` にプロジェクト ID、行 ID 一覧、目標本数、total（合計）か add（追加）、一意の request_id を渡す。ローカル限定、LoRA なし |
| 採用音声の出力 | 本人が GUI で採用後、`prepare_export` でプロジェクト ID（必要なセリフだけ絞る場合は任意の `line_ids` 配列）を指定。既定の保存先に台本順で行別 WAV と管理用ファイルを出力。GUI の書き出し設定は維持。保存先が個別に設定されている場合は停止 |

見積もりだけならここで終了します。実行する場合は同じ接続の `apply_production` に見積もりの `review_id` を渡します。本人が内容を照合し、クライアントで「上記の1件を実行する」を選び、送信したときだけ実行します。確認番号は15分以内、1回限りです。拒否、切断、期限切れ、アプリや MCP の再起動、条件変更時は状態を確認してください。結果が不明なら再送せず、生成は `get_request` で照合します。採用、評価、ボツは本人が GUI で行います。

生成・書き出しの確認画面では、接続先のポート、操作名、プロジェクト名と ID を照合してください。生成の「今回追加」の本数は、合計指定の目標本数とは区別して表示されます。書き出しでは全件か指定セリフの選択か、採用済みのテイク、行別 WAV の本数（選択時に対象外があればその件数）を確認できます。「ほか」と表示された場合は、同じ依頼の見積もりで全明細を確認してください。

MCP を更新してもアプリ本体が更新前の状態で動作している間は、生成の確認画面にプロジェクト名と台本 ID が出ない場合があり、`prepare_export` の `line_ids` 指定は `unsupported_automation` で停止します。見積もりと内部 ID で照合するか、アプリの再起動後に見積もりを取り直してください。

この制限は制作用 MCP の登録に適用されます。制限のないクライアント、CLI や HTTP API を含めたアプリ全体のアクセス制御ではありません。信頼できるローカルのクライアントだけで使ってください。

### PDD 4ステップで追加する例

[専用環境とモデル](PDD4.md)を設定し、[Skill](AGENT_SKILL.md) を更新します。Orca 上の Codex など、本人確認フォームを表示できるクライアントを使います。制作用の接続で `get_app_info` の `automation` に `production_pdd4` があり、`prepare_generation` が `model_kind` を受け取ることを確認します。

例「台本AのID欄7にPDD版で2テイク追加する見積もりを出して」。AI は `model_kind=pdd4`、`mode=add`、`count=2` を指定します。合計にそろえる場合（`total`）は、他のモデルの既存・待機分も数えます。実行時はフォームの「PDD 4ステップ」と対象行・追加本数を照合してください。生成後は画面で試聴・採用し、行別WAVの書き出しを別に許可します。CLI と直接生成 MCP での PDD 生成は未対応です。

### 対話型の Claude Code で照会と制作を試す

GochamazeVox と同じ PC で Claude Code を起動します。以下は独立コピーと専用データを使う例です。PowerShell で試験用の作業フォルダを開き、実際のパスと空きポートに置き換えて登録してください。`--scope local` は現在の作業フォルダ用の個人設定です。

```powershell
claude mcp add --scope local --transport stdio gochamazevox-test-read -- "<試験アプリのフォルダ>\backend\.venv\Scripts\python.exe" "<試験アプリのフォルダ>\backend\mcp_server.py" --url http://127.0.0.1:18877 --expect-data-dir "<試験データの絶対パス>" --read-only
claude mcp add --scope local --transport stdio gochamazevox-test-production -- "<試験アプリのフォルダ>\backend\.venv\Scripts\python.exe" "<試験アプリのフォルダ>\backend\mcp_server.py" --url http://127.0.0.1:18877 --expect-data-dir "<試験データの絶対パス>" --production
```

そのセッションだけで試す場合は、`mcpServers` を持つ試験専用 JSON に同じ2登録を書き、`claude --strict-mcp-config --mcp-config "<試験設定の絶対パス>"` で起動します。最初の依頼を送る前に、`/mcp` で両方の接続を確認します。制作時は MCP のツール利用許可に加え、操作の内容が表示された確認フォームで本人が回答します。許可する場合は「上記の1件を実行する」の値をオンにしてから **Accept** を選びます。埋め込み端末でフォームのキー入力が効かない場合は、Windows Terminal の対話セッションで試してください。

他のエディターで試す場合も、照会にはローカルの `stdio` 接続、制作には MCP の [確認フォーム（elicitation）](https://modelcontextprotocol.io/specification/2025-06-18/client/elicitation) と本人の回答が必要です。端末やアプリの種類によってフォームの見え方は変わります。

| 実際に試した環境 | 確認した範囲 |
| --- | --- |
| Orca 上の Codex | 照会・見積もり。隔離環境で本人確認付きの CSV 取り込み・読み修正・音声生成・採用音声の書き出し |
| Claude Code 2.1.346 の対話セッション | 隔離環境で照会・見積もり、読み修正の拒否による変更 0 件、Windows Terminal での許可による変更 1 件、確認番号の再使用拒否 |

Orca の試験では、操作名や対象が表示された MCP の確認フォームで Yes または No を選びました。クライアントによってボタン名や操作方法が異なります。ツールの利用許可とは別に、この操作内容を表示するフォームで回答します。

### 独立した検証用の全機能登録

以下の例は照会専用の制限がありません。[CLI の準備手順](CLI.md)で用意した独立コピーのルートと専用ポートを使い、保存先も照合してください。

### Claude Code の場合

ターミナル（PowerShell）で、次のコマンドを実行します。

```powershell
claude mcp add gochamazevox-test -- "<このアプリのフォルダ>\backend\.venv\Scripts\python.exe" "<このアプリのフォルダ>\backend\mcp_server.py" --url http://127.0.0.1:18877 --expect-data-dir "<試験用データの絶対パス>"
```

### 設定ファイルに書いてつなぐ AI アプリ（Claude Desktop など）の場合

AI アプリの設定ファイルに、次の内容を書き足します。

```json
{
  "mcpServers": {
    "gochamazevox-test": {
      "command": "<このアプリのフォルダ>\\backend\\.venv\\Scripts\\python.exe",
      "args": ["<このアプリのフォルダ>\\backend\\mcp_server.py", "--url", "http://127.0.0.1:18877", "--expect-data-dir", "<試験用データの絶対パス>"]
    }
  }
}
```

### このアプリを、ふだんと違うポートで起動している場合

照合付きの例ではポートとデータフォルダの両方を明示し、接続先を変えるたびに再確認してください。

### バージョン 0.8 も AI アプリにつないでいる場合

0.8 の接続を `gochamazevox` などの名前で登録済みなら、0.9 系、0.10 系、0.11 系または 0.12 系の接続には `gochamazevox-main` や `gochamazevox-test` などの別名を使ってください。接続ごとに起動ファイル・URL・データフォルダを確認します。

---

## 4. AI への頼み方の例

- 「未生成のセリフを各3本にそろえる見込みを出して。実行はまだしないで」
- 「依頼IDを照合し、失敗した分だけ原因と残り本数を教えて」
- 「元の台本から取り込む差分と重複を見せて。了承するまで止めて」

- 「GochamazeVox のプロジェクト「朝の公園」で、まだテイクがないセリフを、3本ずつ生成して」
- 「さっき頼んだ生成が終わったか、確かめて」
- 「採用していないセリフの一覧を見せて」
- 「★4以上のテイクがあるセリフは、いちばん評価の高いテイクを採用して」
- 「採用した音声を、字幕つきで書き出して」

---

## 5. 困った時

| 困っていること | 直し方 |
|---|---|
| AI が「つながらない」と言う | このアプリが起動しているか、確かめてください。ふだんと違うポートで起動している時は、3章に書いてある `--url` の指定をしてください |
| `python.exe` が見つからないと表示される | 先に[試用環境の起動手順](CLI.md)で準備を済ませてください。準備が済むと、`backend\.venv` のフォルダが作られます |
| AI が、何かを消そうとする | MCP サーバーには、消すための道具が入っていないので、AI が消すことはできません。消したい時は、このアプリの画面で操作してください |
