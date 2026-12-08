**English** | [日本語](README.ja.md)

# GochamazeVox

<p align="center">
  <img src="docs/images/hero-banner.jpg" alt="GochamazeVox — Character Voices for the Stories You Tell" width="100%" />
</p>

GochamazeVox is a local Windows 11 web application for **batch-generating, managing, auditioning, comparing, retaking, post-processing, and exporting character voices** using [**Irodori-TTS**](https://github.com/Aratako/Irodori-TTS).

GochamazeVox reuses your existing `Irodori-TTS` environment **read-only without modifying it**, while cleanly separating source code from user data (database, generated WAV files, dictionaries, settings, and logs).

> [!NOTE]
> **New to PC setup or IT tools?** Start with the step-by-step **[Getting Started Guide](docs/GETTING_STARTED.md)** — it walks you through downloading, launching with double-clicks, registering your first character, generating voices, and exporting audio in plain language.
>
> **Bilingual Web UI (EN / JA)**: GochamazeVox supports both **English and Japanese** in the web UI. It automatically detects your browser language on first launch, and you can switch anytime via the **`JA / EN`** button in the top bar (or in **Settings → Appearance & Language**), with automatic cross-tab sync.

---

https://github.com/user-attachments/assets/13b5b5b1-21c3-49cc-a9bb-d580925a4778

<p align="center">A ~1-minute introduction video (all voices are generated with GochamazeVox) | <a href="https://www.youtube.com/watch?v=HAZhLMYg8To">YouTube</a></p>

---

## Usage Examples

This example shows how to give each character a distinct voice and use those voices to tell a story.

https://github.com/user-attachments/assets/f1d4d0b0-82ca-4ee1-9018-dc8ad40450a2

<p align="center">Usage example (all voices were generated with GochamazeVox) | <a href="https://www.youtube.com/watch?v=0PuhykBU84U">YouTube</a></p>

This example shows how to fix misreadings with the reading dictionary while keeping the subtitle text unchanged.

https://github.com/user-attachments/assets/b69cd70d-95f3-4a69-82af-780f10f8cc27

<p align="center">Usage example (all voices were generated with GochamazeVox) | <a href="https://www.youtube.com/watch?v=PnP5_04TuH8">YouTube</a></p>

The characters explain the *kagami-ita*, the back panel of a Noh stage with a painting of an old pine tree.

https://github.com/user-attachments/assets/36951986-8397-4987-8f43-dfca91b683da

<p align="center">Usage example (character voices generated with GochamazeVox) | <a href="https://www.youtube.com/watch?v=cePBa1-XAPc">YouTube</a></p>

---

## Table of Contents

- [Usage Examples](#usage-examples)
- [Why GochamazeVox?](#why-gochamazevox)
- [Screenshots](#screenshots)
- [Voice Samples](#voice-samples)
- [Key Features](#key-features)
- [Requirements](#requirements)
- [Quick Start (Download, Setup, Launch, Stop)](#quick-start-download-setup-launch-stop)
- [Directory Structure](#directory-structure)
- [Documentation (3-Tier Guide)](#documentation-3-tier-guide)
- [Architecture Overview](#architecture-overview)
- [Development & Testing](#development--testing)
- [Credits, License & Disclaimer](#credits-license--disclaimer)
- [Support & Contribution Policy](#support--contribution-policy)

---

## Why GochamazeVox?

When creating explainer videos, narration, or character voice libraries with Irodori-TTS, generating lines one by one quickly becomes painful:

- Managing dozens or hundreds of dialogue lines across multiple characters
- Keeping track of which Take you selected, which seed/caption/LoRA produced it, and which lines still need retakes
- Fixing misreadings without rewriting your subtitle text
- Adjusting speaking speed or loudness after generation without overwriting original WAV files
- Exporting adopted voices with clean filenames and a manifest CSV/JSON for video editors

**GochamazeVox** solves all of these in a single local browser-based workbench that runs entirely on your own Windows PC.

---

## Screenshots

[![Dialogue list with the take inspector and waveform player](docs/images/workspace-list-en.png)](docs/images/workspace-list-en.png)

<details open>
<summary>View five more screens</summary>

<table>
  <tr>
    <td width="50%"><strong>Character Matrix</strong><br><a href="docs/images/workspace-matrix-en.png"><img src="docs/images/workspace-matrix-en.png" alt="Dialogue assignments and take status in the character matrix"></a></td>
    <td width="50%"><strong>Quick Generation</strong><br><a href="docs/images/quick-generation-light-en.png"><img src="docs/images/quick-generation-light-en.png" alt="Quick Generation in light mode with a generated clip ready to play"></a></td>
  </tr>
  <tr>
    <td><strong>Character Presets</strong><br><a href="docs/images/presets-en.png"><img src="docs/images/presets-en.png" alt="Character list, preset settings, and audition bench"></a></td>
    <td><strong>Reading Dictionary</strong><br><a href="docs/images/dictionary-light-en.png"><img src="docs/images/dictionary-light-en.png" alt="Reading Dictionary in light mode with three highlighted reading substitutions"></a></td>
  </tr>
  <tr>
    <td><strong>Side-by-Side Take Comparison</strong><br><a href="docs/images/compare-modal-en.png"><img src="docs/images/compare-modal-en.png" alt="Two generated takes with waveforms, review controls, and an adopted take"></a></td>
    <td></td>
  </tr>
</table>

</details>

---

## Voice Samples

> Since **Irodori-TTS** specializes in Japanese speech, the samples below demonstrate Japanese voice generation (with English translations). Click any video to play and unmute the player if necessary.

### 1. Preset-Free Examples Using Official Style Emojis & Captions (5 Patterns)

Generated directly from `text` and `caption` without registering a custom character preset.

<table>
  <thead>
    <tr>
      <th>Sample (Click to Play)</th>
      <th>Scene &amp; Prompt (<code>text</code> / <code>caption</code>)</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="260"><video src="https://github.com/user-attachments/assets/41d45f6a-3841-4838-9d07-7836291a0622" controls></video></td>
      <td>
        <strong>01. Co-Host Dialogue &amp; Reaction (Bright, Energetic Young Woman)</strong><br><br>
        <strong>text:</strong> 😲 えっ、これだけのセリフをボタン一つでまとめて生成できるの！？🤔 でも、漢字の読み間違いとか大丈夫なのかな……😆 あっ、辞書機能で一発で直せるんだ！すごいね！<br>
        <sub><em>EN: "Wait, you can batch-generate all of these lines with one button?! Hmm, what about misread kanji though... Oh, you can fix it right away with the dictionary! Awesome!"</em></sub><br><br>
        <strong>caption:</strong> 明るく元気な若い女性の声。高めでハリのある可愛らしい声質。感情の起伏が豊かで、自然な会話テンポのいきいきとした話し方。<br>
        <sub><em>EN: Bright, energetic young woman's voice with a lively higher pitch, rich emotional shifts, and natural conversational pacing.</em></sub>
      </td>
    </tr>
    <tr>
      <td width="260"><video src="https://github.com/user-attachments/assets/28c9d9d8-761c-42e3-aff6-64a133cf2bb8" controls></video></td>
      <td>
        <strong>02. Situation Voice &amp; Whisper (Soft, Soothing Woman)</strong><br><br>
        <strong>text:</strong> 😮‍💨 ふぅ……今日も一日、本当におつかれさま。👂 ねぇ、ここだけの秘密なんだけど……🫶 あなたが頑張ってるの、ちゃんと見てたよ。🤭 ふふっ、少しは元気出た？<br>
        <sub><em>EN: "Phew... you worked so hard today. Hey, just between us... I've been watching how hard you try. Hehe, feeling a little better?"</em></sub><br><br>
        <strong>caption:</strong> 柔らかく艶のある女性の声。息成分を多く含んだ穏やかな低めの中音域。距離感が近く、優しく包み込むような落ち着いた話し方。<br>
        <sub><em>EN: Soft, breathy, warm woman's voice in a gentle low-mid range; intimate, comforting, and calm delivery.</em></sub>
      </td>
    </tr>
    <tr>
      <td width="260"><video src="https://github.com/user-attachments/assets/8a06d677-2813-4720-9666-91f693d438ff" controls></video></td>
      <td>
        <strong>03. Explainer Video &amp; Narration (Calm Adult Woman)</strong><br><br>
        <strong>text:</strong> 📖 こんにちは。今日は、たくさんのセリフをまとめて管理できる音声制作ツールをご紹介します。⏸️ 😊 ちょっとした絵文字を入れるだけで、声の表情もぐっと豊かになるんですよ。<br>
        <sub><em>EN: "Hello. Today I'll introduce a voice production tool that manages many lines at once. Just adding a few emojis makes the voice much more expressive."</em></sub><br><br>
        <strong>caption:</strong> 落ち着いた大人の女性の声。明瞭で聞き取りやすい中音域。知的で丁寧なナレーション調で、後半は親しみやすく柔らかいトーン。静かなスタジオ録音。<br>
        <sub><em>EN: Calm, articulate adult woman's voice in a clear mid-range; polite narration transitioning into a warm, friendly tone. Clean studio recording.</em></sub>
      </td>
    </tr>
    <tr>
      <td width="260"><video src="https://github.com/user-attachments/assets/f730fd9d-02fe-4a73-91a8-a04fc7852c23" controls></video></td>
      <td>
        <strong>04. Dramatic Urgent Phone Call (Flustered Young Man)</strong><br><br>
        <strong>text:</strong> 📞 もしもし、聞こえますか！？😰 すみません、予定より到着が早まりそうで……！⏩ 今すぐ資料と機材の準備をお願いします、あと三分で着きます！💥 急いで！<br>
        <sub><em>EN: "Hello, can you hear me?! Sorry, we're arriving earlier than planned! Please get the files and gear ready right now—three minutes away! Hurry!"</em></sub><br><br>
        <strong>caption:</strong> 若手の男性の声。少し高めではっきりした声質。切羽詰まった緊迫感のある演技で、息せき切った焦りと勢いのある話し方。<br>
        <sub><em>EN: Young man's clear, slightly higher voice; urgent, breathless panic with rapid, forceful delivery.</em></sub>
      </td>
    </tr>
    <tr>
      <td width="260"><video src="https://github.com/user-attachments/assets/a2585025-d55d-4030-bc8b-f5bd1b498958" controls></video></td>
      <td>
        <strong>05. Game &amp; Movie Trailer Narration (Deep, Resonant Adult Man)</strong><br><br>
        <strong>text:</strong> 📢 🐢 永い眠りから、ついに目覚めの時が来た。⏸️ 💪 さあ、新たな物語の扉を――今、その手で開くのだ！<br>
        <sub><em>EN: "From an endless slumber, the hour of awakening has finally come. Now, open the gates to a new story with your own hands!"</em></sub><br><br>
        <strong>caption:</strong> 深く響く低音の渋い大人の男性の声。威厳と重厚感のある落ち着いた声質。映画の予告編やファンタジーゲームのナレーションのような、堂々として力強い語り口。<br>
        <sub><em>EN: Deep, resonant adult man's voice with gravitas and authority; commanding movie-trailer and fantasy narration style.</em></sub>
      </td>
    </tr>
  </tbody>
</table>

### 2. Custom Character Preset Examples (Original Characters)

Examples generated using custom character presets (built from Irodori-TTS VoiceDesign-derived voices) managed in GochamazeVox.

<table>
  <thead>
    <tr>
      <th>Sample (Click to Play)</th>
      <th>Character &amp; Dialogue (<code>text</code>)</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="260"><video src="https://github.com/user-attachments/assets/dc6294e7-0f7c-4cba-93fe-8f01c304ccc4" controls></video></td>
      <td>
        <strong>Uki Ugayama (穿山うき)</strong><br><br>
        <strong>text:</strong> 😲 わっ、見て見て！こんなにいろんな表現ができるんだね！⏩ しかも絵文字ひとつで話し方まで一気に変えられるなんてすごすぎるよ！😆 これ、楽しくてずっと遊んじゃいそうだよ！<br>
        <sub><em>EN: "Whoa, look! It can do so many expressions! Changing the whole delivery with a single emoji is amazing—I could play with this forever!"</em></sub>
      </td>
    </tr>
    <tr>
      <td width="260"><video src="https://github.com/user-attachments/assets/4c7d4140-f441-499d-8c0c-e3348e0e815e" controls></video></td>
      <td>
        <strong>Kasane Mochigusa (餅草かさね)</strong><br><br>
        <strong>text:</strong> 🤔 あれ、この設定を少し変えるだけで、声の雰囲気がぜんぜん違うんだね？😎 なるほど、コツがわかってきたよ！これなら思い通りの声がつくれるね！💥 よし、この調子でどんどん試してみよう！すごく面白いんだよ！<br>
        <sub><em>EN: "Huh, just tweaking this setting completely changes the vibe of the voice! Oh, I get the hang of it now—let's keep trying more!"</em></sub>
      </td>
    </tr>
    <tr>
      <td width="260"><video src="https://github.com/user-attachments/assets/9b93e2bb-777b-459b-90bb-889291d30167" controls></video></td>
      <td>
        <strong>Akari Koketsubaki (苔椿あかり)</strong><br><br>
        <strong>text:</strong> 🤔 んー、次はどんな声にしようかな？🫣 えへへ、なんだか少し照れちゃうけど、こういうのもいい感じだね！💪 よーし、気合いはバッチリ！これからもっとワクワクする時間のはじまりだよ！<br>
        <sub><em>EN: "Hmm, what kind of voice should we try next? Hehe, it's a little embarrassing, but I like this too! Alright, all fired up—let the fun begin!"</em></sub>
      </td>
    </tr>
  </tbody>
</table>

---

## Key Features

### 1. Safe, Non-Destructive Reuse of Your Existing Irodori-TTS Environment
- Runs its own isolated Python 3.12 backend while invoking your existing `Irodori-TTS` `.venv` (Python 3.10 + PyTorch CUDA) in a separate persistent worker process.
- Keeps the model loaded in VRAM across batch jobs to avoid repeated reload overhead.
- Supports base model switching (`v4.1-Small`, `v4-Large`, `v4.1-Anime`, INT8 quantized, etc.), dynamic PEFT LoRA, Speaker Inversion (`.speaker.safetensors`), Reference Latent, single/multi reference audio, and Caption prompts.
- Probes your local `Irodori-TTS` capabilities on startup and clearly disables unsupported options with reasons in the UI.

### 2. Two Modes & List / Character Matrix Views
- Supports both **Video Script Mode** and **Voice Asset Library Mode** on a unified data model, plus **preset-free synthesis** (built-in **"No Character (Free)"** workspace slot and topbar **Quick Gen** modal with Explorer folder access and one-click promotion to project Takes or new reference-audio characters).
- Assign multiple characters (M:N) to each dialogue line and switch between **List View** and **Character Matrix View** (rows = lines, columns = characters with sticky headers, 1-click assignment, row/column bulk selection, and per-character counts).
- Supports category filtering & bulk category rename/merge, drag-and-drop character ordering, and lightweight virtual scrolling for large scripts (500–1,000+ lines).

### 3. Unified Script Import & CSV Export (CSV / TSV / Google Sheets)
- 3-step import wizard supporting **CSV (UTF-8 / BOM / CP932 auto-detect)**, **TSV copy-paste** from Excel/Sheets, and **read-only Google Sheets OAuth2** (`spreadsheets.readonly` only).
- Supports Wide and Long formats, flexible column mapping presets, duplicate ID policies (skip / update while keeping existing Takes / insert new), and automatic 4-digit zero-padded numeric IDs (`0001`).
- Re-import diff preview highlights changed text, settings, and removed rows without losing existing Takes.

### 4. 6-Stage Configuration Inheritance & Validation
- Resolves generation parameters across 6 stages: App Defaults → Project → Character Preset → Dialogue → Per-Character Assignment → Runtime Override.
- Validates mutually exclusive speaker modes and speed/target-seconds settings before queuing, with an **Effective Parameters Preview** panel.

### 5. Non-Destructive Takes, Parallel Comparison, FFmpeg Post-Processing & Batch Export
- Every generated Take is atomically saved with sequential numbering and an immutable parameter/dictionary snapshot — original WAVs are never overwritten or auto-deleted.
- Supports **Target Duration (`seconds`) mode** and **FFmpeg non-destructive post-processing (`AudioVariant`)**: speaking speed (`atempo`), gain (dB), loudness normalization (LUFS), silence trim/padding, and sample rate conversion (48kHz / 44.1kHz / 24kHz), with A/B comparison against the original Take.
- **Parallel Candidate Comparison Modal** (`C` key) with cached Canvas waveforms, issue tags, notes, and instant adoption.
- **Batch Adopted Audio Export** copies adopted Takes/Variants non-destructively using customizable filename templates (`{YYMMDD}`, `{order}`, `{line_id}`, `{character}`, `{Speaker Inversion}`, `{LoRA}`, `{variant}`, `{target_seconds}`, `{text:N}`, etc.) and generates the selected manifest formats. `manifest.csv` (UTF-8 BOM) and `manifest.json` are both enabled by default.

### 6. Persistent Generation Queue & Crash Recovery
- Single background worker processes queued jobs sequentially with pause, resume, cancel, retry, priority ordering, and model/LoRA grouping to minimize VRAM swaps.
- Automatically recovers incomplete jobs as `interrupted` after unexpected shutdowns.

### 7. Engine-Independent Multi-Dictionary System, Ruby Notation & Official Emoji Palette
- Transforms only the TTS reading text (`resolved_tts_text`) without altering subtitle text (`text`) or original text (`original_text`).
- Deterministic longest-match, non-chaining replacement engine, inline ruby syntax (`|赤い花《レッドフラワー》`), and all 45 official Irodori-TTS style emojis.
- **6-tier dictionary priority** (assignment override > dialogue override > project dictionary > character preset dictionary > domain dictionary > global dictionary), conflict detection, per-entry exclusions, and **dictionary impact diff detection** so you only regenerate lines whose actual TTS text changed.

### 8. Local-First Privacy, Bilingual UI, Backups & Diagnostics
- Binds strictly to `127.0.0.1` with `Host`/`Origin` validation (DNS rebinding & CSRF protection), path traversal & Windows reserved-name guards, and `shell=False` subprocess execution.
- User data (`../user-data/`) stays completely outside the Git repository, with SQLite Online Backup ZIP export/restore (DB-only or with WAVs; Google OAuth credentials always excluded), automatic daily backups, and one-click environment diagnostics.
- Supports **English / Japanese UI switching** (`JA / EN` topbar toggle, browser language auto-detection, cross-tab sync, and `Accept-Language` backend validation/diagnostic messages) as well as **Light / Dark themes**.

### 9. AI Agent Interface (CLI, stdio MCP Server & Agent Skill)
- Includes a thin, safe automation layer (`backend/app/agent/`) built over the local REST API, exposing **13 core operations** (health, diagnostics, character listing, quick synthesis, project/dialogue creation, validation + batch generation & job wait, Take listing/adoption, adopted audio export, and dictionary preview/entry addition) while excluding blocking GUI dialog endpoints.
- **Non-interactive JSON CLI** (`gochamazevox-cli`, zero extra dependencies), **stdio MCP server** (`gochamazevox-mcp`, `uv sync --extra mcp`), and ready-to-use **Agent Skill** ([`skills/gochamazevox/SKILL.md`](skills/gochamazevox/SKILL.md)).

---

## Requirements

- Windows 11 and an internet connection for first setup
- Voice generation requires a CUDA-capable NVIDIA GPU and a working Irodori-TTS installation with its own `.venv` and models.
- **GochamazeVox 0.8.x supports the Irodori-TTS v4 line only** (v4 / v4.1 / v4-Large). Since 2026-12-08 the `main` branch of the official Irodori-TTS repository is v5-only (Python 3.12 or later, a different inference API) and cannot load v4.1 models. **Do not run `git pull` or `uv sync` on the Irodori-TTS folder you connect to GochamazeVox.** To set up a new v4 environment, use the official `v4` tag. See [Troubleshooting](docs/TROUBLESHOOTING.md#irodori-tts-was-updated-to-v5-and-generation-stopped-working).
- FFmpeg is optional for speed, volume, and other audio adjustments. Setup tries to install it with WinGet.

---

## Quick Start (Download, Setup, Launch, Stop)

1. From the official [GitHub Releases](https://github.com/YukinobuKurata/GochamazeVox/releases), download **GochamazeVox-…-win11.zip** under **Assets**.
2. Right-click the ZIP, choose **Extract All…**, and set the destination to `C:\Tools\GochamazeVox` or another short path outside OneDrive. Open the extracted folder that contains `start.bat`.
3. Double-click `start.bat`. Keep the console window open while using the app. First launch prepares Python 3.12 and may take a few minutes. The packaged UI needs no Node.js or pnpm.

GochamazeVox opens at `http://127.0.0.1:8765` in an Edge or Chrome app window when available. To use an ordinary browser tab, double-click `scripts\start_browser.bat` or run `.\start.bat -Browser` in PowerShell. To stop or check the installation, use `stop.bat` or `diagnose.bat` in the same folder.

If **Windows protected your PC** appears, verify the ZIP came from the official Releases page. Then choose **More info → Run anyway** if Windows offers it. You can also right-click the downloaded ZIP before extracting it, open **Properties → General**, tick **Unblock** if shown, and click **Apply**.

Before generating your first voice, connect your existing Irodori-TTS folder and its Python executable in **Settings & Diagnostics**. Follow the [Getting Started guide](docs/GETTING_STARTED.md).

When upgrading, stop the app and extract the new ZIP to the same folder name and parent location after moving the old application folder aside. Scripts, voices, and settings stay in the sibling `../user-data/` folder. Keep that folder in place. See the [upgrade guide](docs/MAINTENANCE.md#3-upgrades--rollback).

### Build from source

Clone the source with Git. Install Node.js 22+ with Corepack and install [uv](https://docs.astral.sh/uv/getting-started/installation/) if WinGet is unavailable. Run `.\scripts\setup.ps1 -Dev` to install development dependencies and build the UI. Launch with `.\start.bat`.

---

## Directory Structure

```text
<parent-folder>/
├── GochamazeVox/          # Source code (Git repository; or main/ in worktree setups)
│   ├── backend/
│   │   ├── app/           # FastAPI + SQLite + domain services (Python 3.12 / uv)
│   │   └── worker/        # Persistent inference worker running inside Irodori-TTS .venv
│   ├── frontend/          # React + TypeScript + Vite (pnpm)
│   ├── scripts/           # Windows setup, start, stop, diagnose, and verification scripts
│   ├── skills/            # Agent Skill (skills/gochamazevox/SKILL.md) for AI agents
│   ├── tests/             # GPU-free automated tests & real-GPU E2E tests (pytest)
│   ├── docs/              # English documentation (docs/ja/ for Japanese)
│   ├── LICENSE            # MIT License
│   ├── README.md          # English README (default)
│   ├── README.ja.md       # Japanese README
│   ├── CHANGELOG.md       # Release history (English)
│   └── CHANGELOG.ja.md    # Release history (Japanese)
└── user-data/             # Auto-created outside Git (DB, WAVs, settings, logs, backups)
```

---

## Documentation (3-Tier Guide)

### Tier 1 & 2: Getting Started
- **[Getting Started Guide (Beginner-Friendly)](docs/GETTING_STARTED.md)** ([日本語](docs/ja/GETTING_STARTED.md)) — Step-by-step guide in plain language for users unfamiliar with IT tools.

### Tier 3: Full Manuals & Reference
- **[User Guide (Full Manual)](docs/USER_GUIDE.md)** ([日本語](docs/ja/USER_GUIDE.md))
- **[Import, Export & Backup Guide](docs/IMPORT_EXPORT.md)** ([日本語](docs/ja/IMPORT_EXPORT.md))
- **[User Dictionary & Reading Control](docs/DICTIONARY.md)** ([日本語](docs/ja/DICTIONARY.md))
- **[Google Sheets Read-Only OAuth2 Setup](docs/GOOGLE_SHEETS_SETUP.md)** ([日本語](docs/ja/GOOGLE_SHEETS_SETUP.md))
- **[Maintenance & Operations Guide](docs/MAINTENANCE.md)** ([日本語](docs/ja/MAINTENANCE.md))
- **[Troubleshooting](docs/TROUBLESHOOTING.md)** ([日本語](docs/ja/TROUBLESHOOTING.md))

### Technical & Developer Documentation
- **[Local REST API, CLI & MCP Specification](docs/API.md)** ([日本語](docs/ja/API.md))
- **[AI Agent Skill (`SKILL.md`)](skills/gochamazevox/SKILL.md)**
- **[Architecture Design](docs/ARCHITECTURE.md)** ([日本語](docs/ja/ARCHITECTURE.md))
- **[Database Schema](docs/DATA_SCHEMA.md)** ([日本語](docs/ja/DATA_SCHEMA.md))
- **[Irodori-TTS Integration & Benchmarks](docs/IRODORI_INTEGRATION.md)** ([日本語](docs/ja/IRODORI_INTEGRATION.md))
- **[Testing & Verification Guide](docs/TESTING.md)** ([日本語](docs/ja/TESTING.md))
- **[Changelog](CHANGELOG.md)** ([日本語](CHANGELOG.ja.md))

---

## Architecture Overview

- **Frontend**: React 19 + TypeScript + Vite (`pnpm`), communicating via REST (`/api/v1/*`) and Server-Sent Events (`/api/v1/events`).
- **Backend**: FastAPI + SQLite (WAL mode, forward-compatible migrations), exposing all core operations via local REST API for CLI / MCP / AI-agent automation.
- **TTS Engine Adapter Layer**:
  - `LocalIrodoriWorkerAdapter` (default): launches `backend/worker/irodori_worker.py` inside your existing `Irodori-TTS` `.venv` and communicates over JSON Lines stdin/stdout.
  - `MockTTSEngineAdapter` (test-only): GPU-free test double for automated tests.

---

## Development & Testing

```powershell
# Backend lint & GPU-free automated tests
cd backend
uv run ruff check app worker ../tests
uv run pytest -v -m "not gpu"

# Frontend typecheck, unit tests & production build
cd ..
corepack pnpm typecheck:frontend
corepack pnpm test:frontend
corepack pnpm build:frontend
```

See [Testing & Verification Guide](docs/TESTING.md) for real-GPU integration tests.

---

## Credits, License & Disclaimer

- **License**: GochamazeVox source code is released under the **[MIT License](LICENSE)** (`Copyright (c) 2026 Yukinobu Kurata`).
- **Unofficial Third-Party Tool & Credits**:
  - GochamazeVox is an **unofficial third-party tool** built for [**Aratako/Irodori-TTS**](https://github.com/Aratako/Irodori-TTS) (MIT License, `Copyright (c) 2026 Aratako`). We are grateful to the Irodori-TTS authors and community.
  - The 45 official style emoji definitions in `backend/app/core/config.py` (`IRODORI_STYLE_EMOJIS`) are referenced from `gradio_emoji_palette.py` in `Aratako/Irodori-TTS` (MIT License).
- **Models & Audio Rights Disclaimer**:
  - The MIT License applies **only to the GochamazeVox source code**.
  - Pretrained TTS model weights, LoRA adapters, Speaker Inversion files, reference audio, and generated audio are subject to their respective licenses, model terms, and voice rights. Please verify and comply with all applicable terms at your own responsibility.
- **Original Characters, Artwork & Voice Samples (Excluded from MIT License)**:
  - All rights to the banner artwork, Social Preview image, screenshots, demo illustrations, and voice samples — including the original characters **Uki Ugayama (穿山うき)**, **Kasane Mochigusa (餅草かさね)**, and **Akari Koketsubaki (苔椿あかり)** — are reserved by the author (`Copyright (c) 2026 Yukinobu Kurata`, **All Rights Reserved**) and are **not covered by the MIT License**.
  - Please refrain from unauthorized reposting, redistribution, voice cloning, or training AI models using these character artworks or voice samples.

---

## Support & Contribution Policy

- GochamazeVox is a **personal open-source project**.
- Bug reports and feature suggestions are welcome via **GitHub Issues**, though responses and fixes are provided on a best-effort, irregular schedule.
- **Pull Requests**: Because development is maintained privately and published per release, unsolicited Pull Requests are generally not expected. If you would like to propose a code change, please open an Issue to discuss it first.
