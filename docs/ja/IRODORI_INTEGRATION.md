[English](../IRODORI_INTEGRATION.md) | **日本語**

# Irodori-TTS 連携仕様・実機検証結果

## 1. 検証対象バージョン

このページの実機結果は v0.5.1 の文書に収録された過去の記録です。測定日と測定時の GochamazeVox 版は記録上確認できません。以下は当時の Irodori-TTS 環境です。

- ローカル既存環境：`Irodori-TTS`（commit `f728820`、`v4-Large` / `rf_velocity` / ローカルモデル選択対応）、Python 3.10.18、PyTorch `2.10.0+cu128`、CUDA 12.8、RTX 4090（24,564 MiB VRAM）
- 上流公式リポジトリ確認：`Aratako/Irodori-TTS`（HEAD `f01c08c`）、`Aratako/Irodori-TTS-Server`（HEAD `b3c34e1`）

## 2. 接続方式の設計判断
- **既定アダプター：`LocalIrodoriWorkerAdapter`**
  - 既存の `Irodori-TTS\.venv\Scripts\python.exe` を読み取り専用で常駐ワーカープロセスとして起動し、`InferenceRuntime` を VRAM 上に保持したまま連続生成を行います。
  - ベースモデル切替時は `runtime.unload()` + `gc.collect()` + `torch.cuda.empty_cache()` により VRAM を安全に解放してから新モデルをロードします。
  - `Irodori-TTS-Server` は 1 プロセス＝1 固定ベースモデル・単一候補返却・`speaker_uncond_mode` 非対応であるため、マルチモデル運用・複数候補生成・既存環境互換の観点から常駐ローカルワーカーを既定としています。

## 3. 検証済みパラメーター仕様・排他ルール

| 機能・パラメーター | 正式仕様・制約 | 本アプリでの扱い |
|---|---|---|
| 話者指定（排他） | `ref_wav` / `ref_wavs` / `ref_latent` / `ref_latents` / `ref_embed` (`.speaker.safetensors`) / `no_ref` の**いずれか 1 つのみ** | `speaker_mode` で厳格に単一選択します。送信前バリデーションで競合を拒否します |
| PEFT LoRA (`lora_adapter`) | ディレクトリ（`adapter_config.json` 含む）を動的ロード・キャッシュします。`lora_adapter=None` でベース復帰、`compile_model=True` と併用不可。ランタイム強度パラメーターは現行仕様に**存在しません** | `compile_model=False` を強制します。存在しない強度スライダーは実装していません |
| Caption (`caption`) | v4 系 / VoiceDesign 系で有効です。参照音声・Speaker Inversion・LoRA と併用できます | 5 つの結合/上書きモードで最終 Caption を生成前にプレビューできます |
| 話速・長さ (`duration_scale` / `seconds`) | `seconds` 指定時は自動長予測・`duration_scale` を上書きします。`duration_scale = 1 / speed` | 「自動 / 話速倍率 / 目標音声長」を排他選択します。極端値（0.5 未満・2.0 超等）は警告します |
| 複数候補 (`num_candidates`) | 1 回の推論で複数波形を生成できます（`audios` 配列返却） | 各候補を連番 Take として非破壊保存します |
| 出力フォーマット | DACVAE デコード出力は **48,000 Hz / 16-bit PCM / mono WAV** です | オリジナル WAV をそのまま保存します（ウォーターマーク無効化は一切行いません） |
| テキスト前処理・絵文字 | 本家 `text_normalization.py` は NFKC・外枠括弧除去等のみです。公式スタイル絵文字 45 種に対応し、辞書/音素 API はありません | アプリ側でエンジン非依存のユーザー辞書前処理を実装し、絵文字・ZWJ を保護します |
| `length_check` / `MeanFlow` | ローカル環境バージョンによっては未収録の場合があります | ワーカー起動時の機能プローブで自動検知し、未対応環境では UI で理由を表示して無効化します |

## 4. 実機 GPU 検証結果（RTX 4090 / 20 steps）

`scripts/verify_irodori_runtime.py` による実測結果です（既存環境・既存資産は読み取り専用）：

| 検証ケース | 結果 | 処理時間 | 生成音声長 | 出力仕様 | ピーク VRAM (PyTorch) | 備考 |
|---|---|---:|---:|---|---:|---|
| 初期モデルロード (`v4.1-Small` FP32) | 合格 | 22.25s | — | — | 3,484 MiB | 初回コーデック・透かし含む |
| 01. 参照なし + Caption | 合格 | 1.59s | 4.88s | 48kHz/16bit/1ch | 4,155 MiB | ウォームアップ含む |
| 02. 参照音声 (`ref_wav`) | 合格 | 0.78s | 4.20s | 48kHz/16bit/1ch | 4,733 MiB | `-16 dB` 自動正規化適用 |
| 03. Speaker Inversion (`ref_embed`) | 合格 | 0.55s | 3.88s | 48kHz/16bit/1ch | 4,142 MiB | 16 tokens / `uncond_mode=mask` |
| 04. LoRA + Caption | 合格 | 1.38s | 3.56s | 48kHz/16bit/1ch | 4,154 MiB | 初回 PEFT ロード含む |
| 05. SI + LoRA + Caption + `speed=1.25x` | 合格 | 0.69s | 3.12s | 48kHz/16bit/1ch | 4,261 MiB | キャッシュ済 LoRA、`scale=0.800` |
| 06. 固定長 `seconds=4.0` + ベース復帰 | 合格 | 0.67s | 4.00s | 48kHz/16bit/1ch | 4,096 MiB | `lora_adapter=None` でベース復帰 |
| 07. 複数候補生成 (`num_candidates=2`) | 合格 | 0.94s | 3.24s×2 | 48kHz/16bit/1ch | 4,548 MiB | 2 候補すべて有限値・非無音 |
| モデルアンロード (`unload` + `empty_cache`) | 合格 | — | — | — | 割当 9.1 MiB | 予約 6,000 → 52 MiB へ正常解放 |
| 08. モデル切替 (`v4.1-Anime` FP32) | 合格 | 0.71s | 4.00s | 48kHz/16bit/1ch | 4,081 MiB | ロード 8.32s、生成後再解放 9.1 MiB |
| 09. FFmpeg `atempo=1.2` 後処理 | 合格 | 0.09s | 4.07s | 48kHz/16bit/1ch | — | 元 4.88s → 予想 4.07s / 実測 4.07s |

※ 自動検証では WAV 整合性・有限値・非無音・実測長を確認済みです。声質・発音・演技の聴感評価は人間による試聴確認が必要です。
