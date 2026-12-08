**English** | [日本語](ja/GETTING_STARTED.md)

# Getting Started with GochamazeVox

Welcome to **GochamazeVox**!  
This guide is written in plain language for anyone who wants to generate character voices for videos or audio libraries without needing deep IT or programming knowledge.

Follow the steps below in order to go from download to exporting your first voice files.

---

## What You Need Before Starting

- Windows 11 and an internet connection for first setup
- Voice generation requires a CUDA-capable NVIDIA GPU and a working Irodori-TTS installation with its own `.venv` and models.
- FFmpeg is optional for speed, volume, and other audio adjustments. Setup tries to install it with WinGet.

## Steps 1–3: Download, Extract, and Launch

1. From the official [GitHub Releases](https://github.com/YukinobuKurata/GochamazeVox/releases), download **GochamazeVox-…-win11.zip** under **Assets**.
2. Right-click the ZIP, choose **Extract All…**, and set the destination to `C:\Tools\GochamazeVox` or another short path outside OneDrive. Open the extracted folder that contains `start.bat`.
3. Double-click `start.bat`. Keep the console window open while using the app. First launch prepares Python 3.12 and may take a few minutes. The packaged UI needs no Node.js or pnpm.

GochamazeVox opens at `http://127.0.0.1:8765` in an Edge or Chrome app window when available. To use an ordinary browser tab, double-click `scripts\start_browser.bat` or run `.\start.bat -Browser` in PowerShell. To stop or check the installation, use `stop.bat` or `diagnose.bat` in the same folder.

If **Windows protected your PC** appears, verify the ZIP came from the official Releases page. Then choose **More info → Run anyway** if Windows offers it. You can also right-click the downloaded ZIP before extracting it, open **Properties → General**, tick **Unblock** if shown, and click **Apply**.

On first launch, uv obtains Python 3.12 if needed. Your existing Irodori-TTS installation can stay where it is. See [Troubleshooting](TROUBLESHOOTING.md) if setup fails.

When upgrading, stop the app and extract the new ZIP to the same folder name and parent location after moving the old application folder aside. Scripts, voices, and settings stay in the sibling `../user-data/` folder. Keep that folder in place. See the [upgrade guide](MAINTENANCE.md#3-upgrades--rollback).

### Build from source

Clone the source with Git. Install Node.js 22+ with Corepack and install [uv](https://docs.astral.sh/uv/getting-started/installation/) if WinGet is unavailable. Run `.\scripts\setup.ps1 -Dev` to install development dependencies and build the UI. Launch with `.\start.bat`.

---

## Step 4: Connect Your Existing Irodori-TTS Folder (First Time Only)

1. Click the **Settings** tab at the top of the screen.
2. Check the **Irodori-TTS Folder** and **Python Path** fields.
   - If they are already filled in automatically, you are good to go!
   - If they are empty, select your existing `Irodori-TTS` folder and its `.venv\Scripts\python.exe` file, then click **Save**.
3. Click **Probe Worker & GPU** to check the Irodori-TTS connection and GPU. The FFmpeg status matters when you use audio processing such as speed or volume adjustment.

> **Note:** GochamazeVox 0.8.x works with the Irodori-TTS **v4 line** (v4 / v4.1 / v4-Large). The official repository's `main` branch became v5-only on 2026-12-08, so do not update the connected folder with `git pull` or `uv sync`. For a fresh install, clone the official repository and check out the `v4` tag (`git checkout v4`, then `uv sync --extra cu128`). If generation stopped after an update, see [Troubleshooting](TROUBLESHOOTING.md#irodori-tts-was-updated-to-v5-and-generation-stopped-working).

---

## Step 5: Register Your First Character

To generate a single clip, open **Quick Gen** in the top bar, enter text, and click **Generate Now**. To work with a script without creating a preset, go to Step 6 and choose **No Character (Free)**. To reuse a character's voice, register a preset below.

1. Open the **Presets** tab.
2. Click **`+ Add`** in the left sidebar.
3. Enter:
   - **Character ID**: Short English letters/numbers (e.g., `speaker_a` — used in exported filenames)
   - **Display Name**: Any name you like (e.g., `Character A`)
4. Choose how to specify the voice (pick **one**):
   - **Reference Audio**: Select a short WAV file of the voice you want to imitate
   - **Speaker Inversion**: Select a `.speaker.safetensors` file
   - **No Reference (Caption Only)**: Describe the voice style in text
5. Try the **Audition / Test Speech** box on the right side to hear a quick test voice!

---

## Step 6: Create a Project & Add Dialogue Lines

1. Open the **Dialogues** tab.
2. Click the **`+`** button next to the project selector in the top bar and give your project a name (e.g., `Episode 01`).
3. Add dialogue lines using any of these easy ways:
   - **Quick Add Bar** at the bottom: Choose a character or **No Character (Free)**, type a line, and press `Enter`.
   - **Bulk Paste**: Paste multiple lines at once (you can write `speaker_a: Hello!` to auto-assign characters).
   - **Import Script**: Import a CSV file, paste from Excel/Sheets, or connect Google Sheets.

---

## Step 7: Generate, Listen, Compare & Pick Your Favorite

1. Check the lines you want to generate (or click **Generate All Ungenerated**).
2. GochamazeVox generates voices one by one in the background while keeping the model loaded in GPU memory.
3. Click any generated line to play it from the bottom audio bar:
   - Press **`Space`** to play/pause.
   - If you want another take, click **Retake** (or press `R`). Previous takes are **never overwritten**.
   - If a word is mispronounced, click **Fix Reading** to register the reading in your dictionary without changing your subtitle text.
   - When you like a take, click **Adopt** (or press `A`).

---

## Step 8: Export Your Adopted Voices

1. Click **Batch Export Audio** on the toolbar.
2. Choose which Takes to export and the filename pattern. Select the manifest formats you want. CSV and JSON are both selected by default.
3. Click **Export**, then click **Open Folder** in the notification to find your WAV files and any manifests you selected.

---

## Step 9: How to Close Safely

When you are finished:
- Double-click **`stop.bat`**, or simply close the black server window that opened in Step 3.
- Your projects, takes, and settings are automatically saved in the `user-data` folder next to GochamazeVox.

---

## Where to Go Next?

Once you are comfortable with the basics, explore all advanced features (Matrix View, FFmpeg speed/loudness processing, multiple dictionaries, Google Sheets sync, and backups) in:

- **[Full User Guide](USER_GUIDE.md)**
- **[Troubleshooting](TROUBLESHOOTING.md)** (if anything goes wrong)
