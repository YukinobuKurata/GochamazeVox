**English** | [日本語](ja/FOR_V08_USERS.md)

# For version 0.8 users

This page is for people who use GochamazeVox version 0.8 (Irodori-TTS v4 series). It lists what you should know before you start using version 0.9. Please read it **before you extract the 0.9 release ZIP**.

---

## 1. 0.9 is not an update of 0.8, but a separate app

- Version 0.9 is a separate app rebuilt for Irodori-TTS v5. It works only with Irodori-TTS v5, not with Irodori-TTS v4.
- So you do not "update" 0.8 to 0.9. You set up 0.9 anew, in a different folder from 0.8.
- You can leave 0.8 as it is and keep using it.

---

## 2. Data from 0.8 cannot be carried over to 0.9

- Data made in 0.8 (projects, characters, takes, dictionaries, and so on) cannot be used in 0.9, because 0.9 stores its data in a completely different way (a different database structure).
- Starting to use 0.9 does not delete or change your 0.8 data. You can keep using it in 0.8.
- The 0.8 release ZIP and guides are available from the [0.8 release](https://github.com/YukinobuKurata/GochamazeVox/releases/tag/v0.8.5).

---

## 3. Where to extract 0.9

### How the layout differs between 0.8 and 0.9

The 0.8 guide used `C:\Tools\GochamazeVox` as the example for extracting the 0.8 app. In that case, your 0.8 data is in `C:\Tools\user-data`, next to it.

In 0.9, you make one folder named `GochamazeVox` and extract the app into the `app` folder inside it. The 0.9 data is saved in `user-data` next to `app`.

So if 0.8 is in `C:\Tools\GochamazeVox` and you extract 0.9 into `C:\Tools\GochamazeVox\app` as in the 0.9 guide, **0.9 ends up inside the 0.8 folder**. Then, if you later delete the 0.8 folder, the 0.9 app and its data inside it would be deleted too.

### Extract 0.9 outside the 0.8 folder

Extract 0.9 **outside** the 0.8 folder, for example into `C:\Apps\GochamazeVox\app`. `C:\Apps` is only an example; any place outside the 0.8 folder is fine.

```text
C:\Tools\
├─ GochamazeVox\    ← the 0.8 app
└─ user-data\       ← the 0.8 data

C:\Apps\
└─ GochamazeVox\
    ├─ app\         ← the 0.9 app (extract the release ZIP here)
    └─ user-data\   ← the 0.9 data (created automatically the first time you start 0.9)
```

When you follow "[Getting Started (for beginners)](EASY_GUIDE.md)" or "[Getting Started](GETTING_STARTED.md)", read `C:\Tools\GochamazeVox` in them as `C:\Apps\GochamazeVox`.

### Do not extract over the 0.8 folder

If you extract the 0.9 release ZIP over the 0.8 folder (for example `C:\Tools\GochamazeVox`), some 0.8 app files are replaced by 0.9 files. The folder then works as neither 0.8 nor 0.9 (your 0.8 data is safe).

If a confirmation window appears while extracting, saying that files with the same names already exist, the destination is the 0.8 folder. Do not press the button to replace the files; close the confirmation window and check the destination again.

---

## 4. Using 0.8 and 0.9 at the same time

You can start and use 0.8 and 0.9 on the same PC at the same time.

| Item | 0.8 | 0.9 |
|---|---|---|
| Address to open in the web browser | `http://127.0.0.1:8765` | `http://127.0.0.1:8766` |
| Data folder | `user-data` next to the 0.8 app folder | `user-data` next to the 0.9 `app` folder |
| Environment variable to move the data folder | `GOCHAMAZEVOX_DATA_DIR` | `GOCHAMAZEVOX_ITTS_V5_DATA_DIR` |
| Voice generation | The Irodori-TTS v4 folder | The Irodori-TTS v5 folder (set up separately from v4) |

- 0.9 reads neither the 0.8 data folder nor the 0.8 environment variable. 0.9 data never mixes with 0.8 data.
- Because the addresses (port numbers) differ, the display settings the web browser keeps (such as the display language, and light or dark display) are also kept separately.
- Keep the Irodori-TTS v4 folder as it is. 0.9 does not use it. Setting up Irodori-TTS v5 is explained in "[Getting Started](GETTING_STARTED.md)".
- Desktop shortcut: when the 0.9 first-time setup makes a desktop shortcut and a shortcut with the same name (`GochamazeVox`) already exists, 0.9 keeps that shortcut (the 0.8 one) and does not make a new one. If you need a shortcut for 0.9, right-click `start.bat` in the 0.9 `app` folder, then choose **Show more options** → **Create shortcut**.

---

## 5. If 0.8 is connected to an AI app (MCP)

Both the 0.8 and 0.9 instructions use the same example name, `gochamazevox`, when registering with an AI app. To keep the 0.8 registration and use 0.9 as well, register 0.9 under **another name** (for example `gochamazevox-v09`). Registering under the same name replaces the 0.8 registration with 0.9, and the AI app can no longer use 0.8 (the 0.8 app and data stay as they are).

How to register is explained in "3. Connecting" in "[Using MCP](MCP.md)".

---

## 6. If you put 0.9 in the wrong place

Even if 0.9 is in the wrong place, it **stops without writing anything to the 0.8 app or the 0.8 data**. When you double-click the 0.9 `start.bat`, one of these messages appears in the black window.

| Message in the black window | What is happening |
|---|---|
| "is inside a GochamazeVox 0.8 app folder" | 0.9 is inside the 0.8 folder |
| "contains GochamazeVox 0.8 files" | 0.9 was extracted over the 0.8 folder |
| "is a GochamazeVox 0.8 data folder" | The `user-data` next to the 0.9 `app` folder is a 0.8 data folder (for example, 0.9 was extracted next to the 0.8 folder, such as `C:\Tools\GochamazeVox09`, without making an `app` folder) |

How to fix each is explained in "7. Data" in "[Troubleshooting](TROUBLESHOOTING.md)".

---

## 7. When you stop using 0.8

When you no longer use 0.8, you can delete the 0.8 app folder and the 0.8 data folder (for example `C:\Tools\GochamazeVox` and `C:\Tools\user-data`).

- Before deleting, make sure no 0.9 folder is inside the 0.8 folder.
- If you may need the audio or data you made in 0.8 later, move it elsewhere or rename it instead of deleting it.
