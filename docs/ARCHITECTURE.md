# 全体の作り（GochamazeVox 0.12）

## 条件別生成（v0.12.0）

[制作MCP](../backend/app/mcp/production.py)から[条件別生成](../backend/app/services/variants.py)へ同じ引数で見積もりと確認後の受付を行う。見積もりにはアプリ起動単位の識別子、依頼、案ごとの実効条件と元条件の照合値を結び付ける。受付は単一の書き込みトランザクションで、1案1ジョブ。実生成は既存のローカルキューで行う。セリフのコピーに指定差分を適用し、分割実行の各回と最終保存後に再検査。変更があれば完了分を残し停止する。依頼照会は[DBの対応](DATA_SCHEMA.md)を同一時点で読み、候補番号と保存数を検査する。

> [高速版の専用環境](ja/PDD4.md)はローカルGUIと、依頼ごとの明示指定に対応する制作用MCPで使用する。推論方式・作業フォルダ・Pythonが変わればプロセスを破棄する。専用ワーカーの起動時のみ [PDDの出力層とサンプラー](../backend/worker/pdd4.py) を組み込み、既存の生成キューと保存処理を共用する。

作成：2026-12-09（段階0）。0.8 系の同名の文書は `main` ブランチにあります。
関連文書は [データの作り](DATA_SCHEMA.md) と [使い方](ja/USER_GUIDE.md) です。元の台本との同期は、この文書の「6. API」と使い方の「2. プロジェクトと元の台本」を参照してください。
「決定 ○」は決定事項の一覧、「画面 ○」は画面設計書の番号です。

---

## 1. 設計の方針

1. **利用者のデータを壊さない**：テイクのファイルは作ったら変えない。元の台本へは確認画面を経て、値だけを書く。データの作りを変える前と復元の前に、自動で控えを作る。
2. **推論は別のプロセス**：v5 の重い処理は、v5 の環境の Python で動くワーカーに任せる。バックエンドは軽く保ち、ワーカーが止まっても画面とデータは無事にする。
3. **1つの順番待ち**：GPU は1つなので、生成は1本の順番待ちで直列に処理する。試し生成と辞書の試し読みも、同じ順番待ちに「先に入れる」形で並べる。
4. **画面とバックエンドは API だけでつなぐ**：MCP と CLI も同じ API を使う。文言は画面側の翻訳ファイルに置き、バックエンドはエラーの種類（コード）と値を返す（決定 15-2）。
5. **仕様にない引数を使わない**：v5 への指示は、確かめた版（main 8761685）の `SamplingRequest` と `RuntimeKey` にある項目だけを使う。

---

## 2. プロセスとフォルダ

```text
start.bat ─ scripts/start.ps1
   │  ① uv の環境でバックエンドを起動（127.0.0.1:8766）
   │  ② 健康の確認を待つ
   │  ③ Edge／Chrome をアプリモード（--app=URL）で開く
   ▼
┌────────────────────────────┐   HTTP / SSE   ┌──────────────────────────┐
│ バックエンド（FastAPI）       │◀─────────────▶│ 画面（React、ビルド済み）    │
│ Python 3.12（このアプリの uv）│                └──────────────────────────┘
│  ├ API（/api/v1/...）          │
│  ├ 生成の順番待ち（1本）       │   標準入出力の JSON Lines
│  ├ 同期（取り込み・書き戻し）  │◀────────────────────────────▶ ┌────────────────────────┐
│  ├ SQLite（WAL）               │                                │ 推論ワーカー             │
│  └ MCP・CLI 用の API          │                                │ Irodori-TTS-v5\.venv の  │
└────────────────────────────┘                                │ Python 3.12 + torch 2.10 │
                                                                └────────────────────────┘
```

- バックエンドは `127.0.0.1` だけで待ち受ける。ポートは 8766（0.8 系は 8765）。
- 画面はビルドしたものをバックエンドが配る（開発中は Vite の開発サーバー）。
- 黒い画面（コンソール）はそのまま残す（決定 26-3）。窓を閉じてもサーバーは動き続ける。止めるのは `stop.bat` か黒い画面を閉じる。

### 2-1. リポジトリの中（0.9 で作り直す形）

