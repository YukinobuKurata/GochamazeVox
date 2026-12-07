**English** | [日本語](ja/API.md)

# Local REST API & SSE Specification

This document specifies the local REST API and Server-Sent Events (SSE) interface for automating **GochamazeVox** (`v0.8.4`) from external video production pipelines, CLI scripts, or AI agents (Antigravity CLI, Claude Code, Codex, or MCP clients).

---

## 1. Connection & Security

| Item | Specification |
|---|---|
| Base URL | `http://127.0.0.1:8765` (customizable via `scripts\start.ps1 -Port <port>`) |
| API Prefix | `/api/v1` |
| OpenAPI Schema | `GET /openapi.json` / Swagger UI: `GET /docs` / ReDoc: `GET /redoc` |
| Bind Address | `127.0.0.1` only (never exposed to external networks) |
| `Host` / `Origin` Guard | Rejects requests outside `127.0.0.1`, `localhost`, `::1` with `403 Forbidden` (DNS rebinding & CSRF protection) |
| Auth | No token required for local scripts |
| Encoding | UTF-8 JSON (`Content-Type: application/json`) |

> [!IMPORTANT]
> - All internal IDs (`project_id`, `dialogue_id`, `dialogue_character_id`, `character_id`, `preset_id`, `take_id`, `variant_id`, `dictionary_id`, etc.) are immutable UUID strings. Always key external integrations by ID rather than filename.
> - Voice synthesis and retakes execute asynchronously via `/api/v1/jobs/*`. Wait for completion via SSE (`GET /api/v1/events`) or polling `GET /api/v1/jobs`.

---

## 2. Main Endpoints (137 Paths / 157 Operations)

### 2-0. Quick Generation (Preset-Free Standalone Synthesis & Promotion)

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/v1/quick/synthesize` | Synthesize a standalone WAV from `text` (+ optional `caption`) into `user-data/outputs/quick/` |
| `GET` | `/api/v1/quick/history` | List recent quick generation records and `quick_dir` path |
| `POST` | `/api/v1/quick/{quick_id}/promote-to-project` | Copy WAV into a project as a new Dialogue + Take 1 (non-destructive) |
| `POST` | `/api/v1/quick/{quick_id}/promote-to-reference` | Copy WAV into managed reference assets and optionally create a new character or attach to a preset |

### 2-1. System, Diagnostics, Settings & Maintenance

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/system/health` | Health check (app name, version, engine status) |
| `GET` | `/api/v1/system/diagnostics` | Environment diagnostics (`?probe_worker=true` probes real GPU/VRAM & Irodori capabilities) |
| `GET` | `/api/v1/system/settings` | Get app settings |
| `PUT` | `/api/v1/system/settings` | Patch app settings |
| `GET` | `/api/v1/system/settings/export` | Export settings JSON (OAuth credentials excluded) |
| `POST` | `/api/v1/system/settings/import` | Selective settings JSON import |
| `POST` | `/api/v1/system/unload-model` | Immediately unload TTS model from VRAM |
| `POST` | `/api/v1/system/restart` | Safely restart local server & GPU worker |
| `POST` | `/api/v1/system/bootstrap-local-defaults` | Bootstrap characters from `local_defaults.json` |
| `POST` | `/api/v1/system/browse-files` | List files under allowed asset roots |
| `POST` | `/api/v1/system/native-pick` | Open Windows native file/folder picker |
| `POST` | `/api/v1/system/save-json-dialog` | Save JSON via Windows Save dialog |
| `POST` | `/api/v1/system/open-json-dialog` | Open JSON via Windows Open dialog |
| `POST` | `/api/v1/system/open-folder` | Reveal file/folder in Windows Explorer |
| `GET` | `/api/v1/system/integrity` | SQLite integrity (`integrity_check`/`foreign_key_check`), incomplete WAVs & free disk check |
| `POST` | `/api/v1/system/cleanup-cache` | Safely clean preview/waveform caches & orphaned `.tmp` files |
| `GET` | `/api/v1/system/logs` | Fetch recent secret-masked `backend.log` lines (`?lines=120&level=ERROR`) |
| `POST` | `/api/v1/system/diagnostics-bundle` | Export sanitized diagnostics JSON (no OAuth or dialogue text) |
| `GET` | `/api/v1/files/media` | Stream image/reference audio under allowed roots (`?path=...`) |

