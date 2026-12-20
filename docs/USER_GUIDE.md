[日本語](ja/USER_GUIDE.md) | **English**

# User Guide (GochamazeVox 0.12)

> In production MCP, [reviewed variants](MCP.md) add takes with different speeds and acting directions. Line settings, ratings and existing selections stay intact. New takes count toward total and unrated counts. Listen and adopt a variant to see its conditions in Line details. Its intentional speed and direction differences alone do not trigger a remake warning. Changes to the script, reading or reference audio can still show a warning alongside the variant.

This guide covers the GochamazeVox 0.12 interface. See [Getting Started](EASY_GUIDE.md) for a new installation or the upgrade instructions for [0.11](GETTING_STARTED.md#update-from-v011x), [0.9](GETTING_STARTED.md#update-from-09) or [0.10](GETTING_STARTED.md#update-from-v010x). For automation, see [Using MCP](MCP.md) or the [command line (CLI) guide](CLI.md).

**Comparing variants** After your agent adds variants, select the line, play the takes under Line details and adopt one. Intentional speed and acting changes alone no longer trigger a regeneration warning before adoption. Check changes to the text, reading or speaker, and model differences after adoption. If you replace failed or canceled work during the same generation period, progress counts the transferred remainder once.

## Contents

1. [The screens](#1-the-screens)
2. [Projects and source scripts](#2-projects-and-source-scripts)
3. [The line list and line details](#3-the-line-list-and-line-details)
4. [Generate](#4-generate)
5. [Compare and adopt](#5-compare-and-adopt)
6. [Needs-regeneration marks](#6-needs-regeneration-marks)
7. [Undo and redo](#7-undo-and-redo)
8. [Generate with Google Colab](#8-generate-with-google-colab)
9. [Speakers (voice settings)](#9-speakers-voice-settings)
10. [Dictionaries (fixing pronunciation)](#10-dictionaries-fixing-pronunciation)
11. [Export](#11-export)
12. [Backup and restore](#12-backup-and-restore)
13. [Settings](#13-settings)
14. [Where your data is, and safety](#14-where-your-data-is-and-safety)

### Words used in this guide

| Word | Meaning |
|---|---|
| Source script | The Google Sheets, Excel, Calc, or CSV file where your script is written |
| Line | One row of the script (including sound-effect rows) |
| Speaker | The name of the person who speaks the line |
| Take | One audio clip made by one generation. You make several from the same line and choose one to use |
| Adopt | Choose the one take that the line actually uses |
| Reading | The text that is actually read aloud. You write tags and pronunciation fixes here |
| Delivery | How to speak (Style Caption in v5) |
| Voice description | The voice described in words (Voice Caption in v5) |

---

## 1. The screens

Use the tabs at the top to switch between four screens.

| Tab | What you do there |
|---|---|
| **Projects** | List the lines of a script, make takes, compare them, adopt, and export. You usually work here |
| **Speakers** | Register how each speaker's voice is made (reference audio and so on). You can also try test generation |
| **Dictionary** | Make tables that fix pronunciation |
| **Settings** | Irodori-TTS and model, Google, Colab, backups, diagnostics, and more |

The Projects screen has the **line list** on the left, **Line details** at the top right, **Takes** at the bottom right, and the **playback bar** and **generation progress** at the bottom.

---

## 2. Projects and source scripts

One project matches one script (one tab of a source script).

### Make a project

The first time you use this app, a box called **Getting started** is shown in the middle of the window; press the blue **+ New project…** button in it. For later projects, press the **⋯** button at the top left of this app's window and choose **+ New project…** at the top of the menu. You can also choose **+ New project…** at the bottom of the menu that opens from "▾" next to the project name.

In the **New project** window, enter a name in **Project name**, then choose one of the two options below it.

- **From a source script**: choose a file (Excel, Calc, CSV) or Google Sheets, then **Find tabs** → **Next (review contents)**. You can check what will be imported before importing it.
- **Empty project**: write the script inside this app. You can connect a source script later with **Connect or change the source script…**.

### Source script columns

Each column is recognized by its name in the first row. The official English names include `ID`, `Order`, `Generate`, `Speaker`, `Voice description`, `Line`, `Reading`, `Reference set`, `Delivery`, and `Speed` (Japanese column names are recognized too).

- Columns this app does not use (scene, cut, and so on) are kept as they are, as **pass-through columns**.
- If there is an export-file column, the location (full path) of the exported audio can be written into it.

### Make a script by pasting

With **Paste script**, paste text like the following to add lines. You can also paste a table copied from a spreadsheet.

```text
Akari: Good morning!
Uki: Hey, can I tell you something?
```

### Go back and forth with the source script

| Button | What it does |
|---|---|
| **Import from source script** | Brings changes in the source script into this app. First you review a list of what changes (new lines, changed lines, lines gone from the source script, conflicts), then apply it |
| **Write to source script** | Writes your changes in this app (reading, speaker, and so on) back to the source script. You can review it before writing |

- **Conflict**: the same place was changed to different values both in this app and in the source script. You choose which value to keep.
- Lines that disappeared from the source script are not deleted from this app. They move to "lines not in the source script" at the bottom of the list. Their takes are not deleted either.
- To write back to Google Sheets, turn on **Write back to source script** in Settings and sign in with the "view and edit" permission ([Google Sheets setup](GOOGLE_SHEETS_SETUP.md)).
- Reopen the preview after changing the connection or after an hour. If a write finishes only partly or the result is unknown, check the source script before opening a new preview and retrying.

### The project "⋯" menu

You can rename, choose common dictionaries, connect or change the source script, open the source script location, open the project folder, duplicate, save to a ZIP, and remove from the list. A project removed from the list can be brought back with **Undo** in the notice that appears at that time. Its audio files and folder stay on your PC.

---

## 3. The line list and line details

### The line list

- Columns: order, ID, speaker, line, length, state, actions. Drag the right edge of the state column to change its width.
- At the top, filter by speaker and state, and choose the sort order. When sorted by script order, drag the handle on the left to reorder.
- **Selecting**: use the checkboxes on the left. The header checkbox shows a dash when some lines are selected; pressing it clears the selection. When nothing is selected, pressing it selects all lines shown.
- With lines selected, you can: **Generate**, **Edit together…** (speaker, reference audio group, delivery, speed, voice description), generate or skip, **Keep as is** (clear the needs-regeneration mark), and duplicate the checked lines.
- **Batch adoption** applies to checked lines in the current list. Adopt the take played by ▶ for each unadopted line, or remove adoption from the adopted lines. Lines without audio and rejected previews are skipped when adopting. Undo reverses the whole group in one step.
- The row actions on the right let you play (▶), generate, open a folder, remove a line from the list, or duplicate a line. ▶ plays the adopted take. Otherwise it plays the highest-rated non-rejected take, preferring newer takes in a tie. If none qualifies, it plays the latest take, even if rejected.
- With a line selected and focused in the line list (showing the blue outline), press Space to play or pause the same take as ▶. If that take is already playing or paused, Space pauses or resumes at the current position (keeping the queue during continuous playback such as **Play the script through**). Selecting another line and pressing Space starts a single preview from the beginning. When a checkbox, button, or text field is focused, its normal behavior takes priority.

### Line details

At the top right, edit the selected line. Changes are saved automatically after a short pause.
If you click Generate immediately after editing, the app saves the affected lines first. If saving fails, the app keeps your edits and skips generation. Check your edits and click Generate again.

| Field | Contents |
|---|---|
| Speaker | Choose from the list or type. Registered speakers have a colored name tag; unregistered speakers have a dotted circle. Register an unregistered speaker with **＋ Register** |
| Line | The original text, used for subtitles |
| Reading | The text actually read aloud. If empty, the line text is read. Use **Tag ▾** to insert [tags](#tags), and **Ruby** to insert a pronunciation (`｜漢字《かんじ》`) |
| Reference audio group | If empty, the speaker's default reference audio group is used |
| Voice description | A voice described in words, used for unregistered speakers |
| Delivery | How to speak. Putting a tag at the start of the reading sometimes works better |

- **Before sending (the text that is sent)**: check the actual text sent, after dictionaries and tags are applied.
- **Advanced**: speed, seed, and overrides of the five strengths (CFG).
- **Remove this line from the list**: the audio files stay, and **Undo** brings it back.

### Tags

Write `[...]` or `<...>...</...>` in the reading to ask for acting such as laughing or whispering. Pick from the quick reference in **Tag ▾** to insert them. The available tags follow the Irodori-TTS v5 list.

---

## 4. Generate

1. Select lines (under the list), and press **Generate**.
2. In **Takes per line**, set how many takes to make per line.
3. With "▾" to the right of **Generate**, switch where to generate (this PC / Google Colab) and **Generate without LoRA**.

### Generation progress

The bar at the bottom shows overall progress, the current generation's progress, and an estimate of the time left.

- You can **Pause**, **Resume**, and **Cancel**. Under **Details**, check waiting and failed generations, and use **Generate again**.
- The first generation after starting the app loads the model, which takes a while. Meanwhile it says "Getting ready to generate".
- The top bar shows the engine state (starting, loading the model, generating) only when there is something to know.
- When all generation is done, you are notified with a sound and a Windows notification (change this in [Settings](#13-settings)).

---

## 5. Compare and adopt

**Takes** at the bottom right lists the takes of the selected line.

| Control | What it does |
|---|---|
| ▶ | Play or pause |
| Waveform | Plays from the point you press. The played part changes color |
| ★ | Rating (1–5). Press the same star again to clear it |
| ✕ | Marks a take you will not use. Marking the adopted take also un-adopts it |
| Adopt | Makes this take the one this line uses |
| ⋯ | Regenerate with the same seed, edit reading and regenerate, overwrite the line details with this take's generation settings, add this voice to a reference audio group, copy file location (full path), open folder |

- At the top, filter by rating and choose the order (newest, number, rating). You can also switch **Show ✕** and **Play the next take automatically**.
- With **Play the next take automatically** on, start playback in the Takes panel to hear the remaining takes in display order. The setting stays on when you move to another line.
- **Edit reading and regenerate**: fix the reading, then make new takes. You can also register the selected words in a dictionary. The line (subtitle text) does not change.

### Keyboard

**Takes**

| Key | What it does |
|---|---|
| Space | Play or stop |
| ↑ ↓ | Previous or next take |
| J K | Previous or next line |
| 1–5 | Stars |
| 0 | Clear stars |
| X | ✕ |
| Enter | Adopt or un-adopt |

**Line list**

| Key | What it does |
|---|---|
| ↑ ↓ | Previous or next line |
| Space | Play or pause the selected line (same take as ▶) |
| Alt + ↑ ↓ | Reorder lines (only when sorted by script order) |

### Playback bar

**Play the script through** plays the same take as ▶ on each line in display order, skipping lines without audio. Playback leaves adoption unchanged.

- Check the lines you want to hear, then click the text of the line to start from. Checking 2, 4, 6 and 8 and moving the blue outline to 6 plays 6 and 8. All four checks stay in place.
- With no checks, all visible lines are eligible. If the outlined line is outside the selection, playback starts at the first eligible line. Hidden lines are skipped. If there is no audio from the chosen start onward, choose an earlier line.
- The same button changes to **Pause** and then **Resume**. While paused, select another line or change the checks, filters or sort order to start a new sequence.
- When the script ends with the same checks and filters, **Play again** repeats the same range. To hear just the last line, click its text again before playing.
- Open **▾** to choose either playback option.
  - **Restart script from here** starts a new sequence using the current selection, even during a single preview.
  - **Play only adopted takes from the top of the current list** ignores checks and focus.

The bar at the bottom also moves to the previous or next line and sets the playback speed and volume. Press the bar's waveform to jump to that point. While the bar's waveform is selected, ← → move 1 second and Space plays or pauses.

---

## 6. Needs-regeneration marks

If a line's conditions change after its takes were made (reading, the speaker's reference audio, dictionaries, the model in use, and so on), the line and its takes get a **needs-regeneration** mark. What changed is shown in the state column and in the line details.

- To regenerate, just press **Generate**.
- If you do not need to regenerate, clear only the mark with **Keep as is**.

---

## 7. Undo and redo

Actions on the Projects screen can be undone.

| Action | How |
|---|---|
| Undo | Ctrl+Z, or ↶ in the top bar |
| Redo | Ctrl+Shift+Z or Ctrl+Y, or ↷ |

- Hover over ↶ to see what will be undone. After undoing, you can also press **Redo** in the notice at the bottom.
- **Can be undone**: removing lines, reordering, editing together, editing line details (after they are saved), ratings, ✕, adopting and un-adopting, overwriting with generation settings.
- **Cannot be undone**: generating, importing, writing to the source script, exporting, backup and restore, actions on the Speakers and Dictionary screens, and actions from AI (MCP).
- While you are typing in a text field, Ctrl+Z is the normal text undo.
- The undo history is kept per project, only while this app is open (up to 50 actions).
- If the line was changed elsewhere (another tab or an AI), nothing is changed and you see a message that it cannot be undone because it changed elsewhere.

---

## 8. Generate with Google Colab

Instead of this PC's GPU, you can generate with the Google Colab GPU of your own Google account.

### Preparation

1. Install Google's official Colab CLI (the `colab` command) and sign in once, following its instructions.
   - The Colab CLI officially supports Linux and macOS. It worked on the author's Windows 11, but it may not work in every environment.
2. In **Generation and Colab** in Settings, set the Colab CLI location (if empty, it is found on PATH), the GPU preference order, the GPU wait limit, the auto-stop idle time, and the max compute units per run.

### Generate

1. With "▾" to the right of **Generate**, set where to generate to **Google Colab**.
2. The first time, a confirmation window appears. Check what is sent to Colab (reading text, delivery, voice description, reference audio) and agree. You can withdraw your consent in **Generation and Colab** in Settings.
3. Getting a GPU can take a few minutes.
4. When you are done, press **Stop Colab**, or it stops automatically after the time you set.

- Using Colab may cost money or compute units from Google. Setting a compute unit limit is a good idea.
- Speakers with a LoRA can also be generated on Colab (with the standard model).

---

## 9. Speakers (voice settings)

On the **Speakers** screen, register each speaker's voice. If you register a speaker with the same display name as in the script, it is used for that speaker's lines.

- **＋ Add speaker**: register a new speaker.
- **Speaker groups**: boxes for grouping speakers (for example main, supporting, title A). Each speaker belongs to one group. Move them by dragging.
- Add an image, and it appears in the list and in suggestions.

### How the voice is made

| Method | Contents |
|---|---|
| Reference audio | Register recordings whose voice is imitated. A set of recordings is called a **reference audio group**, and each speaker can have several (for example everyday, shouting). One of them is the default reference audio group, used when a line's reference audio group field is empty |
| Voice Caption | Describe the voice in words |
| Speaker Inversion | Use a Speaker Inversion file for v5 |
| None | No voice is specified |

- You can also set the **default delivery, default speed, and seed** (random each time / fixed).
- **LoRA**: register a LoRA folder trained on Irodori-TTS v5-Small. It works only with the standard model.
- Change the five strengths (CFG) under **Advanced**.

Click the folder button next to a reference recording to select the stored copy in File Explorer. Its location and filename may differ from those of the original recording.

### Test generation

With **Test generation** on the right, try the speaker's voice without putting it into a project. If you like a voice, register it as reference audio with "add this voice to a reference audio group".

### Export and import

From the speaker's "⋯", export the speaker settings to a ZIP and import them in another environment (reference audio, image, and LoRA are included).

---

## 10. Dictionaries (fixing pronunciation)

On the **Dictionary** screen, make tables that fix how words are read.

| Dictionary | Where it applies |
|---|---|
| Project dictionaries | Only that project |
| Speaker dictionaries | Only that speaker's lines |
| Common dictionaries | Projects you choose. Make as many as you like |

- From highest priority: **project → speaker → common dictionaries**. Reorder the common dictionaries in the list on the left.
- Entries: word, reading, match type (exact match, English word boundary, ignore case), enabled or disabled, notes.
- When you add or change entries, **Lines whose pronunciation changes** appears on the right. Lines that already have takes get a needs-regeneration mark.
- **Try pronunciation** reads text with the dictionaries applied.
- From "⋯", import from CSV, JSON, or Google Sheets, and export to CSV or JSON. Entries can also be moved or copied to another dictionary.
- Tags in the reading are sent as they are. You can write ruby directly, like `｜赤い花《レッドフラワー》`.

---

## 11. Export

With **Export** at the top, choose what to export.

### Adopted audio

Copies the adopted takes into one folder, with export file names.

- **Target**: all adopted lines, or the selected lines.
- **Location**: by default, `exports\<project name>_date-time\` in the data folder. With **Change…** you can choose another folder, and it is remembered per project. A new folder with the date and time is made every time, so earlier exports are never overwritten. If a previously chosen folder was deleted or moved and no longer exists, the app stops with an error without saving elsewhere or changing settings automatically. Use **Change…** to pick an existing folder so the estimate refreshes, then review and export (exporting updates the remembered destination).
- **Audio format**: choose **WAV (uncompressed, standard)** or **MP3 (smaller size)** (default: WAV). Your choice is remembered per project. Takes already in the chosen format are copied without re-encoding, and takes in the other format are converted. Exporting as MP3 requires FFmpeg.
- **File names**: the script order number is added at the start. The extension matches the chosen audio format (`.wav` or `.mp3`). Change the pattern in **File names** in Settings.
- **manifest**: `manifest.json` and `manifest.csv` contain the line ID, speaker, text, file name, length, rating, pass-through columns, and more. `manifest.json` also records `audio_format`. Use them in video editors and other tools.
- **Also export**:
  - Subtitles (SRT, with times that match the combined audio)
  - Audio with all lines joined into one file (WAV or MP3, matching the chosen audio format). You set the gap between lines (seconds)
  - The speaker's name before each subtitle (for example, Aoi: Good morning)
  - Per-line subtitles (SRT, one for each audio file)
- If some lines are not adopted, or some adopted takes need regeneration, you are told before exporting.
- With **Write to the source script after exporting** checked, the audio locations (full paths) can be written into the source script's export-file column.
- After exporting, **Open folder** opens the export folder.

### Script CSV and more

Saves the lines with the same columns as the source script, to CSV, Excel, or Google Sheets. Use it also to save a script made in an empty project as a table.

---

## 12. Backup and restore

| Kind | Contents |
|---|---|
| Daily automatic backup | Backs up only the database every day. You choose how many days to keep (default 14) |
| Full backup | Puts the database, audio, dictionaries, and speaker settings and files into one ZIP. Make it with **Back up now** in **Backup and restore** in Settings. It is never deleted automatically |
| Project ZIP | Saves one project to a ZIP, which can be imported as a new project in another environment. From the project "⋯" |
| Duplicate project | Duplicates a project in the same environment (you choose whether to copy the takes too) |

- Full backups are saved by default to `user-data-backups` next to the data folder. You can change this in Settings.
- **Restore**: check the contents in the list first, then schedule the restore. The restore happens **the next time this app starts**. Right before it, your current data is saved automatically (`backups\pre-restore`).

---

## 13. Settings

| Section | Contents |
|---|---|
| General | Language (日本語 / English), color mode, completion notices (sound / Windows notification / both; also when stopped partway) |
| Irodori-TTS and model | Irodori-TTS v5 folder, Python location, model to use (standard / low-memory / fast), model locations, environment check |
| File names | Take audio format (WAV / MP3), MP3 quality (192 kbps / 128 kbps), FFmpeg location, and patterns for take file names and export file names |
| Google Sheets | Register client_secret, sign in, write back to the source script |
| Generation and Colab | Where you usually generate, Colab consent, CLI location, GPU order and wait times, compute unit limit |
| Backup and restore | Location, days to keep daily backups, full backups, restore |
| Diagnostics and cleanup | Release VRAM when not generating, integrity check, clean up cache, convert WAV takes to MP3 (with a confirmation window; keeps adopted takes as WAV by default), folder usage, latest log, and a diagnostics report for asking for help |
| Export and import settings | Export this screen's settings to JSON and import them in another environment (Google sign-in information and secrets are not included) |
| About this app | Version, data location, this app's address, links to the guides |

- Changing the model gives needs-regeneration marks to the takes made with the previous model.
- Setting the take audio format to **MP3 (smaller size)** saves newly generated takes and test voices as MP3 (existing WAV files stay as they are, and WAV and MP3 takes can be mixed freely for playback, adoption, and export). Saving, exporting, or converting MP3 requires FFmpeg. Leave **FFmpeg location** empty to detect `ffmpeg` on PATH automatically.
- To free disk space used by existing WAV takes, open **Convert WAV takes to MP3** under **Diagnostics and cleanup** in Settings, choose the target project, MP3 quality, and whether to keep adopted takes as WAV, review the preview, and convert.
- Windows notifications need Microsoft Edge's notification permission. If no permission prompt appears, follow the steps shown under **General** in Settings.

### Fast model

[Set up the dedicated runtime](PDD4.md) before first use.

Use Fast to generate candidates for listening and selection. The initial load can take longer. Check transitions from whispering to speech and listen for doubled voices, especially at the start of a line. Regenerate affected lines with Standard if needed.

1. Select local generation. Finish or cancel all queued, running and paused jobs. In Settings → Irodori-TTS and model, select Fast (DeNA PDD, 4 steps). This selection applies across projects.
2. In the Fast section, specify a separate Irodori-TTS checkout at Git commit `671c62b078acc6477662488d12da8e5814029e45` and its Python executable. Keep the existing runtime for Standard and Low-memory.
3. Select `model.safetensors` from [DeNA v5-Small PDD 4-step](https://huggingface.co/dena-ai/Irodori-TTS-v5-Small-PDD-4step) with the bundled `tokenizer/` alongside it. The runtime needs offline access to the [cached](GETTING_STARTED.md) standard 48 kHz codec and SilentCipher.
4. Run the GPU and worker check to verify the revision, weights, tokenizer, GPU and caches. Generate a short line and check the model in the take details.

Fast uses fixed guidance. Switch back to Standard to apply saved strengths or to use LoRA, Speaker Inversion, Colab, external generation tasks or CLI or direct MCP generation.

---

## 14. Where your data is, and safety

- Your data goes into `user-data` next to this app's folder (for example, if the app folder is `C:\Tools\GochamazeVox\app`, the data is in `C:\Tools\GochamazeVox\user-data`). You can change it with the environment variable `GOCHAMAZEVOX_ITTS_V5_DATA_DIR`.
  - `projects\`: take audio for each project
  - `characters\`: speakers' reference audio, images, and LoRA
  - `exports\`: exports
  - `backups\`: daily automatic backups and the copies saved before a restore
- This app runs only inside this PC (`127.0.0.1`). Other PCs cannot connect to it.
- Take and reference audio files are never overwritten, moved, or deleted automatically.
- Google sign-in information is saved only in `secrets\` in the data folder, and is never included in logs, settings exports, or diagnostic information.
- The Irodori-TTS v5 folder and models are only read, never changed.

You can also control this app from AI apps (such as Claude Code). See [Using MCP](MCP.md).