| フォルダ | 中身 |
|---|---|
| `backend/app/api/` | API のルーター（画面ごとではなく、データの種類ごと） |
| `backend/app/core/` | 設定、データフォルダ、ログ、エラーのコード、パスの検査 |
| `backend/app/db/` | 接続、データの作りの更新（番号付き、更新前に控え） |
| `backend/app/domain/` | 画面や DB に依存しない決まり（ID の照合、並び順、指紋、ファイル名、辞書のかけ方、声の組み立て、差分の分類、音声形式変換 `audio_io.py`） |
| `backend/app/services/` | 処理（プロジェクト、セリフ、テイク、生成、同期、キャラクター、辞書、書き出し、バックアップ、診断） |
| `backend/app/sources/` | 元の台本の読み書き（`csv`、`xlsx`、`ods`、`google`）。読んだ結果は同じ形の表（`table.py`）、書く中身も同じ形（`plan.py`） |
| `backend/app/sync/` | 同期の決まり（列の認識、値の比べ方、点検、取り込み・書き戻しの差分、Google の行の並べ替えの計算）。DB にも形式にも依存しない |
| `backend/app/engine/` | ワーカーの起動・やり取り、偽の推論（試験用） |
| `backend/worker/` | 推論ワーカー本体（v5 の環境で動く。このアプリの依存は持ち込まない） |
| `backend/mcp_server.py`、`backend/app/mcp/` | MCP の起動と stdio の受け渡し |
| `gochamazevox.cmd`、`backend/app/cli.py` | CLI の引数・待機・終了コード |
| `backend/app/operations.py`、`backend/app/local_client.py` | MCP・CLI 共通の操作と HTTP 接続 |
| `frontend/src/` | 画面（`app/`、`screens/`、`components/`、`api/`、`i18n/`、`styles/`） |
| `scripts/` | 起動・停止・診断・公開のスクリプト |
| `tests/backend/`、`frontend/src/**/*.test.tsx` | 自動試験 |

### 2-2. データフォルダ（`..\user-data`。0.8 のデータのフォルダなら使わずに止まる）

環境変数 `GOCHAMAZEVOX_ITTS_V5_DATA_DIR` で場所を変えられる。中身は [DATA_SCHEMA.md](DATA_SCHEMA.md) の 1 章。

**0.8 と混ざらないための安全装置**（何も書く前に止まる。起動の手順の `runtime_tools.ps1` の `Get-GochamazeVoxDataDir` と、backend の `lifespan` の最初の、両方で確かめる）：
1. アプリのフォルダの中に 0.8 のファイル（`V08_APP_MARKERS`：`backend\worker\irodori_worker.py`・`backend\app\api\routers\dialogues.py`。0.5.1〜0.8.5 に必ずあり、0.9 には無い）がある → 0.8 のアプリのフォルダに上書きで展開された（`check_app_folder`）。
2. アプリのフォルダの1つ上が 0.8 のアプリのフォルダ → 0.8 のフォルダの中に置かれた。0.8 のフォルダを消すと 0.9 とデータも消えるため（`check_app_folder`）。
3. データフォルダに `database\irodori_studio.db` がある → 0.8 のデータのフォルダ（`check_not_v08_data`）。

---

## 3. 推論ワーカー

### 3-1. 起動と寿命
- バックエンドが、設定の「Irodori-TTS v5 のフォルダ」と「Python の場所」（空欄なら `<フォルダ>\.venv\Scripts\python.exe`）で、`backend/worker/itts_v5_worker.py` を起動する。`shell=False`、作業フォルダは v5 のフォルダ。モデルとコーデックは CUDA、コーデックは FP32（段階1の試しと同じ）。
- 起動したら `hello` で版と機能を確かめる。v5 の版（git のコミット）は、環境の確認（決定 26-7）の材料にする。
- モデルは最初の生成の時に読み込む（「モデルを準備中」と表示。決定 7-11）。「VRAM のモデルを解放」でモデルを外し、次の生成でまた読み込む。
- ワーカーが落ちたら、生成中のものを「失敗」にし、次の生成の時に起動し直す（利用者の操作は要らない。決定 26-5）。

### 3-2. やり取り（JSON Lines）
1行に1つの JSON。標準出力は JSON だけ（v5 や torch の表示は標準エラーへ回し、ログに残す）。

**バックエンド → ワーカー（命令）**　どれも `id` を付けて送り、ワーカーは同じ `id` の `reply` で答える（`ok: true` と中身、または `ok: false` と `error: {code, detail, params}`）。