### 2-2. Backup & Restore

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/backups` | List managed backups, size estimates & auto-backup settings |
| `POST` | `/api/v1/backups/full` | Create full backup ZIP (SQLite Online Backup API; `include_audio: false` default; OAuth excluded) |
| `POST` | `/api/v1/backups/projects/{project_id}` | Create single-project backup ZIP (optional WAVs) |
| `POST` | `/api/v1/backups/inspect` | Dry-run backup ZIP inspection (Zip Slip, ZIP bomb, schema version, SHA-256) |
| `POST` | `/api/v1/backups/restore/full` | Full restore (`confirm: true` required; auto `pre-restore` snapshot & rollback) |
| `POST` | `/api/v1/backups/restore/project` | Non-destructively restore project ZIP as a new project ID |
| `POST` | `/api/v1/backups/auto-run` | Manually trigger daily auto-backup & retention pruning |
| `DELETE` | `/api/v1/backups/{filename}` | Delete a managed backup file under `user-data/backups/` |

### 2-3. Projects, Script Import/Export & Google Sheets

| Method | Path | Purpose |
|---|---|---|
| `GET` / `POST` | `/api/v1/projects` | List or create projects |
| `GET` / `PATCH` / `DELETE` | `/api/v1/projects/{project_id}` | Get, update, or delete project (preserves generated WAVs) |
| `POST` | `/api/v1/projects/{project_id}/duplicate` | Duplicate project (without Takes) |
| `GET` | `/api/v1/projects/{project_id}/export` | Export portable project JSON |
| `POST` | `/api/v1/projects/import` | Import project JSON as a new project |
| `POST` | `/api/v1/projects/{project_id}/open-output-folder` | Open project output folder in Explorer |
| `POST` | `/api/v1/projects/{project_id}/export-audio/preview` | Preview batch adopted audio export |
| `POST` | `/api/v1/projects/{project_id}/export-audio` | Batch copy adopted audio + `manifest.csv` / `manifest.json` (`escape_csv_formulas` supported) |
| `POST` | `/api/v1/projects/{project_id}/import/preview` | Preview CSV / TSV / Google Sheets column mapping & diff |
| `POST` | `/api/v1/projects/{project_id}/import/commit` | Commit script import (never auto-generates audio) |
| `POST` | `/api/v1/projects/{project_id}/export-csv` | Export Wide or Long CSV (`escape_csv_formulas` supported) |
| `GET` | `/api/v1/import/csv-template` | Download standard CSV template (`?format=wide\|long`) |
| `GET` / `POST` / `DELETE` | `/api/v1/import-mappings`, `/api/v1/import-mappings/{mapping_id}` | Column mapping preset CRUD |
| `GET` | `/api/v1/projects/{project_id}/import-sources` | List past import sources for re-import |
| `GET` / `POST` | `/api/v1/integrations/google-sheets/{status\|credentials\|auth-start\|disconnect\|inspect\|fetch}` | Read-only Google Sheets OAuth2 (`spreadsheets.readonly` only) |

### 2-4. Characters & Presets

| Method | Path | Purpose |
|---|---|---|
| `GET` / `POST` | `/api/v1/characters` | List characters (with presets) or create character |
| `PATCH` | `/api/v1/characters/{character_id}` | Update character |
| `POST` | `/api/v1/characters/reorder` | Reorder characters (syncs with Matrix view) |
| `POST` | `/api/v1/characters/{character_id}/presets` | Create preset |
| `PATCH` / `DELETE` | `/api/v1/presets/{preset_id}` | Update or delete preset |
| `POST` | `/api/v1/presets/{preset_id}/duplicate` | Duplicate preset |
| `GET` | `/api/v1/presets/{preset_id}/export` | Export single preset JSON |
| `GET` / `POST` | `/api/v1/characters/{character_id}/presets/{export\|import}` | Export/import all presets for a character |
| `POST` | `/api/v1/preview/synthesize` | Instant audition synthesis for presets/dictionaries |

### 2-5. Dialogues, Assignments, Bulk Edit & Staleness

| Method | Path | Purpose |
|---|---|---|
| `GET` / `POST` | `/api/v1/projects/{project_id}/dialogues` | List dialogues (with assignments & playable audio) or create one |
| `POST` | `/api/v1/projects/{project_id}/dialogues/bulk` | Bulk add dialogues (up to 500/request) |
| `POST` | `/api/v1/projects/{project_id}/dialogues/reorder` | Reorder dialogues |
| `POST` | `/api/v1/projects/{project_id}/dialogues/normalize-ids` | Zero-pad numeric `external_id` values to 4 digits |
| `POST` | `/api/v1/projects/{project_id}/categories/rename` | Bulk rename/merge/clear categories |
| `POST` | `/api/v1/projects/{project_id}/bulk-edit` | Atomic bulk partial edit across selected rows |
| `PATCH` / `DELETE` | `/api/v1/dialogues/{dialogue_id}` | Update or delete dialogue |
| `POST` | `/api/v1/dialogues/{dialogue_id}/assignments` | Add character assignment to a dialogue |
| `POST` | `/api/v1/projects/{project_id}/assignments/bulk` | Idempotent bulk assignment of `(dialogue, character)` pairs |
| `PATCH` / `DELETE` | `/api/v1/dialogue-characters/{dc_id}` | Update or remove a specific assignment |
| `GET` | `/api/v1/dialogue-characters/{dc_id}/effective-config` | Resolve 6-stage effective config, TTS text, Caption & validation |
| `POST` / `GET` | `/api/v1/projects/{project_id}/staleness/scan`, `/api/v1/projects/{project_id}/staleness` | Scan & list staleness diffs via normalized hash |
| `POST` | `/api/v1/dialogue-characters/{dc_id}/acknowledge-staleness` | Acknowledge staleness warning & keep current take |

### 2-6. Generation Queue, Retakes, Takes, Variants, Waveforms & SSE

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/v1/jobs/validate` | Batch-validate effective configs before queuing |
| `POST` | `/api/v1/jobs/enqueue` | Enqueue batch synthesis (`num_candidates: 1..4`, `order_strategy: script_order\|optimize_model_lora\|by_character`) |
| `POST` | `/api/v1/dialogue-characters/{dc_id}/retake` | Enqueue retake (new/same/fixed seed, overrides, multi-candidate) |
| `GET` | `/api/v1/jobs` | List queue jobs, progress summary & ETA (optional filters: `?job_ids=...&project_id=...&status=...`) |
| `GET` | `/api/v1/jobs/{job_id}` | Get a single generation job by ID |
| `POST` | `/api/v1/jobs/pause`, `/api/v1/jobs/resume` | Pause or resume queue |
| `PATCH` | `/api/v1/jobs/{job_id}` | Update queued job priority |
| `POST` | `/api/v1/jobs/reorder` | Reorder queued jobs |
| `POST` | `/api/v1/jobs/{job_id}/cancel`, `/api/v1/jobs/{job_id}/retry` | Cancel or retry a job (`failed` / `interrupted` / `cancelled`) |
| `GET` | `/api/v1/dialogue-characters/{dc_id}/takes` | List Takes (with immutable snapshots) |
| `GET` | `/api/v1/takes/{take_id}/audio`, `/api/v1/takes/{take_id}/waveform` | Stream Take WAV / cached 160-point peak waveform |
| `PATCH` | `/api/v1/takes/{take_id}/review` | Save review status, issue tags & notes |
| `POST` | `/api/v1/dialogue-characters/{dc_id}/adopt/{take_id}` | Adopt a Take |
| `GET` | `/api/v1/dialogue-characters/{dc_id}/variants` | List `AudioVariant` items |
| `POST` | `/api/v1/takes/{take_id}/variants/speed`, `/api/v1/takes/{take_id}/variants/process` | Non-destructive FFmpeg speed / unified audio processing |
| `POST` | `/api/v1/projects/{project_id}/variants/speed-batch`, `/api/v1/projects/{project_id}/variants/process-batch` | Batch non-destructive FFmpeg processing |
| `GET` / `PATCH` / `DELETE` | `/api/v1/variants/{variant_id}`, `/audio`, `/waveform`, `/review` | Get, review, or delete a Variant (safely reverts to source Take if adopted) |
| `POST` | `/api/v1/dialogue-characters/{dc_id}/adopt-variant/{variant_id}` | Adopt an `AudioVariant` |
| `GET` | `/api/v1/events` | Real-time SSE stream (`queue_state`, `job_started`, `job_completed`, `job_failed`, `queue_updated`) |

