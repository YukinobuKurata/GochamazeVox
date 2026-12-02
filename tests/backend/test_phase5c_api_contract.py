"""Phase 5C contract tests: OpenAPI schema integrity, docs/API.md route coverage, and required docs existence."""
from __future__ import annotations

import re
from pathlib import Path

from app.core.config import APP_VERSION, AppPaths
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app


def test_openapi_schema_and_api_md_paths_match_live_router(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[2]
    app = create_app(
        paths=AppPaths(repo_root=repo_root, user_data_dir=tmp_path / "ud"),
        engine_override=MockTTSEngineAdapter(),
        start_worker=False,
    )
    schema = app.openapi()
    assert schema["info"]["version"] == APP_VERSION
    live_paths = set(schema["paths"].keys())
    assert len(live_paths) >= 130

    # Verify key documented endpoints in docs/API.md exist in live OpenAPI schema
    api_md = (repo_root / "docs" / "API.md").read_text(encoding="utf-8")
    # Match concrete /api/v1/... paths in backticks (skip shorthand brace alternations like {a|b})
    documented = set(re.findall(r"`(/api/v1/[a-zA-Z0-9_/{}-]+)`", api_md))
    assert len(documented) >= 50
    missing_in_live = [p for p in sorted(documented) if "|" not in p and p not in live_paths]
    assert missing_in_live == [], f"docs/API.md references non-existent paths: {missing_in_live}"


def test_all_required_phase5_documents_and_scripts_exist() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    required_files = [
        "LICENSE",
        "README.md",
        "README.ja.md",
        "CHANGELOG.md",
        "docs/GETTING_STARTED.md",
        "docs/ja/GETTING_STARTED.md",
        "docs/ARCHITECTURE.md",
        "docs/ja/ARCHITECTURE.md",
        "docs/DATA_SCHEMA.md",
        "docs/ja/DATA_SCHEMA.md",
        "docs/USER_GUIDE.md",
        "docs/ja/USER_GUIDE.md",
        "docs/API.md",
        "docs/ja/API.md",
        "docs/IMPORT_EXPORT.md",
        "docs/ja/IMPORT_EXPORT.md",
        "docs/DICTIONARY.md",
        "docs/ja/DICTIONARY.md",
        "docs/GOOGLE_SHEETS_SETUP.md",
        "docs/ja/GOOGLE_SHEETS_SETUP.md",
        "docs/IRODORI_INTEGRATION.md",
        "docs/ja/IRODORI_INTEGRATION.md",
        "docs/MAINTENANCE.md",
        "docs/ja/MAINTENANCE.md",
        "docs/TROUBLESHOOTING.md",
        "docs/ja/TROUBLESHOOTING.md",
        "docs/TESTING.md",
        "docs/ja/TESTING.md",
        "scripts/setup.ps1",
        "scripts/setup.bat",
        "scripts/start.ps1",
        "scripts/start.bat",
        "scripts/stop.ps1",
        "scripts/stop.bat",
        "scripts/diagnose.ps1",
        "scripts/diagnose.bat",
    ]
    for rel in required_files:
        p = repo_root / rel
        assert p.is_file(), f"Missing required document/script: {rel}"
        assert p.stat().st_size > 50, f"Document/script appears empty: {rel}"

    # Verify ACCEPTANCE_CHECKLIST.md covers all 50 items when present (Private dev repo)
    checklist_path = repo_root / "docs" / "ACCEPTANCE_CHECKLIST.md"
    if checklist_path.is_file():
        checklist = checklist_path.read_text(encoding="utf-8")
        for n in range(1, 51):
            assert f"| {n} |" in checklist, f"Acceptance item {n} missing from ACCEPTANCE_CHECKLIST.md"
