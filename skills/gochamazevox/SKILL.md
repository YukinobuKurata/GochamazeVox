---
name: gochamazevox
description: Operate a local GochamazeVox server via its MCP tools or CLI to synthesize character voices, manage scripts, preview/update reading dictionaries, adopt Takes, and export audio with manifests.
---

# GochamazeVox Agent Skill

Use this skill when generating voices, managing dialogue scripts, checking/updating reading dictionaries, or exporting adopted WAV files with **GochamazeVox** (`http://127.0.0.1:8765`).

## 1. Prerequisites & Health Check

1. Always call **`health`** first (MCP tool `health` or CLI `gochamazevox-cli health`).
2. If the MCP error or CLI JSON reports `SERVER_NOT_RUNNING`, **do not try to auto-start it silently**. Report the error to the user and provide the start command:
   ```powershell
   .\scripts\start.ps1 -NoBrowser -Background
   ```
3. To inspect available models, environment status, and the 45 official Irodori-TTS style emojis, call **`diagnostics`**.

## 2. Safety & Prohibited Operations

- **Never call Windows GUI dialog APIs directly** (`/api/v1/system/native-pick`, `/api/v1/system/save-json-dialog`, `/api/v1/system/open-json-dialog`, `/api/v1/system/open-folder`, or `use_native_dialog: true`). They open blocking desktop dialogs and will hang headless agents.
- **Never edit SQLite databases, generated WAV files, or the user's `Irodori-TTS` directory directly.** Always go through the GochamazeVox MCP tools, CLI, or REST API.
- **Ask the user before destructive operations** (deleting projects/dictionaries or restoring full backups).
- **Never misrepresent mock output as real GPU synthesis.** Always check and report `is_mock` when returning synthesized audio.

## 3. Available Interface Options

### Option A: stdio MCP Server (Recommended for MCP-compatible agents)
Install optional MCP dependencies in `backend/`:
```powershell
uv sync --extra mcp
```
Register the stdio MCP server in your agent configuration:
```json
{
  "mcpServers": {
    "gochamazevox": {
      "command": "uv",
      "args": ["--directory", "<GochamazeVox-dir>/backend", "run", "--locked", "--extra", "mcp", "gochamazevox-mcp"]
    }
  }
}
```
Override the server URL with `GOCHAMAZEVOX_BASE_URL` if running on a custom port.

### Option B: Non-Interactive JSON CLI (Zero extra dependencies)
Run from `<GochamazeVox-dir>/backend`:
```powershell
uv run gochamazevox-cli health
uv run gochamazevox-cli list-characters
uv run gochamazevox-cli quick-synthesize --text "こんにちは、テストです。" --caption "明るく元気な女性の声"
```
Commands that pass argument parsing emit UTF-8 JSON (`{"ok": true, "data": ...}` or `{"ok": false, "error": ...}`). Exit codes are `0` for success, `1` for a command/API error, and `2` for an unreachable server (`error.code == "SERVER_NOT_RUNNING"`). Argument parsing errors also exit with `2` and print usage to stderr. `--help` prints help text. Check for a JSON error before treating exit `2` as a connection failure.

## 4. Standard Workflows (13 Core Tools)

### A. Quick Single-Line Synthesis (Fastest)
1. Call `list_characters` if using an existing character (`character_slug` or `preset_id`).
2. Call `quick_synthesize` with `text` (+ optional `caption`, `character_slug`, `speed`, `target_seconds`, `seed`).
3. Report the resulting `record.file_path`, `record.duration_ms`, `warnings`, and `is_mock`.

### B. Batch Script Synthesis & Export
1. `list_characters` → confirm `slug` values (or omit to use the built-in unassigned slot).
2. `create_project` (or `list_projects` to reuse an existing project).
3. `add_dialogues` → pass `project_id` and `items` (each with `text`, optional `external_id`, `character_slugs`, `caption`, `category`). Collect the returned `dialogue_character_ids`.
4. `generate_and_wait` → validates configs, enqueues jobs (`optimize_model_lora` by default), polls only those specific `job_ids`, and returns `takes_by_dialogue_character` plus any `failed_jobs`.
5. `list_takes` / `adopt_take` → review and adopt the desired Take per assignment.
6. `export_audio` → copies adopted WAVs non-destructively and generates `manifest.json` and `manifest.csv`. Report `output_dir`, exported count, and `verified`.

### C. Reading Control (Inline Ruby & Dictionary)
- For one-off pronunciation fixes without changing subtitles, use inline ruby in `text`: `|漢字《よみ》`.
- To check how a line will be read before synthesis, call `preview_dictionary`.
- To register a recurring term, call `add_dictionary_entry` (`surface`, `reading`; defaults to the active `global` dictionary) and check `impact_summary`.

## 5. Completion Report Checklist
When finishing a voice generation task, always report:
- Generated or exported WAV file paths (and manifest paths if exported)
- Adopted Take IDs / duration (`duration_ms`)
- Any `warnings` or failed jobs (`error_code` / `error_message`)
- Whether synthesis ran on real GPU (`is_mock: false`) or mock engine (`is_mock: true`)
