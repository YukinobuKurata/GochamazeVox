**日本語** | [English](README.en.md)

# GochamazeVox（ごちゃまぜボックス）

<p align="center">
  <img src="docs/images/hero-banner.jpg" alt="GochamazeVox — Character Voices for the Stories You Tell" width="100%" />
</p>

GochamazeVox（ごちゃまぜボックス）は、物語や会話劇などの台本（脚本）から、登場人物やキャラクターの、セリフの読み上げ音声を作ることができるアプリです。

特定の声を「話者」（キャラクター）として登録できたり、ひとつのセリフを1回で複数個生成できたり、複数のセリフを一括生成できたり、作った音声を聞き比べて5つ星評価で選定したり、話速を指定できたり、複数の台本を登録できたり、台本ごとに音声を管理できたり、Google Colab（グーグルコラボ）のクラウドGPUを利用して生成ができたり、AIエージェントからMCP経由で操作できたり、といったことができます。

※Windows 11 向けアプリです。音声生成AIモデルの [**Irodori-TTS**](https://github.com/Aratako/Irodori-TTS) v5 を使用します。

> [!IMPORTANT]
> **GochamazeVox バージョン 0.9 は、Irodori-TTS v5 専用です。** バージョン 0.8 を更新したものではなく、別のアプリです。0.8 を使っている方は、展開する前に「[バージョン 0.8 を使っている方へ](docs/ja/FOR_V08_USERS.md)」を読んでください。

---

## できること

<p align="center">
  <img src="docs/images/work-ja.png" alt="プロジェクトの画面。左側にセリフの一覧（話者は穿山うき・餅草かさね・苔椿あかり）、右側にセリフの詳細とテイクが表示されている" width="100%" />
</p>

| 作業の流れ | できること |
|---|---|
| 台本を取り込む | Google スプレッドシート・Excel・CSV のファイルから、または文を貼り付けて、台本を取り込みます。このアプリの中で直した内容は、元の台本に書き戻すことができます |
| 声を決める | 話者ごとに、参照音声（声をまねるための、お手本の録音）・声質（声の特徴の、言葉での指定）・LoRA などを登録します。辞書を使って、言葉の読み方を直すこともできます |
| 音声を作る | 1つのセリフにつき、何本かの音声を作ります（このパソコンの GPU か、Google Colab を使います）。1回の生成で作られた1本の音声のことを、「テイク」と呼びます |
| 選ぶ | 波形を見ながらテイクを聞き比べて、★（星）で評価し、実際に使う1本を「採用」します。操作は、キーボードの Ctrl キー＋Z キーで、元に戻すことができます |
| 書き出す | 採用したテイクを、書き出し用のファイル名を付けて、1つのフォルダに書き出します。すべてのセリフを1つにつないだ音声（WAV）、字幕（SRT）、manifest（CSV・JSON）のファイルも、一緒に書き出せます |
| データを守る | 毎日の自動バックアップ、全体のバックアップと復元、プロジェクトの ZIP での保存ができます |
| AI から使う | Claude Code などの AI アプリから、MCP という仕組みを使って、生成・評価・採用・書き出しを頼むことができます |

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

1. [Releases のページ](https://github.com/YukinobuKurata/GochamazeVox/releases) から、`GochamazeVox-v0.9.0-win11.zip` をダウンロードします。ダウンロードした ZIP のファイルを右クリックして、表示されたメニューの中の「すべて展開」を押し、短いフルパスの場所にある `app` という名前のフォルダ（例：`C:\Tools\GochamazeVox\app`）に展開します。このアプリで作ったデータは、その隣の `user-data` のフォルダ（例：`C:\Tools\GochamazeVox\user-data`）に保存されます。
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
| [バージョン 0.8 を使っている方へ](docs/ja/FOR_V08_USERS.md) | バージョン 0.8 を使っている方が、0.9 を使い始める前に知っておいてほしいことです |
| [使い方](docs/ja/USER_GUIDE.md) | このアプリのすべての機能を説明しています |
| [困った時](docs/ja/TROUBLESHOOTING.md) | うまく動かない時の、原因と直し方を説明しています |
| [Google スプレッドシートの準備](docs/ja/GOOGLE_SHEETS_SETUP.md) | OAuth クライアントの作り方と、ログインの方法を説明しています |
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

バージョン 0.8（Irodori-TTS v4 系）の時に作った紹介動画です。動画の中の画面は、バージョン 0.9 の画面とは違います。

- [約1分の紹介動画](https://www.youtube.com/watch?v=b0We6P-fTb8)（YouTube）
- [使い方の例 1](https://www.youtube.com/watch?v=0PuhykBU84U)・[使い方の例 2](https://www.youtube.com/watch?v=PnP5_04TuH8)・[使い方の例 3](https://www.youtube.com/watch?v=cePBa1-XAPc)（YouTube）

---

## 謝辞・ライセンス・免責事項

- **ライセンス**：GochamazeVox のソースコードは、[MIT ライセンス](LICENSE)（`Copyright (c) Yukinobu Kurata`）で公開しています。
- **非公式のツールであること**：GochamazeVox は、[Aratako/Irodori-TTS](https://github.com/Aratako/Irodori-TTS)（MIT License, `Copyright (c) 2026 Aratako`）のための、**非公式**のツールです。すばらしい音声合成のモデルと仕組みを公開してくださった作者の方と、コミュニティの皆さまに、心から感謝いたします。
- **モデルと音声の権利**：MIT ライセンスが当てはまるのは、GochamazeVox のソースコードだけです。学習済みのモデル、LoRA、Speaker Inversion、参照音声、このアプリで作った音声の権利と利用の決まりについては、それぞれの配布元の規約を、ご自身で確かめてください。
- **オリジナルキャラクターの権利（MIT ライセンスの対象外）**：紹介動画などに出てくるオリジナルキャラクター（穿山うき・餅草かさね・苔椿あかり）の名前・イラスト・声の権利は作者（`Copyright (c) Yukinobu Kurata`）にあり、MIT ライセンスの対象外です。無断の転載・再配布、音声の学習や声の複製への利用はご遠慮ください。

## サポート

- GochamazeVox は、個人で開発しているオープンソースのソフトウェアです。
- 不具合のご報告や、機能のご要望は、[GitHub Issues](https://github.com/YukinobuKurata/GochamazeVox/issues) のページにお寄せください。お返事や修正は、作者のペースで、不定期に行います。
- ふだんの開発は、非公開のリポジトリで行い、バージョンごとに公開しています。そのため、外部からの Pull Request は、原則として受け付けていません。コードの変更をご提案いただける場合は、先に Issue でご相談ください。
