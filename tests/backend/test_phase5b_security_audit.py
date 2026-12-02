"""Phase 5B security audit tests: traversal, Host/Origin/SSE guards, shell=False AST audit, OAuth redaction, CSV formula escaping."""
from __future__ import annotations

import ast
import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import AppPaths
from app.core.security import is_secret_relative_path, sanitize_csv_cell
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    paths = AppPaths(repo_root=Path(__file__).resolve().parents[2], user_data_dir=tmp_path / "ud")
    paths.ensure_directories()
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=False)
    return TestClient(app)


def test_static_ast_audit_no_shell_true_or_os_system() -> None:
    """Audit all backend Python files to guarantee subprocess calls never use shell=True or os.system."""
    backend_root = Path(__file__).resolve().parents[2] / "backend"
    py_files = [
        p
        for p in backend_root.rglob("*.py")
        if ".venv" not in p.parts and "__pycache__" not in p.parts
    ]
    assert len(py_files) >= 15

    violations: list[str] = []
    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                # Ban os.system / os.popen
                if isinstance(node.func, ast.Attribute) and node.func.attr in {"system", "popen"}:
                    if isinstance(node.func.value, ast.Name) and node.func.value.id == "os":
                        violations.append(f"{py_file.name}:{node.lineno} uses os.{node.func.attr}")
                # Ban shell=True in any subprocess call
                for kw in node.keywords:
                    if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                        violations.append(f"{py_file.name}:{node.lineno} passes shell=True")
    assert violations == [], f"Security violations found: {violations}"


def test_secret_path_detection_and_diagnostics_bundle_oauth_exclusion(tmp_path: Path) -> None:
    assert is_secret_relative_path("config/google_oauth/client_secret.json") is True
    assert is_secret_relative_path("config/google_oauth/token.json") is True
    assert is_secret_relative_path("foo/bar/.env") is True
    assert is_secret_relative_path("certs/private.pem") is True
    assert is_secret_relative_path("outputs/takes/0001_speaker_a_take001.wav") is False

    with _make_client(tmp_path) as client:
        st = client.app.state.studio
        oauth_dir = st.paths.config_dir / "google_oauth"
        oauth_dir.mkdir(parents=True, exist_ok=True)
        (oauth_dir / "client_secret.json").write_text(
            json.dumps({"installed": {"client_id": "cid", "client_secret": "TOP_SECRET_OAUTH_123"}}),
            encoding="utf-8",
        )
        (oauth_dir / "token.json").write_text(
            json.dumps({"access_token": "ACCESS_SECRET_999", "refresh_token": "REFRESH_SECRET_888"}),
            encoding="utf-8",
        )
        # Also write a log line containing a bearer token and api_key
        (st.paths.logs_dir / "backend.log").write_text(
            "2026-12-01 [INFO] app: Authorization: Bearer LEAK_BEARER_XYZ api_key=LEAK_APIKEY_777\n",
            encoding="utf-8",
        )
        # Create a project with private dialogue text that must not leak into diagnostics bundle
        proj = client.post("/api/v1/projects", json={"name": "非公開台本"}).json()
        client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0001", "text": "PRIVATE_SCRIPT_LINE_SECRET_CONTENT"},
        )

        # 1) /system/logs redacts secrets
        logs_res = client.get("/api/v1/system/logs?lines=50")
        assert logs_res.status_code == 200
        joined_logs = "\n".join(logs_res.json()["lines"])
        assert "LEAK_BEARER_XYZ" not in joined_logs
        assert "LEAK_APIKEY_777" not in joined_logs
        assert "***REDACTED***" in joined_logs

        # 2) /system/settings/export excludes OAuth
        set_exp = json.dumps(client.get("/api/v1/system/settings/export").json())
        assert "TOP_SECRET_OAUTH_123" not in set_exp
        assert "REFRESH_SECRET_888" not in set_exp

        # 3) /system/diagnostics-bundle excludes OAuth AND private dialogue text
        diag_res = client.post("/api/v1/system/diagnostics-bundle")
        assert diag_res.status_code == 201
        bundle_text = Path(diag_res.json()["saved_path"]).read_text(encoding="utf-8")
        assert "TOP_SECRET_OAUTH_123" not in bundle_text
        assert "ACCESS_SECRET_999" not in bundle_text
        assert "REFRESH_SECRET_888" not in bundle_text
        assert "LEAK_BEARER_XYZ" not in bundle_text
        assert "PRIVATE_SCRIPT_LINE_SECRET_CONTENT" not in bundle_text


