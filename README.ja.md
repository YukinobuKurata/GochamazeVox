[English](README.md) | **日本語**

# GochamazeVox（ごちゃまぜボックス）

<p align="center">
  <img src="docs/images/hero-banner.jpg" alt="GochamazeVox — Character Voices for the Stories You Tell" width="100%" />
</p>

GochamazeVox（ごちゃまぜボックス）は、[**Irodori-TTS**](https://github.com/Aratako/Irodori-TTS) を使って、解説動画や音声素材ライブラリ向けのキャラクター読み上げ音声を **一括生成・管理・試聴・比較・リテイク・音声加工・採用・エクスポート** するための Windows 11 向けローカル Web アプリケーションです。

すでにお持ちの `Irodori-TTS` 環境を一切改造せずに読み取り専用で再利用し、ソースコードとユーザーデータ（データベース・生成音声・設定・ログ）を分離して安全に運用できる設計になっています。

> [!NOTE]
> **パソコン操作や IT の専門用語にあまり詳しくない方へ**  
> まずはやさしい言葉で手順をまとめた **[はじめてガイド（docs/ja/GETTING_STARTED.md）](docs/ja/GETTING_STARTED.md)** をご覧ください。ダウンロードからダブルクリックでの起動、キャラクター登録、音声生成、書き出しまでを順番にご案内しています。
>
> **英語／日本語 UI 切替に対応しています**：初回アクセス時はブラウザ言語から自動判定し、画面右上の **`JA / EN`** ボタン（または「設定・診断」タブ）からいつでも切り替えられます。

---

https://github.com/user-attachments/assets/53c157fb-74f6-4931-8608-18f6dc935795

<p align="center">約1分の紹介動画（声はすべて GochamazeVox で生成）｜<a href="https://www.youtube.com/watch?v=b0We6P-fTb8">YouTube</a></p>

---

## 使い方の例

キャラクターごとに声を作って、物語をしゃべらせる使い道の例です。

https://github.com/user-attachments/assets/f1d4d0b0-82ca-4ee1-9018-dc8ad40450a2

<p align="center">使い方の例（声はすべて GochamazeVox で生成）｜<a href="https://www.youtube.com/watch?v=0PuhykBU84U">YouTube</a></p>

読み間違いを、字幕はそのままに辞書で直す使い方の例です。

https://github.com/user-attachments/assets/b69cd70d-95f3-4a69-82af-780f10f8cc27

<p align="center">使い方の例（声はすべて GochamazeVox で生成）｜<a href="https://www.youtube.com/watch?v=PnP5_04TuH8">YouTube</a></p>

穿山うき、餅草かさね、苔椿あかりが、能舞台の背景に老松が描かれた「鏡板」について話す動画です。

https://github.com/user-attachments/assets/36951986-8397-4987-8f43-dfca91b683da

<p align="center">使い方の例（キャラクターの声は GochamazeVox で生成）｜<a href="https://www.youtube.com/watch?v=cePBa1-XAPc">YouTube</a></p>

---

## 目次

- [使い方の例](#使い方の例)
- [どんな悩みを解決するツールですか？](#どんな悩みを解決するツールですか)
- [スクリーンショット](#スクリーンショット)
- [サンプル音声](#サンプル音声)
- [主な特徴](#主な特徴)
- [動作要件](#動作要件)
- [はじめかた（ダウンロード・セットアップ・起動・停止）](#はじめかたダウンロードセットアップ起動停止)
- [ディレクトリ構成](#ディレクトリ構成)
- [ドキュメント案内（3 層構成）](#ドキュメント案内3-層構成)
- [アーキテクチャ概要](#アーキテクチャ概要)
- [開発・テストコマンド](#開発テストコマンド)
- [謝辞・ライセンス・免責事項](#謝辞ライセンス免責事項)
- [サポート・Issue / PR について](#サポートissue--pr-について)

---

## どんな悩みを解決するツールですか？

Irodori-TTS を使って動画のナレーションやキャラクター掛け合い音声、音声素材ライブラリをたくさん作ろうとすると、1 本ずつの手作業では次のような手間がかかります。

- 何十行・何百行ものセリフを複数キャラクター分まとめて管理するのが大変
- どの Take（生成結果）を採用したか、どんな Seed やプロンプト・LoRA で作ったかが分からなくなる
- 漢字の読み間違いを直したいけれど、字幕用の本文までは書き換えたくない
- 生成した音声のスピードや音量を調整したいが、元の音声ファイルは劣化・上書きしたくない
- 動画編集ソフトへ渡すために、分かりやすいファイル名と一覧表（CSV / JSON）付きで一括書き出ししたい

**GochamazeVox** は、こうした作業をすべてご自身の Windows PC 内のブラウザ画面だけで完結できるローカル制作ツールです。

---

## スクリーンショット

[![セリフ一覧と右側の Take 確認パネル、下部の波形プレイヤー](docs/images/workspace-list-ja.png)](docs/images/workspace-list-ja.png)

<details open>
<summary>ほかの5画面を見る</summary>

<table>
  <tr>
    <td width="50%"><strong>キャラクター別マトリックス</strong><br><a href="docs/images/workspace-matrix-ja.png"><img src="docs/images/workspace-matrix-ja.png" alt="キャラクターごとのセリフ割り当てと生成・採用状況"></a></td>
    <td width="50%"><strong>クイック生成</strong><br><a href="docs/images/quick-generation-light-ja.png"><img src="docs/images/quick-generation-light-ja.png" alt="生成した音声を再生できるクイック生成画面（ライトモード）"></a></td>
  </tr>
  <tr>
    <td><strong>キャラクター・プリセット</strong><br><a href="docs/images/presets-ja.png"><img src="docs/images/presets-ja.png" alt="キャラクター一覧、プリセット設定、試し読みベンチ"></a></td>
    <td><strong>読み上げ辞書</strong><br><a href="docs/images/dictionary-light-ja.png"><img src="docs/images/dictionary-light-ja.png" alt="3件の変換箇所を強調した読み上げ辞書のプレビュー（ライトモード）"></a></td>
  </tr>
  <tr>
    <td><strong>複数 Take の並列比較</strong><br><a href="docs/images/compare-modal-ja.png"><img src="docs/images/compare-modal-ja.png" alt="2つの Take の波形、品質評価、採用状態を並べた比較画面"></a></td>
    <td></td>
  </tr>
</table>

</details>

---

## サンプル音声

> クリックするとその場で再生できます。必要に応じてプレイヤーのミュートを解除してお聴きください。

### 1. プリセット不要・公式絵文字 ＆ Caption による 5 パターン

キャラクタープリセットを登録せず、`text` と `caption` だけを指定して生成したサンプルです。

<table>
  <thead>
    <tr>
      <th>サンプル音声（クリックで再生）</th>
      <th>シーン ＆ プロンプト（<code>text</code> / <code>caption</code>）</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="260"><video src="https://github.com/user-attachments/assets/41d45f6a-3841-4838-9d07-7836291a0622" controls></video></td>
      <td>
        <strong>01. 掛け合い動画・リアクション（明るく元気な若い女性）</strong><br><br>
        <strong>text:</strong> 😲 えっ、これだけのセリフをボタン一つでまとめて生成できるの！？🤔 でも、漢字の読み間違いとか大丈夫なのかな……😆 あっ、辞書機能で一発で直せるんだ！すごいね！<br><br>
        <strong>caption:</strong> 明るく元気な若い女性の声。高めでハリのある可愛らしい声質。感情の起伏が豊かで、自然な会話テンポのいきいきとした話し方。
      </td>
    </tr>
    <tr>
      <td width="260"><video src="https://github.com/user-attachments/assets/28c9d9d8-761c-42e3-aff6-64a133cf2bb8" controls></video></td>
      <td>
        <strong>02. シチュエーションボイス・囁き演出（柔らかく艶のある女性）</strong><br><br>
        <strong>text:</strong> 😮‍💨 ふぅ……今日も一日、本当におつかれさま。👂 ねぇ、ここだけの秘密なんだけど……🫶 あなたが頑張ってるの、ちゃんと見てたよ。🤭 ふふっ、少しは元気出た？<br><br>
        <strong>caption:</strong> 柔らかく艶のある女性の声。息成分を多く含んだ穏やかな低めの中音域。距離感が近く、優しく包み込むような落ち着いた話し方。
      </td>
    </tr>
    <tr>
      <td width="260"><video src="https://github.com/user-attachments/assets/8a06d677-2813-4720-9666-91f693d438ff" controls></video></td>
      <td>
        <strong>03. 解説動画・ナレーション（落ち着いた大人の女性）</strong><br><br>
        <strong>text:</strong> 📖 こんにちは。今日は、たくさんのセリフをまとめて管理できる音声制作ツールをご紹介します。⏸️ 😊 ちょっとした絵文字を入れるだけで、声の表情もぐっと豊かになるんですよ。<br><br>
        <strong>caption:</strong> 落ち着いた大人の女性の声。明瞭で聞き取りやすい中音域。知的で丁寧なナレーション調で、後半は親しみやすく柔らかいトーン。静かなスタジオ録音。
      </td>
    </tr>
    <tr>
      <td width="260"><video src="https://github.com/user-attachments/assets/f730fd9d-02fe-4a73-91a8-a04fc7852c23" controls></video></td>
      <td>
        <strong>04. ドラマ・緊迫シーン（電話越し・焦る若手男性）</strong><br><br>
        <strong>text:</strong> 📞 もしもし、聞こえますか！？😰 すみません、予定より到着が早まりそうで……！⏩ 今すぐ資料と機材の準備をお願いします、あと三分で着きます！💥 急いで！<br><br>
        <strong>caption:</strong> 若手の男性の声。少し高めではっきりした声質。切羽詰まった緊迫感のある演技で、息せき切った焦りと勢いのある話し方。
      </td>
    </tr>
    <tr>
      <td width="260"><video src="https://github.com/user-attachments/assets/a2585025-d55d-4030-bc8b-f5bd1b498958" controls></video></td>
      <td>
        <strong>05. ゲーム・映画予告風ナレーション（重厚な低音の渋い大人の男性）</strong><br><br>
        <strong>text:</strong> 📢 🐢 永い眠りから、ついに目覚めの時が来た。⏸️ 💪 さあ、新たな物語の扉を――今、その手で開くのだ！<br><br>
        <strong>caption:</strong> 深く響く低音の渋い大人の男性の声。威厳と重厚感のある落ち着いた声質。映画の予告編やファンタジーゲームのナレーションのような、堂々として力強い語り口。
      </td>
    </tr>
  </tbody>
</table>

### 2. オリジナルキャラクターのプリセット活用例（3 キャラクター）

Irodori-TTS の VoiceDesign 由来で作成したオリジナルキャラクター 3 人のプリセットを GochamazeVox に登録し、セリフを生成した活用例です。

<table>
  <thead>
    <tr>
      <th>サンプル音声（クリックで再生）</th>
      <th>キャラクター ＆ セリフ（<code>text</code>）</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="260"><video src="https://github.com/user-attachments/assets/dc6294e7-0f7c-4cba-93fe-8f01c304ccc4" controls></video></td>
      <td>
        <strong>穿山うき（Uki Ugayama）</strong><br><br>
        <strong>text:</strong> 😲 わっ、見て見て！こんなにいろんな表現ができるんだね！⏩ しかも絵文字ひとつで話し方まで一気に変えられるなんてすごすぎるよ！😆 これ、楽しくてずっと遊んじゃいそうだよ！
      </td>
    </tr>
    <tr>
      <td width="260"><video src="https://github.com/user-attachments/assets/4c7d4140-f441-499d-8c0c-e3348e0e815e" controls></video></td>
      <td>
        <strong>餅草かさね（Kasane Mochigusa）</strong><br><br>
        <strong>text:</strong> 🤔 あれ、この設定を少し変えるだけで、声の雰囲気がぜんぜん違うんだね？😎 なるほど、コツがわかってきたよ！これなら思い通りの声がつくれるね！💥 よし、この調子でどんどん試してみよう！すごく面白いんだよ！
      </td>
    </tr>
    <tr>
      <td width="260"><video src="https://github.com/user-attachments/assets/9b93e2bb-777b-459b-90bb-889291d30167" controls></video></td>
      <td>
        <strong>苔椿あかり（Akari Koketsubaki）</strong><br><br>
        <strong>text:</strong> 🤔 んー、次はどんな声にしようかな？🫣 えへへ、なんだか少し照れちゃうけど、こういうのもいい感じだね！💪 よーし、気合いはバッチリ！これからもっとワクワクする時間のはじまりだよ！
      </td>
    </tr>
  </tbody>
</table>

---

## 主な特徴

### 1. 既存の Irodori-TTS 環境を無改造・安全に再利用できます
- アプリ本体の Python 3.12 環境と、既存の `Irodori-TTS` `.venv`（Python 3.10 + PyTorch CUDA）を別プロセスで分離しています。
- 常駐ローカル推論ワーカーが既存 `.venv` の `InferenceRuntime` を VRAM 常駐で呼び出すため、毎回モデルを読み込み直す待ち時間を抑えて高速に連続生成できます。
- ベースモデル切替（`v4.1-Small` / `v4-Large` / `v4.1-Anime` / INT8 など）、動的 LoRA、Speaker Inversion（`.speaker.safetensors`）、Reference Latent、複数参照音声、Caption に対応しています。
- 起動時の機能プローブにより未対応機能を自動検知し、画面上で理由を明示して安全に制御します。

### 2. 2 つの利用モードと「一覧／マトリックス」ビュー
- **動画台本モード** と **セリフ素材・音声素材ライブラリモード** の両方を共通のデータ構造で扱えるほか、キャラクタープリセット不要で `text`（＋任意 `caption`）から生成できる **「キャラクター指定なし」枠** およびトップバーの単発 **「クイック生成」**（専用フォルダ保存・エクスプローラー表示・プロジェクト Take／参照音声キャラへの昇格対応）を備えています。
- 1 つのセリフに複数キャラクターを割り当てられる多対多（M:N）管理に対応しており、**一覧ビュー** と **キャラクター別マトリックスビュー** を 1 クリックで切り替えられます。
- マトリックス画面では行＝セリフ・列＝キャラクター（固定ヘッダー付き）で生成状態・採用状態・Take 数を一覧でき、未割当セルの 1 クリック割当や行／列単位の一括選択・キャラ別件数集計に対応しています。
- カテゴリー絞り込み・一括リネーム／統合、キャラクターのドラッグ＆ドロップ並び替え、大量行（500〜1,000 行以上）向けの軽量仮想スクロールにも対応しています。

### 3. 共通台本インポート＆CSV エクスポート（CSV / TSV / Google Sheets 連携）
- **CSV（UTF-8 / BOM / CP932 自動判定）・TSV コピペ・Google Sheets（読み取り専用 OAuth2）** を共通の 3 ステップウィザードで取り込めます。
- 横持ち（Wide）・縦持ち（Long）の双方向フォーマット、柔軟な列マッピング＆プリセット保存、重複 ID ポリシー（スキップ／既存 Take 保持の上書き更新／新規追加）、数値 ID の 4 桁ゼロ埋め統一（`0001` 形式）に対応しています。
- Google Sheets 連携は `spreadsheets.readonly` スコープのみを使用し、認証情報（`client_secret.json` / `token.json`）は Git 管理外の `user-data/config/google_oauth/` に隔離保存します（[セットアップ手順](docs/ja/GOOGLE_SHEETS_SETUP.md)）。
- 編集後の台本は横持ち／縦持ち CSV として書き出しでき、完了通知から Windows エクスプローラーで保存先フォルダを直接開けます。

### 4. 6 段階の設定継承と排他バリデーション
- アプリ既定 → プロジェクト → キャラクタープリセット → セリフ → 個別割当 → 実行時指定の 6 段階で生成条件を継承・解決します。
- Caption の 5 モード（結合・上書きなど）や、話者指定方式・`seconds` などの排他パラメーターを事前検証し、送信前に「実効生成条件」を確認できます。

### 5. 非破壊の Take 管理・並列比較・FFmpeg 音声加工・採用音声一括エクスポート
- 生成された音声（Take）は連番でアトミック保存され、上書きや自動削除は一切行いません。各 Take には生成時のパラメーター・辞書適用結果のスナップショットが不変保存されます。
- 生成時の **目標音声長（`seconds`）モード** に加え、**FFmpeg による非破壊統合音声加工（`AudioVariant`）**（話速 `atempo`・ゲイン dB・ラウドネス正規化 LUFS・前後無音トリム／余白・サンプリングレート変換）に対応しており、元 Take との A/B 比較試聴や一括加工が可能です。
- 波形表示付きの下部試聴ドック、複数候補の並列比較＆品質評価モーダル（`C` キー）、品質タグ付与、採用音声の選択、プロジェクト複製／JSON 入出力に対応しています。
- **採用音声の一括エクスポート** では、カスタマイズ可能なファイル命名規則（`{YYMMDD}`・`{order}`・`{line_id}`・`{character}`・`{Speaker Inversion}`・`{LoRA}`・`{variant}`・`{target_seconds}`・`{text:N}` など）で元 Take を非破壊コピーし、ルビ除去済み字幕や実測音声長を含む `manifest.csv`（UTF-8 BOM 付き）と `manifest.json` のうち、選択した形式を生成します。既定では両方が有効です。

### 6. 永続化生成キューと異常終了復旧
- バックグラウンドの単一ワーカーがキューを順次処理し、一時停止・再開・取消・再試行・優先度制御・モデル/LoRA グルーピング生成に対応しています。
- 異常終了しても次回起動時に未完了ジョブを `interrupted` として自動復旧し、1 件の失敗で全体が止まらない構成です。

### 7. TTS 非依存の複数ユーザー辞書・ルビ記法・影響範囲差分検出・公式絵文字パレット
- 字幕用テキスト（`text`）や元テキスト（`original_text`）を書き換えず、音声生成時の読み上げ用テキストのみを安全に変換します。
- 決定的な最長一致・非連鎖置換エンジン、インラインルビ記法（`|赤い花《レッドフラワー》`）、公式 45 種の Irodori-TTS スタイル絵文字パレットに対応しています。
- **複数辞書管理＆6 段階優先順位**（セリフ×キャラ固有上書き ＞ セリフ共通上書き ＞ プロジェクト専用辞書 ＞ キャラ専用辞書 ＞ 分野別辞書 ＞ 共通辞書）に対応し、重複・競合検出、特定項目の個別除外、試聴画面からの辞書登録＆即リテイクが行えます。
- **辞書変更時の影響範囲差分検出** により、実際の読み上げ文（`resolved_tts_text`）が変化した生成済み音声だけを抽出して再生成または「確認済み・現採用維持」を選択できます。

### 8. ローカル完結のプライバシー・セキュリティ設計とバックアップ
- バックエンドは `127.0.0.1` のみにバインドし、許可された `Host` / `Origin` 以外のアクセスを拒否します（DNS リバインディング / CSRF 対策）。
- ファイル選択・音声配信は許可ルート配下に限定し、パストラバーサルや Windows 予約名を検証します。
- SQLite Online Backup API による全体／プロジェクト単位の ZIP バックアップ＆ドライラン検証付き復元、日次自動バックアップ、ワンクリック環境診断を備えています。
- **英語／日本語 UI 切替**（ブラウザ言語自動判定・トップバー `JA / EN` ボタン・タブ間自動同期・バックエンド `Accept-Language` 連動）と、ライト／ダーク両モード（オレンジ系テーマ）に対応しています。

### 9. AI エージェント連携インターフェース（CLI / stdio MCP サーバー / Agent Skill）
- 既存ローカル REST API の上に、GUI ダイアログ系 API を除外して **主要 13 機能**（稼働確認・環境診断・キャラ一覧・クイック生成・プロジェクト＆セリフ登録・生成＆個別完了待ち・Take 確認＆採用・採用音声書き出し・辞書プレビュー＆単語登録）へ絞った薄い連携層（`backend/app/agent/`）を同梱しています。
- 追加依存ゼロの **非対話 JSON CLI（`gochamazevox-cli`）**、**stdio MCP サーバー（`gochamazevox-mcp`、`uv sync --extra mcp`）**、およびそのまま導入できる **公式 Agent Skill（[`skills/gochamazevox/SKILL.md`](skills/gochamazevox/SKILL.md)）** を提供しています。

---

## 動作要件

- Windows 11 と、初回セットアップ用のインターネット接続
- 音声生成には CUDA 対応の NVIDIA GPU と、動作する既存の Irodori-TTS 環境（`.venv` とモデル）が必要です。
- **GochamazeVox 0.8.x が対応しているのは Irodori-TTS の v4 系（v4 / v4.1 / v4-Large）だけです。** 公式の Irodori-TTS は、2026-12-08 から `main` ブランチが v5 専用（Python 3.12 以上・推論 API が別物）になり、v4.1 のモデルは読み込めません。**GochamazeVox につないでいる Irodori-TTS のフォルダでは、`git pull` や `uv sync` を実行しないでください。** v4 の環境を新しく作るときは、公式の `v4` タグを使います。詳しくは [トラブルシューティング](docs/ja/TROUBLESHOOTING.md#irodori-tts-を-v5-に更新したら生成できなくなった) を参照してください。
- FFmpeg は話速・音量などの加工用です。セットアップ時に WinGet で導入を試みます。

---

## はじめかた（ダウンロード・セットアップ・起動・停止）

1. 公式の [GitHub Releases](https://github.com/YukinobuKurata/GochamazeVox/releases) を開き、**Assets** から **GochamazeVox-…-win11.zip** をダウンロードします。
2. ZIP を右クリックして **すべて展開** を選び、展開先に `C:\Tools\GochamazeVox` など、OneDrive の外の短いパスを指定します。展開後に `start.bat` が入っているフォルダーを開きます。
3. `start.bat` をダブルクリックします。使用中は黒いウィンドウを開いたままにしてください。初回は Python 3.12 の準備に数分かかることがあります。配布版の画面は Node.js や pnpm の導入なしで使えます。

Edge または Chrome があれば、`http://127.0.0.1:8765` がアプリ用のウィンドウで開きます。通常のブラウザータブで開くには、`scripts\start_browser.bat` をダブルクリックするか、PowerShell で `.\start.bat -Browser` を実行します。終了や環境確認には同じフォルダーの `stop.bat` や `diagnose.bat` を使えます。

「Windows によって PC が保護されました」と表示されたら、公式 Releases から取得した ZIP であることを確認し、選択できる場合は **詳細情報 → 実行** を押します。展開前に ZIP を右クリックし、**プロパティ → 全般 → ブロックの解除（または許可する）→ 適用** を選ぶ方法もあります。

初めて音声を作るときは「設定・診断」で既存の Irodori-TTS フォルダーと Python を指定してください。手順は [はじめてガイド](docs/ja/GETTING_STARTED.md) にあります。

更新するときはアプリを停止し、旧アプリのフォルダーを退避してから、同じ親フォルダー・同じ名前の場所に新しい ZIP を展開します。台本・音声・設定が入った隣の `../user-data/` は元の場所に残るので、新しい配布版から引き続き使えます。詳しくは [保守・運用ガイド](docs/ja/MAINTENANCE.md) を参照してください。

### 開発者向け

Git でソースをクローンし、Node.js 22 以上と Corepack を用意します。WinGet が使えない場合は [uv の公式手順](https://docs.astral.sh/uv/getting-started/installation/)で uv を導入してください。`.\scripts\setup.ps1 -Dev` で開発用依存関係を導入して画面をビルドし、`.\start.bat` で起動します。

---

## ディレクトリ構成

```text
<親フォルダ>/
├── GochamazeVox/          # ソースコード（Git リポジトリ。worktree 構成では main/）
│   ├── backend/
│   │   ├── app/           # FastAPI + SQLite + ドメインサービス（Python 3.12 / uv）
│   │   └── worker/        # 既存 Irodori-TTS .venv 上で稼働する常駐推論ワーカー
│   ├── frontend/          # React + TypeScript + Vite（pnpm）
│   ├── scripts/           # Windows 向けセットアップ・起動・停止・診断・検証スクリプト
│   ├── skills/            # AI エージェント向け公式 Skill（skills/gochamazevox/SKILL.md）
│   ├── tests/             # GPU 不要の自動テスト & 実機 GPU テスト（pytest）
│   ├── docs/              # 英語ドキュメント（日本語版は docs/ja/ 配下）
│   ├── LICENSE            # MIT ライセンス
│   ├── README.md          # 英語版 README（デフォルト）
│   ├── README.ja.md       # 日本語版 README
│   ├── CHANGELOG.md       # 変更履歴（英語）
│   └── CHANGELOG.ja.md    # 変更履歴（日本語）
└── user-data/             # Git 管理外に自動作成されるユーザーデータ領域（DB・音声・設定・ログ）
```

---

## ドキュメント案内（3 層構成）

### はじめての方へ（やさしいステップガイド）
- **[はじめてガイド](docs/ja/GETTING_STARTED.md)**（[English](docs/GETTING_STARTED.md)） — パソコン操作や IT 用語に不慣れな方向けに、導入から最初の音声書き出しまでを丁寧に説明しています。

### 詳しい操作マニュアル・運用ガイド
- **[ユーザーガイド（全機能マニュアル）](docs/ja/USER_GUIDE.md)**（[English](docs/USER_GUIDE.md)）
- **[インポート・エクスポート・バックアップ仕様](docs/ja/IMPORT_EXPORT.md)**（[English](docs/IMPORT_EXPORT.md)）
- **[ユーザー辞書・読み制御仕様](docs/ja/DICTIONARY.md)**（[English](docs/DICTIONARY.md)）
- **[Google スプレッドシート連携セットアップ手順](docs/ja/GOOGLE_SHEETS_SETUP.md)**（[English](docs/GOOGLE_SHEETS_SETUP.md)）
- **[保守・運用ガイド](docs/ja/MAINTENANCE.md)**（[English](docs/MAINTENANCE.md)）
- **[トラブルシューティング](docs/ja/TROUBLESHOOTING.md)**（[English](docs/TROUBLESHOOTING.md)）

### 技術仕様・開発者向けドキュメント
- **[ローカル REST API・CLI ＆ MCP 仕様書](docs/ja/API.md)**（[English](docs/API.md)）
- **[AI エージェント向け公式 Skill（`SKILL.md`）](skills/gochamazevox/SKILL.md)**
- **[アーキテクチャ設計](docs/ja/ARCHITECTURE.md)**（[English](docs/ARCHITECTURE.md)）
- **[データベース設計](docs/ja/DATA_SCHEMA.md)**（[English](docs/DATA_SCHEMA.md)）
- **[Irodori-TTS 連携仕様・実機検証結果](docs/ja/IRODORI_INTEGRATION.md)**（[English](docs/IRODORI_INTEGRATION.md)）
- **[テスト・検証ガイド](docs/ja/TESTING.md)**（[English](docs/TESTING.md)）
- **[変更履歴（CHANGELOG）](CHANGELOG.ja.md)**（[English](CHANGELOG.md)）

---

## アーキテクチャ概要

- **Frontend**：React 19 + TypeScript + Vite（`pnpm`）。バックエンドとは REST API（`/api/v1/*`）および SSE（`/api/v1/events`）で通信します。
- **Backend**：FastAPI + SQLite（WAL モード／前方互換マイグレーション）。主要操作をローカル REST API として提供しており、CLI / MCP / AI エージェント連携にも活用できます。
- **TTS Engine Adapter Layer**：
  - `LocalIrodoriWorkerAdapter`（既定）：`backend/worker/irodori_worker.py` を既存 `Irodori-TTS` `.venv` 上で常駐サブプロセス起動し、JSON Lines（標準入出力パイプ）で通信します。
  - `MockTTSEngineAdapter`（テスト専用）：GPU 不要の自動テスト用テストダブルです。

---

## 開発・テストコマンド

```powershell
# バックエンド（Lint ＆ GPU 不要の自動テスト）
cd backend
uv run ruff check app worker ../tests
uv run pytest -v -m "not gpu"

# フロントエンド（型チェック・単体テスト・本番ビルド）
cd ..
corepack pnpm typecheck:frontend
corepack pnpm test:frontend
corepack pnpm build:frontend
```

実機 GPU 結合テストの実行方法は [テスト・検証ガイド](docs/ja/TESTING.md) をご覧ください。

---

## 謝辞・ライセンス・免責事項

- **ライセンス**：GochamazeVox のソースコードは **[MIT ライセンス](LICENSE)**（`Copyright (c) 2026 Yukinobu Kurata`）のもとで公開しています。
- **非公式サードパーティ製ツールであることと謝辞**：
  - 本ツールは [**Aratako/Irodori-TTS**](https://github.com/Aratako/Irodori-TTS)（MIT License, `Copyright (c) 2026 Aratako`）向けの**非公式サードパーティ製ツール**です。素晴らしい音声合成モデルと基盤を公開してくださった作者様およびコミュニティの皆様に感謝いたします。
  - `backend/app/core/config.py` に収録している公式スタイル絵文字 45 種リスト（`IRODORI_STYLE_EMOJIS`）は、`Aratako/Irodori-TTS`（MIT License）の `gradio_emoji_palette.py` を参照しています。
- **モデル・音声素材の権利に関する免責事項**：
  - MIT ライセンスが適用されるのは **GochamazeVox のソースコード部分のみ** です。
  - 学習済み TTS モデル、LoRA、Speaker Inversion、参照音声、および生成された音声の権利・利用規約については、それぞれの配布元の規約に従って利用者ご自身の責任でご確認ください。
- **オリジナルキャラクター・イラスト・サンプル音声の権利について（MIT ライセンス適用対象外）**：
  - バナー画像・Social Preview・スクリーンショット・デモ用イメージ画像・サンプル音声に含まれるオリジナルキャラクター（**穿山うき / Uki Ugayama**、**餅草かさね / Kasane Mochigusa**、**苔椿あかり / Akari Koketsubaki**）の名称・イラスト・音声の権利は作者（`Copyright (c) 2026 Yukinobu Kurata`, **All Rights Reserved**）に帰属し、**MIT ライセンスの適用対象外** です。
  - これらのキャラクターイラストやサンプル音声の無断転載・再配布・音声学習やボイスクローンへの利用はご遠慮ください。

---

## サポート・Issue / PR について

- GochamazeVox は**個人開発のオープンソースソフトウェア**です。
- 不具合のご報告や機能のご要望は **GitHub Issues** からお気軽にお寄せください。ただし、返信や修正の対応は作者のペースで不定期に行いますので、あらかじめご了承ください。
- **Pull Request（PR）について**：普段の開発は非公開リポジトリで進めてリリースごとに公開する運用をとっているため、原則として外部からの直接の PR は想定していません。コード変更をご提案いただける場合は、事前に Issue でご相談いただけますと幸いです。