### 2-7. User Dictionaries & Impact Analysis

| Method | Path | Purpose |
|---|---|---|
| `GET` / `POST` | `/api/v1/dictionaries` | List or create dictionaries (`global`/`domain`/`character`/`project`) |
| `PATCH` / `DELETE` / `POST` | `/api/v1/dictionaries/{dictionary_id}`, `/duplicate` | Update, delete, or duplicate dictionary |
| `GET` | `/api/v1/dictionaries/conflicts` | List cross-dictionary and intra-dictionary conflicts/duplicates |
| `GET` / `PUT` | `/api/v1/projects/{project_id}/dictionaries`, `/api/v1/presets/{preset_id}/dictionaries` | Manage dictionary assignments on projects/presets |
| `GET` / `POST` | `/api/v1/dictionaries/{dictionary_id}/entries`, `/entries/bulk` | List, add, or bulk-edit dictionary entries |
| `PATCH` / `DELETE` / `POST` | `/api/v1/dictionary-entries/{entry_id}`, `/duplicate` | Update, delete, or duplicate entry |
| `GET` / `POST` / `DELETE` | `/api/v1/dialogue-characters/{dc_id}/reading-overrides`, `/reading-override`, `/api/v1/reading-overrides/{override_id}` | Per-dialogue / per-assignment overrides & entry exclusions |
| `POST` | `/api/v1/dictionaries/preview` | Preview dictionary + ruby resolution with highlights |
| `POST` / `GET` | `/api/v1/dictionaries/impact-scan`, `/api/v1/projects/{project_id}/dictionary-impact` | Detect Takes whose actual `resolved_tts_text` changed |
| `GET` / `POST` | `/api/v1/dictionaries/export`, `/api/v1/dictionaries/{dictionary_id}/export`, `/api/v1/dictionaries/import`, `/csv-template`, `/import-tabular/{preview\|commit}`, `/export-tabular` | Dictionary JSON / CSV / TSV / Google Sheets import & export |

