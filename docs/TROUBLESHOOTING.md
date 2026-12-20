[日本語](ja/TROUBLESHOOTING.md) | **English**

# Troubleshooting (GochamazeVox 0.12)

Common causes and fixes when something does not work. If this does not solve it, ask for help with the information in [the last section](#8-asking-for-help).

---

## After an upgrade or during AI production

- **Missing auxiliary model** (`aux_model_not_found`). Follow [cache setup](GETTING_STARTED.md) for the standard codec and watermark weights. Match the worker’s cache paths and select “Also check GPU and worker” in Settings. Static diagnostics leave this `not_checked`. For `ref_not_found`, check the speaker’s reference audio instead.
- **Connection failed or tools missing.** Close the old MCP process, check the [new registration](MCP.md) and [Skill](AGENT_SKILL.md). In a fresh chat, verify the version, port, schema 9, data folder, form support and capabilities. Batch setup is disabled on ordinary launches.
- **No response or interrupted work.** Follow [recovery instructions](PRODUCTION_SETUP.md) to check receipts and saved counts using the original request IDs. Never resubmit uncertain work. For a failed or canceled job, first check for a replacement. Review and approve only the missing takes separately.
- **Need to roll back?** [Preserve new audio separately](GETTING_STARTED.md#update-from-v011x) before restoring the old installation.

## 1. Starting

### "Right-click the ZIP → Extract All, then run it" appears

You are running `start.bat` from inside the ZIP. Right-click the ZIP → **Extract All**, then run `start.bat` in the extracted folder.

### The first setup stops

- Check your internet connection. The first setup downloads Python 3.12 and other parts.
- If it says uv was not found, install uv with the Windows steps in [installing uv](https://docs.astral.sh/uv/getting-started/installation/), then run `start.bat` again.
- Setup can fail in OneDrive-synced folders or very long paths. Extract again to a short path such as `C:\Tools\GochamazeVox\app`.
- The setup log is `logs\setup.log` in the data folder.

### The screen does not open, or the port is in use

- This app runs at `http://127.0.0.1:8766`. If another program uses this port, open a terminal in this app's folder and start it on a different port:

  ```powershell
  .\start.bat -Port 8767
  ```

- If you only closed the window, run `start.bat` again to open it.
- If it will not stop, run `stop.bat`, then `start.bat` again.

### Opening it in a browser other than Microsoft Edge

`scripts\start_browser.bat` opens it as a tab in your usual browser.

---

## 2. Items without a ✓ in the environment check

### The worker reports `c10.dll` or `WinError 126`

A missing Visual C++ runtime can cause this error. Install the latest **x64** redistributable from [Microsoft](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist). Stop the app with `stop.bat`, restart with `start.bat` and choose **Also check GPU and worker** under **Settings → Irodori-TTS and model**.

### A model download stalls

Check disk space and connectivity. Make sure another window is not downloading the same files. To retry, stop the affected downloads with `Ctrl+C`. Open a new PowerShell window in the relevant inference folder, run the command below, then repeat the stalled `hf.exe download` command once in that window.

```powershell
$env:HF_HUB_DISABLE_XET = '1'
```

This temporarily changes how Hugging Face transfers files. Close the window when finished. New PowerShell sessions will keep their usual settings.


How to fix items without a ✓ under **Environment check** in **Irodori-TTS and model** in Settings.

| Item | Fix |
|---|---|
| Irodori-TTS v5 folder | Check the folder location (full path). [Getting Started, section 5](GETTING_STARTED.md#5-prepare-the-irodori-tts-v5-folder) |
| v5 version | It differs from the verified version. It may still work, but if you have problems, go back to the verified version (`git checkout 8761685dfca6fa5fd56a4f1db0316f8254a4ee6a`) |
| Python environment | Check that you ran `uv sync --extra cu128` in the Irodori-TTS v5 folder. If you set a Python location, check it too |
| Model | Check the location (full path) of `model.safetensors`. [Getting Started, section 6](GETTING_STARTED.md#6-place-the-models) |
| Tokenizer | Check that a `tokenizer` folder (`tokenizer.json` and `tokenizer_config.json`) is in the model's folder or one folder above it |
| NVIDIA GPU | Check that `nvidia-smi` shows your GPU. If not, reinstall the NVIDIA driver |
| Codec and watermark caches | Run the two commands in [Getting Started, section 7](GETTING_STARTED.md#7-prepare-the-caches). This app does not connect to the internet while generating, so they must be downloaded in advance |
| Inference worker start | Check that all the items above have a ✓. If it still fails, look at the log with **Show the latest log** under **Diagnostics and cleanup** |

> [!WARNING]
> Running `git pull` in the Irodori-TTS v5 folder changes its version. Check the notes for a newer version of this app before you update.

---

## 3. Generating

### Not enough GPU memory

- Set **Model to use** to **Low-memory** in Settings. It uses about half the GPU memory.
- Close other programs that use the GPU (games, image generation, and so on).
- **Release VRAM** under **Diagnostics and cleanup** removes the model from the GPU while you are not generating.
- If this PC's GPU is not enough, you can [generate with Google Colab](USER_GUIDE.md#8-generate-with-google-colab).

### The first generation is slow

The first generation after starting the app loads the model. Meanwhile it says "Getting ready to generate". Later generations are faster.

### The audio cuts off, skips words, or repeats

- Long lines are more stable when split in two.
- Make several takes of the same line and choose one. Each take turns out differently.
- Words that are read wrongly can be fixed with a [dictionary](USER_GUIDE.md#10-dictionaries-fixing-pronunciation) or ruby (`｜漢字《かんじ》`). You can also use **Edit reading and regenerate** in the take's "⋯".
- A quiet, low sound at the very start of a take may be the first syllable, not noise. Listen before you cut it.

### "There is no default reference audio group. Generation is unavailable." appears

The speaker's voice method is reference audio, but there is no default reference audio group. On the Speakers screen, press **Set as default** on a reference audio group, or set the reference audio group in the line details.

### Reference audio shows "Missing or unreadable"

The reference audio file was deleted or is in a format that cannot be read. On the Speakers screen, remove that reference audio and add it again.

### The LoRA is not used

LoRA works only with the standard model. It is not used with the low-memory model. Also check that **Generate without LoRA** in "▾" is off.

---

## 4. Google Colab

### "The Google Colab CLI (the colab command) was not found" appears

Install the Colab CLI and sign in once. If you installed it somewhere not on PATH, enter its location in **Colab CLI location (full path)** under **Generation and Colab** in Settings.

### A GPU takes a long time to get

Depending on how busy Colab is, it can take from a few minutes to over ten minutes. Adjust **GPU wait limit (minutes)** and **GPU preference order** in Settings.

### Worried that Colab is still running

- After generating, it stops automatically after **Auto-stop idle time** in Settings. To stop it right away, press **Stop Colab**.
- Run `colab sessions` in PowerShell to check the sessions you are using.

---

## 5. Google Sheets

### The sign-in expires after about a week

When the OAuth consent screen in Google Cloud is in "Testing", the sign-in expires after about 7 days. Press **Sign in** again under **Google Sheets** in Settings.

### "Google did not allow access" appears

- Check that the **Google Sheets API** and **Google Drive API** are enabled in your Google Cloud project.
- Check that the signed-in Google account can view the spreadsheet.
- Check that your account is in the "test users" of the OAuth consent screen.

### Cannot write back (needs the "view and edit" permission)

Turn on **Write back to source script** in Settings, then sign in again.

See [Google Sheets setup](GOOGLE_SHEETS_SETUP.md) for details.

---

## 6. Notices (Windows notifications)

If no prompt appears when you press **Allow notifications**, or if you did not allow it, allow it in Microsoft Edge's settings:

1. Enter `edge://settings/content/notifications` in Microsoft Edge's address bar.
2. Under "Allow", press "Add" and enter `http://127.0.0.1:8766`.
3. Reopen this app.

While notifications are not allowed, you are notified with a sound only.

---

## 7. Data

### My 0.8 projects and characters are missing

0.12 works only with Irodori-TTS v5, and data from 0.8 cannot be carried over. 0.12 saves its data anew in the `user-data` folder next to the 0.12 app folder. You can keep using 0.8 in its own folder.

### "is a GochamazeVox 0.8 data folder" appears and the app does not start

Version 0.8 also made a `user-data` folder next to its app folder. If the `user-data` next to the 0.12 app folder is a version 0.8 data folder, 0.12 does not use it; it shows this message and stops, so that 0.12 data never mixes with 0.8 data.

Fix it in one of these ways:
- Put the 0.12 app somewhere else from 0.8. For example, extract it into a folder named `app` inside a new folder outside the 0.8 folder, such as `C:\Apps\GochamazeVox\app`.
- If you no longer use 0.8, rename the 0.8 data folder (for example to `user-data-v0.8-itts-v4`).

### "is inside a GochamazeVox 0.8 app folder" appears and the app does not start

This message appears in the black window when you double-click the 0.12 `start.bat`. The 0.12 app folder is inside a version 0.8 app folder: for example, 0.8 is in `C:\Tools\GochamazeVox` and 0.12 was extracted into `C:\Tools\GochamazeVox\app`.

Nothing of 0.8 is broken. But if you later delete the 0.8 folder because you no longer use 0.8, the 0.12 app and its data inside it would be deleted too. To prevent that, 0.12 stops without writing anything.

To fix it:
1. Close the black window with the ✕ (close button) at its top right.
2. Move the 0.12 `app` folder out of the 0.8 folder. For example, make a new folder `C:\Apps\GochamazeVox` and move the whole `app` folder into it, so it becomes `C:\Apps\GochamazeVox\app` (0.12 wrote nothing before stopping, so moving it is enough).
3. Double-click `start.bat` in the moved `app` folder. The 0.12 data is created next to it, in `C:\Apps\GochamazeVox\user-data`.

### "contains GochamazeVox 0.8 files" appears and the app does not start

This message appears in the black window when you double-click the 0.12 `start.bat`. It happens when the 0.12 release ZIP was extracted over a version 0.8 app folder.

- **Your 0.8 data** (the `user-data` folder next to the 0.8 app folder) is untouched. 0.12 stops without writing anything.
- **The 0.8 app** had some of its files replaced by 0.12 files, so the folder works as neither 0.8 nor 0.12.

To fix it:
1. Close the black window with the ✕ (close button) at its top right.
2. Extract the 0.12 release ZIP again into a new, empty folder outside the 0.8 folder (for example `C:\Apps\GochamazeVox\app`).
3. To keep using 0.8 as well:
   1. Rename the mixed folder (for example `C:\Tools\GochamazeVox`) to another name (for example `GochamazeVox-mixed`). Renaming instead of deleting is just to be safe.
   2. Download `GochamazeVox-v0.8.5-win11.zip` from the [0.8 release](https://github.com/YukinobuKurata/GochamazeVox/releases/tag/v0.8.5).
   3. Make a new folder with the same name in the same place as the original 0.8 folder (for example `C:\Tools\GochamazeVox`) and extract it there.
   4. Double-click `start.bat` in that folder. 0.8 uses your existing 0.8 data in the `user-data` next to it.
   5. Once 0.8 works as before, you can delete the renamed mixed folder (for example `GochamazeVox-mixed`).

### Returning to an older version after a schema 9 upgrade

An older app limited to schema 8 stops when it opens a schema 9 data folder. To return to v0.9.0 or the public v0.9.1 release, use the schema 8 backup you made before upgrading.

1. Stop the app and copy the upgraded `user-data` folder, including its audio, to a separate location. Open this copy in a version that supports schema 9 to access edits and takes added after the upgrade.
2. Use the full backup you made before updating. If you use the automatic database snapshot in `backups/pre-migrate`, also get the matching scripts, takes and reference recordings from before the upgrade.
3. Set up the old `app` in a separate folder. For a full backup, copy the pre-upgrade ZIP to the location shown in Backup and restore (by default, `user-data-backups` next to `app`). Schedule the restore, restart the old app and check your scripts and adopted audio. If you use the database snapshot, place it and the matching files in the old app's `user-data` before launching.

### FFmpeg is missing when saving or exporting MP3

Put FFmpeg on PATH or point Settings → File names → FFmpeg location (full path) at the executable. FFmpeg is also used when an export converts the source audio to another format.

### I want to go back to an earlier state

- Actions on the Projects screen can be undone with Ctrl+Z ([Undo and redo](USER_GUIDE.md#7-undo-and-redo)).
- Restore from a full backup in **Backup and restore** in Settings. The restore happens at the next start, and right before it your current data is saved to `backups\pre-restore`.
- Daily automatic backups (database only) are in `backups` in the data folder.

### Not enough disk space

- **Folder usage** under **Diagnostics and cleanup** shows which folders are large.
- **Clean up cache** deletes temporary files (test generation audio, waveform data, and so on).
- Takes you do not use can be deleted with **Delete the files of ✕ takes…** in Takes (deleted files cannot be restored).
- Full backups are never deleted automatically. Delete the ones you do not need from the list in **Backup and restore** in Settings.

---

## 8. Asking for help

Please include one of these when asking for help:

- The file made with **Write diagnostics report** under **Diagnostics and cleanup** in Settings (it contains the version, environment check, settings, usage, integrity check, and latest log; Google sign-in information is not included).
- The output of `diagnose.bat` in this app's folder.
- The logs in `logs` in the data folder.

Ask in [GitHub Issues](https://github.com/YukinobuKurata/GochamazeVox/issues).

## Fast generation fails

[Check the separate runtime and weights](PDD4.md). Once jobs finish, you can return to the standard model in Settings.
