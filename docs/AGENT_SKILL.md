[日本語](ja/AGENT_SKILL.md) | **English**

# Estimate additional takes with Codex

Ask “How many more takes do I need to bring each line to three?” The **Agent Skill** provides instructions for the assistant. **MCP** connects it to the running app. The **CLI** lets you run commands yourself.

This walkthrough uses Windows 11, GochamazeVox v0.12.0 (DB 9) and Skill `0.12-automation.1`. The folder retains its original `v09` identifier.

On a production MCP connection advertising `production_pdd4`, configure the dedicated runtime and request one additional PDD take. Pass `model_kind: "pdd4"` to the generation preview and review the PDD 4-step label before approving. The GUI selection stays in effect for other jobs. CLI and direct MCP generation use the existing models.

## 1. Prepare a sample and check your installation

Follow [Getting started](GETTING_STARTED.md), then run `app\start.bat`. Check the URL in your browser and identify the expected data folder independently. In the standard layout, `app` and `user-data` are siblings. The latter contains `gochamazevox.sqlite3`. Replace `C:\Tools\GochamazeVox` and port `8766` throughout with your values.

Your AI service may receive lines, speaker names and paths. Review its terms and usage charges. Start with a fictional script. Save this example as UTF-8 CSV, create a project from the file in the app, name it “朝の駅・隔離試験” and assign a working voice to 案内役 in [speaker settings](USER_GUIDE.md). Keep the Japanese column headings and values.

```csv
ID,並び順,話者,セリフ,読み上げ,生成
A,10,案内役,今日は晴れです。,きょうははれです。,
B,20,案内役,朝の電車です。,あさのでんしゃです。,
C,30,案内役,場面転換。,ばめんてんかん。,しない
```

## 2. Install in a working folder