### 2-8. Audio Library, Confirmed Reuse & External Audio Registry

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/library/audio` | Cross-project search over Takes & Variants |
| `GET` | `/api/v1/library/audio/candidates` | Suggest reuse candidates for an assignment (never auto-adopted) |
| `GET` / `POST` / `DELETE` | `/api/v1/dialogue-characters/{dc_id}/reuse-links`, `/reuse-audio` | Apply or remove confirmed reference-link audio reuse |
| `GET` | `/api/v1/reused-audio/{link_id}/audio`, `/waveform` | Stream reused audio & waveform |
| `GET` / `POST` | `/api/v1/audio-assets` | List or register external/reference audio (`reference`/`managed`) |
| `POST` | `/api/v1/audio-assets/scan-folder` | Batch-scan folder with SHA-256 deduplication |
| `POST` | `/api/v1/audio-assets/verify` | Verify missing/duplicate files across registry |
| `POST` | `/api/v1/audio-assets/promote` | Promote a generated Take/Variant to reference audio |
| `GET` / `PATCH` / `DELETE` | `/api/v1/audio-assets/{asset_id}`, `/audio`, `/waveform` | Stream, waveform, relink, or delete registry asset |

---

## 3. Minimal Python Automation Example (`httpx`)

Register a character with the slug `speaker_a` before running this example. It creates a project, validates the generation settings, waits up to 10 minutes for its own jobs, and exports the Takes created by those jobs. If it stops with an error or times out, check the submitted jobs in the queue before retrying.

```python
import time

import httpx

BASE = "http://127.0.0.1:8765/api/v1"
TERMINAL_FAILURES = {"failed", "cancelled", "interrupted"}


def wait_for_jobs(client, job_ids, timeout_seconds=600.0):
    deadline = time.monotonic() + timeout_seconds
    pending = set(job_ids)
    while pending:
        for job_id in sorted(pending):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"Still waiting for jobs: {sorted(pending)}")
            job = client.get(f"/jobs/{job_id}", timeout=min(30.0, remaining)).raise_for_status().json()
            if job["status"] in TERMINAL_FAILURES:
                detail = job.get("error_message") or job.get("error_code")
                raise RuntimeError(f"Job {job_id}: {job['status']} ({detail})")
            if job["status"] == "completed":
                pending.remove(job_id)
        if pending:
            time.sleep(min(0.5, max(0.0, deadline - time.monotonic())))