| `cmd` | 中身 | 返事の中身 |
|---|---|---|
| `hello` | なし | `protocol`、`versions: {python, torch, cuda, irodori_commit}`、`gpu: {name, total_mib}` |
| `probe_env` | `checkpoints: {normal, int8}` | モデルごとの有無とトークナイザーの場所、コーデックと透かしのキャッシュの有無、`HF_HUB_OFFLINE` |
| `load` | `runtime_key`（`RuntimeKey` の項目だけ。知らない項目は断る） | `loaded`、`load_seconds` |
| `generate` | `job_id`、`request`（`SamplingRequest` の項目だけの辞書1つ。`num_candidates` と `seed` は必ず入れる）、`out_paths`（候補ごとのフルパス） | `takes: [{path, duration_sec, sample_rate, seed, head_trim_sec}]`、`messages`（v5 の info・warning） |
| `cancel` | `job_id` | すぐ答える。生成中の `generate` は次のステップの区切りで止まり、`CANCELED` で答える |
| `unload` | なし | `vram` |
| `shutdown` | なし | 答えてから終わる |

- 重い命令（`load`、`generate` など）は1つずつ。動いている間に別の重い命令が来たら `BUSY` で断る。`cancel` はいつでも受ける。
- `generate` は、v5 に渡す前にトークン数を点検し（決定 18-5）、超えていれば `TOKEN_LIMIT`（`params: {field, tokens, limit}`）で断る。書き出す前に同じ名前のファイルがあれば `FILE_EXISTS`（上書きしない）。`<名前>.part.wav` に書いてから名前を変える（拡張子で形式が決まるため）。
- 命令は、標準入力の写し（`os.dup(0)`）から UTF-8 で読む（フォルダ名に日本語が入るため）。ライブラリには空の標準入力を渡す。Windows では、メインのスレッドが標準入力を待っている間に、別のスレッドのライブラリが `sys.stdin` に触れると止まるため（段階2の実機で、モデルの読み込みが止まった）。
- ワーカーは、作業フォルダ（v5 のフォルダ）を `sys.path` の先頭に入れてから、torch と `irodori_tts` を、命令を読み始める前に読み込む（`irodori_tts` は v5 の環境に入っておらず、フォルダから読むため）。
- ワーカーの環境には `HF_HUB_OFFLINE=1`、`PYTHONUTF8=1` を入れる（コーデックと透かしは Hugging Face のキャッシュから読む）。

**ワーカー → バックエンド（知らせ）**

| `event` | 中身 |
|---|---|
| `step` | `job_id`、`done`、`total`（`step_callback(done, total)` から。送るのは1秒に5回まで。最後の1回は必ず送る） |
| `stage` | `job_id`、`stage`（`sampling`、`writing`） |
| `log` | 短い情報（ふつうは標準エラーに書き、バックエンドのログに残す） |

- エラーのコード：`OOM`（GPU のメモリ不足）、`TOKEN_LIMIT`（決定 18-5）、`EMPTY_TEXT`、`REF_NOT_FOUND`、`LORA_NOT_FOUND`、`LORA_INCOMPATIBLE`、`MODEL_NOT_FOUND`、`MODEL_NOT_LOADED`、`FILE_EXISTS`、`CANCELED`、`BUSY`、`BAD_REQUEST`、`GENERATION_FAILED`、`WORKER_ERROR`。プロセスが落ちた時は、バックエンドが `WORKER_CRASHED` とする。生成の仕事の記録（`generation_jobs.error_code`）には小文字で残す（例：`oom`）。
- 60秒の上限（決定 18-6）は、v5 がモデルの学習時の長さで自分で抑えるので、アプリでは点検しない。
- 中止は、`step_callback` の中で中止の印を見て例外を出し、v5 の処理を抜ける。

### 3-3. v5 への指示の組み立て（決定 6 章、18 章、23 章）

