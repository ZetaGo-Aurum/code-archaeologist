"""Security boundary tests: path traversal, read-only guarantees, malformed input, headers."""

from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path
from typing import Any, Callable

import pytest
from fastapi import HTTPException

from code_archaeologist.api.app import _safe_subpath, _validate_project_path
from code_archaeologist.config import AnalysisConfig
from code_archaeologist.scanner import scan_project


# --------------------------------------------------------------------------- #
# _safe_subpath
# --------------------------------------------------------------------------- #


def test_safe_subpath_accepts_normal_files(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    target = tmp_path / "src" / "app.py"
    target.write_text("x = 1\n", encoding="utf-8")
    assert _safe_subpath(tmp_path, "src/app.py") == target.resolve()
    assert _safe_subpath(tmp_path, "src\\app.py") == target.resolve()
    assert _safe_subpath(tmp_path, "./src/app.py") == target.resolve()


@pytest.mark.parametrize(
    "candidate",
    [
        "../secret.txt",
        "src/../../secret.txt",
        "..\\secret.txt",
        "/etc/passwd",
        "C:/Windows/win.ini",
        "c:\\Windows\\win.ini",
        "\\\\server\\share\\file.txt",
        "",
        "src/\x00/app.py",
    ],
)
def test_safe_subpath_rejects_traversal_and_absolute(tmp_path: Path, candidate: str) -> None:
    (tmp_path / "src").mkdir(exist_ok=True)
    with pytest.raises(HTTPException) as excinfo:
        _safe_subpath(tmp_path, candidate)
    assert excinfo.value.status_code in {400, 404}


def test_safe_subpath_rejects_symlink_escape(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("TOP SECRET\n", encoding="utf-8")
    link = root / "escape.txt"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not permitted on this platform")
    with pytest.raises(HTTPException) as excinfo:
        _safe_subpath(root, "escape.txt")
    assert excinfo.value.status_code == 400
    assert "escapes" in excinfo.value.detail.lower()


def test_safe_subpath_rejects_directory_and_missing(tmp_path: Path) -> None:
    (tmp_path / "pkg").mkdir()
    with pytest.raises(HTTPException) as excinfo:
        _safe_subpath(tmp_path, "pkg")
    assert excinfo.value.status_code == 404
    with pytest.raises(HTTPException) as excinfo:
        _safe_subpath(tmp_path, "pkg/missing.py")
    assert excinfo.value.status_code == 404


# --------------------------------------------------------------------------- #
# _validate_project_path
# --------------------------------------------------------------------------- #


def test_validate_project_path_refuses_wide_locations(tmp_path: Path) -> None:
    with pytest.raises(HTTPException) as excinfo:
        _validate_project_path(str(Path(tmp_path.anchor)))
    assert excinfo.value.status_code == 400
    with pytest.raises(HTTPException) as excinfo:
        _validate_project_path(str(Path.home()))
    assert excinfo.value.status_code == 400
    with pytest.raises(HTTPException) as excinfo:
        _validate_project_path("")
    assert excinfo.value.status_code == 400
    with pytest.raises(HTTPException) as excinfo:
        _validate_project_path(str(tmp_path / "does-not-exist"))
    assert excinfo.value.status_code == 400

    a_file = tmp_path / "file.txt"
    a_file.write_text("x", encoding="utf-8")
    with pytest.raises(HTTPException) as excinfo:
        _validate_project_path(str(a_file))
    assert excinfo.value.status_code == 400
    assert "not a directory" in excinfo.value.detail.lower()


def test_validate_project_path_accepts_project_folder(tmp_path: Path) -> None:
    project = tmp_path / "my-project"
    project.mkdir()
    assert _validate_project_path(str(project)) == project.resolve()


# --------------------------------------------------------------------------- #
# Read-only guarantees and safe handling of hostile input
# --------------------------------------------------------------------------- #


def _snapshot(root: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and not path.is_symlink():
            rel = path.relative_to(root).as_posix()
            result[rel] = hashlib.sha256(path.read_bytes()).hexdigest() + f":{path.stat().st_mtime_ns}"
    return result


def test_pipeline_never_modifies_project_files(demo_shop_path: Path, tmp_path: Path, run_pipeline: Callable[..., Any]) -> None:
    copy = tmp_path / "readonly_check"
    shutil.copytree(demo_shop_path, copy)
    before = _snapshot(copy)
    run_pipeline(copy)
    run_pipeline(copy)
    after = _snapshot(copy)
    assert before == after
    # No new files (caches, reports, databases) were created inside the project.
    assert {p.relative_to(copy).as_posix() for p in copy.rglob("*") if p.is_file()} == set(before)


def test_malformed_files_do_not_crash_pipeline(make_project: Callable[..., Any], run_pipeline: Callable[..., Any]) -> None:
    root = make_project(
        {
            "pkg/__init__.py": "",
            "pkg/good.py": "def ok():\n    return 1\n",
            "pkg/broken_syntax.py": "def broken(:\n    pass\n",
            "pkg/invalid_encoding.py": "x = 1\n",
            "pkg/empty.py": "",
            "web/broken.js": "function ( { ] }",
            "web/binary_nul.py": "x = 1\n",
        }
    )
    (root / "pkg/invalid_encoding.py").write_bytes(b"x = '\xff\xfe\xfa'\n")
    (root / "web/binary_nul.py").write_bytes(b"x = 1\x00\x00\n")
    result = run_pipeline(root)

    by_path = {f.path: f for f in result.files}
    assert by_path["pkg/broken_syntax.py"].is_parse_error is True
    assert by_path["pkg/broken_syntax.py"].parse_error
    assert any("pkg/broken_syntax.py" in warning for warning in result.warnings)
    # Good files are still analyzed.
    assert not by_path["pkg/good.py"].is_parse_error
    assert any(s.name == "ok" for s in result.symbols)
    # Binary content disguised as source is skipped (classified as asset) instead of parsed.
    assert by_path["web/binary_nul.py"].category == "assets"
    assert by_path["web/binary_nul.py"].is_parse_error is False
    # Invalid UTF-8 bytes are decoded with replacement characters, never crash the parser.
    assert by_path["pkg/invalid_encoding.py"].is_parse_error is False
    assert by_path["pkg/empty.py"].is_parse_error is False
    # Broken JavaScript is tolerated by the error-recovering tree-sitter grammar.
    assert by_path["web/broken.js"].category == "source"
    assert result.summary.analyzed_files >= 3


def test_unreadable_file_is_skipped_and_reported(tmp_path: Path) -> None:
    root = tmp_path / "perm"
    root.mkdir()
    target = root / "locked.py"
    target.write_text("SECRET = 1\n", encoding="utf-8")
    try:
        os.chmod(target, 0)
    except OSError:
        pytest.skip("cannot change file permissions on this platform")
    try:
        # On Windows chmod(0) does not block reads; only assert when the OS enforces it.
        try:
            target.read_text(encoding="utf-8")
            pytest.skip("platform does not enforce chmod-based read restrictions")
        except OSError:
            pass
        scan = scan_project(root, AnalysisConfig())
        rels = {f.rel_path for f in scan.files}
        assert "locked.py" not in rels or scan.stats.skipped_unreadable >= 1
    finally:
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass


def test_api_never_serves_files_outside_project(client: Any, tmp_path: Path, demo_shop_path: Path) -> None:
    pid = client.project_id
    secret = tmp_path / "secret_outside_project.txt"
    secret.write_text("TOP SECRET", encoding="utf-8")
    for bad in ("../../secret_outside_project.txt", "..\\..\\secret_outside_project.txt", str(secret), "/etc/passwd", "C:/Windows/win.ini"):
        response = client.get(f"/api/projects/{pid}/file", params={"path": bad})
        assert response.status_code in {400, 404}, (bad, response.status_code)
        assert "TOP SECRET" not in response.text

    # Also via an in-project symlink that points outside the project.
    link = demo_shop_path / "_pytest_escape_link.txt"
    try:
        os.symlink(secret, link)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not permitted on this platform")
    try:
        response = client.get(f"/api/projects/{pid}/file", params={"path": "_pytest_escape_link.txt"})
        assert response.status_code in {400, 404}
        assert "TOP SECRET" not in response.text
    finally:
        link.unlink(missing_ok=True)


def test_security_headers_and_csp(client: Any) -> None:
    for path in ("/", "/api/health", "/api/projects"):
        response = client.get(path)
        headers = response.headers
        assert headers.get("x-content-type-options") == "nosniff"
        assert headers.get("x-frame-options") == "SAMEORIGIN"
        assert headers.get("referrer-policy") == "no-referrer"
        csp = headers.get("content-security-policy", "")
        assert "default-src 'self'" in csp
        assert "script-src 'self'" in csp
        assert "unsafe-eval" not in csp
        assert headers.get("cache-control") == "no-store"


def test_frontend_has_no_external_resources(client: Any) -> None:
    html = client.get("/").text
    script = client.get("/static/app.js").text
    style = client.get("/static/style.css").text
    for text in (html, script, style):
        assert "http://" not in text.replace("http://www.w3.org", "").replace("http://localhost", "").replace("http://127.0.0.1", "")
        assert "https://" not in text
        assert "cdn." not in text.lower()
    assert "<script src=\"/static/app.js\"" in html
    assert "onclick=" not in html  # inline handlers would violate the CSP


def test_health_endpoint_declares_local_only(client: Any) -> None:
    payload = client.get("/api/health").json()
    assert payload["local_only"] is True
    assert payload["external_calls"] == "none"
    assert payload["ai_integration"] == "not included"