def generate_and_export(client):
    health = client.get("/system/health").raise_for_status().json()
    if health["status"] != "ok":
        raise RuntimeError(f"Unexpected health response: {health}")
    chars = client.get("/characters").raise_for_status().json()
    speaker = next((char for char in chars if char["slug"] == "speaker_a"), None)
    if speaker is None:
        raise RuntimeError("Register a character with slug speaker_a before running this example.")

    project = client.post(
        "/projects", json={"name": "Automation Demo", "project_type": "video_script"}
    ).raise_for_status().json()
    bulk = client.post(
        f"/projects/{project['id']}/dialogues/bulk",
        json={
            "items": [
                {"external_id": "0001", "text": "今日は音声制作の流れを解説します。", "character_ids": [speaker["id"]]},
                {"external_id": "0002", "text": "難読語は|鏡板《かがみいた》のようにルビで指定できます。", "character_ids": [speaker["id"]]},
            ]
        },
    ).raise_for_status().json()
    assignment_ids = [d["assignments"][0]["id"] for d in bulk["created"]]
    payload = {"dialogue_character_ids": assignment_ids, "num_candidates": 1, "order_strategy": "optimize_model_lora"}
    validation = client.post("/jobs/validate", json=payload).raise_for_status().json()
    if validation["invalid_count"]:
        raise RuntimeError(f"Generation validation failed: {validation}")

    queued = client.post("/jobs/enqueue", json=payload).raise_for_status().json()
    jobs = queued["enqueued"]
    if not jobs or queued["skipped"] or {job["dialogue_character_id"] for job in jobs} != set(assignment_ids):
        raise RuntimeError(f"Some or all assignments were not enqueued: {queued}")
    wait_for_jobs(client, [job["id"] for job in jobs])

    selections = []
    for job in jobs:
        assignment_id = job["dialogue_character_id"]
        takes = client.get(f"/dialogue-characters/{assignment_id}/takes").raise_for_status().json()
        take = next((t for t in takes if t["job_id"] == job["id"] and not t["is_incomplete"]), None)
        if take is None:
            raise RuntimeError(f"No complete Take found for job {job['id']}")
        selections.append((assignment_id, take["id"]))
    for assignment_id, take_id in selections:
        client.post(f"/dialogue-characters/{assignment_id}/adopt/{take_id}").raise_for_status()

    exported = client.post(
        f"/projects/{project['id']}/export-audio",
        json={"selection_mode": "adopted_only", "include_json_manifest": True, "include_csv_manifest": True},
    ).raise_for_status().json()
    if not exported["verified"]:
        raise RuntimeError(f"Could not verify exported files: {exported}")
    return exported


if __name__ == "__main__":
    with httpx.Client(base_url=BASE, timeout=30.0) as client:
        result = generate_and_export(client)
        print("Exported:", result["output_dir"])
```

---

## 4. Error Responses & Job `error_code` Values

| HTTP Status | Meaning |
|---|---|
| `400 Bad Request` | Parameter conflict, invalid JSON/CSV/ZIP, Zip Slip detected, or checksum mismatch |
| `403 Forbidden` | Disallowed `Host`/`Origin` or file path outside allowed roots |
| `404 Not Found` | Resource or file not found |
| `409 Conflict` | Conflicting operation (e.g., full restore while jobs are running) |
| `507 Insufficient Storage` | Free disk space below `min_free_disk_mb` |

Common `generation_jobs.error_code` values: `INTERRUPTED`, `DISK_FULL`, `LORA_MODEL_MISMATCH`, `SI_MODEL_MISMATCH`, `CUDA_OOM`, `GENERATION_ERROR`.

---

## 5. Built-In AI Agent Interface (CLI, stdio MCP Server & Skill)

GochamazeVox includes a thin AI-agent interface layer (`backend/app/agent/`) built directly on top of this local REST API, exposing 13 core operations while excluding blocking Windows GUI dialog endpoints:

- **CLI** (`gochamazevox-cli` / `python -m app.agent.cli`): After argument parsing, commands emit UTF-8 JSON (`{"ok": true, "data": ...}` or `{"ok": false, "error": ...}`). Exit codes are `0` for success, `1` for a command/API error, and `2` when the server is unreachable and the error object has `error.code == "SERVER_NOT_RUNNING"`. Argument parsing errors also exit with `2` and print usage to stderr. `--help` prints help text. Check for a JSON response and its error code before interpreting exit `2` as a connection failure.
- **stdio MCP Server** (`gochamazevox-mcp` / `python -m app.agent.mcp_server`): install optional MCP support via `cd backend && uv sync --extra mcp` (or `.\scripts\setup.ps1 -Mcp` on Windows). From the backend directory, launch with `uv run --locked --extra mcp gochamazevox-mcp`. Windows updates preserve the installed MCP support.
- **Agent Skill**: see [`skills/gochamazevox/SKILL.md`](../skills/gochamazevox/SKILL.md) for setup snippets and workflows.

Exposed 13 tools/commands: `health`, `diagnostics`, `list_characters`, `quick_synthesize`, `list_projects`, `create_project`, `add_dialogues`, `generate_and_wait`, `list_takes`, `adopt_take`, `export_audio`, `preview_dictionary`, `add_dictionary_entry`.
