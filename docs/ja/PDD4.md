**日本語** | [English](../PDD4.md)

# 高速版（DeNA PDD・4ステップ）の追加

[通常版の導入](GETTING_STARTED.md)を済ませ、短い音声を1本生成してください。高速版は、このPCで複数の候補を作り、聞き比べるときに使えます。切り替え後の初回はモデルの読み込みに時間がかかります。

## 1. 専用環境を作る

Windows 11、NVIDIA GPU（CUDA 12.8対応ドライバー）、Git、uvを使う例です。追加の空き容量はダウンロードキャッシュを含めて15 GB以上を目安にしてください。PowerShellで次を実行します。通常版と別の空き場所を選び、例のパスを実際の場所に合わせてください。すでに同名のフォルダがある場合は新しい名前にします。

```powershell
Set-Location C:\Tools
git clone https://github.com/Aratako/Irodori-TTS.git Irodori-PDD4
if ($LASTEXITCODE) { throw 'Clone failed' }
Set-Location Irodori-PDD4
git checkout --detach 671c62b078acc6477662488d12da8e5814029e45
if ($LASTEXITCODE) { throw 'Checkout failed' }
uv sync --locked --extra cu128 --python 3.12
if ($LASTEXITCODE) { throw 'Environment setup failed' }
.\.venv\Scripts\hf.exe download dena-ai/Irodori-TTS-v5-Small-PDD-4step --revision a18e2a2f21398e3b870af86110804d551a6d216c --local-dir C:\Tools\models\PDD4
if ($LASTEXITCODE) { throw 'Download failed' }
Get-FileHash C:\Tools\models\PDD4\model.safetensors -Algorithm SHA256
```

[DeNAのモデル](https://huggingface.co/dena-ai/Irodori-TTS-v5-Small-PDD-4step)はAratakoのv5-Smallを基にしています。[モデルのライセンス（MIT）](https://huggingface.co/dena-ai/Irodori-TTS-v5-Small-PDD-4step/blob/a18e2a2f21398e3b870af86110804d551a6d216c/LICENSE)と、各配布元の条件を確認してください。重みのSHA-256（大文字・小文字は同じ扱い）は次の値です。

`d012100123a4ac959a6911d3137a015a8dffd00d639e0e6050193442f96a6ddd`

## 2. 画面で設定する

生成先を「このPC」にします。待機・実行・一時停止中のジョブがなくなったら「設定」→「Irodori-TTS とモデル」で高速版を選び、専用欄に次の3つを指定します。モデルの選択はすべてのプロジェクトに適用されます。

1. 専用フォルダ `C:\Tools\Irodori-PDD4`
2. Python `C:\Tools\Irodori-PDD4\.venv\Scripts\python.exe`
3. モデル `C:\Tools\models\PDD4\model.safetensors`

「GPU・ワーカーも含めて確かめる」を実行し、短いセリフを1本生成します。「生成条件を見る」で4ステップを確認し、再起動後も同じ設定で使えることを確認してください。

## 3. うまくいかないとき

- 版が違う場合は専用フォルダで `git rev-parse HEAD` を実行し、上記のコミットと照合します。Gitの管理情報も必要です。重みが違う場合は指定のリビジョンを新しい場所に取得してください。`model.safetensors` の隣に付属の `tokenizer` フォルダを置きます。
- キャッシュの診断が失敗したら、アプリと同じWindowsアカウントで[標準48 kHzコーデックとSilentCipherの準備](GETTING_STARTED.md#7-キャッシュの用意)を行います。取得後はオフラインで生成できます。
- 声が急に変わる、二重に聞こえるときは別テイクを試してください。違和感が続く場合や、CFG調整、LoRA、Speaker Inversion、Colab、外部タスク、CLI・直接生成MCPでの生成には、ジョブ終了後に通常版40ステップへ戻します。保存済みのCFGが再び使えます。

対応する制作用MCPでは、GUIのモデル選択を保ったまま「PDD版で1本追加」と依頼できます。[MCPの使い方](MCP.md)を参照してください。
