"""Check portable skill instructions against the actual tools/list response."""
import json
import re
from pathlib import Path

from app.cli import parse
from app.mcp.server import Client, Server, Tools
from app.operations import _validate


def test_agent_skill():
    skill = Path(__file__).parents[2] / "skills" / "gochamazevox-operation-guide"
    if not skill.is_dir():
        # Public packages exclude the entire private skills tree.
        assert not skill.parent.is_dir()
        return
    body = (skill / "SKILL.md").read_text(encoding="utf-8")
    assert body.startswith("---\nname: " + skill.name + "\ndescription:")
    specs = Server(Tools(Client("http://127.0.0.1:8766"))).handle(
        {"jsonrpc": "2.0", "method": "tools/list", "id": 1}
    )["result"]["tools"]
    examples = json.loads((skill / "references/examples.json").read_text(encoding="utf-8"))
    assert set(examples) == {tool["name"] for tool in specs}
    assert examples["preview_export_audio"] == examples["export_audio"]
    for lang in ("", "ja"):
        guide = (skill.parents[1] / "docs" / lang / "MCP.md").read_text(encoding="utf-8")
        assert all(f"`{name}`" in guide for name in examples)
    for tool in specs:
        schema = tool["inputSchema"]
        assert set(schema["required"]) <= schema["properties"].keys()
        _validate(schema, examples[tool["name"]])
    docs = "\n".join((skill / path).read_text(encoding="utf-8")
                     for path in re.findall(r"\((references/[^)]+)\)", body))
    assert {s["name"] for s in specs} == set(re.findall(r"`([a-z_]+)`", docs))
    cli = (skill / "references/cli.md").read_text(encoding="utf-8")
    # Only expand the documented PowerShell array. Never execute text from the skill.
    target = "$target = @('--url', $url, '--expect-data-dir', $data)"
    assert re.findall(r"(?m)^\$target\s*=.*$", cli) == [target]
    assert cli.index(target) < cli.index("gochamazevox.cmd")
    url, data = "http://127.0.0.1:18877", "試験 データ"
    commands = re.findall(r"gochamazevox\.cmd ([^|\n]+)", docs)
    operations = set()
    for command in commands:
        words = command.split()
        assert words.count("@target") == 1 and "--json" in words
        index = words.index("@target")
        words[index:index + 1] = ["--url", url, "--expect-data-dir", data]
        args = parse(words)
        assert (args.url, args.expect_data_dir) == (url, data)
        operations.add((args.command, getattr(args, "action", None), getattr(args, "dry_run", False)))
    assert {
        ("health", None, False), ("project", "list", False), ("line", "list", False),
        ("generate", None, True), ("generate", None, False),
        ("job", "status", False), ("job", "retry", False),
        ("export", None, True), ("export", None, False),
    } <= operations
    for obsolete in ("8765", "generate_and_wait", "gochamazevox-cli", ":\\"):
        assert obsolete not in docs + body
