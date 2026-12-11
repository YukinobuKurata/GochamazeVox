from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    return tmp_path / "user-data"


@pytest.fixture
def client(data_dir: Path, tmp_path: Path) -> Iterator[TestClient]:
    # dist_dir points at an empty folder so the tests never depend on a built screen.
    app = create_app(data_dir, dist_dir=tmp_path / "no-dist")
    with TestClient(app, base_url="http://127.0.0.1:8766") as c:
        yield c


def pytest_configure(config: pytest.Config) -> None:
    # Also registered in backend/pyproject.toml; repeated here for runs that name a test file
    # outside the backend folder (the ini file is then not found).
    config.addinivalue_line("markers", "gpu: real Irodori-TTS v5 on the local GPU (not automatic)")
