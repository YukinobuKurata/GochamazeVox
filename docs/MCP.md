[日本語](ja/MCP.md) | **English**

# Using MCP (control this app from AI apps)

GochamazeVox 0.9 includes an **MCP server** that lets AI apps such as Claude Code control this app.

**Words**
- **MCP** (Model Context Protocol): a standard way for AI apps to call features of other apps.
- **MCP server**: a small program that offers this app's features to AI apps. The AI app starts it.

---

## 1. How it works, and safety

- The MCP server only asks this app, while it is running (`http://127.0.0.1:8766`). The same rules and checks as the screen apply.
- **It works only while this app is running.**
- No extra parts are needed. It runs on the Python that this app's setup (`start.bat`) installs.
- **Actions that cannot be taken back, such as deleting and restoring, cannot be given to an AI.** There are no tools for them (see the table below).
- Actions from AI are not part of undo (Ctrl+Z).

---

## 2. What an AI can do

| Tool | What it does |
|---|---|
| `list_projects` | List projects |
| `list_lines` | List lines (all / not adopted / needs regeneration / no takes) |
| `list_takes` | List the takes of a line |
| `preview_update_from_source` | The list of what changes before importing from the source script. Nothing changes yet |
| `apply_update_from_source` | Import from the source script with the contents a person approved |
| `generate` | Request a job that makes takes. Returns the job number |
| `generation_status` | Check whether a generation job is done |
| `rate_take` | Rate a take (★) |
| `adopt_take` | Adopt a take |
| `preview_export_audio`, `export_audio` | Preview and run the export of adopted audio. Options left out use the values chosen last time in that project |

**Not available to AI**: deleting, restoring, backups, diagnostics and cleanup, changing settings, writing to the source script.

When importing from the source script, the MCP server tells the AI to show you the result of `preview_update_from_source` first, and to call `apply_update_from_source` only after you approve.

---

## 3. Connecting

`<app folder>` is the folder where you extracted this app (for example `C:\Tools\GochamazeVox\app`). Run `start.bat` once first so that setup is done.

### Claude Code

Run this in PowerShell:

```powershell
claude mcp add gochamazevox -- "<app folder>\backend\.venv\Scripts\python.exe" "<app folder>\backend\mcp_server.py"
```

### AI apps configured with a settings file (Claude Desktop and others)

```json
{
  "mcpServers": {
    "gochamazevox": {
      "command": "<app folder>\\backend\\.venv\\Scripts\\python.exe",
      "args": ["<app folder>\\backend\\mcp_server.py"]
    }
  }
}
```

### When this app runs on a different port

Add `"--url", "http://127.0.0.1:8767"` at the end of `args`, or put the address in the environment variable `GOCHAMAZEVOX_URL`.

### When version 0.8 is also connected to an AI app

The version 0.8 instructions (`skills\gochamazevox\SKILL.md`) also registered it under the name `gochamazevox`. To keep the 0.8 registration and use 0.9 as well, register 0.9 under **another name** (for example `gochamazevox-v09`): replace `gochamazevox` in the command or the config file above with that name. Registering under the same name replaces the 0.8 registration with 0.9, and the AI app can no longer use 0.8 (the 0.8 app and data stay as they are).

---

## 4. Example requests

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
| `python.exe` is not found | Run `start.bat` once so that setup creates `backend\.venv` |
| The AI tries to delete something | The MCP server has no tools for deleting. Delete things on the screen |
