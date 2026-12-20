[日本語](ja/MCP.md) | **English**

# Using MCP (control this app from AI apps)

Start with the read-only registration below. To generate variants, use a separate `--production` registration in a client that supports confirmation forms. After an upgrade, stop the old MCP process and reconnect with the new files. The following workflow targets v0.12.0. Stop if any required tool or capability is missing.

## Production setup

Use the verified production connection only. Check production_readiness_v1 before calling check_production_readiness. A dedicated launch with explicit local inputs also advertises production_setup_v1. Review prepare_production_setup and use apply_production only with the user's confirmation. Keep CSV and generation approvals separate. Recover by setup_request_id and import_request_id before considering a new request. See [setup and recovery](PRODUCTION_SETUP.md).

## Add variants

1. Use the reviewed production connection. After checking the target as described below, verify that `production`, `data_dir_verified` and `client_confirmation` are true in `get_app_info`. Require `production_variants_v1` in `automation`, plus `production_variants_multi` for multiple lines and `production_pdd4` for PDD. Stop if `prepare_variants` is absent. The version alone is insufficient.
2. Record a fresh request ID and verify internal IDs. Request one project and one local model (normal or explicitly requested pdd4), without LoRA. Use distinct lines, distinct variant IDs per line, speed 0.25–4, a nonempty acting direction and 1–20 additional takes per variant. Limit each request to 20 variants and 50 takes in total. Example arguments for `prepare_variants` adding five takes follow.

```json
{"project_id":"PROJECT","request_id":"sample-001","model_kind":"normal","lines":[{"line_id":"LINE","variants":[{"variant_id":"A","speed":1.1,"style_caption":"Calm","count":2},{"variant_id":"B","speed":1.15,"style_caption":"Excited","count":3,"base_seed":12345}]}]}
```

3. Check the estimate. Send only its `review_id` to `apply_production` on that connection. The user reviews all entries once within 15 minutes. Messages over 6,000 characters return `split_variant_review`. Stop if any entry is clipped. Let the user decide whether to split. Never bypass a refusal.
4. On reconnect, verify the target again. Use the request summary below when supported. On older versions, match `get_request` results against `list_takes` per line. Exclude mismatched, unknown, rejected, deleted, missing or inaccessible results. Record temporary choices in the video project. The user makes the final selection.
5. Never resubmit pending or uncertain work. For a failed or canceled job without `replaced_by`, keep its conditions and variant ID, pass its job ID as `resume_job_id`, set `count` to the remainder, omit the seed and review a new request. For a creative revision, omit `resume_job_id` and review separately.

### Read one variant request

On a verified production connection, require both `production_request_summary_v1` and `get_request_summary`. Call the latter with `{"project_id":"PROJECT","request_id":"sample-001","view":"progress"}`. Use `view:"takes"` to include saved candidates. Optionally add `take_ids` with 1–50 unique IDs from this request. A mixed or unknown selection fails as a whole. Stop on errors. This read never authorizes generation.

Counts cover the whole request. Check `status`, `jobs` and `issues` even when `finished` is true, since canceled and failed jobs also finish. Use `get_request` for per-job details before considering retries. Results follow variant and candidate order. Seeds are decimal strings, durations are in seconds and shared runtime metadata is at the top level, otherwise per variant. Skip candidates marked `unavailable` or `mismatch`. Verify the file before use.

To ask Codex for an estimate in plain language, follow [Agent Skill setup](AGENT_SKILL.md).

GochamazeVox 0.9, 0.10, 0.11 and 0.12 include an **MCP server** that lets AI apps such as Claude Code control this app.

**Words**
- **MCP** (Model Context Protocol): a standard way for AI apps to call features of other apps.
- **MCP server**: a small program that offers this app's features to AI apps. The AI app starts it.

---

On a production MCP connection advertising `production_pdd4`, configure the dedicated runtime and request one additional PDD take. Pass `model_kind: "pdd4"` to the generation preview and review the PDD 4-step label before approving. The GUI selection stays in effect for other jobs. CLI and direct MCP generation use the existing models.

## 1. How it works, and safety

- The MCP server only asks this app, while it is running (`http://127.0.0.1:8766`). The same rules and checks as the screen apply.
- **It works only while this app is running.**
- No extra parts are needed. It runs on the Python that this app's setup (`start.bat`) installs.
- **Actions that cannot be taken back, such as deleting and restoring, cannot be given to an AI.** There are no tools for them (see the table below).
- Actions from AI are not part of undo (Ctrl+Z).

---

## 2. What an AI can do