| アプリの値 | `SamplingRequest` の項目 | 備考 |
|---|---|---|
| 辞書とルビをかけた読み上げ文 | `text` | タグはそのまま（決定 10-6） |
| 演技指示（セリフ → キャラクターの既定の順） | `style_caption` | 空なら `None` |
| 声質（声の決め方が Voice Caption の時。キャラクターの声質、なければセリフの「声質」列。決定 6-3、6-4） | `voice_caption` | 参照音声・Speaker Inversion と同時に使わない（18-3） |
| 参照音声の組（1本） | `ref_wav` | |
| 参照音声の組（2本以上、順番どおり） | `ref_wavs` | 段階1の試しで、1本と複数で音量の正規化の単位が違うと分かった。そのまま使う |
| Speaker Inversion | `ref_embed` | |
| LoRA（今回だけ LoRA なし、の時は渡さない） | `lora_adapter`（フォルダ） | 通常版のモデルの時だけ（決定 6-8） |
| 話速 | `duration_scale` = 1 ÷ 話速 | 話速 1.1（少し速く）→ 0.909。**段階2で耳で確かめる** |
| 5つの強さ | `cfg_scale_text`、`cfg_scale_speaker`、`cfg_scale_voice`、`cfg_scale_style`、`cfg_scale_tag` | セリフの上書き → キャラクターの値 → 公式の既定（3・5・3・5・5） |
| 1回に作る本数 | `num_candidates` | 下の 3-4 |
| シード | `seed` | 下の 3-5 |
| その他 | `num_steps` は既定（40）、`cfg_guidance_mode` は `independent`、`trim_tail` は既定 | 画面に出さない（決定 23-8） |

- モデル：通常版は `model_precision=fp32`、省メモリ版（INT8 weight-only）は `bf16`（段階1の試しと同じ）。`RuntimeKey` が変わる時だけ読み込み直す。
- 送る前に、トークン数の上限（Voice・Style の Caption は各 256、本文は 1024）を点検する（決定 18-5）。上限を超えるものは送らず、そのセリフを「失敗（長すぎる）」にする。

### 3-4. 本数の分け方（決定 7-2、7-4、7-5）
- 「1セリフあたり N 本」は、裏で数本ずつに分けて `num_candidates` で一度に作る（最初は 1 回 4 本）。
- `OOM` が返ったら、1回の本数を半分にして続ける（1 本でも足りなければ、そのセリフを失敗にする）。分け方は覚えておき、モデルを読み込み直すまで使う。
- 1回の指定は 50 本まで。それを超える時は確認を出す。

### 3-5. シード（決定 7-7）
- v5 は、1回で N 本作る時、k 本目（0 から数える）のシードを「基本のシード ＋ k × 100000」にする（`inference_runtime.py` の作り）。
- アプリは、**テイクごとに実際のシード**（基本のシード＋k×100000）と、基本のシード・何本目かを記録する。
- 「同じシードで作り直す」（E04）は、記録した実際のシードを基本のシードにして 1 本だけ作る。**1 本だけで作った時に同じ音になるかは段階2で確かめる**（ならない場合は、同じ組み合わせで作り直す方法に変える）。
- セリフの「シード」列に値がある時は、そのセリフで**最初に作る1回**の基本のシードに使う。2回目以降の追加生成は、同じテイクが重ならないよう毎回新しい乱数を使う。

### 3-6. 生成した後の処理
- ワーカーが WAV（v5 の出力のサンプリング周波数のまま）を出力する。保存形式が `wav` の時は、バックエンドが決めたテイクの置き場所に保存する。保存形式が `mp3` の時は、保存先の下に今回専用の一時フォルダを作り、WAV を受け取ってから、[`audio_io.py`](../backend/app/domain/audio_io.py) で外部 FFmpeg を使って MP3 に変換する。処理には `shell=False`、`-nostdin` と原子的置き換えを使い、成功後に一時 WAV を削除する。同じ名前のファイルがある場合はエラーで停止する。
- 生成した音声の形式（WAV／MP3）は同じプロジェクト内に混在できる。再生配信（`audio/wav`・`audio/mpeg`）、波形計算、参照音声グループへの追加、書き出し（WAV／MP3 選択と混在結合）、整合性チェック、既存 WAV テイクの一括 MP3 変換はすべて `audio_io.py` を通して扱う。
- 前後の無音を詰める（決定 7-9）：末尾は v5 の `trim_tail` に任せる。先頭は、小さく低い音を最初の一音として残す慎重な基準で詰める。基準は段階2で、段階1の試しの音声を使って決める。
- 透かし（SilentCipher）は v5 の既定のまま入る（決定 18-7）。

---

### 3-7. 生成の仕事と実行係（段階 C1。D-41〜D-44）

