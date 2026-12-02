"""Golden OpenAPI contract lock: guarantees zero path/method/operationId/schema drift across refactoring."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from app.core.config import AppPaths
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app

EXPECTED_PATH_COUNT = 137
EXPECTED_OP_COUNT = 156
EXPECTED_OPS_SHA256 = "d2d3e306bc2144e2e8495362b25818ef5c9e777324323b2a95b51d0244a005ad"
EXPECTED_PATHS_SCHEMA_SHA256 = "87972a8da206a5f6f818f4de81813a44784836a3b0bbe4a4c5facc73aae20c97"


def test_openapi_paths_and_operations_match_v050_snapshot(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[2]
    app = create_app(
        paths=AppPaths(repo_root=repo_root, user_data_dir=tmp_path / "ud"),
        engine_override=MockTTSEngineAdapter(),
        start_worker=False,
    )
    schema = app.openapi()
    paths = schema["paths"]

    ops = sorted(
        (path, method, meta.get("operationId"))
        for path, methods in paths.items()
        for method, meta in methods.items()
    )
    tags_present = [
        (path, method, meta.get("tags"))
        for path, methods in paths.items()
        for method, meta in methods.items()
        if meta.get("tags") is not None
    ]

    assert len(paths) == EXPECTED_PATH_COUNT
    assert len(ops) == EXPECTED_OP_COUNT
    assert tags_present == []

    ops_digest = hashlib.sha256(
        json.dumps(ops, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    assert ops_digest == EXPECTED_OPS_SHA256

    paths_digest = hashlib.sha256(
        json.dumps(paths, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    assert paths_digest == EXPECTED_PATHS_SCHEMA_SHA256
