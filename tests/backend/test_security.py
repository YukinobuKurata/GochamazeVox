from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.security import is_safe_name, is_within, safe_join


def test_foreign_host_is_refused(client: TestClient) -> None:
    r = client.get("/api/v1/health", headers={"Host": "evil.example:8766"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "forbidden_host"


def test_foreign_origin_is_refused(client: TestClient) -> None:
    r = client.get("/api/v1/health", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "forbidden_origin"
    # Another local port (another local app) is a different site too.
    r = client.patch(
        "/api/v1/settings", json={"language": "en"}, headers={"Origin": "http://127.0.0.1:9999"}
    )
    assert r.status_code == 403


def test_same_origin_and_no_origin_are_allowed(client: TestClient) -> None:
    assert client.get("/api/v1/health", headers={"Origin": "http://127.0.0.1:8766"}).status_code == 200
    assert client.get("/api/v1/health").status_code == 200


@pytest.mark.parametrize(
    "name", ["voice.wav", "あかり", "a b", "take-0001.wav", "COM10.txt".replace("COM10", "com10x")]
)
def test_safe_names(name: str) -> None:
    assert is_safe_name(name)


@pytest.mark.parametrize(
    "name",
    ["", "..", ".", "a/b", "a\\b", "con", "NUL.txt", "com1.wav", "lpt9", "a:b", "x?", "trail.", " lead", "a" * 101],
)
def test_unsafe_names(name: str) -> None:
    assert not is_safe_name(name)


def test_safe_join_blocks_traversal(tmp_path: Path) -> None:
    assert safe_join(tmp_path, "projects", "p1") == tmp_path / "projects" / "p1"
    for bad in ("../x", "a/../../x", "..\\x", "con"):
        with pytest.raises(ValueError):
            safe_join(tmp_path, bad)


def test_safe_join_blocks_long_paths(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        safe_join(tmp_path, *["a" * 50] * 6)


def test_is_within(tmp_path: Path) -> None:
    assert is_within(tmp_path / "a" / "b", tmp_path)
    assert not is_within(tmp_path.parent, tmp_path)