- 生成の列は、1回の呼び出し分を **生成の仕事**（`app/domain/task.py`）にして、**実行係**（`app/engine/runner.py`）に渡す。仕事は場所に頼らない（入力のファイルは SHA-256 で指す）。
- `LocalRunner`：この PC。仕事のファイルをデータフォルダの中の場所に当てはめ、段階2のエンジンとワーカーで生成する（3-1〜3-6 のまま）。
- Colab の実行係（C2）：同じ約束。Colab の上では、パッケージの `worker/run_tasks.py` がワーカーを動かす。
- 外で動かす：`POST /generation/tasks/export` で ZIP を作り、v5 の環境で `python worker/run_tasks.py --package . --out results --repo <Irodori-TTS> --checkpoint <model>` を動かし、`results` を `POST /generation/tasks/import` で取り込む。取り込みは、仕事の ID・何本目か・シード・SHA-256・WAV の頭を確かめてからテイクにする。
- テイクには、場所（`local`／`colab`／`external`）と GPU の名前を記録する。指紋に場所は入れない。

### 3-8. Colab の実行係（段階 C2。D-46、D-47）

- 置き場所：`backend/colab_runner/`（`cli.py`：CLI を包む、`runner.py`：実行係、`remote/`：Colab の上で動かす ASCII だけの台本 `setup_env.py`・`start_run.py`・`poll.py`）。
- 生成の列：次の仕事の場所が `colab` なら、待っている Colab の仕事をまとめて `run_batch` に渡す（1つの GPU、1つのパッケージ）。テイクは届いたものから、仕事ごとの `done_count` に足す。一時停止・中止・「この PC に切り替え」は、Colab の上の `run_tasks.py` に中止の合図を送り、終わっていない仕事を、それぞれ一時停止・中止・この PC の列に戻す。
- 流れと安全装置は D-46・D-47。状態は `GET /generation/status` の `colab`（`stopped`／`provisioning`／`setup`／`ready`／`running`／`stopping`、GPU、推定のユニット）と、`current` の `stage`（`colab_provisioning`・`colab_setup`・`colab_upload`・`generating`）、`gpu`、`attempt`、`waited_sec`。
- API：`GET /colab/status?check=true`（CLI の有無・版・ログイン・残高）、`POST /colab/login`（ログインの窓を開く）、`POST /colab/stop`、`POST /generation/switch-to-local`。`POST /generation/jobs` の `location` を省くと設定の `generation_location`。
- 設定：`generation_location`、`colab_consented`、`colab_cli_path`、`colab_gpu_order`（既定 A100・L4・T4）、`colab_wait_limit_min`（20）、`colab_retry_wait_sec`（60）、`colab_idle_stop_min`（10）、`colab_max_units_per_run`（30）。

## 4. 生成の順番待ち

- 1つの順番待ちに、「仕事」（どのセリフを何本）を台本順に並べる（決定 7-1）。仕事は DB に保存し、アプリを閉じても残る（次の起動で「中断していた仕事があります」と知らせ、続けるか消すか選ぶ）。
- 試し生成と辞書の試し読みは、今の仕事の区切りの次に割り込ませる（待たせないため）。
- 状態：待機中 → 生成中 → 完了／失敗／中止。一時停止は「今の 1 回が終わったら止まる」。
- 画面は対象セリフの保存完了を待ち、生成先を明示して依頼する。開始時には待機状態と生成先を確認し、条件に合う仕事だけを生成中にする。中止済みの仕事には結果を登録しない。中止と同時に保存が終わった未登録の音声ファイルは保全し、再試行時には別のファイル名を使う。
- 進み具合（決定 7-11）：全体（何本中何本、何セリフ中何セリフ、残り時間の目安）と、今の生成（ステップ）。残り時間は数本終わってから、最近の平均で出す。
- 画面への知らせは SSE（`/api/v1/events`）で送る。送るのは 1 秒に数回まで。
- 終わった時・途中で止まった時のお知らせは、画面側で出す（音、Windows の通知。決定 7-12）。

### 4-1. 生成処理の分担（D-55）

| 担当 | 役割 |
|---|---|
| [generation_service.py](../backend/app/services/generation_service.py) | 単一キュー、ジョブの状態遷移、中止・再試行の判断、ロック、進捗通知、ローカルとバッチ実行の制御 |
| [generation_preview.py](../backend/app/services/generation_preview.py) | 件数の上限、台本順での対象照合、見積もり、条件変更の検出、追加本数の決定。受付側の書き込みトランザクションを使う |
| [generation_prepare.py](../backend/app/services/generation_prepare.py) | 読み・話者・指紋・基準シードを解決し、名前付きの `Prepared` から実行用タスクを作る。基準シードの永続化はキュー側が行う |
| [generation_audio.py](../backend/app/services/generation_audio.py) | 通常・試し生成の出力照合、WAV のコピー、MP3 変換、音声形式とセリフ詳細の記録。取り込み元は変更しない |
| [take_files.py](../backend/app/services/take_files.py) と [trial_service.py](../backend/app/services/trial_service.py) | ファイル名の衝突回避とテイク・試し生成の記録。外部結果の検証と取り込みは [task_exchange.py](../backend/app/services/task_exchange.py) が担う |

