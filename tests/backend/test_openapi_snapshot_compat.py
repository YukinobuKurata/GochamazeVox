"""Golden OpenAPI contract lock: guarantees zero path/method/operationId/schema drift across refactoring."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from app.core.config import AppPaths
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app

EXPECTED_PATH_COUNT = 137
EXPECTED_OP_COUNT = 157
EXPECTED_OPS_SHA256 = "c38697c1b6e6c7a6baf0d4ed4763e65682e782d3b4a883ca17143c030d648c48"
EXPECTED_PATHS_SCHEMA_SHA256 = "11f09b3f70adc2e0e046cf0d170b08734ec295ecdea1d4ce750c11635fb6ac30"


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