def test_cross_origin_sse_and_path_traversal_across_endpoints(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        # Cross-origin SSE blocked
        r_sse = client.get("/api/v1/events", headers={"Origin": "https://attacker.example"})
        assert r_sse.status_code == 403

        # DNS rebinding Host blocked on POST too
        r_post_host = client.post(
            "/api/v1/projects",
            json={"name": "evil"},
            headers={"Host": "attacker.example"},
        )
        assert r_post_host.status_code == 403

        # Outside file access blocked on backup inspect / open-folder / media
        outside = tmp_path / "secret_outside.zip"
        outside.write_bytes(b"PK\x03\x04")
        assert client.post("/api/v1/backups/inspect", json={"zip_path": str(outside)}).status_code == 403
        assert client.post("/api/v1/system/open-folder", json={"file_path": str(outside)}).status_code == 403
        assert client.get("/api/v1/files/media", params={"path": str(outside)}).status_code == 403


def test_csv_formula_injection_opt_in_escaping_vs_exact_preservation(tmp_path: Path) -> None:
    assert sanitize_csv_cell("=CMD()", escape_formulas=False) == "=CMD()"
    assert sanitize_csv_cell("=CMD()", escape_formulas=True) == "'=CMD()"
    assert sanitize_csv_cell("+100点", escape_formulas=True) == "'+100点"
    assert sanitize_csv_cell("-テスト", escape_formulas=True) == "'-テスト"
    assert sanitize_csv_cell("@mention", escape_formulas=True) == "'@mention"
    assert sanitize_csv_cell("通常のセリフ", escape_formulas=True) == "通常のセリフ"

    with _make_client(tmp_path) as client:
        ch = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        proj = client.post("/api/v1/projects", json={"name": "CSV数式検証"}).json()
        client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={
                "external_id": "0001",
                "text": "=SUM(A1:A2) テスト",
                "notes": "+メモ",
                "character_ids": [ch["id"]],
            },
        )

        # Default: exact preservation (escape_csv_formulas=False)
        r_exact = client.post(
            f"/api/v1/projects/{proj['id']}/export-csv",
            json={"format_type": "wide", "escape_csv_formulas": False},
        )
        assert r_exact.status_code == 200
        assert "=SUM(A1:A2) テスト" in r_exact.json()["csv_content"]
        assert "'=SUM(A1:A2)" not in r_exact.json()["csv_content"]

        # Opt-in Excel safe escape (escape_csv_formulas=True)
        r_safe = client.post(
            f"/api/v1/projects/{proj['id']}/export-csv",
            json={"format_type": "wide", "escape_csv_formulas": True},
        )
        assert r_safe.status_code == 200
        assert "'=SUM(A1:A2) テスト" in r_safe.json()["csv_content"]

        # Dictionary CSV export opt-in escape
        dicts = client.get("/api/v1/dictionaries").json()
        client.post(
            f"/api/v1/dictionaries/{dicts[0]['id']}/entries",
            json={"surface": "=式=", "reading": "いこーるしき"},
        )
        r_dict_safe = client.post(
            f"/api/v1/dictionaries/{dicts[0]['id']}/export-tabular",
            json={"format_type": "csv", "escape_csv_formulas": True},
        )
        assert r_dict_safe.status_code == 200
        assert "'=式=" in r_dict_safe.json()["content"]
