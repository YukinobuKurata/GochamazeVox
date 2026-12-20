[日本語](ja/PRODUCTION_SETUP.md) | **English**

# Set up production MCP and resume interrupted work

For setup in the GUI, follow [Getting Started](GETTING_STARTED.md). In v0.12.0 (schema 9), [production MCP](MCP.md) can run static checks during an ordinary session. Use the dedicated launch below only to fill missing Standard engine settings or add new speakers with your approval. It cannot replace existing speakers or settings.

## Launch a dedicated session

1. [Set up](GETTING_STARTED.md) a separate app in `C:\VoxSetup\app`, then stop it. Prepare the Standard Irodori-TTS v5 engine and auxiliary models. Create two separate empty folders, `C:\VoxSetup\data` and `C:\VoxSetup\wav`. Put a copy of an approved reference, `narrator.wav`, directly in the latter. On subsequent launches, check the data, pending restores, export location and external connections first.
2. Use trusted local folders without links, network shares or sync. Trust the OS account, runtime and local clients. Keep the API local. The MCP adapter handles confirmation and the host receives file paths. Open PowerShell in `C:\VoxSetup\app\backend`. Enter absolute paths without quotes for the source directory, engine Python and Standard weights. If the engine is already configured, omit the three `Read-Host` lines and the final `--normal $source $python $model`.

```powershell
$port = 18877
$data = 'C:\VoxSetup\data'
$wavFolder = 'C:\VoxSetup\wav'
if ([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port -contains $port) { throw 'Port in use' }
$source = Read-Host 'Irodori-TTS v5 source directory'
$python = Read-Host 'Irodori-TTS v5 python.exe'
$model = Read-Host 'Standard model file'
.\.venv\Scripts\python.exe -B -m app.setup_server --port $port --data $data --inbox $wavFolder --normal $source $python $model
```

You can add WAV files directly to the allowed folder during the session. Alternatively, repeat `--asset narrator-ref $narratorWav` with unique IDs and absolute WAV paths and omit `--inbox $wavFolder` if using individual files only. Keep the engine files unchanged. Startup checks include the source revision, local tokenizer and file hashes. They cannot establish the authenticity of all dependencies or prove GPU readiness.

3. Follow [MCP registration](MCP.md) with a separate name and a form-capable client. Use the executable on the first line and the arguments on the second. Match the launch port and data directory.

```text
C:\VoxSetup\app\backend\.venv\Scripts\python.exe
-B C:\VoxSetup\app\backend\mcp_server.py --production --url http://127.0.0.1:18877 --expect-data-dir C:\VoxSetup\data
```

## Check and review setup

These sample `prepare_production_setup` arguments match the speaker in the [Skill guide](AGENT_SKILL.md). Omit `engine` if you skipped `--normal`. Record a unique request ID before each new submission.

```json
{
  "setup_request_id": "scene01-setup1",
  "engine": {"candidate_id": "normal-local", "policy": "fill_missing"},
  "speakers": [
    {"display_name": "案内役", "voice_mode": "reference", "default_ref_set": "通常",
     "ref_sets": [{"name": "通常", "assets": ["narrator.wav"]}]}
  ],
  "existing": "reuse_exact_or_stop"
}
```

1. Start with `get_app_info`. Verify port, schema 9, `production`, `client_confirmation`, `data_dir_verified` and available tools. Require `production_readiness_v1` in `automation` for diagnostics and `production_setup_v1` for setup changes.
2. Put a CSV copy directly in `production-inbox` under the data folder. Call `check_production_readiness` with `filename` and the required `speakers`, including any needed for excluded lines. Check `blocking_issues` and `suggested_action`. For local Standard WAV production (up to 100 lines), `script.importable` concerns the CSV, `prepared` covers the requested static checks and `ready` concerns estimating after import. Supply both `project_id` and internal `line_ids` after import. Free space and write access are estimates. The check does not run a model, test writes or measure free VRAM. For `engine.auxiliary_cache` set to `not_checked`, select “Also check GPU and worker” in Settings.
3. Review `prepare_production_setup`. For `changes.no_change`, keep the existing IDs and skip approval. Stop on `changes.blocking_issues` or `source_changed` and recheck inputs. Allow up to 10 speakers and 20 uncompressed PCM WAVs, each at most 64 MiB and together at most 256 MiB. Avoid duplicate audio in a set. Use `voice_mode=voice_caption` with `voice_caption` only when requested.
4. For a change, submit the single-use `review_id` to `apply_production` on the same connection within 15 minutes. Personally verify the destination, paths, voice assignments, durations, hashes and final line. Split reviews longer than 6,000 characters. Stop on rejection, cancellation, timeout or uncertainty.
5. Recheck readiness. Review `prepare_csv` with `filename`, `name` and a unique `import_request_id`. After import, verify internal IDs, spoken text, mode, group and reference hash. Stop on mismatches. Review [variants](MCP.md) separately. Setup, import, generation and export each need their own approval. Listen and adopt in the GUI before export.

## Resume safely

- Have the previous operator stop submitting work. Privately record the operator, time, last confirmed step, connection, port, expected data identifier, schema, required features, request IDs, hashes, project and line mappings, known job IDs and next check. Never transfer review IDs or preview tokens.
- Start again with `get_app_info`. Call `check_production_readiness` with `setup_request_id` and, after import, `import_request_id`. Check both completion and `current` in `receipts`. Verify speakers and references. For the returned project, use `list_lines` to check readings and enabled lines. Then diagnose the project with its internal line IDs. A project ID alone returns 422.
- Check [request progress](MCP.md) by `request_id`. If the summary feature is absent, use `get_request` and `list_takes`. Do not resubmit uncertain, pending, missing, changed or rejected requests under any ID. For `saved_check_worker` check the worker manually. Only refresh a stopped estimate with the same operator and request ID if no apply was attempted and there was no refusal.
- Setup and CSV completion records remain in the database. Restarting ends setup permissions. Reference copies leave the originals untouched. If `incomplete_setup_files` appears after an interruption, preserve the files and compare the database, folders and backup before further setup.

## End the session

Wait for work to finish, disconnect MCP and press Ctrl+C in the server console. Saved data stays in place. To continue in ordinary mode with the same data, change to `C:\VoxSetuppp` in the same PowerShell window and run the following commands.

```powershell
$env:GOCHAMAZEVOX_ITTS_V5_DATA_DIR = $data
$env:GOCHAMAZEVOX_URL = "http://127.0.0.1:$port"
.\start.bat -Background -NoBrowser -NoAutoSetup -Port $port
if ($LASTEXITCODE -ne 0) { throw 'Startup failed' }
.\gochamazevox.cmd health --url $env:GOCHAMAZEVOX_URL --expect-data-dir $data --json
```

Stop on a failed check. Otherwise open the specified URL and recheck `get_app_info` if reconnecting MCP. Run `.\stop.bat` in the same shell before closing it. A shortcut launched elsewhere may select a different data folder.
