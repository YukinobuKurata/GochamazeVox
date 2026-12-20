[日本語](ja/CLI.md) | **English**

# Generate and export from the command line (CLI)

To ask Codex for an estimate in plain language, follow [Agent Skill setup](AGENT_SKILL.md).

The CLI lets you control the app by typing commands. `gochamazevox.cmd` also runs from Command Prompt and Git Bash. Use `.\gochamazevox.cmd` in Command Prompt and `./gochamazevox.cmd` in Git Bash. The examples on this page use PowerShell, which is included with Windows 11. In another shell, adapt the variable syntax (such as `$data` and `@target`) and PowerShell commands such as `ConvertFrom-Json`.

These examples connect to a running GochamazeVox 0.9, 0.10, 0.11 or 0.12 server on this PC with database schema 9. Set up speakers and lines in the GUI, listen to takes and adopt the ones you want there. [MCP](MCP.md) uses the same projects.

The production [MCP](MCP.md) confirmation form applies only to that registration. Do not use CLI writes to bypass pending, declined or failed requests. Pin the same URL and data folder for diagnostics.

Select Standard in Settings before generating with the CLI. PDD generation is available in the local GUI and through compatible production MCP connections.

## Verify the running application

Run this from the app root for a regular installation. If you use a different data folder, specify the absolute path you verified beforehand. Stop if verification fails.

```powershell
$data = Join-Path (Split-Path -Parent $PWD.Path) 'user-data'
$target = @('--url', 'http://127.0.0.1:8766', '--expect-data-dir', $data)
.\gochamazevox.cmd health @target --json
if ($LASTEXITCODE -ne 0) { throw 'Wrong server or data' }
.\gochamazevox.cmd project list @target --json
```

Check port 8766, data_dir_verified true and schema 9. Supply both `--url` and `--expect-data-dir` on each subsequent command. MCP read-only restrictions apply to that registration only. Do not use the CLI to bypass them.

## Start an isolated test copy

