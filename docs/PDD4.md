**English** | [日本語](ja/PDD4.md)

# Add the fast model (DeNA PDD, 4 steps)

[Set up the standard model](GETTING_STARTED.md) and generate a short take first. Use the fast model to audition multiple local takes. The first take after switching models includes loading time.

## 1. Create a separate runtime

This example uses Windows 11, an NVIDIA GPU with a CUDA 12.8 compatible driver, Git and uv. Allow about 15 GB or more of additional free space including download caches. Run the following in PowerShell. Adjust the example paths to your PC and choose new folders for the runtime and model if the names are in use.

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

[DeNA’s model](https://huggingface.co/dena-ai/Irodori-TTS-v5-Small-PDD-4step) is based on Aratako’s v5-Small. Review the [model license (MIT)](https://huggingface.co/dena-ai/Irodori-TTS-v5-Small-PDD-4step/blob/a18e2a2f21398e3b870af86110804d551a6d216c/LICENSE) and each dependency’s terms. The expected SHA-256 for the weights is case insensitive.

`d012100123a4ac959a6911d3137a015a8dffd00d639e0e6050193442f96a6ddd`

## 2. Configure the app

Select local generation. When there are no queued, running or paused jobs, select Fast in Settings → Irodori-TTS and model. Fill in these three fast model fields. The selection applies to all projects.

1. Runtime folder `C:\Tools\Irodori-PDD4`
2. Python `C:\Tools\Irodori-PDD4\.venv\Scripts\python.exe`
3. Model `C:\Tools\models\PDD4\model.safetensors`

Click **Also check GPU and worker**, generate a short line and inspect the generation settings for that take. Check for four steps and confirm the settings persist after restarting.

## 3. Troubleshooting

- Compare `git rev-parse HEAD` in the dedicated folder with the commit above. Keep the Git metadata. If the weights differ, download the pinned revision into a new folder. Keep its `tokenizer` folder next to `model.safetensors`.
- If the cache check fails, prepare the standard 48 kHz codec and SilentCipher under the same Windows account as the app, following [section 7](GETTING_STARTED.md). Once cached, you can generate offline.
- Try another take if the voice changes unexpectedly or sounds doubled. Once jobs finish, switch back to Standard (40 steps) if the issue persists, or for CFG controls, LoRA, Speaker Inversion, Colab, external tasks and CLI or direct MCP generation. Your saved CFG settings will apply again.

Request an additional PDD take through a compatible production connection while keeping your GUI model selection. See [Using MCP](MCP.md).