ローカル生成では推論・変換後に、ジョブが実行中かどうかを再確認する。テイクの登録と完了数の更新は同じトランザクションで確定する。登録を見送った場合は古い実行の進捗を加算しない。ローカル生成・外部取り込みのテイク通知はコミット成功後に限る。SQLite のロールバックでは実ファイルは元に戻らない。

設定の「診断と整理」→「整合性チェック」は、プロジェクトのテイクフォルダで記録にない音声の件数と容量を表示する。未登録だけなら `ok` は真で、件数は `unknown_files`、容量は `unknown_bytes` に入る。試し生成のフォルダはこの集計に含めない。

---

## 5. 作り直しの印（決定 9 章）

- テイクを作る時、**生成に渡す中身の指紋**を作って記録する。今の条件で同じように指紋を作り、採用中のテイク（採用がなければ最新のテイク）の指紋と違えば、印を付ける。
- 指紋は、部分ごとの値の SHA-256 を並べたものの SHA-256。部分を別々に記録しておくので、**どこが違うか**（理由）を出せる。

| 部分 | 中身 | 理由の表示 |
|---|---|---|
| `text` | 辞書とルビをかけた後の読み上げ文 | 読み上げ文が変わった |
| `style` | 実際に使う演技指示 | 演技指示が変わった |
| `voice` | 声の決め方と中身（声質の文、参照音声のファイルの SHA-256 の並び、Speaker Inversion のファイルの SHA-256） | 声（参照音声など）が変わった |
| `lora` | LoRA のファイルの SHA-256、または「なし」 | LoRA が変わった |
| `speed` | 話速 | 話速が変わった |
| `cfg` | 5つの強さ | 強さが変わった |
| `model` | モデルの種類と精度、`num_steps` など画面に出さない設定 | モデル・設定が変わった |

- シードは指紋に入れない（テイクごとに違うため）。
- 「作り直さずに印を消す」は、そのセリフに「この指紋で印を消した」と記録する。条件がさらに変わって指紋が変われば、また印が付く。
- 指紋の計算は、セリフや辞書・キャラクターを変えた時に、関係するセリフだけ計算し直す。

---

## 6. API（/api/v1）

REST と JSON。エラーは `{"error": {"code": "...", "params": {...}}}`。画面の言葉はコードから画面側で作る。OpenAPI は FastAPI で自動生成する（英語）。