This example starts a set-up copy with an empty data folder and a free port. Run it in a fresh PowerShell session. To upgrade an existing data folder, follow the [backup and update instructions](GETTING_STARTED.md#update-from-09).

```powershell
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$port = 18877
$data = Join-Path (Split-Path -Parent $PWD.Path) ('user-data-test-' + [guid]::NewGuid())
if (Test-Path -LiteralPath $data) { throw 'Data folder exists' }
if ([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port -contains $port) { throw 'Port in use' }
$env:GOCHAMAZEVOX_ITTS_V5_DATA_DIR = $data
$env:GOCHAMAZEVOX_URL = "http://127.0.0.1:$port"
.\start.bat -Background -NoBrowser -NoAutoSetup -Port $port
if ($LASTEXITCODE -ne 0) { throw 'Startup failed' }
$target = @('--url', $env:GOCHAMAZEVOX_URL, '--expect-data-dir', $data)
.\gochamazevox.cmd health @target --json
if ($LASTEXITCODE -ne 0) { throw 'Wrong server or data' }
.\gochamazevox.cmd project list @target --json
```

The CLI accepts `--url`, then GOCHAMAZEVOX_URL, then the default `http://127.0.0.1:8766`. It accepts only HTTP on 127.0.0.1 with an explicit port. It leaves server startup and shutdown to the user. No PATH change is needed. From backend you can also use `.\.venv\Scripts\python.exe -m app.cli --help`.

## Bring lines with no takes up to three takes each

Replace PROJECT_ID with the project ID from the list.

```powershell
$projectId = 'PROJECT_ID'
.\gochamazevox.cmd line list --project-id $projectId --filter ungenerated @target --json
$options = @('generate','--project-id',$projectId,'--filter','ungenerated','--takes','3','--mode','total')
$preview = .\gochamazevox.cmd @options --dry-run @target --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Check the preview' }
$preview.lines | Format-Table line_id,speaker,existing,rejected,adoptable,pending,add,skip,error
$preview.total
```

- Use `ungenerated` for enabled lines with zero undeleted takes, `unadopted` for enabled lines without an adopted take, `stale` for lines marked for regeneration or `all` for the full list. Line listing supports `--offset` and `--limit` (1–500).
- Distinguish the three common goals by combining filter and mode (for a line that already has 2 saved takes, the additions are 0, 1 and 3 respectively):
  - Bring only ungenerated lines up to 3 takes: `--filter ungenerated --takes 3 --mode total`
  - Bring all enabled lines up to 3 takes: `--filter all --takes 3 --mode total`
  - Add 3 more takes regardless of existing ones: `--mode add --takes 3` (with `--filter all` or `--line-id`)
- For specific lines, replace the filter with one or more `--line-id` arguments. Use internal IDs. Generation accepts up to 5,000 lines and 1–20 takes per line. Disabled lines are skipped. Dry runs never create jobs.
- Mode `total` subtracts saved takes (`existing`) and remaining queued/running work (`pending`) without double-counting completed takes in an active job (for example, 2 queued takes with `--takes 3 --mode total` adds 1 take). Mode `add`, the default, requests additional takes. Include `--base-seed` in the preview if needed.
- **Undeleted rejected takes**: under the existing rule, rejected takes whose files have not been deleted still count toward `existing` (so a line with 2 undeleted rejected takes is excluded from `ungenerated` and counted as `existing = 2` in `mode total`), even though `adoptable` is `0` (`rejected = 2`). Deleted rejected takes are not counted in `existing`. Check `rejected` and `adoptable` in the preview (or `takes` and `rejected` in `line list`) before deciding whether to delete rejected files in the GUI or use `--mode add`.
- CLI generation runs locally. Check warnings, skipped lines and totals. Resolve speaker or reference errors before submitting.

Save the request ID before submitting. Supply the preview token to stop on changed targets, script, reading, assets or generation settings. If `preview_changed` is returned (exit code 3), run `--dry-run` again and submit with a new preview token and request ID.

```powershell
$requestId = [guid]::NewGuid().ToString()
$requestId
.\gochamazevox.cmd @options --preview-token $preview.preview_token --request-id $requestId --wait --timeout 1800 @target --json
```

## Reconnect and retry

Run the first command with your saved request ID. Use the other two only for an individual job ID from the result. Retry only after a transient failure.

```powershell
.\gochamazevox.cmd job status --request-id $requestId --wait @target --json
.\gochamazevox.cmd job status --job-id $jobId @target --json
.\gochamazevox.cmd job retry --job-id $jobId --wait @target --json
```

Running the same command with the same request ID reconnects before evaluating the selection again. Use a new ID for a new generation. Without an explicit ID the CLI creates one. A retry keeps completed takes and queues only the remainder of a failed local job when `can_retry` is true. Jobs that failed with `preview_changed`, or whose script, reading, assets or settings changed after preview, have `can_retry = false` and cannot be retried; run `generate --dry-run` again and submit a new request. Canceled jobs stay canceled.

## Export adopted audio

The second command previews the export. Check counts, unadopted lines, stale takes, the destination and remembered options before running the third command.

```powershell
$export = @('export','--project-id',$projectId,'--per-line-srt','--combined-srt','--no-combined-wav','--no-speaker-names','--gap-sec','0.5')
.\gochamazevox.cmd @export --dry-run @target --json
.\gochamazevox.cmd @export @target --json
```

Repeat --line-id to export a selection. Each export gets a fresh directory. Its result includes a file list and, on a compatible server, verification data. Keep these results local. If a destination folder previously chosen in the GUI no longer exists, both preview and export stop with `export_path_invalid` without falling back to the default folder or changing settings automatically. Open **Export** → **Adopted audio** in the GUI, select an existing folder with **Change…**, review the updated estimate and export from the GUI to update the remembered destination, then re-run `--dry-run` in the CLI.

In the project menu, select **View activity…**. Expand a generation event to see related events for its request. Stop only your own test copy with `.\stop.bat` in the same PowerShell session you used to start it.

## Exit codes

Use --json for a single UTF-8 JSON value on stdout. Progress and errors go to stderr. Use --quiet to suppress progress. The default --wait timeout is 3,600 seconds.

| Code | Meaning |
|---|---|
| 0 | Success. Check status for preview, accepted, queued, running, done or skipped |
| 1 | Invalid input, ID or selection |
| 2 | Server or connection unavailable |
| 3 | Review required, incompatible server, conflict or paused queue |
| 4 | Failed, partially completed or canceled |
| 5 | Wait timed out. Generation continues |
| 130 | Ctrl+C interrupted monitoring. No cancellation was sent |

Use `.\gochamazevox.cmd --help` or `.\gochamazevox.cmd --version` for command help and the CLI version.
