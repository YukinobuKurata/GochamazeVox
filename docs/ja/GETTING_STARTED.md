**日本語** | [English](../GETTING_STARTED.md)

# 利用開始の手引き（標準版）

このガイドでは、GochamazeVox 0.11 を使い始めるまでの準備を、順番に説明します。パソコンにあまり詳しくない方は、先に [利用開始の手引き（初心者向け）](EASY_GUIDE.md) をご覧ください。

このアプリのすべての機能の説明は [使い方](USER_GUIDE.md) に、うまくいかない時の対処は [困った時](TROUBLESHOOTING.md) に書いてあります。

> [!IMPORTANT]
> **GochamazeVox バージョン 0.11 は、Irodori-TTS v5 専用です。** バージョン 0.8 を更新したものではなく、別のアプリです。0.8 を使っている方は、展開する前に「[バージョン 0.8 を使っている方へ](FOR_V08_USERS.md)」を読んでください。

---

通常版で音声を生成できたら、必要に応じて[高速版（DeNA PDD・4ステップ）を追加](PDD4.md)できます。

## 1. このアプリでできること

GochamazeVox は、動画などの台本のセリフごとに、[Irodori-TTS](https://github.com/Aratako/Irodori-TTS) v5 を使って読み上げの音声を作るアプリです。

- 台本（Google スプレッドシート・Excel・CSV のファイル、または文の貼り付け）を、このアプリに取り込みます。
- 1つのセリフにつき、何本かの音声を作り、聞き比べて、実際に使う1本を選びます。
  - 1回の生成で作られた1本の音声のことを、「**テイク**」と呼びます。
  - 実際に使う1本のテイクを選ぶことを、「**採用**」と呼びます。
- 採用したテイクを、書き出し用のファイル名を付けて、1つのフォルダに書き出します。すべてのセリフを1つにつないだ音声と、字幕（SRT）のファイルも作れます。
- このアプリの中で直した内容を、元の台本に書き戻すことができます。

---

## 2. 必要なもの

| 必要なもの | 説明 |
|---|---|
| パソコン | Windows 11（64 ビット版） |
| GPU | NVIDIA の GPU が必要です。作者のパソコン（RTX 4090）では、通常版のモデルで生成している間に、約 6 GB の GPU メモリを使いました。省メモリ版のモデルを使うと、その約半分で済みます |
| ブラウザー | Microsoft Edge（このアプリの画面は、Microsoft Edge のアプリのウィンドウとして開きます） |
| インターネット | 最初の準備の時に、Python の部品とモデルをダウンロードするために使います |
| FFmpeg | MP3 の保存、変換、MP3 を含む書き出しに使います。PATH に追加するか、設定の「ファイル名」で場所を指定します |
| 空き容量 | モデルと Python の環境のために、15 GB くらい必要です。そのほかに、作った音声を保存する分の容量も必要です |
| Git | Irodori-TTS v5 を、インターネットから取ってくるために使います（[Git for Windows](https://gitforwindows.org/)） |
| Microsoft Visual C++ 再頒布可能パッケージ（x64） | 音声生成に使う PyTorch に必要です。入っていない場合は [Microsoft の配布ページ](https://learn.microsoft.com/ja-jp/cpp/windows/latest-supported-vc-redist) から最新版の x64 をインストールしてください。不足していると `c10.dll` のエラー（WinError 126）が出ることがあります。導入後はアプリを起動し直し、ワーカーの確認を再実行してください。 |
| uv | Python の環境を作るための道具です。アプリの初回準備では、uv が見つからない場合に WinGet で導入を試みます。次の手順で Irodori-TTS v5 を先に準備する場合は、[uv をインストール](https://docs.astral.sh/uv/getting-started/installation/)してください |

Windows 用の配布 ZIP はビルド済みの画面を同梱しているため、Node.js や Corepack の準備は不要です。

> [!NOTE]
> このパソコンの GPU で生成する代わりに、ご自分の Google アカウントの **Google Colab** の GPU を使って生成することもできます。くわしくは、[使い方の「Google Colab で生成する」](USER_GUIDE.md#8-google-colab-で生成する) をご覧ください。

---

## 3. 準備の流れ

| 順番 | すること | 1回だけでよいか |
|---|---|---|
| 1 | このアプリを展開する | はい |
| 2 | Irodori-TTS v5 のフォルダを用意する | はい |
| 3 | モデルとトークナイザーを置く | はい |
| 4 | キャッシュ（コーデックと透かし）を用意する | はい |
| 5 | このアプリを起動する（最初の起動の時だけ、自動で準備が行われます） | 準備は最初の1回だけです |
| 6 | 設定の画面で、Irodori-TTS v5 とモデルの場所を入力して、確かめる | はい |

---

## 4. このアプリを展開する

既存の環境を引き継ぐ場合は、[v0.11.0の更新手順](#v0110-から更新する)、[0.9系の更新手順](#09系から更新する)または[v0.10.xの更新手順](#v010x-から更新する)へ進んでください。0.8 を使っている場合は、[0.8 と別フォルダに導入する手順](FOR_V08_USERS.md#3-09-を展開する場所)を確認してから進んでください。

### 新規導入

1. GitHub の [v0.11.1 の配布ページ](https://github.com/YukinobuKurata/GochamazeVox/releases/tag/v0.11.1)から、`GochamazeVox-v0.11.1-win11.zip` をダウンロードします。
2. ダウンロードした ZIP のファイルを右クリックして、表示されたメニューの中の「すべて展開」を押し、短いフルパスの場所にある、`app` という名前のフォルダに展開します（例：`C:\Tools\GochamazeVox\app`）。
   - ZIP のファイルを開いたまま、その中のファイルを実行しないでください。
   - OneDrive で同期しているフォルダや、とても長いフルパスの場所は、避けてください。
3. このアプリで作ったデータは、展開したフォルダの**隣**にできる `user-data` というフォルダに保存されます（例：`C:\Tools\GochamazeVox\user-data`）。こうすると、このアプリに関係するものが、すべて `C:\Tools\GochamazeVox` のフォルダの中にまとまります。

### 0.9系から更新する

1. 旧版の「設定」→「バックアップと復元」で**音声を含む全体バックアップ**を作り、ZIP の保存先を確認します。
2. `stop.bat` で旧版を停止し、今の `app` を `app-0.9.1` などに改名して残します。
3. [v0.11.1 の配布 ZIP](https://github.com/YukinobuKurata/GochamazeVox/releases/tag/v0.11.1) をダウンロードし、同じ場所に新しい `app` を作って展開します。隣の `user-data` を引き継いで、新しい `app` の `start.bat` で起動します。
4. 台本と採用音声を確認します。DB 8 からは初回起動時に DB 9 へ移行します。すでに DB 9 を使っている場合も、全体バックアップから始める同じ更新手順を使います。旧版へ戻す場合は[復旧手順](TROUBLESHOOTING.md#db-9-に更新したあとで旧版に戻したい)に進んでください。

### v0.11.0 から更新する

1. 待機中・一時停止中を含めてジョブが終わったら、音声を含む全体バックアップを作成し、アプリと MCP 接続を停止します。
2. 旧 `app` を別名で保管し、[v0.11.1 のアプリ ZIP](https://github.com/YukinobuKurata/GochamazeVox/releases/tag/v0.11.1) を新しい `app` に展開します。隣の `user-data` を引き継ぎ、`start.bat` で起動して台本と採用済み音声を確認します。DB は 9 のままです。
3. AI から高速版を使う場合は [Skill](AGENT_SKILL.md) を更新し、新しいアプリを指す[制作用 MCP](MCP.md) で新しい会話を始めます。確認画面に「PDD 4ステップ」と表示されることを確認してください。
4. 旧版に戻す場合は未処理のジョブを解消し、アプリを停止します。更新後のデータを音声ごと保全してから、別の場所で旧アプリと更新前のデータ、以前の Skill と接続設定を復元します。更新後の編集や音声は保全した新版側に残ります。

### v0.10.x から更新する

1. 「設定」→「バックアップと復元」で**音声を含む全体バックアップ**を作ります。
2. 旧版の `stop.bat` で停止し、今の `app` を `app-0.10.1` として残します。停止中に更新前の `user-data` フォルダ全体も別の場所にコピーします。
3. [v0.11.1 の配布 ZIP](https://github.com/YukinobuKurata/GochamazeVox/releases/tag/v0.11.1) を新しい `app` に展開し、隣の `user-data` を引き継ぎます。新しい `start.bat` で起動し、台本と採用済み音声を確認します。DB は 9 のままです。
4. v0.10.x に戻す場合は、新版を停止してから `user-data` を音声ごと別の場所にコピーし、現在の状態を控えます。別の場所で `app-0.10.1` を `app` として、**更新前**の控えを `user-data` として復元します。更新後に追加した音声や編集内容は新版側の控えにのみ残ります。

---

## 5. Irodori-TTS v5 のフォルダの用意

Irodori-TTS v5 の推論環境（声を作るためのプログラム一式）は、このアプリとは別のフォルダに用意します。このアプリは、そのフォルダの中身を**読むだけ**で、書き換えることはありません。

ターミナル（PowerShell）を開いて、次のコマンドを順番に実行します。`C:\Tools` は例です。

```powershell
cd C:\Tools
git clone https://github.com/Aratako/Irodori-TTS.git Irodori-TTS-v5
cd Irodori-TTS-v5
git checkout 8761685dfca6fa5fd56a4f1db0316f8254a4ee6a
```

### 確かめた版（コミット）

このアプリは、Irodori-TTS v5 の **`8761685`**（`8761685dfca6fa5fd56a4f1db0316f8254a4ee6a`）という版で、正しく動くことを確かめています。上の `git checkout` のコマンドは、Irodori-TTS v5 をこの版にそろえるための操作です。

- これとは違う版でも動くことはありますが、作者は確かめていません。このアプリの設定の画面にある「環境の確認」では、違う版の時に、注意として表示されます。
- Irodori-TTS v5 のフォルダの中で `git pull` のコマンドを実行すると、版が変わってしまいます。版を上げる前に、このアプリの新しいバージョンの案内を確かめてください。

### Python 環境の用意

同じフォルダの中で、次のコマンドを実行します。Python 3.12 と、PyTorch などの部品が、`.venv` というフォルダの中に入ります（数 GB のファイルをダウンロードします）。

```powershell
uv sync --extra cu128 --python 3.12
```

- 終わると、`C:\Tools\Irodori-TTS-v5\.venv\Scripts\python.exe` というファイルができます。このアプリは、ふだんはこの Python を使って、声を作ります。
- `cu128` は、CUDA 12.8 用の PyTorch を入れるための指定です。

---

## 6. モデルの配置

声を作るためのモデルは、Hugging Face というサイトからダウンロードします。モデルには、次の2種類があります。

| 種類 | Hugging Face のページ | 特徴 |
|---|---|---|
| 通常版 | [Aratako/Irodori-TTS-v5-Small](https://huggingface.co/Aratako/Irodori-TTS-v5-Small) | 最初に選ばれているモデルです。省メモリ版より少し速く生成できます |
| 省メモリ版（INT8） | [Aratako/Irodori-TTS-v5-Small-Quantized](https://huggingface.co/Aratako/Irodori-TTS-v5-Small-Quantized) | 必要な GPU メモリが、通常版の約半分で済みます。作者が聞き比べた時は、通常版との違いは聞き分けられませんでした |

どちらか一方だけを使うこともできます。Irodori-TTS v5 のフォルダの中で、次のコマンドを実行します（モデルを置く場所の `C:\Tools\models` は例です）。

```powershell
cd C:\Tools\Irodori-TTS-v5
.\.venv\Scripts\hf.exe download Aratako/Irodori-TTS-v5-Small --local-dir C:\Tools\models\Irodori-TTS-v5-Small
.\.venv\Scripts\hf.exe download Aratako/Irodori-TTS-v5-Small-Quantized --local-dir C:\Tools\models\Irodori-TTS-v5-Small-Quantized
```

### トークナイザーの配置

モデルのファイル（`model.safetensors`）と同じフォルダか、その1つ上のフォルダに、`tokenizer` というフォルダ（その中に `tokenizer.json` と `tokenizer_config.json` の2つのファイル）が必要です。

正しく置けると、フォルダの中は次のような形になります。

```text
C:\Tools\models\
├─ Irodori-TTS-v5-Small\
│  ├─ model.safetensors          ← 通常版のモデルの場所
│  └─ tokenizer\
│     ├─ tokenizer.json
│     └─ tokenizer_config.json
└─ Irodori-TTS-v5-Small-Quantized\
   ├─ int8-weight-only\
   │  └─ model.safetensors       ← 省メモリ版のモデルの場所
   └─ tokenizer\                 ← 無い場合は、通常版の tokenizer フォルダをコピーします
      ├─ tokenizer.json
      └─ tokenizer_config.json
```

省メモリ版のフォルダの中に `tokenizer` のフォルダが無い場合は、通常版の `tokenizer` のフォルダを、そのままコピーして置いてください。

---

## 7. キャッシュの用意

このアプリは、声を生成している間は、インターネットにつながりません（Hugging Face を、インターネットにつながない設定で使います）。そのため、Irodori-TTS v5 が使う**コーデック**（音声を作るための部品）と、**透かし**（作った音声に入れる、耳には聞こえない印）を、前もってダウンロードしておきます。

```powershell
cd C:\Tools\Irodori-TTS-v5
.\.venv\Scripts\hf.exe download Aratako/Semantic-DACVAE-Japanese-32dim
.\.venv\Scripts\hf.exe download sony/silentcipher
```

[標準コーデック](https://huggingface.co/Aratako/Semantic-DACVAE-Japanese-32dim)と[SilentCipher の重み](https://huggingface.co/sony/silentcipher)は別途取得します。利用前に各配布元の条件を確認してください。[SilentCipher のコード](https://github.com/sony/silentcipher#license)のライセンス表記はコードに関するものです。

ダウンロードしたものは、Hugging Face の共通の置き場所（ふだんは `%USERPROFILE%\.cache\huggingface\hub`）に保存されます。

---

## 8. GPU の確認

ターミナル（PowerShell）で次のコマンドを実行して、GPU の名前が表示されることを確かめます。

```powershell
nvidia-smi
```

GPU の名前が表示されない時は、NVIDIA のドライバーを入れ直してください。

---

## 9. このアプリを起動する

1. 展開したフォルダの中にある、`start.bat` のファイルをダブルクリックします。
2. **最初の起動の時だけ**、このアプリの準備が自動で行われます。
   - uv が入っていない場合は、WinGet を使って自動で入れます。
   - Python 3.12 と、このアプリの部品を用意します。
   - 準備の最後に、「デスクトップに GochamazeVox の起動ショートカットを作成しますか？」と聞かれます。
3. 準備が終わると、このアプリの画面が、Microsoft Edge のアプリのウィンドウとして開きます（アドレスは `http://127.0.0.1:8766` です）。
   - このアプリは、このパソコンの中だけで動きます。ほかのパソコンからは、このアプリにつなぐことはできません。

**このアプリを終了する時は**、展開したフォルダの中にある `stop.bat` のファイルをダブルクリックします。

---

## 10. 設定の画面で、Irodori-TTS v5 とモデルの場所を設定する

1. このアプリのウィンドウの上部にある、「**設定**」タブを押します。
2. 設定の画面の左側にある一覧の中の、「**Irodori-TTS とモデル**」を押します。
3. 次の欄に、それぞれのフルパスを入力します（欄の右にある「フォルダを選ぶ…」「ファイルを選ぶ…」のボタンを押して、選ぶこともできます）。

| 欄の名前 | 入力する内容の例 |
|---|---|
| Irodori-TTS v5 のフォルダ（フルパス） | `C:\Tools\Irodori-TTS-v5` |
| Python の場所（フルパス） | 空欄のままにします（空欄の時は、上のフォルダの中の `.venv\Scripts\python.exe` を使います） |
| 使うモデル | 「通常版」か「省メモリ版」を選びます |
| 通常版モデルの場所（フルパス） | `C:\Tools\models\Irodori-TTS-v5-Small\model.safetensors` |
| 省メモリ版モデルの場所（フルパス） | `C:\Tools\models\Irodori-TTS-v5-Small-Quantized\int8-weight-only\model.safetensors` |

4. 設定の画面の下のほうにある「**環境の確認**」のところの、「**GPU・ワーカーも含めて確かめる**」ボタンを押します。すべての項目の先頭に ✓（チェックの印）が表示されれば、準備は完了です。
   - ✓ が表示されない項目には、このガイドのどこを見ればよいかが表示されます。
   - このアプリは、確かめた結果を知らせるだけで、Irodori-TTS v5 のフォルダの中身などを入れ替えることはありません。

---

## 11. 最初のプロジェクトを作ってみる

このアプリでは、1つの台本を、1つの「プロジェクト」として扱います。

1. このアプリのウィンドウの上部にある、「**プロジェクト**」タブを押します。
2. このアプリを初めて使う時は、ウィンドウの中央に「**はじめに**」というボックスが表示されています。そのボックスの中にある、青色の「**＋ 新しいプロジェクト…**」ボタンを押してください。
   - 2つ目からのプロジェクトを作る時は、このアプリのウィンドウの左上にある「**⋯**」ボタンを押して、表示されたメニューの一番上にある「**＋ 新しいプロジェクト…**」を押します。
3. 「**新しいプロジェクト**」というウィンドウが表示されます。「**プロジェクト名**」の欄に名前を入力してから、その下にある2つの選択肢のうち、どちらかを選びます。
   - **元の台本から作る**：「元の台本の種類」で、「ファイル（Excel・Calc・CSV）」か「Google スプレッドシート」のどちらかを選びます。ファイルか URL を指定してから、「タブを調べる」ボタンを押して、取り込むタブを選び、「**次へ（内容を確かめる）**」ボタンを押します。Google スプレッドシートを使う場合は、先に準備が必要です（[Google スプレッドシートの準備](GOOGLE_SHEETS_SETUP.md)）。
   - **空のプロジェクト（このアプリ内で台本をつくる）**：ウィンドウの右下にある「作る」ボタンを押すと、空のプロジェクトができます。そのあと、このアプリのウィンドウの右上のほうにある「**台本を貼り付け**」ボタンを使って、`あかり：おはよう！` のような文を貼り付けると、セリフを足すことができます。
4. このアプリのウィンドウの左側に、セリフの一覧が表示されたら、任意のセリフを選択して、セリフの一覧の下にある青色の「**生成する**」ボタンを押します。1つのセリフにつき何本のテイクを作るかは、ボタンの隣にある「1セリフあたり」の欄で変えられます。
5. このアプリのウィンドウの右下にある「**テイク**」のボックスの中で、▶（再生ボタン）を押して聞き比べ、★（星）で評価をして、実際に使う1本のテイクの「**採用する**」ボタンを押します。
6. このアプリのウィンドウの右上のほうにある「**書き出し**」ボタンを押して、「採用した音声」を書き出します。

話者ごとに声の設定（参照音声の登録など）をしておくと、いつも同じ声で音声を作れます。くわしくは、[使い方](USER_GUIDE.md) をご覧ください。

---

## 次に読むもの

- [使い方](USER_GUIDE.md)：このアプリのすべての機能の説明です
- [困った時](TROUBLESHOOTING.md)：うまくいかない時の対処の説明です
- [Google スプレッドシートの準備](GOOGLE_SHEETS_SETUP.md)：台本を Google スプレッドシートで書いている時の準備の説明です
- [MCP の使い方](MCP.md)：Claude Code などの AI アプリから、このアプリを操作する方法の説明です
