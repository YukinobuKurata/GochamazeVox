**日本語** | [English](README.en.md)

# GochamazeVox（ごちゃまぜボックス）

<p align="center">
  <img src="docs/images/hero-banner.jpg" alt="GochamazeVox — Character Voices for the Stories You Tell" width="100%" />
</p>

**▼ 紹介動画「選んだ声で、物語が飛び立つ」**（[YouTubeで見る](https://www.youtube.com/watch?v=v6DBERUs86c)）

https://github.com/user-attachments/assets/fd38cd5b-d0e4-43e8-a822-eecd7954b60d

**▼ 紹介動画「声がそろえば、幕が上がる」**（[YouTubeで見る](https://www.youtube.com/watch?v=a9RUDLn-vVo)）

https://github.com/user-attachments/assets/dc353c41-a7da-4acc-9708-a00068c853c9

**▼ 紹介動画「声の表情は、星の数ほど」**（[YouTubeで見る](https://www.youtube.com/watch?v=Pqm1z0otq4g)）

https://github.com/user-attachments/assets/9f270d4f-8847-4dca-964c-68d158fa9a14

**▼ 紹介動画「その駅、なんて読む？」ルビと辞書で読み方を指定する**（[YouTubeで見る](https://www.youtube.com/watch?v=H03_h1NZexI)）

https://github.com/user-attachments/assets/cbfa1b5c-e0d4-44bf-a9dc-f4c3f00dfb3a

**▼ 紹介動画 操作説明（v0.9.0 の画面）**（[YouTubeで見る](https://www.youtube.com/watch?v=3P_GU3nJmn0)）

https://github.com/user-attachments/assets/66c8a49c-3c0d-489f-98f6-3fd109f1fc7b

GochamazeVox（ごちゃまぜボックス）は、物語や、会話劇、アニメ、ドラマなどの台本から、キャラクターのセリフの読み上げ音声や、ナレーションの音声を、一括生成できるアプリです。

登場人物ごとに声を登録したり、演技や、話速を変えて生成した複数の音声を聞き比べたり、5つ星評価での採用選定、台本の Google スプレッドシート・Excel・CSV との連携、ルビ・読み方辞書、音声（WAV・MP3）と字幕（SRT）の書き出し、MCP による AI エージェントとの連携、Google Colab での音声生成にも対応しています。台本と音声はプロジェクトごとに管理できます。

Windows 11 向けアプリです。音声の生成には、音声合成AIモデルの [Irodori-TTS](https://github.com/Aratako/Irodori-TTS) v5 を使います。

> [!IMPORTANT]
> **GochamazeVox バージョン 0.12 は、Irodori-TTS v5 専用です。** バージョン 0.8 を更新したものではなく、別のアプリです。0.8 を使っている方は、展開する前に「[バージョン 0.8 を使っている方へ](docs/ja/FOR_V08_USERS.md)」を読んでください。

**v0.12.0 では、同じセリフを話速や演技を変えて聞き比べられます。**

- **画面だけで使う方**は[導入手順](docs/ja/EASY_GUIDE.md)に沿って通常版を設定し、台本を取り込んで生成・試聴・採用します。AI 連携は任意です。
- **AI に依頼する方**は[制作用 MCP](docs/ja/MCP.md)と[Agent Skill](docs/ja/AGENT_SKILL.md)を設定します。「ID A を普通の速さで穏やかに2本、少し速く明るく1本追加して」のように頼み、確認画面で条件と合計を確認します。[PDD 4ステップ](docs/ja/PDD4.md)は別途準備が必要です。

> v0.11.x をお使いの方は、[アプリ・MCP・Skill の更新手順](docs/ja/GETTING_STARTED.md#v011x-から更新する)をご覧ください。

> [!WARNING]
> **0.9系・v0.10.xから更新する方へ**
> 設定の「バックアップと復元」で**音声を含む全体バックアップ**を作成してから、[0.9系の更新手順](docs/ja/GETTING_STARTED.md#09系から更新する)または[v0.10.xの更新手順](docs/ja/GETTING_STARTED.md#v010x-から更新する)に進んでください。DB 8 は初回起動時に DB 9 に更新されます。v0.10.x の DB 9 はそのまま使えます。

---

## 画面の例

<p align="center">
  <img src="docs/images/readme-project-ja.png" alt="プロジェクトの画面。左側にセリフの一覧、右上にセリフの詳細、右下に★で評価したテイクの一覧が表示されている" width="100%" />
</p>

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/readme-paste-ja.png" alt="「台本を貼り付け」のウィンドウに、追加する前の3つのセリフが表示されている" width="100%" /><br />
      <strong>台本を貼り付ける</strong><br />
      「話す人の名前：セリフ」の形の文を貼り付けるだけで、セリフを足せます。
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/readme-source-update-ja.png" alt="「元の台本から取り込み」の確認ウィンドウに、新しいセリフ・変わったセリフ・衝突が表示されている" width="100%" /><br />
      <strong>元の台本から取り込む</strong><br />
      Google スプレッドシート・Excel・CSV の台本で変わった所を、一覧で確かめてから取り込めます。
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/readme-speakers-ja.png" alt="話者の画面で、話者グループ「メイン」の3人のうち1人が選ばれている" width="100%" /><br />
      <strong>話者ごとに声を決める</strong><br />
      参照音声グループ・声質・LoRA などで、話者ごとの声を登録します。
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/readme-dictionary-ja.png" alt="辞書の画面に、プロジェクトの辞書に足した2つの項目と、「小径 → こみち」で読みが変わるセリフ（ID 6）が表示されている" width="100%" /><br />
      <strong>読み方を直す</strong><br />
      辞書で言葉の読み方を直すと、読みが変わるセリフが一覧で分かります。
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/readme-generating-ja.png" alt="生成中のプロジェクトの画面に、生成が済んだセリフと待っているセリフが並び、一番下に進み具合が表示されている" width="100%" /><br />
      <strong>まとめて生成する</strong><br />
      複数のセリフをまとめて生成し、1つのセリフにつき何本ものテイクを作れます。進み具合と残りの時間も表示されます。
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/readme-colab-ja.png" alt="「生成する」の右のメニューが開き、生成する場所にこのパソコンと Google Colab が表示されている" width="100%" /><br />
      <strong>Google Colab でも生成できる</strong><br />
      生成する場所を、このパソコンの GPU と Google Colab で切り替えられます。
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/readme-export-ja.png" alt="書き出す前のウィンドウで「採用した音声」が選ばれている" width="100%" /><br />
      <strong>書き出す</strong><br />
      採用したテイクを、ファイル名を付けて書き出します。字幕（SRT）やつないだ音声（WAV）も一緒に作れます。
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/readme-ai-estimate-ja.png" alt="Codex CLI のウィンドウに、プロジェクト「朝の駅・隔離試験」で3つの条件ごとに追加するテイクの本数（3本・4本・3本）と、対象外のセリフとその理由、生成や変更をしていないことが表示されている" width="100%" /><br />
      <strong>AI エージェントに見積もりを頼む</strong><br />
      Codex CLI の画面の例です。Agent Skill の手順に沿って、照会専用の MCP で、追加するテイクの本数を見積もります。
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/readme-ai-confirm-ja.png" alt="Orca の Codex のチャットの一番下に、GochamazeVox の確認フォームが表示されている。接続先 127.0.0.1:18766、操作「音声を生成」、プロジェクト「朝の駅・隔離試験」、台本 ID A に追加1本と書かれ、その下に Yes と No の選択肢がある" width="100%" /><br />
      <strong>AI エージェントの操作は、実行の前に本人が確かめる</strong><br />
      AI エージェント（Orca の Codex）が、MCP を使って音声の生成や書き出しを頼んだ時に出る、確認フォームの例です。接続先・プロジェクト・本数などを、あなたが確かめて許可した時だけ実行されます。
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/readme-activity-ja.png" alt="「操作履歴」のウィンドウに、GUI での評価と採用、MCP と CLI からの生成の依頼と生成が、新しい順に並んでいる" width="100%" /><br />
      <strong>操作履歴で確かめる</strong><br />
      AI や CLI がした操作も、このアプリの「操作履歴」に残ります。「操作元」で、GUI（このアプリの画面）・MCP・CLI を見分けられます。
    </td>
  </tr>
</table>

---

## できること

| 作業の流れ | できること |
|---|---|
| 台本を取り込む | Google スプレッドシート・Excel・CSV のファイルから、または文を貼り付けて、台本を取り込みます。このアプリの中で直した内容は、元の台本に書き戻すことができます |
| 声を決める | 話者ごとに、参照音声（声をまねるための、お手本の録音）・声質（声の特徴の、言葉での指定）・LoRA などを登録します。辞書を使って、言葉の読み方を直すこともできます |
| 音声を作る | 1つのセリフにつき、何本かの音声を作ります（このパソコンの GPU か、Google Colab を使います）。1回の生成で作られた1本の音声のことを、「テイク」と呼びます |
| 選ぶ | 波形を見ながらテイクを聞き比べて、★（星）で評価し、実際に使う1本を「採用」します。操作は、キーボードの Ctrl キー＋Z キーで、元に戻すことができます |
| 書き出す | 採用したテイクを、書き出し用のファイル名を付けて、1つのフォルダに書き出します。すべてのセリフを1つにつないだ音声（WAV）、字幕（SRT）、manifest（CSV・JSON）のファイルも、一緒に書き出せます |
| データを守る | 毎日の自動バックアップ、全体のバックアップと復元、プロジェクトの ZIP での保存ができます |
| AI エージェントと連携する | Codex などの AI エージェントに、台本やテイクの確認と、生成の見積もりを頼めます。本人の確認に対応した AI アプリでは、生成や、採用した音声の書き出しも頼めます。くわしくは、下の「[AI エージェントとの連携](#ai-エージェントとの連携)」をご覧ください |

### AI エージェントとの連携

Codex などの AI エージェントに、話しかけるように、このアプリの作業を頼めます。たとえば「未生成のセリフを各3本にそろえるには、あと何本必要？」と聞くと、AI がこのアプリに問い合わせて答えます。

| 部品 | 役割 | 説明書 |
|---|---|---|
| Agent Skill | AI に接続先の確認や生成本数の見積もり、実行前の確認方法を伝える手順書です。[v0.12.0 の配布ページ](https://github.com/YukinobuKurata/GochamazeVox/releases/tag/v0.12.0)から、アプリとは別に Skill の ZIP と照合用ファイルを入手できます | [Agent Skill の導入](docs/ja/AGENT_SKILL.md) |
| MCP | AI アプリが、起動しているこのアプリにつなぐための仕組みです。照会専用（調べる・見積もるだけ）と、本人の確認付きの制作用を、別々に登録できます | [MCP の使い方](docs/ja/MCP.md) |
| コマンドでの操作（CLI） | コマンドを入力して、照会・見積もり・生成・書き出しを行います | [コマンドでの操作（CLI）](docs/ja/CLI.md) |

制作用の MCP と CLI では、セリフを指定して、そのセリフで採用した音声だけを行ごとの WAV ファイルに書き出せます。

はじめは、Agent Skill と照会専用の MCP の組み合わせから試すことをおすすめします。

CLI では、たとえば次のように、接続先を照合しながら、プロジェクトの一覧を表示したり、生成の本数を見積もったりできます（`PROJECT_ID` は、一覧に表示されるプロジェクトの `id` に置き換えます）。

```powershell
$target = @('--url', 'http://127.0.0.1:8766', '--expect-data-dir', 'C:\Tools\GochamazeVox\user-data')
.\gochamazevox.cmd project list @target --json
.\gochamazevox.cmd generate --project-id PROJECT_ID --filter ungenerated --takes 3 --mode total --dry-run @target --json
```

**AI に作業を頼むときの確認事項**

- 消す・復元する・設定を変えるなど、取り返しのつかない操作は、MCP にも CLI にもありません。AI に任せることはできません。
- 制作用の MCP では、生成や書き出しは、AI アプリに表示される確認フォームで、あなたが内容を確かめて許可した時だけ行われます。
- MCP と CLI では、つなぐ先のポートとデータのフォルダを指定して照合し、違うアプリやデータを操作しないようにします。
- Agent Skill の手順では、テイクの評価（★）と採用は、あなたがこのアプリの画面で行います。
- 「操作履歴」のウィンドウの「操作元」で、GUI（このアプリの画面）・MCP・CLI のどれから操作したかを確かめられます。

確かめた AI アプリと、確かめた範囲は、「[Agent Skill の導入](docs/ja/AGENT_SKILL.md#確認した範囲)」と「[MCP の使い方](docs/ja/MCP.md)」に書いてあります。確認フォームの見え方やボタンの名前は、AI アプリによって違います。

---

## 動作に必要な環境

- Windows 11（64 ビット版）
- NVIDIA の GPU（作者のパソコンの RTX 4090 では、通常版のモデルで生成している間に、約 6 GB の GPU メモリを使いました。省メモリ版のモデルなら、その約半分で済みます）
- Microsoft Edge（マイクロソフト・エッジ）
- ローカル生成には [Microsoft Visual C++ 再頒布可能パッケージ（x64）](https://learn.microsoft.com/ja-jp/cpp/windows/latest-supported-vc-redist) と Irodori-TTS v5 が必要です。モデルはアプリの ZIP に含まれないので、別途ダウンロードしてください。

| モデル | こんなときに | 確認した Irodori-TTS の版 |
|---|---|---|
| [通常版](https://huggingface.co/Aratako/Irodori-TTS-v5-Small)（既定・40ステップ） | 初めて使うときや、声や話し方の指示がどの程度反映されるかを調整したいとき | `8761685` |
| [省メモリ版](https://huggingface.co/Aratako/Irodori-TTS-v5-Small-Quantized)（INT8） | GPU メモリの使用量を抑えたいとき | 通常版と共通 |
| [高速版](docs/ja/PDD4.md)（DeNA PDD・4ステップ） | この PC で複数のテイクを作って聞き比べたいとき | `671c62b`（専用のフォルダと Python が必要） |

モデルの選択は全プロジェクトに共通です。待機中や一時停止中のジョブも含め、すべてのジョブが終わってから切り替えてください。高速版で声が二重に聞こえたり、途中で話し方が変わったりするときは、別のテイクや通常版を試してください。CFG の調整、LoRA、Speaker Inversion、Colab、外部タスク、CLI・直接生成MCPには通常版をお使いください。対応する[制作用MCP](docs/ja/MCP.md)には「PDD版で1本追加」と依頼できます。

通常版では、ご自分の Google アカウントで Google Colab の GPU を使って音声を生成することもできます。

---

## 使い始め方

パソコンにあまり詳しくない方は、**[利用開始の手引き（初心者向け）](docs/ja/EASY_GUIDE.md)** を、上から順番に進めてください。くわしい手順は、**[利用開始の手引き（標準版）](docs/ja/GETTING_STARTED.md)** に書いてあります。

**更新する方**は、音声を含む全体バックアップを作ってから、[0.11 系の手順](docs/ja/GETTING_STARTED.md#v011x-から更新する)、[0.9 系の手順](docs/ja/GETTING_STARTED.md#09系から更新する)または [0.10 系の手順](docs/ja/GETTING_STARTED.md#v010x-から更新する)に進んでください。

1. [v0.12.0 の配布ページ](https://github.com/YukinobuKurata/GochamazeVox/releases/tag/v0.12.0)から、`GochamazeVox-v0.12.0-win11.zip` をダウンロードします。この ZIP は画面をビルド済みで、Node.js を用意せずに起動できます。ZIP を右クリックして「すべて展開」を選び、短いパスの `app` フォルダ（例：`C:\Tools\GochamazeVox\app`）に展開します。台本やテイクは、その隣の `user-data` に保存されます。
2. [初期設定の手順](docs/ja/GETTING_STARTED.md)に沿って、Git、uv、Visual C++ x64、通常版の推論環境、モデル、コーデック、透かし用のデータを用意します。
3. 展開したフォルダの中にある `start.bat` のファイルを、ダブルクリックします。最初の1回だけ、このアプリの準備が自動で行われます。
4. このアプリのウィンドウの上部にある「設定」タブを押し、設定の画面の「Irodori-TTS とモデル」の所で、v5 のフォルダとモデルの場所を入力して、「環境の確認」をします。

このアプリを終了する時は、展開したフォルダの中にある `stop.bat` のファイルを、ダブルクリックします。

---

## Google OAuth クライアントの JSON の作り方

Google スプレッドシートで書いた台本を使う場合は、ご自分の Google Cloud で「OAuth クライアント」を作り、その JSON のファイルを、このアプリに登録します。

1. Google Cloud で、プロジェクトを作ります。
2. Google Sheets API と Google Drive API を、有効にします。
3. 「OAuth 同意画面」を設定して、種類が「デスクトップ アプリ」の OAuth クライアントを作ります。
4. JSON のファイルを保存します。
5. このアプリのウィンドウの上部にある「設定」タブを押し、設定の画面の「Google スプレッドシート」の所にある「JSON ファイルを選ぶ…」ボタンを押して、保存した JSON のファイルを選びます。

くわしい手順は、**[Google スプレッドシートの準備](docs/ja/GOOGLE_SHEETS_SETUP.md)** をご覧ください。

---

## 説明書

| 説明書 | 内容 |
|---|---|
| [利用開始の手引き（初心者向け）](docs/ja/EASY_GUIDE.md) | パソコンにあまり詳しくない方に向けて、準備から、最初の声を作るまでを説明しています |
| [利用開始の手引き（標準版）](docs/ja/GETTING_STARTED.md) | 準備から、最初のプロジェクトを作るまでを、くわしく説明しています |
| [バージョン 0.8 を使っている方へ](docs/ja/FOR_V08_USERS.md) | 0.8 を使い続けながら、Irodori-TTS v5 対応版を別フォルダに導入する方法です |
| [使い方](docs/ja/USER_GUIDE.md) | このアプリのすべての機能を説明しています |
| [困った時](docs/ja/TROUBLESHOOTING.md) | うまく動かない時の、原因と直し方を説明しています |
| [Google スプレッドシートの準備](docs/ja/GOOGLE_SHEETS_SETUP.md) | OAuth クライアントの作り方と、ログインの方法を説明しています |
| [コマンドでの操作（CLI）](docs/ja/CLI.md) | 接続先を確認し、照会・見積もり・生成・書き出しを行います。手順の例は PowerShell で書いています |
| [Agent Skill の導入](docs/ja/AGENT_SKILL.md) | Agent Skill を入れて、Codex などの AI エージェントに、追加するテイクの本数を見積もってもらう方法を説明しています |
| [MCP の使い方](docs/ja/MCP.md) | AI アプリから、このアプリを操作する方法を説明しています |
| [変更履歴](CHANGELOG.ja.md) | バージョンごとの変更点です |

開発者向けの文書：[全体の作り](docs/ARCHITECTURE.md)、[データの作り](docs/DATA_SCHEMA.md)（どちらも日本語です）。

---

## 安全のための仕組み

- このアプリは、このパソコンの中だけ（`127.0.0.1`）で動きます。ほかのパソコンからは、このアプリにつなぐことはできません。
- 生成したテイクや参照音声のファイルは、利用者の操作なしに上書き・移動・削除されることはありません。
- Irodori-TTS v5 のフォルダとモデルは、読むだけで、書き換えることはありません。
- Google のログイン情報は、データのフォルダの中にだけ保存し、ログやバックアップには含めません。

---

## バージョン 0.8 の紹介動画

バージョン 0.8（Irodori-TTS v4 系）の画面で作った紹介動画です。

- [約1分の紹介動画](https://www.youtube.com/watch?v=b0We6P-fTb8)（YouTube）
- [使い方の例 1](https://www.youtube.com/watch?v=0PuhykBU84U)・[使い方の例 2](https://www.youtube.com/watch?v=PnP5_04TuH8)・[使い方の例 3](https://www.youtube.com/watch?v=cePBa1-XAPc)（YouTube）

---

## 謝辞・ライセンス・免責事項

- **ライセンス**：GochamazeVox のソースコードは、[MIT ライセンス](LICENSE)（`Copyright (c) Yukinobu Kurata`）で公開しています。
- **非公式のツールであること**：GochamazeVox は、[Aratako/Irodori-TTS](https://github.com/Aratako/Irodori-TTS)（MIT License, `Copyright (c) 2026 Aratako`）のための、**非公式**のツールです。すばらしい音声合成のモデルと仕組みを公開してくださった作者の方と、コミュニティの皆さまに、心から感謝いたします。
- **モデルと音声の権利**：MIT ライセンスが当てはまるのは、GochamazeVox のソースコードだけです。学習済みのモデル、LoRA、Speaker Inversion、参照音声、このアプリで作った音声の権利と利用の決まりについては、それぞれの配布元の規約を、ご自身で確かめてください。
- **オリジナルキャラクターの権利（MIT ライセンスの対象外）**：紹介動画や README の画像などに出てくるオリジナルキャラクター（穿山うき・餅草かさね・苔椿あかり）の名前・イラスト・声の権利は作者（`Copyright (c) Yukinobu Kurata`）にあり、MIT ライセンスの対象外です。無断の転載・再配布、音声の学習や声の複製への利用はご遠慮ください。

## サポート

- GochamazeVox は、個人で開発しているオープンソースのソフトウェアです。
- 不具合のご報告や、機能のご要望は、[GitHub Issues](https://github.com/YukinobuKurata/GochamazeVox/issues) のページにお寄せください。お返事や修正は、作者のペースで、不定期に行います。
- ふだんの開発は、非公開のリポジトリで行い、バージョンごとに公開しています。そのため、外部からの Pull Request は、原則として受け付けていません。コードの変更をご提案いただける場合は、先に Issue でご相談ください。
