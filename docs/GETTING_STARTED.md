**English** | [日本語](ja/GETTING_STARTED.md)

# Getting Started with GochamazeVox

Welcome to **GochamazeVox**!  
This guide is written in plain language for anyone who wants to generate character voices for videos or audio libraries without needing deep IT or programming knowledge.

Follow the steps below in order to go from download to exporting your first voice files.

---

## What You Need Before Starting

GochamazeVox works together with **Irodori-TTS** already installed on your Windows 11 PC. Please make sure the following are ready:

1. **Windows 11 PC with an NVIDIA GPU** (graphics card)
2. **An existing `Irodori-TTS` folder** that already works on your PC (GochamazeVox only reads it and never modifies it)
3. **Python 3.12 (or 3.13)** and **`uv`**
4. **Node.js 22 or newer**
5. **FFmpeg** (used for adjusting audio speed and volume)

> **Not sure if everything is installed?**  
> Don't worry — after downloading GochamazeVox, you can double-click `scripts\diagnose.bat` to check what is ready and what is missing automatically.

---

## Step 1: Download GochamazeVox

Choose whichever method feels easier for you:

### Option A: Download as ZIP (No Git needed — easiest)
1. Open the GochamazeVox GitHub page in your browser.
2. Click the green **`<> Code`** button near the top right, then click **`Download ZIP`**.
3. Right-click the downloaded ZIP file and choose **Extract All...**.
4. Place the extracted folder somewhere easy to find (for example, `C:\Tools\GochamazeVox`).
   - Avoid paths with very long names or special symbols.

### Option B: Clone with Git
If you use Git, run:
```powershell
git clone https://github.com/YukinobuKurata/GochamazeVox.git
```

---

## Step 2: Run First-Time Setup (Only Needed Once)

1. Open the `GochamazeVox` folder, then open the **`scripts`** folder inside it.
2. Double-click **`setup.bat`**.
3. A black command window will open and prepare GochamazeVox automatically.
   - This may take a few minutes the first time.
   - Please wait until it finishes and says setup is complete.
   - Your existing `Irodori-TTS` folder will **not** be changed.

---

## Step 3: Launch GochamazeVox

1. In the **`scripts`** folder, double-click **`start.bat`**.
2. A black window will appear — **please leave this window open while using GochamazeVox** (it is the local engine running on your PC).
3. After a few seconds, your web browser will automatically open `http://127.0.0.1:8765`.
   - Everything runs locally on your PC; your scripts and voices are not sent to external servers.
   - **Switching UI Language**: GochamazeVox automatically matches your browser language on first launch (English or Japanese). You can switch anytime by clicking **`JA / EN`** in the top-right corner (or in **Settings → Appearance & Language**).

---

## Step 4: Connect Your Existing Irodori-TTS Folder (First Time Only)

1. Click the **Settings** tab at the top of the screen.
2. Check the **Irodori-TTS Folder** and **Python Path** fields.
   - If they are already filled in automatically, you are good to go!
   - If they are empty, select your existing `Irodori-TTS` folder and its `.venv\Scripts\python.exe` file, then click **Save**.
3. Click the **Diagnostics** button to confirm your GPU, Irodori-TTS, and FFmpeg show green checkmarks.

---

## Step 5: Register Your First Character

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
   - **Quick Add Bar** at the bottom: Type a line and press `Enter`.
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
2. Choose whether to export only adopted takes and pick your preferred filename pattern.
3. Click **Export**, then click **Open Folder** in the notification to immediately see your WAV files along with `manifest.csv` and `manifest.json`!

---

## Step 9: How to Close Safely

When you are finished:
- Double-click **`scripts\stop.bat`**, or simply close the black server window that opened in Step 3.
- Your projects, takes, and settings are automatically saved in the `user-data` folder next to GochamazeVox.

---

## Where to Go Next?

Once you are comfortable with the basics, explore all advanced features (Matrix View, FFmpeg speed/loudness processing, multiple dictionaries, Google Sheets sync, and backups) in:

- **[Full User Guide](USER_GUIDE.md)**
- **[Troubleshooting](TROUBLESHOOTING.md)** (if anything goes wrong)