| まとまり | 主なもの |
|---|---|
| アプリ | `GET /health`、`GET /app/info`、`GET /events`（SSE） |
| 設定 | `GET/PATCH /settings`、`POST /settings/export`、`POST /settings/import` |
| 環境 | `GET /env/check`、`POST /env/release-vram` |
| プロジェクト | `GET/POST /projects`、`GET/PATCH/DELETE /projects/{id}`、`POST /projects/{id}/duplicate`、`POST /projects/{id}/rename-folder`、`POST /projects/{id}/open-folder`、`POST /projects/{id}/zip` |
| 元の台本 | `PUT /projects/{id}/source`（つなぐ・切り替える）、`DELETE /projects/{id}/source`、`POST /sources/inspect`（タブの一覧） |
| Google | `GET /google/status`、`POST /google/client-secret`、`POST /google/sign-in`、`POST /google/sign-out` |
| 取り込み | `POST /projects/{id}/import/preview` → `POST /projects/{id}/import/apply`（確認画面 C） |
| 書き戻し | `POST /projects/{id}/writeback/preview` → `POST /projects/{id}/writeback/apply`（確認画面 D） |
| セリフ | `GET /projects/{id}/lines`（絞り込み・並べ替え）、`POST /projects/{id}/lines`、`POST /projects/{id}/lines/paste`、`PATCH /lines/{id}`、`POST /projects/{id}/lines/reorder`、`POST /projects/{id}/lines/bulk`（まとめて編集・生成する／しない・印を消す） |
| テイク | `GET /lines/{id}/takes`、`PATCH /takes/{id}`（評価・✕）、`POST /lines/{id}/adopt`、`POST /lines/{id}/takes/delete-rejected`、`GET /takes/{id}/audio`（範囲指定の読み出しに対応）、`POST /takes/{id}/open-folder` |
| 取り消し・やり直し | `POST /projects/{id}/history/apply`。画面が送る変更（対象・ID・`expect`・`set`、最大 5000 件）を一つのトランザクションで適用する。現在の値が一つでも違えば `409 undo_conflict` を返し、どの値も変更しない。記録は画面がプロジェクトごとに保持する |
| 生成 | `POST /generation/jobs`、`GET /generation/status`、`POST /generation/pause`・`resume`・`cancel`、`POST /generation/jobs/{id}/retry`、`DELETE /generation/jobs/{id}` |
| 外で生成（段階 C1） | `POST /generation/tasks/export`（仕事のパッケージ。ZIP）、`POST /generation/tasks/import`（結果のフォルダか ZIP）。`POST /generation/jobs` の `location`（今は `local` だけ。C2 で `colab`） |
| Colab（段階 C2） | `GET /colab/status`、`POST /colab/login`、`POST /colab/stop`、`POST /generation/switch-to-local` |
| キャラクター | `GET/POST /characters`、`PATCH/DELETE /characters/{id}`、`POST /characters/reorder`、画像、参照の組と音声（追加・並べ替え・外す）、LoRA・Speaker Inversion の登録と点検、書き出し・読み込み（話者グループの名前も入る）。話者グループ：`GET/POST /speaker-groups`、`PATCH/DELETE /speaker-groups/{id}`、`POST /speaker-groups/reorder`（どれも一覧を返す。S-3b）。`PATCH /characters/{id}` の `speaker_group_id` で入れる・外す |
| 参照音声の場所 | `POST /characters/{character_id}/ref-sets/{group_id}/clips/{clip_id}/reveal`。所属と保存先を照合し、Windows Shell でアプリ内の録音を選択表示する。任意のパスは受け取らない |
| 試し生成 | `POST /trials`、`GET /trials`、`DELETE /trials`、`POST /trials/{id}/to-reference` |
| 辞書 | `GET/POST /dictionaries`、項目の CRUD、`POST /dictionaries/{id}/impact`（影響するセリフ）、`POST /dictionaries/try-read`、使うプロジェクトの選択、取り込み・書き出し |
| 書き出し | `POST /projects/{id}/export/preview` → `POST /projects/{id}/export`（音声と manifest、または CSV） |
| バックアップ | `GET/POST /backups`、`POST /backups/{id}/verify`、`POST /backups/{id}/restore` |
| 診断 | `POST /diagnostics/integrity`、`GET /diagnostics/usage`、`POST /diagnostics/cleanup-cache`、`GET /diagnostics/logs`、`POST /diagnostics/report`、`POST /diagnostics/convert-mp3/preview`、`POST /diagnostics/convert-mp3`（既存 WAV テイクの一括 MP3 変換。MCP・CLI には公開しない） |
| ファイル | `POST /files/choose`（Windows のファイル・フォルダの選択画面。フルパスを返す。段階4）、`POST /files/open-folder` |
| セリフの操作（段階4・F） | `GET /projects/{id}/lines`（状態と再生するテイク）、`POST /projects/{id}/lines/paste`・`/lines/bulk`（`generate_on`・`generate_off`・`set`・`ack_stale`）、`GET /lines/{id}/send-preview`、`DELETE /lines/{id}`（一覧から外す）、`POST /lines/{id}/restore`（一覧に戻す）、`PATCH /projects/{id}`・`POST /projects/{id}/open`・`DELETE /projects/{id}`、`GET /characters`（一覧だけ） |

- 「開く」系（フォルダを開く）は、データフォルダの中と、利用者が選んだ書き出し先・元の台本のファイルの場所だけを許す（パスの検査）。
- 一覧の `playback` には再生するテイクの ID、番号、種類（`adopted`、`best`、`latest`）が入る。最高評価が同じテイクは番号が大きい方を使う。`restore` はセリフの削除印を外し、そのセリフの並び順とテイクを保持する。

---

### 6-1. CLI と MCP からの自動化

MCP と CLI は独立したプロセス。起動中のアプリの HTTP API を使う。接続先は引数、環境変数、既定値の順で決まり、HTTP の 127.0.0.1 に限定する。送信前に `/health` でアプリ名と対応版（0.9 系または 0.10 系）を確認する。保存先を指定する接続では `/app/info` で DB 9 と実際の保存先を照合する。アプリの機能一覧と MCP のツール一覧は別々に扱う。操作例は [MCP ガイド](ja/MCP.md) と [CLI ガイド](ja/CLI.md) を参照。

