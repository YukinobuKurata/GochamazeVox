[日本語](ja/EASY_GUIDE.md) | **English**

# Getting Started (for beginners)

This guide explains how to start using GochamazeVox 0.12, written for **people who are not very familiar with computers or AI**. Go through it from the top, one step at a time.

- If you are comfortable with computers or want detailed settings, see [Getting Started](GETTING_STARTED.md).
- Setup takes **about 1–2 hours in total**. Most of that is waiting for downloads.
- You only set things up **the first time**. After that, you just double-click to use it.

---

## 0. First: words used in this guide

| Word | Meaning |
|---|---|
| Folder | A container for files. Open it with File Explorer (the yellow folder icon) |
| Full path | The "address" of a folder or file. Example: `C:\Tools\GochamazeVox` (the GochamazeVox folder inside the Tools folder on drive C) |
| ZIP | Several files packed into one. You need to "extract" (unpack, also called "unzip") it before use |
| Terminal | A black screen where you type instructions to run the computer. In this guide, you only copy and paste |
| Command | An instruction you type into the terminal |

> [!TIP]
> **How to paste a command**: copy the command in a gray box with the copy button at its top right. Right-click in the terminal, or press `Ctrl`+`V`, to paste it, then press `Enter`.

---

After generating a take with the standard model, you can [add the optional DeNA PDD 4-step model](PDD4.md).

## 1. What you need (checklist)

Before you start, check the following.

- [ ] Your PC runs **Windows 11**
- [ ] It has an **NVIDIA** GPU (graphics card), with a name such as GeForce RTX
- [ ] It is connected to the **internet**
- [ ] Drive C has **20 GB or more** free
- [ ] **Microsoft Edge** (the web browser that comes with Windows) is available

> [!NOTE]
> If you do not know your GPU's name, right-click the Start button → **Task Manager** → **Performance** → **GPU**.

---

## 2. Install the prerequisites

### 2-1. Install Git

Git is a tool that fetches Irodori-TTS (the voice engine) from the internet.