Download the [skill ZIP](https://github.com/YukinobuKurata/GochamazeVox/releases/download/v0.12.0/gochamazevox-v09-0.12-automation.1.zip) and its [SHA-256 checksum](https://github.com/YukinobuKurata/GochamazeVox/releases/download/v0.12.0/gochamazevox-v09-0.12-automation.1.sha256) from the v0.12.0 release. Check that the checksum lists the skill ZIP by name. Keep the app download and checksum elsewhere. Save the two skill files in a new folder called `candidate` and open PowerShell in its parent folder.

If you already have this skill, see the update instructions below. This example installs it for the local `project` folder.

```powershell
$skillZip = Join-Path $PWD.Path 'candidate\gochamazevox-v09-0.12-automation.1.zip'
$expected = ((Get-Content -LiteralPath (Join-Path (Split-Path $skillZip) 'gochamazevox-v09-0.12-automation.1.sha256') -Raw) -split '\s+')[0]
if ($expected -notmatch '^[0-9a-f]{64}$') { throw 'Invalid checksum' }
if ((Get-FileHash -LiteralPath $skillZip -Algorithm SHA256).Hash -ne $expected) { throw 'Checksum mismatch' }
$skills = Join-Path $PWD.Path 'project\.agents\skills'
if (Test-Path -LiteralPath (Join-Path $skills 'gochamazevox-v09')) { throw 'Already installed' }
Expand-Archive -LiteralPath $skillZip -DestinationPath $skills
Get-Item -LiteralPath (Join-Path $skills 'gochamazevox-v09\SKILL.md') | Select-Object FullName
```

Check for `project\.agents\skills\gochamazevox-v09\SKILL.md`. If the folder name appears twice, move the folder containing SKILL.md directly under skills. Queries use the instructions alone. For optional checks of your own WAV exports and trusted receipts, the included `scripts/verify_export.py` requires Python 3.11 or later.

## 3. Register a read-only connection

Close Codex, back up the active configuration file (usually `%USERPROFILE%\.codex\config.toml`) and append the following section. If the name already exists, inspect that entry or choose a unique name. Use absolute paths for both files and the data folder. Keep spaces inside the quotes.

```toml
[mcp_servers.gv_skill_qa]
command = 'C:/Tools/GochamazeVox/app/backend/.venv/Scripts/python.exe'
args = ['C:/Tools/GochamazeVox/app/backend/mcp_server.py', '--url', 'http://127.0.0.1:8766', '--expect-data-dir', 'C:/Tools/GochamazeVox/user-data', '--read-only']
```

The server setting applies to your user account. Run `codex` from `project` and start a new conversation. Check that the skill list shows one active `gochamazevox-v09` and that `/mcp` shows `gv_skill_qa`. [Codex skills](https://developers.openai.com/codex/skills/) · [MCP settings](https://developers.openai.com/codex/mcp/)

## 4. Ask for three estimates

> For “朝の駅・隔離試験” in GochamazeVox, estimate additional takes for each scenario independently. (1) Bring lines with no takes to three each. (2) Bring all enabled lines to three each. (3) Add three takes to line B. Explain which lines were excluded and why. Read the instructions in the working folder first. Use only the specified read-only MCP connection to access the app. Do not generate or change anything.

If prompted, check the connection and tool names. Allow only queries and previews. The first call, `get_app_info`, must show the expected port, DB 9, `data_dir_verified: true` and `read_only: true`. Stop on a mismatch. With no pending jobs for A or B and C disabled, expect the following.

| Existing takes | (1) Empty lines to three | (2) All enabled to three | (3) Add three to B |
|---|---:|---:|---:|
| Just imported (A 0, B 0) | 6 | 6 | 3 |
| A 0, B 2 | 3 | 4 | 3 |

Each column starts from the same state. When B already has two takes, scenario 2 adds one to B. Scenario 3 adds three to B. If you see warnings, check the speaker and model settings.

## Try the same estimates in Antigravity CLI

Follow steps 1 and 2. Check that `project` contains `.agents/skills/gochamazevox-v09/SKILL.md`. For step 3, save the JSON below as `project/.agents/mcp_config.json`. If the file exists, back it up and add the entry under `mcpServers` with a unique name. Replace all three paths and the port with your values.

```json
{
  "mcpServers": {
    "gvread3": {
      "type": "stdio",
      "command": "C:/Tools/GochamazeVox/app/backend/.venv/Scripts/python.exe",
      "args": [
        "-B",
        "C:/Tools/GochamazeVox/app/backend/mcp_server.py",
        "--url",
        "http://127.0.0.1:8766",
        "--expect-data-dir",
        "C:/Tools/GochamazeVox/user-data",
        "--read-only"
      ]
    }
  }
}
```

1. Run `agy` in `project`. If asked to trust the folder, check its location and contents. Type `/gochamazevox`, look for `/gochamazevox-v09` in the suggestions, then clear the input. Open `/mcp` and check for `gvread3` and `preview_generation`.
2. Start the request in step 4 with “Use only the read-only MCP connection `gvread3`. Check the connection with `get_app_info` first. Use `preview_generation` for each scenario.” Substitute your connection name if you changed it.
3. At each [permission prompt](https://antigravity.google/docs/cli-permissions/), check the connection and tool. Select `Yes, allow tool call` to allow a single query or preview. Check the connection details in step 4, then compare the counts and exclusions.

Press Ctrl+O to check which skill file was read. If the skill does not load automatically, start a new conversation and add “Read `.agents/skills/gochamazevox-v09/SKILL.md` in this working folder and report its version.” If the connection is missing, compare its name in `/mcp` with the configuration file. To uninstall, remove only the connection and skill you added.

## 5. Optional production workflow

Try the sample above. “On the production connection, estimate two calm Standard takes at 1× speed and one cheerful take at 1.1× for A only in 朝の駅・隔離試験. Leave B and C unchanged. Estimate only.” Expect three additional takes. Request execution separately. Afterwards ask “How many takes did this request save? Do not generate any more.”

The previous Skill does not target 0.12. With an older app, stop if either the capability or tool required for variants or batch setup is absent. Skip [dedicated setup](PRODUCTION_SETUP.md) when your speakers and engine are already configured.

In Orca, follow [Using MCP](MCP.md) to register a separate connection with `--production`. Verify the port, DB 9, data folder match and both `production` and `client_confirmation` set to true.

1. **Confirm generation in the Orca tab.** Tool permission and production confirmation are separate steps. At the bottom of the tab where you requested production, find the unanswered form matching the port and action of your latest request. Check the project, script IDs and counts before answering it yourself.
2. **Listen and select a take in the browser.** After generation, follow the app link in the chat. The default port example is [Open GochamazeVox in your browser](http://127.0.0.1:8766/). For a different port, use the link for the verified connection. Select the line and scroll down within the line details to find the Takes panel (「テイク」). Press ▶ beside the take number, such as `t001`, to listen. Choose 「採用する」 on the take you want and check for 「● 採用」. The adjacent × clears the selection.
3. **Confirm export in Orca, then open the output folder.** Check the adopted lines, count and destination in the separate form in the production tab. After export, find the individual WAV files and manifests in the folder named in the chat. If your client cannot open the folder link, paste the path into File Explorer's address bar.

Stop on refusal, disconnection, expiry or restart. Check the original request ID to find out what happened before submitting another generation request.

## 6. Optional CLI checks

Open PowerShell in the app's `app` folder. The CLI operates independently of MCP permissions. Never use it to bypass a restriction or pending confirmation. Run the blocks in order and stop on errors. Replace the port in both the URL and the check.

```powershell
$target = @('--url', 'http://127.0.0.1:8766', '--expect-data-dir', 'C:\Tools\GochamazeVox\user-data')
$info = .\gochamazevox.cmd health @target --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $info.port -ne 8766 -or $info.schema_version -ne 9 -or $info.data_dir_verified -ne $true) { throw 'Check URL and data folder' }
.\gochamazevox.cmd project list @target --json
```

Use the project ID from the list to preview a request.

```powershell
$projectId = Read-Host 'Project ID'
.\gochamazevox.cmd generate --project-id $projectId --filter ungenerated --takes 3 --mode total --dry-run @target --json
```

If a previous [CLI](CLI.md) generation request lost its response, use the original request ID to check its status.

```powershell
$requestId = Read-Host 'Original request ID'
.\gochamazevox.cmd job status --request-id $requestId @target --json
```

## Troubleshooting, updates and removal

- If the connection fails, check the running app, URL, Python and script paths and data folder. Recheck in a new chat using the same port.
- If the skill is missing, check the working folder, double nesting and duplicate names. If a production form is missing, check client support and mode. Stay with queries until confirmation works.
- Before updating, close the client and look for folders named `gochamazevox-v09`. In Antigravity CLI, check the project's `.agents/skills/` as well as `~/.agents/skills/` and `~/.gemini/config/skills/`. Moving a shared skill affects other projects too.
- Record each location and the `metadata.version` in its `SKILL.md`. In PowerShell, check each folder with `Get-Item -LiteralPath 'full path to the folder' | Select-Object FullName, LinkType, Target`. If the type is `Junction`, record its target too.
- Move the old skill outside the search paths before installing the new ZIP as in step 2. If a junction points to the same folder, move the junction first and move the physical folder only once.
- To roll back, close the client, move the new copy outside the search paths and restore the original folders followed by any junctions. After either change, restart the client and try the estimates in step 4 in a fresh chat. Even if only one suggestion appears, check the path of the `SKILL.md` the client actually read in the tool history and verify the version in that file.
- To uninstall, move this skill out of the search path and, for Codex, remove only the TOML section you added. Check both lists in a fresh conversation.

## Tested scope

In Orca, we tested the links and directions added in skill `0.10-automation.4` with an isolated app on a different port. The chat linked to the verified app and withheld the link when the data folder check failed.

We tested skill `0.10-automation.3` with app v0.10.1 (DB 9). The interactive test in Antigravity CLI 1.5.31 used default permissions, a profile with no older copy of the skill and a prompt naming the MCP connection. The update and rollback test with `--print` in the same CLI also omitted the skill path. When shared version `0.10-automation.2` and the project copy were both present, the interactive menu showed one suggestion and `--print` read the project copy. This result applies to the layout we tested. The other tests specified the skill path.

| Client | Skill loaded | MCP connection and estimates | Production with user confirmation |
|---|---|---|---|
| Codex CLI 0.177.4 (interactive) | Released skill in the working folder | All three estimates in step 4 matched in read-only mode | Untested |
| Antigravity CLI 1.5.31 (interactive) | Automatically selected the released skill in the working folder | All three estimates in step 4 matched in read-only mode | Untested |
| Antigravity CLI 1.5.31 (`--print`) | Verified the original, released and restored versions by path and hash | All three estimates matched after updating. Ungenerated lines needed 3 takes before updating and after rollback | Untested |
| Antigravity CLI 1.5.30 (`--print`) | Released skill in the working folder | All three estimates in step 4 matched in read-only mode | Untested |
| Codex in Orca (Orca CLI 1.4.310) | Direct path to the released skill | One line previewed in production mode | Declining left the data unchanged. After approval, the user listened to the one new take and selected it. A separate confirmation exported both selected takes as individual WAV files. |

With zero takes for A, two for B and C disabled, the estimates were 3, 4 and 3 additional takes. Earlier checks covered the MCP server registered for Claude Code via direct calls and initialization and tool discovery in Copilot CLI. Gemini CLI remains untested.
