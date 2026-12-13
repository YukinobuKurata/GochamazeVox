**日本語** | [English](README.en.md)

# GochamazeVox（ごちゃまぜボックス）

> **0.9系・v0.10.0から更新する方へ**
> 設定の「バックアップと復元」で**音声を含む全体バックアップ**を作成してから、[0.9系の更新手順](docs/ja/GETTING_STARTED.md#09系から更新する)または[v0.10.0の更新手順](docs/ja/GETTING_STARTED.md#v0100-から更新する)に進んでください。DB 8 は初回起動時に DB 9 に更新されます。v0.10.0 の DB 9 はそのまま使えます。

<p align="center">
  <img src="docs/images/hero-banner.jpg" alt="GochamazeVox — Character Voices for the Stories You Tell" width="100%" />
</p>

**紹介動画「開演まで、あと少し」（28秒）**

<a href="https://www.youtube.com/watch?v=rsKDuvqAJFE"><img src="docs/media/gochamazevox-curtain-poster.jpg" alt="「開演まで、あと少し」をYouTubeで見る" width="480" /></a>

[YouTubeで見る](https://www.youtube.com/watch?v=rsKDuvqAJFE) · [MP4をダウンロード（24 MB）](https://github.com/YukinobuKurata/GochamazeVox/raw/refs/heads/main/docs/media/gochamazevox-curtain.mp4)

**GochamazeVox の紹介（v0.9.0 の画面、約1分）**

[紹介動画（MP4、約9 MB）](docs/media/gochamazevox-intro.mp4)

**紹介動画「その駅、なんて読む？」ルビと辞書で読み方を指定する（34秒・音声あり）**

<a href="docs/media/gochamazevox-unasaka.mp4"><img src="docs/media/gochamazevox-unasaka-poster.jpg" alt="「その駅、なんて読む？」の動画を開く" width="480" /></a>

[高画質版MP4をダウンロード（26 MB）](https://github.com/YukinobuKurata/GochamazeVox/raw/refs/heads/main/docs/media/gochamazevox-unasaka.mp4)

GochamazeVox（ごちゃまぜボックス）は、物語や会話劇などの台本（脚本）から、登場人物やキャラクターの、セリフの読み上げ音声を作ることができるアプリです。

特定の声を「話者」（キャラクター）として登録できたり、ひとつのセリフを1回で複数個生成できたり、複数のセリフを一括生成できたり、作った音声を聞き比べて5つ星評価で選定したり、話速を指定できたり、複数の台本を登録できたり、台本ごとに音声を管理できたり、Google Colab（グーグルコラボ）のクラウドGPUを利用して生成ができたり、AIエージェントからMCP経由で操作できたり、といったことができます。

※Windows 11 向けアプリです。音声生成AIモデルの [**Irodori-TTS**](https://github.com/Aratako/Irodori-TTS) v5 を使用します。

> [!IMPORTANT]
> **GochamazeVox バージョン 0.10 は、Irodori-TTS v5 専用です。** バージョン 0.8 を更新したものではなく、別のアプリです。0.8 を使っている方は、展開する前に「[バージョン 0.8 を使っている方へ](docs/ja/FOR_V08_USERS.md)」を読んでください。

---

## できること

<p align="center">
  <img src="docs/images/readme-project-ja.png" alt="プロジェクトの画面。左側にセリフの一覧、右上にセリフの詳細、右下に★で評価したテイクの一覧が表示されている" width="100%" />
</p>

| 作業の流れ | できること |
|---|---|
| 台本を取り込む | Google スプレッドシート・Excel・CSV のファイルから、または文を貼り付けて、台本を取り込みます。このアプリの中で直した内容は、元の台本に書き戻すことができます |
| 声を決める | 話者ごとに、参照音声（声をまねるための、お手本の録音）・声質（声の特徴の、言葉での指定）・LoRA などを登録します。辞書を使って、言葉の読み方を直すこともできます |
| 音声を作る | 1つのセリフにつき、何本かの音声を作ります（このパソコンの GPU か、Google Colab を使います）。1回の生成で作られた1本の音声のことを、「テイク」と呼びます |
| 選ぶ | 波形を見ながらテイクを聞き比べて、★（星）で評価し、実際に使う1本を「採用」します。操作は、キーボードの Ctrl キー＋Z キーで、元に戻すことができます |
| 書き出す | 採用したテイクを、書き出し用のファイル名を付けて、1つのフォルダに書き出します。すべてのセリフを1つにつないだ音声（WAV）、字幕（SRT）、manifest（CSV・JSON）のファイルも、一緒に書き出せます |
| データを守る | 毎日の自動バックアップ、全体のバックアップと復元、プロジェクトの ZIP での保存ができます |
| AI から使う | MCP 対応クライアントで台本とテイクを照会し、生成を見積もれます。本人確認に対応するクライアントでは、生成や採用済み音声の書き出しも依頼できます |

---

## 画面の例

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
    <td width="50%"></td>
  </tr>
</table>

---

## 動作に必要な環境

- Windows 11（64 ビット版）
- NVIDIA の GPU（作者のパソコンの RTX 4090 では、通常版のモデルで生成している間に、約 6 GB の GPU メモリを使いました。省メモリ版のモデルなら、その約半分で済みます）
- Microsoft Edge（マイクロソフト・エッジ）
- [Irodori-TTS](https://github.com/Aratako/Irodori-TTS) v5 の推論環境（このアプリで確かめた版：`8761685`）と、v5 のモデル（[通常版](https://huggingface.co/Aratako/Irodori-TTS-v5-Small)／[省メモリ版](https://huggingface.co/Aratako/Irodori-TTS-v5-Small-Quantized)）

このパソコンの GPU の代わりに、ご自分の Google アカウントの Google Colab（グーグルコラボ）を使って、音声を生成することもできます。

---

## 使い始め方

パソコンにあまり詳しくない方は、**[利用開始の手引き（初心者向け）](docs/ja/EASY_GUIDE.md)** を、上から順番に進めてください。くわしい手順は、**[利用開始の手引き（標準版）](docs/ja/GETTING_STARTED.md)** に書いてあります。

おおまかな流れは、次のとおりです。

**0.9系をお使いの方**は、先に全体バックアップを作り、[更新手順](docs/ja/GETTING_STARTED.md#09系から更新する)に沿って隣の `user-data` を引き継いでください。

1. [v0.10.1 の配布ページ](https://github.com/YukinobuKurata/GochamazeVox/releases/tag/v0.10.1)から、`GochamazeVox-v0.10.1-win11.zip` をダウンロードします。この ZIP は画面をビルド済みで、Node.js を用意せずに起動できます。ZIP を右クリックして「すべて展開」を選び、短いパスの `app` フォルダ（例：`C:\Tools\GochamazeVox\app`）に展開します。台本やテイクは、その隣の `user-data` に保存されます。
2. Irodori-TTS v5 の推論環境とモデルを用意します。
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
| [PowerShell での操作](docs/ja/CLI.md) | 接続先を確認し、照会・見積もり・生成・書き出しを行います |
| [MCP の使い方](docs/ja/MCP.md) | AI アプリから、このアプリを操作する方法を説明しています |
| [変更履歴](CHANGELOG.ja.md) | バージョンごとの変更点です |

開発者向けの文書：[全体の作り](docs/ARCHITECTURE.md)、[データの作り](docs/DATA_SCHEMA.md)（どちらも日本語です）。

---

## 安全のための仕組み

- このアプリは、このパソコンの中だけ（`127.0.0.1`）で動きます。ほかのパソコンからは、このアプリにつなぐことはできません。
- 作ったテイクと参照音声のファイルを、このアプリが勝手に上書きしたり、移動したり、削除したりすることはありません。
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
