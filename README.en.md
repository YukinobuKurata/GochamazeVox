[日本語](README.md) | **English**

# GochamazeVox

<p align="center">
  <img src="docs/images/hero-banner.jpg" alt="GochamazeVox — Character Voices for the Stories You Tell" width="100%" />
</p>

**▼ Intro video: With the Voices You Choose, Your Story Takes Flight (Japanese audio and captions)** ([Watch on YouTube](https://www.youtube.com/watch?v=v6DBERUs86c))

https://github.com/user-attachments/assets/fd38cd5b-d0e4-43e8-a822-eecd7954b60d

**▼ Intro video: As Voices Gather, the Curtain Rises (Japanese audio and captions)** ([Watch on YouTube](https://www.youtube.com/watch?v=a9RUDLn-vVo))

https://github.com/user-attachments/assets/dc353c41-a7da-4acc-9708-a00068c853c9

**▼ Intro video: As Many Vocal Expressions as There Are Stars (Japanese audio and captions)** ([Watch on YouTube](https://www.youtube.com/watch?v=Pqm1z0otq4g))

https://github.com/user-attachments/assets/9f270d4f-8847-4dca-964c-68d158fa9a14

**▼ Intro video: How do you say that station name? Set pronunciations with ruby and the dictionary (Japanese audio and captions)** ([Watch on YouTube](https://www.youtube.com/watch?v=H03_h1NZexI))

https://github.com/user-attachments/assets/cbfa1b5c-e0d4-44bf-a9dc-f4c3f00dfb3a

**▼ Intro video: How to use the app (v0.9.0 interface, Japanese audio and captions)** ([Watch on YouTube](https://www.youtube.com/watch?v=3P_GU3nJmn0))

https://github.com/user-attachments/assets/66c8a49c-3c0d-489f-98f6-3fd109f1fc7b

GochamazeVox is an app that generates spoken audio for character dialogue and narration in bulk, from scripts for stories, dialogue-driven plays, anime, drama and more.

You can register a voice for each character, audition multiple takes generated with different acting and speaking speeds, and choose the ones to use with 5-star ratings. It also supports linking your script with Google Sheets, Excel and CSV, ruby and a pronunciation dictionary, exporting audio (WAV, MP3) and subtitles (SRT), working with AI agents through MCP, and generating audio on Google Colab. Each project keeps its script and audio together.

GochamazeVox is an app for Windows 11. It uses [Irodori-TTS](https://github.com/Aratako/Irodori-TTS) v5, a speech synthesis AI model, to generate the audio.

> [!IMPORTANT]
> **GochamazeVox version 0.12 works only with Irodori-TTS v5.** It is not an update of version 0.8, but a separate app. If you use 0.8, read "[For version 0.8 users](docs/FOR_V08_USERS.md)" before extracting.

**In v0.12.0 you can compare takes of the same line at different speeds and with different acting directions.**

- **Using the app on its own?** Follow the [beginner guide](docs/EASY_GUIDE.md) to set up Standard, import a script, generate takes, listen and choose one. AI integration is optional.
- **Working with an AI agent?** Set up [production MCP](docs/MCP.md) and the [Agent Skill](docs/AGENT_SKILL.md). Try “Add two calm takes at normal speed and one cheerful, slightly faster take for ID A.” Check the conditions and total in the confirmation form. [PDD 4-step](docs/PDD4.md) requires separate setup.

> For v0.11.x, see [how to update the app, MCP and Skill](docs/GETTING_STARTED.md#update-from-v011x).

> [!WARNING]
> **Updating from 0.9 or v0.10.x**
> Under Settings → Backup and restore, create a **full backup that includes audio**, then follow the instructions for [updating from 0.9](docs/GETTING_STARTED.md#update-from-09) or [updating from v0.10.x](docs/GETTING_STARTED.md#update-from-v010x). The first launch upgrades a schema 8 database to schema 9. A v0.10.x database stays at schema 9.

---

## Screens

<p align="center">
  <img src="docs/images/readme-project-en.png" alt="The Projects screen shows the line list on the left (with speakers Uki Ugayama, Kasane Mochigusa and Akari Koketsubaki), line details at the top right, and star-rated takes at the bottom right" width="100%" />
</p>

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/readme-paste-en.png" alt="The Paste script window shows three pasted lines ready to add" width="100%" /><br />
      <strong>Paste script</strong><br />
      Paste text in the format “Speaker name: Line” to add lines.
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/readme-source-update-en.png" alt="The Import from source script confirmation window lists new lines, changed lines, and conflicts" width="100%" /><br />
      <strong>Import from source script</strong><br />
      Review changes to a Google Sheets, Excel, or CSV script in a list before importing them.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/readme-speakers-en.png" alt="The Speakers screen shows a group of three speakers, with one selected" width="100%" /><br />
      <strong>Set up voices for each speaker</strong><br />
      Set each speaker's voice using reference audio groups, voice descriptions, LoRA, and more.
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/readme-dictionary-en.png" alt="The Dictionary screen shows two entries added to the project dictionary and the line whose pronunciation changes with 小径 → こみち (ID 6)" width="100%" /><br />
      <strong>Fix pronunciation</strong><br />
      When you fix a word's pronunciation in the dictionary, you can see which lines are affected.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/readme-generating-en.png" alt="During batch generation, the Projects screen lists completed and waiting lines, with progress in the bottom bar" width="100%" /><br />
      <strong>Generate in batches</strong><br />
      Generate several lines in one batch and make multiple takes per line. You can also see progress and the time remaining.
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/readme-colab-en.png" alt="The open menu next to Generate shows this PC and Google Colab as options for where to generate" width="100%" /><br />
      <strong>Generate with Google Colab</strong><br />
      Switch between this PC's GPU and Google Colab for generation.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/readme-export-en.png" alt="The Export window shows Adopted audio selected before export" width="100%" /><br />
      <strong>Export</strong><br />
      Export adopted takes with export file names. You can also create subtitles (SRT) and a combined audio file (WAV).
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/readme-ai-estimate-en.png" alt="The Codex CLI window shows the request for project 朝の駅・隔離試験 and the answer: additional takes for three scenarios (3, 4 and 3), the excluded lines and why, and a note that nothing was generated or changed" width="100%" /><br />
      <strong>Ask an AI agent for an estimate</strong><br />
      An example in Codex CLI. Following the Agent Skill, the agent estimates additional takes through a read-only MCP connection.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/readme-ai-confirm-ja.png" alt="At the bottom of a Codex chat in Orca, the GochamazeVox confirmation form shows the connection 127.0.0.1:18766, the action Generate audio, project 朝の駅・隔離試験 and one take to add for script ID A, followed by Yes and No (form text in Japanese)" width="100%" /><br />
      <strong>Confirm before an AI agent's action runs</strong><br />
      The confirmation form that appears when an AI agent (Codex on Orca) asks, through MCP, to generate or export audio. It runs only after you check the connection, project and number of takes and approve. In v0.12.0 the form text is in Japanese.
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/readme-activity-en.png" alt="The Activity window lists rating and adoption from the GUI, and generation requests and results from MCP and the CLI, newest first" width="100%" /><br />
      <strong>Check the activity</strong><br />
      Changes made by AI agents or the CLI are recorded in this app's Activity window. The Origin column tells GUI (this app's screen), MCP and the CLI apart.
    </td>
  </tr>
</table>

---

## What it does

| Step | Details |
|---|---|
| Import the script | Google Sheets, Excel, CSV, or pasted text. Your edits can be written back to the source script |
| Set up voices | For each speaker, register reference audio (recordings whose voice is imitated), a voice description in words, a LoRA, and more. Fix pronunciation with dictionaries |
| Make | Make several clips per line (on this PC's GPU or on Google Colab). One clip is called a "take" |
| Choose | Compare takes with waveforms, rate them with ★, and "adopt" the one to use. Actions can be undone with Ctrl+Z |
| Export | Put the adopted audio into one folder with export file names, plus one combined audio file (WAV), subtitles (SRT), and a manifest (CSV and JSON) |
| Protect | Daily automatic backups, full backup and restore, and project ZIPs |
| Work with AI agents | Ask AI agents such as Codex to check scripts and takes and to estimate generation. AI apps that support confirmation forms can also request generation and export of adopted audio. See [Working with AI agents](#working-with-ai-agents) below |

### Working with AI agents

You can ask AI agents such as Codex to do work in this app in plain language. For example, ask "How many more takes do I need to bring each line with no takes to three?" and the agent checks this app and answers.

| Part | Role | Guide |
|---|---|---|
| Agent Skill | Instructions for the agent on how to use this app: how to verify the connection, how to estimate takes and how to handle confirmation. Download the ZIP file from the [v0.12.0 release page](https://github.com/YukinobuKurata/GochamazeVox/releases/tag/v0.12.0) | [Agent Skill setup](docs/AGENT_SKILL.md) |
| MCP | Lets an AI app connect to this app while it is running. You can register a read-only connection (query and estimate only) and a production connection with confirmation separately | [Using MCP](docs/MCP.md) |
| Command line (CLI) | Type commands to query, estimate, generate and export | [Command line (CLI)](docs/CLI.md) |

With the production MCP server or CLI, select the lines you need and export their adopted takes as individual WAV files.

We recommend starting with the Agent Skill and a read-only MCP connection.

With the CLI, you can list projects and estimate generation while verifying the connection, for example (replace `PROJECT_ID` with a project `id` from the list):

```powershell
$target = @('--url', 'http://127.0.0.1:8766', '--expect-data-dir', 'C:\Tools\GochamazeVox\user-data')
.\gochamazevox.cmd project list @target --json
.\gochamazevox.cmd generate --project-id PROJECT_ID --filter ungenerated --takes 3 --mode total --dry-run @target --json
```

Safety when you work with AI:

- Neither MCP nor the CLI can delete, restore or change settings. You cannot hand those actions to AI.
- With a production MCP connection, generation and export run only after you review the details in the confirmation form shown by the AI app and approve them.
- MCP and the CLI verify the port and data folder you specify, so they do not operate on the wrong app or data.
- In the Agent Skill workflow, you rate (★) and adopt takes yourself in this app.
- The **Activity** window shows in its Origin column whether each change came from the GUI (this app's screen), MCP or the CLI.

The tested AI apps and scope are listed in [Agent Skill setup](docs/AGENT_SKILL.md#tested-scope) and [Using MCP](docs/MCP.md). Confirmation forms and button names differ between AI apps.

---

## Requirements

- Windows 11 (64-bit)
- An NVIDIA GPU (on the author's RTX 4090, the standard model used about 6 GB of GPU memory; the low-memory model uses about half)
- Microsoft Edge
- For local generation, install the [Microsoft Visual C++ Redistributable (x64)](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) and Irodori-TTS v5. Download model weights separately from the app ZIP.

| Model | When to use it | Tested Irodori-TTS revision |
|---|---|---|
| [Standard](https://huggingface.co/Aratako/Irodori-TTS-v5-Small) (default, 40 steps) | Getting started or adjusting guidance | `8761685` |
| [Low-memory](https://huggingface.co/Aratako/Irodori-TTS-v5-Small-Quantized) (INT8) | Reducing GPU memory use | Same as Standard |
| [Fast](docs/PDD4.md) (DeNA PDD, 4 steps) | Auditioning multiple takes on this PC | `671c62b` in a separate folder with its own Python environment |

The selection applies to all projects. Wait for all jobs to finish, including queued and paused jobs, before switching. If a voice doubles or changes abruptly in Fast mode, try another take or switch to Standard. Use Standard for CFG adjustments, LoRA, Speaker Inversion, Colab, external tasks, CLI and direct MCP generation. With a compatible [production MCP connection](docs/MCP.md), request an additional PDD take for an individual line.

Instead of this PC's GPU, you can also generate with Google Colab on your own Google account.

---

## Getting started

**Upgrading?** Make a full backup including audio and follow the steps for [0.11](docs/GETTING_STARTED.md#update-from-v011x), [0.9](docs/GETTING_STARTED.md#update-from-09) or [0.10](docs/GETTING_STARTED.md#update-from-v010x).

1. Download `GochamazeVox-v0.12.0-win11.zip` from the [v0.12.0 release page](https://github.com/YukinobuKurata/GochamazeVox/releases/tag/v0.12.0). The ZIP includes the built interface and can start without Node.js. Right-click the ZIP, choose **Extract All**, and extract it into an `app` folder at a short path, such as `C:\Tools\GochamazeVox\app`. Scripts and takes are saved in the neighboring `user-data` folder.
2. Follow the [setup guide](docs/GETTING_STARTED.md) to install Git, uv, Visual C++ x64, the Standard runtime and weights, the codec and the watermarking files.
3. Double-click `start.bat` in the extracted folder. The first time, setup runs automatically.
4. In **Settings** → **Irodori-TTS and model**, enter the v5 folder and model locations, and run the **Environment check**.

If you are not very familiar with computers, follow the **[Getting Started (for beginners)](docs/EASY_GUIDE.md)** from the top. The detailed steps are in **[Getting Started](docs/GETTING_STARTED.md)**. To stop, use `stop.bat`.

---

## How to create a Google OAuth client JSON file

To use scripts in Google Sheets, create an OAuth client in your own Google Cloud and register its JSON file in this app.

1. Create a project in Google Cloud.
2. Enable the Google Sheets API and Google Drive API.
3. Set up the OAuth consent screen, and create an OAuth client of type "Desktop app".
4. Save the JSON file.
5. In this app, choose the saved JSON with **Choose JSON file…** under **Settings** → **Google Sheets**.

For the detailed steps, see **[Google Sheets setup](docs/GOOGLE_SHEETS_SETUP.md)**.

---

## Guides

| Guide | Contents |
|---|---|
| [Getting Started (for beginners)](docs/EASY_GUIDE.md) | For people new to computers. From setup to your first voice |
| [Getting Started](docs/GETTING_STARTED.md) | From setup to your first project, with every option and setting |
| [For version 0.8 users](docs/FOR_V08_USERS.md) | Set up the Irodori-TTS v5 edition in a separate folder and keep using 0.8 |
| [User Guide](docs/USER_GUIDE.md) | Every feature |
| [Troubleshooting](docs/TROUBLESHOOTING.md) | What to do when something goes wrong |
| [Google Sheets setup](docs/GOOGLE_SHEETS_SETUP.md) | Creating the OAuth client and signing in |
| [Command line (CLI)](docs/CLI.md) | Verify the connection, query the app, preview generation, generate and export. Examples use PowerShell |
| [Agent Skill setup](docs/AGENT_SKILL.md) | Install the Agent Skill and ask AI agents such as Codex to estimate additional takes |
| [Using MCP](docs/MCP.md) | Control this app from AI apps |
| [Changelog](CHANGELOG.md) | Changes in each version |

For developers: [architecture](docs/ARCHITECTURE.md) and [data schema](docs/DATA_SCHEMA.md) (in Japanese).

---

## Safety

- This app runs only inside this PC (`127.0.0.1`).
- Take and reference audio files are never overwritten, moved, or deleted automatically.
- The Irodori-TTS v5 folder and models are only read, never changed.
- Google sign-in information is saved only in the data folder, and is never included in logs or backups.

---

## 0.8 introduction videos

These videos show version 0.8, which uses Irodori-TTS v4.

- [About 1-minute introduction](https://www.youtube.com/watch?v=b0We6P-fTb8) (YouTube)
- [Example 1](https://www.youtube.com/watch?v=0PuhykBU84U), [Example 2](https://www.youtube.com/watch?v=PnP5_04TuH8), [Example 3](https://www.youtube.com/watch?v=cePBa1-XAPc) (YouTube)

---

## Acknowledgments, license, and disclaimer

- **License**: the GochamazeVox source code is released under the [MIT License](LICENSE) (`Copyright (c) Yukinobu Kurata`).
- **Unofficial tool**: GochamazeVox is an **unofficial** tool for [Aratako/Irodori-TTS](https://github.com/Aratako/Irodori-TTS) (MIT License, `Copyright (c) 2026 Aratako`). Many thanks to the author and the community for releasing such a wonderful speech synthesis model and framework.
- **Rights to models and audio**: the MIT License applies only to the GochamazeVox source code. Please check the terms of each distributor yourself for trained models, LoRA, Speaker Inversion, reference audio, and the audio you make.
- **Rights to the original characters (not covered by the MIT License)**: the names, illustrations, and voices of the original characters in the introduction videos, README images, and elsewhere (Uki Ugayama, Kasane Mochigusa, Akari Koketsubaki) belong to the author (`Copyright (c) Yukinobu Kurata`) and are not covered by the MIT License. Please do not repost or redistribute them, or use them for voice training or voice cloning.

## Support

- This is open-source software developed by one person.
- Please report bugs and request features in [GitHub Issues](https://github.com/YukinobuKurata/GochamazeVox/issues). Replies and fixes happen at the author's own pace.
- Development happens in a private repository and is published for each release, so outside pull requests are generally not accepted. If you want to suggest code changes, please open an issue first.
