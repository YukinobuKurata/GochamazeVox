[日本語](ja/GETTING_STARTED.md) | **English**

# Getting Started (GochamazeVox 0.12)

This guide walks you through everything you need before you start using GochamazeVox 0.12. If you are not very familiar with computers, see the [Getting Started (for beginners)](EASY_GUIDE.md) first. For every feature, see the [User Guide](USER_GUIDE.md). If something goes wrong, see [Troubleshooting](TROUBLESHOOTING.md).

> [!IMPORTANT]
> **GochamazeVox version 0.12 works only with Irodori-TTS v5.** It is not an update of version 0.8, but a separate app. If you use 0.8, read "[For version 0.8 users](FOR_V08_USERS.md)" before extracting.

---

After generating a take with the standard model, you can [add the optional DeNA PDD 4-step model](PDD4.md).

## 1. What this app does

GochamazeVox makes voice audio for each line of a script (for videos and similar work) with [Irodori-TTS](https://github.com/Aratako/Irodori-TTS) v5.

- It imports your script (Google Sheets, Excel, CSV, or pasted text).
- It makes several audio clips for each line, lets you compare them, and you choose the one to use.
  - One audio clip made by one generation is called a **take**.
  - Choosing the one to use is called **adopting** it.
- It exports the adopted audio into one folder with export file names. It can also make one combined audio file and subtitles (SRT).
- It can write your edits back to the source script.

---

## 2. What you need

| Item | Details |
|---|---|
| PC | Windows 11 (64-bit) |
| GPU | An NVIDIA GPU. On the author's PC (RTX 4090), the standard model used about 6 GB of GPU memory while generating. The low-memory model uses about half of that |
| Browser | Microsoft Edge (the app opens in an app window) |
| Internet | Needed for the first setup, to download the Python parts and the models |
| Disk space | About 15 GB for the models and Python environments, plus room for the audio you make |
| Git | Used to get Irodori-TTS v5 ([Git for Windows](https://gitforwindows.org/)) |
| Microsoft Visual C++ Redistributable (x64) | PyTorch needs this runtime. If it is missing, install the latest x64 package from [Microsoft](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist). A missing runtime can cause a `c10.dll` error (WinError 126). Restart the app and run the worker check again. |
| uv | A tool that creates Python environments. The app's first setup tries to install it with WinGet if missing. If you prepare Irodori-TTS v5 first using the steps below, [install uv](https://docs.astral.sh/uv/getting-started/installation/) beforehand |
| FFmpeg | Used to save and convert MP3 takes and to export audio involving MP3. Put it on PATH or set its location under Settings → File names |

The Windows ZIP includes the built interface and can start without Node.js or Corepack.

> [!NOTE]
> Instead of this PC's GPU, you can also generate with the **Google Colab** GPU of your own Google account. See [Generate with Google Colab](USER_GUIDE.md#8-generate-with-google-colab) in the User Guide.

---

## 3. Overview of the setup

| Step | What to do | Only once? |
|---|---|---|
| 1 | Extract this app | Yes |
| 2 | Prepare the Irodori-TTS v5 folder | Yes |
| 3 | Place the models and tokenizers | Yes |
| 4 | Prepare the caches (codec and watermark) | Yes |
| 5 | Start this app (the first start sets things up automatically) | Setup only the first time |
| 6 | In Settings, enter the Irodori-TTS v5 and model locations and check them | Yes |

---

## 4. Extract this app

To carry over an existing installation, follow the steps for [updating from v0.11.x](#update-from-v011x), [updating from 0.9](#update-from-09) or [updating from v0.10.x](#update-from-v010x). If you use 0.8, read the [instructions for setting up in a separate folder](FOR_V08_USERS.md#3-where-to-extract-09) first.

### New installation

1. Download `GochamazeVox-v0.12.0-win11.zip` from the [v0.12.0 release page](https://github.com/YukinobuKurata/GochamazeVox/releases/tag/v0.12.0).
2. Right-click the ZIP → **Extract All**, and extract it into a folder named `app` at a short path (for example `C:\Tools\GochamazeVox\app`).
   - Do not run files from inside the ZIP without extracting it.
   - Avoid folders synced by OneDrive and very long paths.
3. Your data goes into the `user-data` folder **next to** the extracted folder (for example `C:\Tools\GochamazeVox\user-data`). This way, everything for this app stays together in the `C:\Tools\GochamazeVox` folder.

### Update from 0.9

1. In the old app, open Settings → Backup and restore, create a **full backup that includes audio**, and check where the ZIP was saved.
2. Run `stop.bat` and rename the old `app` folder to something like `app-0.9.1`.
3. Download the [v0.12.0 release ZIP](https://github.com/YukinobuKurata/GochamazeVox/releases/tag/v0.12.0). Create a new `app` folder in the same location, extract the ZIP into it and leave the neighboring `user-data` in place. Run `start.bat` from the new folder.
4. Check your scripts and adopted audio. The first launch upgrades a schema 8 database to schema 9. If you already use schema 9, follow the same update steps starting with the full backup. See the [recovery instructions](TROUBLESHOOTING.md#returning-to-an-older-version-after-a-schema-9-upgrade) if you need to return to an older version.

### Update from v0.11.x

These steps cover v0.11.0 and v0.11.1 in the standard layout. Check the actual data folder first if you changed it.

1. Resolve all jobs, including queued and paused ones. In Settings → Backup and restore, create a full backup including audio. Stop the app and MCP. Copy the entire `user-data` folder elsewhere as a pre-update snapshot.
2. Rename and keep the old `app`. Extract the [v0.12.0 app ZIP](https://github.com/YukinobuKurata/GochamazeVox/releases/tag/v0.12.0) into an empty `app` beside the existing `user-data`. Run `start.bat`. The database stays at schema 9. Check scripts, speakers, adopted audio playback and the export location. GUI-only users can stop here.
3. For AI integration, update the [Skill](AGENT_SKILL.md), point [MCP](MCP.md) at the new app, close the old process and reconnect. In a new chat, check the version, port, schema, data folder and features with `get_app_info`. Reconcile outstanding requests first. Discard old review IDs.

**To roll back**, resolve jobs, stop the app and MCP and preserve the post-update data and audio separately. In a separate location, pair the previous app with the pre-update snapshot. Point any custom data setting to the restored copy before launch. Check scripts and playback. Restore the previous Skill and matching MCP registration and verify the connection again. Later edits and takes remain with the newer copy.

### Update from v0.10.x

1. Open Settings → Backup and restore, and create a **full backup that includes audio**.
2. Run `stop.bat` in the old version and copy the entire `user-data` folder to a safe location while the app is stopped. Keep the old `app` folder as `app-0.10.1`.
3. Extract the [v0.12.0 release ZIP](https://github.com/YukinobuKurata/GochamazeVox/releases/tag/v0.12.0) into a new `app` folder beside the existing `user-data`. Start the new app with `start.bat` and check your scripts and adopted audio. The database stays at schema 9.
4. To return to v0.10.x, stop the new app and make a copy of the current `user-data` folder with its audio. Restore the saved `app-0.10.1` and the **pre-update** data copy as `app` and `user-data` in a separate folder. Changes made after the update remain in the newer copy only.

---

## 5. Prepare the Irodori-TTS v5 folder

Prepare the Irodori-TTS v5 inference environment in its own folder, separate from this app. This app only **reads** that folder and never changes its contents.

Open PowerShell and run the following (`C:\Tools` is an example):

```powershell
cd C:\Tools
git clone https://github.com/Aratako/Irodori-TTS.git Irodori-TTS-v5
cd Irodori-TTS-v5
git checkout 8761685dfca6fa5fd56a4f1db0316f8254a4ee6a
```

### Verified version (commit)

This app has been verified with Irodori-TTS v5 commit **`8761685`** (`8761685dfca6fa5fd56a4f1db0316f8254a4ee6a`). The `git checkout` above selects that version.

- Other versions may work, but they have not been verified. The **Environment check** in Settings shows a different version as a caution.
- Running `git pull` in this folder changes the version. Check the notes for a newer version of this app before you update.

### Prepare the Python environment

In the same folder, run the following. It installs Python 3.12 and parts such as PyTorch into `.venv` (it downloads several GB).

```powershell
uv sync --extra cu128 --python 3.12
```

- When it finishes, `C:\Tools\Irodori-TTS-v5\.venv\Scripts\python.exe` exists. This app normally uses this Python.
- `cu128` selects PyTorch for CUDA 12.8.

---

## 6. Place the models

Download the models from Hugging Face. There are two kinds.

| Kind | On Hugging Face | Notes |
|---|---|---|
| Standard | [Aratako/Irodori-TTS-v5-Small](https://huggingface.co/Aratako/Irodori-TTS-v5-Small) | Default. A little faster |
| Low-memory (INT8) | [Aratako/Irodori-TTS-v5-Small-Quantized](https://huggingface.co/Aratako/Irodori-TTS-v5-Small-Quantized) | About half the GPU memory. In the author's listening test, it could not be told apart from the standard model |

You can use just one of them. In the Irodori-TTS v5 folder, run the following (`C:\Tools\models` is an example):

```powershell
cd C:\Tools\Irodori-TTS-v5
.\.venv\Scripts\hf.exe download Aratako/Irodori-TTS-v5-Small --local-dir C:\Tools\models\Irodori-TTS-v5-Small
.\.venv\Scripts\hf.exe download Aratako/Irodori-TTS-v5-Small-Quantized --local-dir C:\Tools\models\Irodori-TTS-v5-Small-Quantized
```

### Place the tokenizers

A `tokenizer` folder (with `tokenizer.json` and `tokenizer_config.json`) is needed in the same folder as the model file (`model.safetensors`), or one folder above it.

When you are done, it looks like this:

```text
C:\Tools\models\
├─ Irodori-TTS-v5-Small\
│  ├─ model.safetensors          ← standard model location
│  └─ tokenizer\
│     ├─ tokenizer.json
│     └─ tokenizer_config.json
└─ Irodori-TTS-v5-Small-Quantized\
   ├─ int8-weight-only\
   │  └─ model.safetensors       ← low-memory model location
   └─ tokenizer\                 ← if missing, copy the standard model's tokenizer folder
      ├─ tokenizer.json
      └─ tokenizer_config.json
```

If the low-memory folder has no `tokenizer` folder, copy the standard model's `tokenizer` folder as it is.

---

## 7. Prepare the caches

This app does not connect to the internet while generating (it uses Hugging Face in offline mode). So download the **codec** (the part that makes the audio) and the **watermark** (an inaudible mark added to the audio) that Irodori-TTS v5 uses, in advance.

```powershell
cd C:\Tools\Irodori-TTS-v5
.\.venv\Scripts\hf.exe download Aratako/Semantic-DACVAE-Japanese-32dim
.\.venv\Scripts\hf.exe download sony/silentcipher
```

The worker normally loads models offline. Use the same account and cache paths (`HF_HOME` and `HF_HUB_CACHE`) for downloading and running. In Settings, select “Also check GPU and worker” to check auxiliary models. The static MCP check reports `engine.auxiliary_cache` as `not_checked` and leaves this check to the worker.

Download the [standard codec](https://huggingface.co/Aratako/Semantic-DACVAE-Japanese-32dim) and [SilentCipher weights](https://huggingface.co/sony/silentcipher) separately. Check the terms on each distribution page before use. The [SilentCipher code license](https://github.com/sony/silentcipher#license) refers to the code.

They go into the shared Hugging Face cache (usually `%USERPROFILE%\.cache\huggingface\hub`).

---

## 8. Check the GPU

In PowerShell, run the following and make sure your GPU name appears.

```powershell
nvidia-smi
```

If it does not appear, reinstall the NVIDIA driver.

---

## 9. Start this app

1. Double-click `start.bat` in the extracted folder.
2. **Only the first time**, setup runs automatically.
   - If uv is missing, it is installed with WinGet.
   - Python 3.12 and this app's parts are prepared.
   - At the end, it asks whether to create a start shortcut on the desktop.
3. When setup finishes, this app opens in Microsoft Edge as an app window (address `http://127.0.0.1:8766`).
   - This app runs only inside this PC. Other PCs cannot connect to it.

**To stop**, double-click `stop.bat`.

---

## 10. Connect Irodori-TTS v5 and the models in Settings

1. Open the **Settings** tab, and choose **Irodori-TTS and model** in the list on the left.
2. Enter full paths in these fields (you can also use **Choose folder…** and **Choose file…**).

| Field | Example |
|---|---|
| Irodori-TTS v5 folder (full path) | `C:\Tools\Irodori-TTS-v5` |
| Python location (full path) | Leave empty (uses `.venv\Scripts\python.exe` in the folder above) |
| Model to use | Standard or Low-memory |
| Standard model location (full path) | `C:\Tools\models\Irodori-TTS-v5-Small\model.safetensors` |
| Low-memory model location (full path) | `C:\Tools\models\Irodori-TTS-v5-Small-Quantized\int8-weight-only\model.safetensors` |

3. Under **Environment check**, press **Also check GPU and worker**. When every item has a ✓, setup is complete.
   - Items without a ✓ show which part of this guide to read.
   - This app only checks and reports. It does not change anything.

---

## 11. Make your first project

1. Press the **Projects** tab at the top of this app's window. The first time you use this app, a box called **Getting started** is shown in the middle of the window; press the blue **+ New project…** button in it. For later projects, press the **⋯** button at the top left of this app's window and choose **+ New project…** at the top of the menu.
2. In the **New project** window, enter a name in **Project name**, then choose one of the two options below it (**From a source script** is selected at first).
   - **From a source script**: under **Kind of source script**, choose **File (Excel, Calc, CSV)** or **Google Sheets**, choose a tab with **Find tabs**, and press **Next (review contents)**. Google Sheets needs some preparation first ([Google Sheets setup](GOOGLE_SHEETS_SETUP.md)).
   - **Empty project (create a script in this app)**: after it is made, you can paste text such as `Akari: Good morning!` with **Paste script**.
3. When the line list appears, select lines and press **Generate**. Change the number of takes per line in the field next to it.
4. In **Takes** at the bottom right, press ▶ to compare, rate with ★, and press **Adopt** on the one to use.
5. Use **Export** at the top to export the **Adopted audio**.

If you set up a voice for each speaker (for example, by registering reference audio), you get the same voice every time. See the [User Guide](USER_GUIDE.md).

---

## What to read next

- [User Guide](USER_GUIDE.md): every feature
- [Troubleshooting](TROUBLESHOOTING.md): what to do when something goes wrong
- [Google Sheets setup](GOOGLE_SHEETS_SETUP.md)
- [Using MCP](MCP.md): control this app from AI apps such as Claude Code