1. Open [Git for Windows](https://gitforwindows.org/) and press **Download**.
2. Open the downloaded file, keep pressing **Next**, and finally press **Install** (the default settings are fine).

### 2-2. Install uv

uv is a tool that prepares Python (which runs programs).

1. Right-click the Start button → open **Terminal**.
2. Paste the following command and press `Enter`.

   ```powershell
   winget install --id=astral-sh.uv -e
   ```

3. When it says the installation finished, **close the terminal** (uv becomes usable only after you close and reopen it).

If `winget` is unavailable, follow the [Windows instructions for uv](https://docs.astral.sh/uv/getting-started/installation/).

### 2-3. Check the Visual C++ runtime

In Windows Settings, go to **Apps → Installed apps** and search for “Visual C++”. If the **x64** Microsoft Visual C++ Redistributable is missing, install the latest x64 version from [Microsoft](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist). The x86 package alone is insufficient for audio generation.

---

## 3. Make a working folder

In this guide, as an example, you make a folder called **`Tools`** on drive C and put this app and the voice engine in it. (This is only an example. A folder with any name, in any place, is fine.)

If you use another place or another folder name, replace `C:\Tools` in the commands and in the text you enter in this guide with the full path of your folder.

1. Open File Explorer, and open **This PC** → **Local Disk (C:)** on the left.
2. Right-click an empty area → **New** → **Folder**, and name it **`Tools`**.

---

## 4. Download and extract this app

**Upgrading?** Follow the instructions for [0.11](GETTING_STARTED.md#update-from-v011x) or [0.10](GETTING_STARTED.md#update-from-v010x). **Updating from 0.9?** Start with the [backup and update instructions](GETTING_STARTED.md#update-from-09).

1. Open the [v0.12.0 release page](https://github.com/YukinobuKurata/GochamazeVox/releases/tag/v0.12.0) and download `GochamazeVox-v0.12.0-win11.zip`. Its interface is ready to use without Node.js.
2. Right-click the downloaded ZIP → **Extract All**.
3. Change the destination field to the following, then press **Extract**.

   ```text
   C:\Tools\GochamazeVox\app
   ```

4. If there is a file called `start.bat` in `C:\Tools\GochamazeVox\app`, it worked.

Everything for this app stays together in the `C:\Tools\GochamazeVox` folder. The app itself goes into the `app` folder, and the data you make is saved in the `user-data` folder, which is created automatically the first time you start the app.

```text
C:\Tools\GochamazeVox\
├─ app\         ← the app itself (what you just extracted)
└─ user-data\   ← the data you make (created automatically at the first start)
```

To update this app to a newer version, replace only the `app` folder. Keep the `user-data` folder as it is.

> **If you use GochamazeVox version 0.8**: take care where you extract. Read "[For version 0.8 users](FOR_V08_USERS.md)".

---

## 5. Prepare the voice engine (Irodori-TTS v5)

From here, you paste commands into the terminal.

### 5-1. Open a terminal in the Tools folder

1. Open `C:\Tools` in File Explorer.
2. Right-click an empty area → **Open in Terminal**.
3. If the line starts with `PS C:\Tools>`, you are ready.

### 5-2. Fetch Irodori-TTS v5

Paste the following commands **one at a time** and press `Enter`. Wait until one finishes and `PS C:\Tools…>` appears before pasting the next.

```powershell
git clone https://github.com/Aratako/Irodori-TTS.git Irodori-TTS-v5
```

```powershell
cd Irodori-TTS-v5
```

```powershell
git checkout 8761685dfca6fa5fd56a4f1db0316f8254a4ee6a
```

If the line starts with `PS C:\Tools\Irodori-TTS-v5>`, you are ready.

### 5-3. Install the Python parts (this takes a while)

```powershell
uv sync --extra cu128 --python 3.12
```

- It downloads several GB, so it takes **about 10–30 minutes**. Lots of text scrolls by; just wait.
- When `PS C:\Tools\Irodori-TTS-v5>` appears, it is done.

---

## 6. Download the voice model (this takes a while)

Download the voice model (about 5 GB) and the parts used to make voices. Keep using the same terminal.

```powershell
.\.venv\Scripts\hf.exe download Aratako/Irodori-TTS-v5-Small --local-dir C:\Tools\models\Irodori-TTS-v5-Small
```

```powershell
.\.venv\Scripts\hf.exe download Aratako/Semantic-DACVAE-Japanese-32dim
```

```powershell
.\.venv\Scripts\hf.exe download sony/silentcipher
```

- The first one takes **about 10–30 minutes**, depending on your connection.
- When all three are done, you can close the terminal.

> [!NOTE]
> If your GPU has little memory (less than 8 GB, for example), you can also use the "low-memory" model, which needs about half the memory. See [Getting Started, section 6](GETTING_STARTED.md#6-place-the-models).

---

## 7. Start this app

1. Open `C:\Tools\GochamazeVox\app` in File Explorer, and double-click **`start.bat`**.
   - If "Windows protected your PC" appears, press **More info** → **Run anyway**.
2. A black window appears, and setup runs **only the first time** (about 5–10 minutes).
3. When it asks whether to create a GochamazeVox start shortcut on the desktop, press `Y` and then `Enter`. Next time, you can start it from the desktop icon.
4. After a while, this app's screen opens.

> [!IMPORTANT]
> Keep the black window open while this app is running. To quit, double-click **`stop.bat`** in `C:\Tools\GochamazeVox\app`.

---

## 8. Tell this app where the voice engine is

1. Press the **Settings** tab at the top of this app's window.
2. In the list on the left of the settings screen, press **Irodori-TTS and model**.
3. Fill in these two fields (copying and pasting is the surest way).

   **Irodori-TTS v5 folder (full path)**

   ```text
   C:\Tools\Irodori-TTS-v5
   ```

   **Standard model location (full path)**

   ```text
   C:\Tools\models\Irodori-TTS-v5-Small\model.safetensors
   ```

4. Leave the other fields as they are.
5. Under **Environment check** near the bottom of the settings screen, press **Also check GPU and worker**. After a short wait, when every item has a **✓**, setup is complete.

<p align="center">
  <img src="images/easy-settings-en.png" alt="The Irodori-TTS and model settings, with fields for the folder and the model location" width="90%" />
</p>

This screenshot shows an earlier version. In v0.12.0, you will also see Fast. Leave Standard selected for this setup.

> [!NOTE]
> It is fine if "Low-memory model" and "Low-memory model tokenizer" have no ✓ (they are needed only when you use the low-memory model). If other items have no ✓, follow the hint shown for that item, or see [Troubleshooting](TROUBLESHOOTING.md#2-items-without-a--in-the-environment-check).

---

## 9. Try making a voice

### 9-1. Make a project

This app treats one script as one "project". First, make a project.

1. Press the **Projects** tab at the top of this app's window.
2. The first time you use this app, a box called **Getting started** is shown in the middle of the window. Press the blue **+ New project…** button in that box.
   - The box says "1. Register a speaker", but if you only want to try making a voice, you can register speakers later.
   - To make your second and later projects, press the **⋯** button at the top left of this app's window, and press **+ New project…** at the top of the menu that appears.
3. A window called **New project** appears. Enter any name in the **Project name** field (for example `My first script`).
4. Of the two choices below the **Project name** field, choose **Empty project (create a script in this app)**. (**From a source script** is selected at first, so change the choice.)
5. Press the blue **Create** button at the bottom right of the window.

   <p align="center">
     <img src="images/easy-newproject-en.png" alt="The New project window, with Empty project selected" width="70%" />
   </p>

### 9-2. Paste a script

1. Press the **Paste script** button near the top right of this app's window.
2. In the large text field of the window that appears, paste text like the following. Write one line per row, in the form "speaker name: line".

   ```text
   Aoi: おはよう！今日はいい天気だね。
   Haruto: ほんとだ。散歩に行こうか。
   ```

3. Press the blue button at the bottom right of the window, named like **Add 2 lines** (the number changes with the number of lines you pasted).
4. The line list appears on the left side of this app's window.

### 9-3. Generate the voice

1. Click any line in the line list to select it.
2. Press the blue **Generate** button below the line list. It shows the ID of the selected line, like "Generate (ID 1)".
   - The first generation after starting this app takes a little time to get ready. Meanwhile, "Getting ready to generate" is shown at the bottom left of this app's window.
3. When it finishes, the generated audio clips (takes) are listed in the **Takes** box at the bottom right of this app's window.
   - A "take" is one audio clip made by one generation.
4. Press ▶ (the play button) on the left of a take to listen to it.
5. If you like a take, press the **Adopt** button on the right of that take. That take becomes the audio used for that line.

<p align="center">
  <img src="images/work-en.png" alt="The Projects screen, with takes listed in the Takes box at the bottom right" width="100%" />
</p>

> [!TIP]
> When you have just started using this app, you have not set up any speaker voices yet, so the same voice cannot be generated. Because of that, each generated take has a different voice. To make audio in the same voice, register a speaker on the **Speakers** tab at the top of this app's window, and set a sample recording of the voice (reference audio). See [User Guide, section 9](USER_GUIDE.md#9-speakers-voice-settings).

> [!NOTE]
> Irodori-TTS v5 is a Japanese voice engine, so write the lines in Japanese.

---

## 10. When something does not work

| Problem | Try this first |
|---|---|
| "is not recognized" appears after pasting a command | Close and reopen the terminal, then paste again. If it still fails, redo the tool installation in section 2 |
| Nothing opens after pressing `start.bat` | Read the text in the black window. Press `stop.bat`, then press `start.bat` again |
| Items in the environment check have no ✓ | Check the two fields in section 8 for typos. [Troubleshooting](TROUBLESHOOTING.md) also has fixes for each item |
| An error appears while generating | Close other software that uses the GPU (games and so on), then try again |

For other problems, see [Troubleshooting](TROUBLESHOOTING.md).

---

## What to read next

- [User Guide](USER_GUIDE.md): registering speakers, dictionaries, export, and every other feature
- [Getting Started](GETTING_STARTED.md): the low-memory model, Google Colab, and more
- [Google Sheets setup](GOOGLE_SHEETS_SETUP.md): if you write your script in Google Sheets