| 入口 | バックエンドでの処理 |
|---|---|
| `POST /generation/preview` と `POST /generation/jobs` | 前者は見込みだけを計算。後者で対象、設定、読み、話者、参照音声、既存本数と処理中の残りを再確認する。total は不足分だけを追加。依頼IDがあればジョブと同時に記録する。新しい自動化経路の生成先はローカル。従来の指定ではアプリの生成場所の設定を引き継ぐ |
| `GET /generation/requests/{request_id}` と `POST /generation/query` | 受付結果からジョブIDを取得し、指定プロジェクト・指定ジョブの進捗を追う。待機時間超過や監視中断でジョブは止めない |
| `POST /projects/{project_id}/jobs/{job_id}/{retry または cancel}` | 所属とローカル実行を確認し、既存サービスで対象だけを再試行または停止。再試行は失敗したジョブの未完了分のみ |
| `POST /automation/...` | 作成、接続、追加、編集、辞書登録、ボツの差分を返す。確認後に同じ引数と署名付きの `preview_token` で適用。対象の変更・15分経過・再起動で再確認する。台本の取り込みは既存の `preview_id` と衝突ごとの選択を使い、MCP は元の台本も再照合する |
| `GET /projects/{project_id}/activity` | 期間・操作元・失敗・依頼IDで絞り込み、連番順に前のページを取得する。操作履歴の閲覧や対象セリフへの移動は編集操作を行わない |
| `POST /projects/{project_id}/exports/audio` | 採用音声を書き出す。対応版では要求に応じて採用テイクの ID と出力ファイルの SHA-256 を含む照合情報を返す |

制作用 MCP は、見積もりの内容をクライアントの確認フォームに表示し、本人の許可を受けてから実行する。CLI や全機能 MCP のプレビュートークンは、同じ条件で実行されることの照合に使う。MCP・CLI で公開する操作と利用条件は各ガイドに記載する。

## 7. 画面

- React と TypeScript。画面の状態は、サーバーのデータ（API の結果を覚えておく層）と、画面だけの状態（選んでいるセリフ、開いているメニュー、幅）に分ける。
- 画面の部品は、見本（`v5-design\mockups\`）の HTML と CSS を元にする。メニューは popover と focusgroup、確認画面は `<dialog>`、説明の「?」は `popover="hint"` と `interestfor`、伸びる入力欄は `field-sizing: content`（見本で使った作り。Modern Web Guidance に沿う）。
- 対象のブラウザーは、アプリモードで使う Edge と Chrome の最新版。Firefox・Safari は対象外（決定 26-1）だが、普通のブラウザーでも開ける作りにしておく。
- 色は `light-dark()` で明るい・暗いの両方を持つ（決定 25-21）。
- 長い一覧（セリフ、テイク）は、見えている所だけを描く。
- 翻訳ファイルは `ja`・`en`。日英の画面操作と表示名は [日英の使い方](ja/USER_GUIDE.md)に合わせ、翻訳テストで確認する。

---

## 8. 安全

- `127.0.0.1` だけで待ち受け、`Host` と `Origin` を確かめる（よそのページから API を呼ばれないように）。
- パスは、データフォルダの中か、利用者が選んだ場所か、を必ず確かめる。`..`、Windows の予約名、長すぎるパスを拒む。ZIP の展開では Zip Slip を防ぐ。
- 外部のプログラム（ワーカー、エクスプローラー、FFmpeg）は `shell=False` の引数のリストで動かす。
- Google の OAuth のトークンは、データフォルダの `secrets\` に置き、ログと診断情報に出さない。権限は、書き戻しがオフの時は読み取りだけ（決定 3-2a）。
- 元の台本に書く文字が `=`、`+`、`-`、`@` で始まる時は、数式として解釈されないように書く（Google は値の種類を指定し、Excel は文字列として書く）。

---

## 9. 試験

| 種類 | 中身 |
|---|---|
| バックエンド（pytest） | 決まり（`domain/`）の単体試験、API の試験（偽の推論）、同期の試験（試験用の CSV・xlsx・ods と、Google は偽の応答）、データの作りの更新の試験 |
| 画面（Vitest） | 主な部品と操作 |
| 実機（`-m gpu`） | v5 での生成（段階2、4、7）。自動試験とは分けて報告する |
| 実際の表 | 作者の試験用の Google スプレッドシートと Excel のファイル（段階3、4、7） |