These tables cover a full-access test connection. Read-only connections cannot make changes. With production MCP, listen, adopt and rate takes yourself in the GUI.

| Tool | What it does |
|---|---|
| `list_projects` | List projects |
| `list_lines` | List lines (all / not adopted / needs regeneration / no takes) |
| `list_takes` | List the takes of a line |
| `preview_update_from_source` | The list of what changes before importing from the source script. Nothing changes yet |
| `apply_update_from_source` | Import from the source script with the contents a person approved |
| `generate` | Request a job that makes takes. Returns the job number |
| `generation_status` | View overall progress. Use list_jobs for individual results |
| `rate_take` | Rate a take (★) |
| `adopt_take` | Adopt a take |
| `preview_export_audio`, `export_audio` | Preview and run the export of adopted audio. Options left out use the values chosen last time in that project |

Handle deletion, restores, backups, data cleanup, changes to existing settings and updates to the source script yourself. [Production checks and batch setup](PRODUCTION_SETUP.md) use a separate connection. Filling missing settings and adding speakers require a dedicated launch and confirmation.

When importing from the source script, the MCP server tells the AI to show you the result of `preview_update_from_source` first, and to call `apply_update_from_source` only after you approve.

---

### Twenty additional tools and server compatibility

The table describes full access for an isolated test installation. A full registration offers 31 tools and a read-only registration offers 11. Start daily use with a read-only registration. Add a separate production registration for actions you intend to approve in a confirmation form. Verify both `tools/list` and `get_app_info`. Data-folder verification for read-only and production registrations requires a supported version and schema 9. [Start with a separate data directory](CLI.md#start-an-isolated-test-copy) for trials.

When upgrading the app from 0.9–0.11 to 0.12, restart the MCP connection with the updated files. Recheck the port, schema and data directory, then request a fresh estimate. Production export writes individual WAV files and management files, including when the adopted take is MP3.

| Tool | Purpose |
|---|---|
| `get_app_info` | Check app identity, version, schema and capabilities |
| `get_project` | Summarize generation and adoption for one project |
| `list_speakers`, `get_speaker` | Inspect speakers and reference groups |
| `get_line`, `get_take` | Inspect a specific line or take and its settings |
| `preview_generation` | Preview local workload, exclusions and warnings |
| `get_request`, `list_jobs`, `get_job` | Recover by request ID and inspect completed counts, remaining work and errors |
| `retry_job`, `cancel_job` | Retry the remaining takes of a failed local job or cancel one local job |
| `create_project`, `set_source` | Create an empty project or connect a source script |
| `add_lines`, `update_lines` | Append lines or apply a batch of selected field changes |
| `preview_reading`, `list_dictionary_entries`, `add_dictionary_entry` | Preview pronunciation, inspect dictionaries and add an entry |
| `reject_take` | Set or clear rejection. Rejecting an adopted take clears adoption |

### Generate and reconnect

1. Resolve the project ID, list lines with `filter=ungenerated` (enabled lines with zero undeleted takes) or `filter=all`, and check disabled lines, pending work and rejected takes. Use internal IDs for writes. If no lines match, report 0 targets without calling `generate`.
2. When automation includes `generation_preview` and `request_id`, call `preview_generation` with `project_id`, `line_ids`, `count` (1–20 per line) and `mode`. Previews never create jobs. Distinguish the three common goals (for a line with 2 existing takes: 0, 1 and 3 additions respectively): ungenerated-only up to 3 (`filter=ungenerated` + `mode=total`), all enabled up to 3 (`filter=all` + `mode=total`), or add 3 more (`mode=add`). Mode `total` subtracts saved takes (`existing`) and remaining queued/running work (`pending`) without double-counting (for example, 2 queued takes with `count=3, mode=total` adds 1). Under the existing rule, undeleted rejected takes still count in `existing` (excluded from `ungenerated`), while `rejected` and `adoptable` show that adoptable candidates are 0; deleted rejected takes are not counted in `existing`. Review exclusions and warnings.
3. Record a fresh request ID, preferably a UUID. Pass it as `request_id` with `preview_token` and the same arguments to `generate`. This workflow is local. If `preview_changed` is returned because script, reading, assets or settings changed, do not submit with the old token—call `preview_generation` again and use a fresh `preview_token` and `request_id`. The original three-argument call uses the app's configured location, which can be Google Colab. Obtain consent before using Colab.
4. After a disconnect, check `get_request` first. A different ID creates a new request. Use `project_id` and `job_ids` with `list_jobs` or `get_job` and check `can_retry` and `error_code`. Specify `project_id` and `job_id` to retry the remaining work of a failed local job (only after a transient failure when `can_retry` is true) or cancel just that job. Jobs that failed with `preview_changed`, or whose conditions changed after preview, have `can_retry = false` and cannot be retried—re-run `preview_generation` and create a new request. Canceled work stays canceled.

### Review changes and check activity

To create a project, connect a script, add or edit lines, add a dictionary entry or change rejection, omit preview_token first. Show the changes to the user. After approval, pass the returned token with exactly the same arguments. Review again after 15 minutes, a restart or a relevant change. The token binds the input to the preview. The agent still needs to obtain actual user consent. Imports use preview_id and a source or app choice for each conflict.

Preview exports with the options intended for execution. Omitted settings, including the destination, may carry over from the previous export. On a compatible server the result includes adopted take IDs and SHA-256 digests. Keep script text and file paths private. If a destination folder previously chosen in the GUI no longer exists, preview and export stop with `export_path_invalid` without falling back to another folder or changing settings automatically. Because MCP cannot change the destination, open **Export** → **Adopted audio** in the GUI, pick a valid folder with **Change…** to refresh the estimate and update the saved destination by exporting, then re-run `preview_export_audio` before exporting.

Choose **View activity…** in the project menu to filter events by time, origin or failure. Origin is a display hint. Activity is read-only and separate from undo.

---

## 3. Connecting

### Register a read-only connection

Use a client that supports local `stdio` connections. The TOML entry below is an example for Codex in Orca. Substitute the verified absolute paths to your app and data folder. For a test copy, register the test port and data folder under a separate name.

```toml
[mcp_servers.gochamazevox-main]
command = 'C:/Tools/GochamazeVox/app/backend/.venv/Scripts/python.exe'
args = ['C:/Tools/GochamazeVox/app/backend/mcp_server.py', '--url', 'http://127.0.0.1:8766', '--expect-data-dir', 'C:/Tools/GochamazeVox/user-data', '--read-only']
```

After reloading, call `get_app_info` first. Verify `version`, `port`, `schema_version=9`, `data_dir_verified=true` and `read_only=true`. If you receive `wrong_data_directory`, check the running app version, schema and data folder along with the port and the absolute path in the registration. Read-only mode offers queries and local previews. Other connections use their own settings.

### Confirm individual production actions

Keep the read-only entry. Register the same command, URL and data folder under a separate name such as `gochamazevox-production`, replacing `--read-only` with `--production`. Use a trusted MCP client that supports form elicitation. Start with `get_app_info` and verify the port, schema 9 and three true flags (`data_dir_verified`, `production`, `client_confirmation`).

- Copy a local CSV into `production-inbox` under the data folder. Give `prepare_csv` the filename and a new project name. Use “skip” for excluded rows. Blank means enabled.
- Use `prepare_reading` with project ID, line ID and the new reading. This preserves the original text.
- Use `prepare_generation` with project ID, line IDs, count, mode (total or add) and a unique request_id. Generation is local with LoRA disabled.
- After listening and adopting in the GUI, use `prepare_export` with the project ID (and optional `line_ids` to limit the export to specific lines) to check individual adopted WAVs and manifests in script order. The export preserves the project's GUI preferences. Custom destinations are blocked.

Stop here for an estimate. To proceed, pass the returned `review_id` to `apply_production` on the same connection. Review the details and explicitly select the affirmative option in the client before submitting. A review expires after 15 minutes or one attempt. After a decline, timeout, restart, changed input or lost response, inspect current state before proceeding. Use `get_request` for generation. Never blindly resend. Adoption, rejection and ratings stay in the GUI. These controls apply to this MCP entry only. Other clients and the HTTP API retain their own behavior.

For generation and export, check the port, operation, project name and ID in the confirmation form. For generation, the number of new takes is shown separately from the target total. For export, check whether it covers the whole project or selected lines, along with the adopted takes and the number of individual WAV files (and any excluded count for selected lines). If the form omits some lines, check the full estimate for the same request.

If the MCP adapter has been updated while an older app process is still running, the generation form may omit the project name and script IDs, and `prepare_export` with `line_ids` stops with `unsupported_automation`. Check the estimate and internal IDs, or request a fresh estimate after restarting the app.

### Request additional PDD takes

Set up the [dedicated runtime and model](PDD4.md) and update the [Skill](AGENT_SKILL.md). Use a client with confirmation forms, such as Codex in Orca. Check that the production connection lists `production_pdd4` under `automation` in `get_app_info` and that `prepare_generation` accepts `model_kind`.

Ask “Estimate two additional PDD takes for line ID 7 in Script A.” The agent uses `model_kind=pdd4`, `mode=add` and `count=2`. A target total (`total`) counts existing and pending takes from all models. Before approving generation, check the PDD 4-step label, lines and additional takes. Listen and adopt in the GUI, then approve per-line WAV export separately. CLI and direct MCP generation do not support PDD.

### Try queries and production in interactive Claude Code

Run Claude Code on the same PC as GochamazeVox. These examples use a separate app copy and test data. Open PowerShell in a dedicated test folder and substitute the verified paths and free port. The local scope keeps the entries personal to the current folder.

```powershell
claude mcp add --scope local --transport stdio gochamazevox-test-read -- "<test app folder>\backend\.venv\Scripts\python.exe" "<test app folder>\backend\mcp_server.py" --url http://127.0.0.1:18877 --expect-data-dir "<absolute test data folder>" --read-only
claude mcp add --scope local --transport stdio gochamazevox-test-production -- "<test app folder>\backend\.venv\Scripts\python.exe" "<test app folder>\backend\mcp_server.py" --url http://127.0.0.1:18877 --expect-data-dir "<absolute test data folder>" --production
```

For a single session, put both entries in a dedicated JSON file under `mcpServers` and launch `claude --strict-mcp-config --mcp-config "<absolute test config path>"`. Use `/mcp` to check that both connections are ready before sending the first request. A production action uses a form showing the proposed change. Answer that form yourself when it appears, in addition to any separate tool permission prompt. To approve, toggle the required field on before selecting **Accept**. If the keys don't work in an embedded terminal, try an interactive session in Windows Terminal.

Clients need local `stdio` for queries and an MCP [elicitation form](https://modelcontextprotocol.io/specification/2025-06-18/client/elicitation) for production. In the Orca tests, the form showed the action and its target, with Yes and No choices. Labels and controls vary by client. Respond to the form that shows the action details in addition to any tool permission prompt.

| Tested client | Verified behavior |
| --- | --- |
| Codex in Orca | Queries and estimates. In isolation, confirmed CSV import, reading edits, audio generation, and adopted-take export |
| Interactive Claude Code 2.1.346 | Queries and estimates in isolation, no change after declining a reading edit, one change after approving in Windows Terminal, and rejection of a reused review ID |

### Full access for an isolated test installation

These examples allow writes. Use the root and port of the separate copy from the [CLI instructions](CLI.md). Check the data folder too.

### Claude Code

Run this in PowerShell:

```powershell
claude mcp add gochamazevox-test -- "<app folder>\backend\.venv\Scripts\python.exe" "<app folder>\backend\mcp_server.py" --url http://127.0.0.1:18877 --expect-data-dir "<absolute test data folder>"
```

### AI apps configured with a settings file (Claude Desktop and others)

```json
{
  "mcpServers": {
    "gochamazevox-test": {
      "command": "<app folder>\\backend\\.venv\\Scripts\\python.exe",
      "args": ["<app folder>\\backend\\mcp_server.py", "--url", "http://127.0.0.1:18877", "--expect-data-dir", "<absolute test data folder>"]
    }
  }
}
```

### When this app runs on a different port

For a pinned connection, specify both the port and folder explicitly and verify them after any change.

### When version 0.8 is also connected to an AI app

If you registered 0.8 as `gochamazevox`, give the 0.9, 0.10, 0.11 or 0.12 connection a separate name, such as `gochamazevox-main` or `gochamazevox-test`. Check the launcher, URL and data folder for each registration.

---

## 4. Example requests

- "Preview bringing ungenerated lines up to three takes each and stop before submitting."
- "Check my request ID and report the remaining work and reasons for failed jobs."
- "Show script changes and duplicate IDs. Wait for approval before importing."

- "In the GochamazeVox project 'Morning park', generate 3 takes for each line that has no takes yet"
- "Check whether that generation has finished"
- "Show me the lines that are not adopted"
- "For lines with takes rated 4 stars or more, adopt the highest-rated take"
- "Export the adopted audio with subtitles"

---

## 5. Troubleshooting

| Problem | Fix |
|---|---|
| The AI says it cannot connect | Check that this app is running. If you changed the port, add `--url` as in section 3 |
| `python.exe` is not found | Follow the [trial startup instructions](CLI.md) to create `backend\.venv` |
| The AI tries to delete something | The MCP server has no tools for deleting. Delete things on the screen |
