"""API endpoint tests (FastAPI TestClient) covering the full dashboard workflow."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

import pytest

from code_archaeologist import __version__
from code_archaeologist.analysis.pipeline import AnalysisCancelled
from code_archaeologist.api.jobs import JobManager

SECTION_NAMES = [
    "summary", "architecture", "deadcode", "complexity", "dna", "health", "git", "dependencies",
    "documentation", "warnings",
]


def _wait_for_job(client: Any, job_id: str, timeout: float = 60.0) -> dict[str, Any]:
    deadline = time.time() + timeout
    job: dict[str, Any] = {}
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] in {"done", "error", "cancelled"}:
            return job
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} did not finish in {timeout}s: {job}")


# --------------------------------------------------------------------------- #
# System + static frontend
# --------------------------------------------------------------------------- #


def test_health_and_frontend(client: Any) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    payload = health.json()
    assert payload["status"] == "ok"
    assert payload["tool"] == "Code Archaeologist"
    assert payload["version"] == __version__
    assert payload["local_only"] is True

    index = client.get("/")
    assert index.status_code == 200
    assert index.headers["content-type"].startswith("text/html")
    assert "Code Archaeologist" in index.text

    js = client.get("/static/app.js")
    assert js.status_code == 200 and "GraphView" in js.text
    css = client.get("/static/style.css")
    assert css.status_code == 200 and "--" in css.text

    docs = client.get("/api/docs")
    assert docs.status_code == 200
    openapi = client.get("/api/openapi.json")
    assert openapi.status_code == 200
    assert "/api/projects" in openapi.json()["paths"]


# --------------------------------------------------------------------------- #
# Projects
# --------------------------------------------------------------------------- #


def test_project_registration_validation_and_listing(client: Any, demo_shop_path: Path, tmp_path: Path) -> None:
    pid = client.project_id
    projects = client.get("/api/projects").json()["projects"]
    assert len(projects) == 1
    assert projects[0]["id"] == pid
    assert projects[0]["name"] == "demo_shop"
    assert projects[0]["analysis_count"] == 1
    assert projects[0]["latest_analysis"] is not None

    # Re-registering the same folder returns the existing project.
    again = client.post("/api/projects", json={"path": str(demo_shop_path.resolve())})
    assert again.status_code == 201
    assert again.json()["id"] == pid

    # A new folder becomes a new project without analyses.
    other = tmp_path / "other_project"
    other.mkdir()
    created = client.post("/api/projects", json={"path": str(other), "name": "Other"})
    assert created.status_code == 201
    other_id = created.json()["id"]
    assert created.json()["name"] == "Other"
    assert client.get(f"/api/projects/{other_id}/analysis").status_code == 404
    assert client.get(f"/api/projects/{other_id}/section/summary").status_code == 404
    assert client.get(f"/api/projects/{other_id}/graph").status_code == 404
    assert client.post(f"/api/projects/{other_id}/impact", json={"files": ["a.py"]}).status_code == 404

    # Validation errors.
    assert client.post("/api/projects", json={"path": ""}).status_code == 422
    assert client.post("/api/projects", json={"path": str(tmp_path / "missing")}).status_code == 400
    assert client.post("/api/projects", json={"path": str(Path(tmp_path.anchor))}).status_code == 400
    assert client.get("/api/projects/99999").status_code == 404
    assert client.get("/api/projects/99999/analysis").status_code == 404

    # Delete only the database record; the folder stays untouched.
    deleted = client.delete(f"/api/projects/{other_id}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert other.is_dir()
    assert client.get(f"/api/projects/{other_id}").status_code == 404


def test_delete_project_with_running_job_is_rejected(client: Any) -> None:
    manager: JobManager = client.app.state.jobs
    started = threading.Event()

    def runner(job: Any, cancel_event: Any, progress: Any) -> str:
        started.set()
        if cancel_event.wait(10):
            raise AnalysisCancelled("cancelled by test")
        return "never"

    job, created = manager.submit(client.project_id, runner)
    assert created is True
    started.wait(5)
    response = client.delete(f"/api/projects/{client.project_id}")
    assert response.status_code == 409
    assert "cancel" in response.json()["detail"].lower()
    assert client.post(f"/api/jobs/{job.id}/cancel").json()["cancelled"] is True

    deadline = time.time() + 10
    while time.time() < deadline and manager.get(job.id).status == "running":  # type: ignore[union-attr]
        time.sleep(0.05)
    assert manager.get(job.id).status == "cancelled"  # type: ignore[union-attr]
    assert client.get(f"/api/projects/{client.project_id}").status_code == 200


# --------------------------------------------------------------------------- #
# Analysis jobs
# --------------------------------------------------------------------------- #


def test_analysis_job_lifecycle(client: Any) -> None:
    pid = client.project_id
    response = client.post(f"/api/projects/{pid}/analyze", json={"compute_git": False})
    assert response.status_code == 202
    body = response.json()
    assert body["created"] is True
    job = _wait_for_job(client, body["job"]["id"])
    assert job["status"] == "done", job
    assert job["percent"] == 100.0
    assert job["analysis_id"]
    assert job["error"] is None

    # Jobs are listed and retrievable; the analysis is the new latest.
    assert any(item["id"] == job["id"] for item in client.get("/api/jobs").json()["jobs"])
    latest = client.get(f"/api/projects/{pid}/analysis").json()
    assert latest["analysis_id"] == job["analysis_id"]
    analyses = client.get(f"/api/projects/{pid}/analyses").json()["analyses"]
    assert len(analyses) == 2
    assert analyses[0]["id"] == job["analysis_id"]
    assert analyses[0]["summary"]["classes"] == latest["summary"]["classes"]

    # Export from a specific analysis id also works.
    export = client.get(f"/api/projects/{pid}/export", params={"format": "json", "analysis_id": job["analysis_id"]})
    assert export.status_code == 200
    assert job["analysis_id"] in export.text

    assert client.get("/api/jobs/unknown-job").status_code == 404
    assert client.post("/api/jobs/unknown-job/cancel").status_code == 404


def test_analysis_options_validation(client: Any) -> None:
    pid = client.project_id
    bad = client.post(f"/api/projects/{pid}/analyze", json={"dead_code_threshold": 2.5})
    assert bad.status_code == 422
    bad_github = client.post(f"/api/projects/{pid}/analyze", json={"max_files": 0})
    assert bad_github.status_code == 422


def test_job_manager_validates_progress_and_cancel() -> None:
    manager = JobManager()

    def runner(job: Any, cancel_event: Any, progress: Any) -> str:
        progress(50.0, "parse", "halfway")
        if cancel_event.wait(5):
            raise AnalysisCancelled("cancelled by test")
        return "unused"

    job, created = manager.submit(1, runner)
    assert created is True
    # A second submit for the same project returns the active job.
    second, created_again = manager.submit(1, runner)
    assert created_again is False and second.id == job.id
    assert manager.cancel(job.id) is True
    deadline = time.time() + 5
    while time.time() < deadline and manager.get(job.id).status in {"queued", "running"}:  # type: ignore[union-attr]
        time.sleep(0.05)
    finished = manager.get(job.id)
    assert finished is not None and finished.status == "cancelled"
    assert manager.cancel(job.id) is False
    assert manager.active_for_project(1) is None

    def failing(job: Any, cancel_event: Any, progress: Any) -> str:
        raise RuntimeError("boom")

    broken, _ = manager.submit(2, failing)
    deadline = time.time() + 5
    while time.time() < deadline and manager.get(broken.id).status in {"queued", "running"}:  # type: ignore[union-attr]
        time.sleep(0.05)
    failed = manager.get(broken.id)
    assert failed is not None and failed.status == "error"
    assert "boom" in (failed.error or "")


# --------------------------------------------------------------------------- #
# Analysis sections, graph, file explorer, search, impact, DNA
# --------------------------------------------------------------------------- #


def test_sections_endpoint(client: Any, demo_result: Any) -> None:
    pid = client.project_id
    for name in SECTION_NAMES:
        response = client.get(f"/api/projects/{pid}/section/{name}")
        assert response.status_code == 200, name
        payload = response.json()
        assert payload["section"] == name
        assert payload["analysis_id"] == demo_result.analysis_id
        assert payload["data"] is not None
    git_section = client.get(f"/api/projects/{pid}/section/git").json()["data"]
    assert git_section["available"] is False
    arch = client.get(f"/api/projects/{pid}/section/architecture").json()["data"]
    assert arch["primary_pattern"] == "Layered Architecture"
    assert arch["is_inference"] is True
    docs = client.get(f"/api/projects/{pid}/section/documentation").json()["data"]
    assert "OrderService" in docs["markdown"]
    assert client.get(f"/api/projects/{pid}/section/nope").status_code == 404


def test_graph_endpoint(client: Any, demo_result: Any) -> None:
    pid = client.project_id
    graph = client.get(f"/api/projects/{pid}/graph").json()
    assert graph["level"] == "file"
    assert len(graph["nodes"]) == 11
    assert all("in_cycle" in node for node in graph["nodes"])

    cycles = client.get(f"/api/projects/{pid}/graph", params={"only_cycles": True}).json()
    assert {n["id"] for n in cycles["nodes"]} == {"shopapp/services/billing.py", "shopapp/services/order_service.py"}

    symbol_graph = client.get(f"/api/projects/{pid}/graph", params={"level": "symbol", "max_nodes": 20}).json()
    assert symbol_graph["level"] == "symbol"
    assert len(symbol_graph["nodes"]) <= 20
    assert symbol_graph["meta"]["truncated"] is True

    clustered = client.get(f"/api/projects/{pid}/graph", params={"cluster": "module"}).json()
    assert clustered["meta"]["clustered"] is True

    assert client.get(f"/api/projects/{pid}/graph", params={"level": "bogus"}).status_code == 422
    assert client.get(f"/api/projects/{pid}/graph", params={"max_nodes": 5}).status_code == 422


def test_file_explorer_endpoint(client: Any, demo_result: Any) -> None:
    pid = client.project_id
    response = client.get(f"/api/projects/{pid}/file", params={"path": "shopapp/services/billing.py"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["path"] == "shopapp/services/billing.py"
    assert payload["name"] == "billing.py"
    assert "class BillingService" in payload["content"]
    assert payload["truncated"] is False and payload["binary"] is False
    assert payload["size_bytes"] == len(payload["content"].encode("utf-8"))
    assert payload["info"]["language"] == "python"
    assert any(s["name"] == "BillingService" for s in payload["symbols"])
    assert payload["dependencies"]["outgoing"], "billing.py imports order_service (circular)"
    # Relative imports are stored as module + level (from ..models import Order -> module "models", level 2).
    assert any(imp["module"] == "models" and imp["names"] and "Order" in imp["names"] and imp["level"] == 2 for imp in payload["imports"])
    assert any(imp["module"] == "order_service" and imp["level"] == 1 for imp in payload["imports"])
    assert payload["analysis_id"] == demo_result.analysis_id

    models = client.get(f"/api/projects/{pid}/file", params={"path": "shopapp/models.py"}).json()
    assert models["dependencies"]["incoming"], "models.py is imported by other files"
    readme = client.get(f"/api/projects/{pid}/file", params={"path": "README.md"}).json()
    assert "demo_shop" in readme["content"].lower() or "shop" in readme["content"].lower()
    assert readme["symbols"] == []

    assert client.get(f"/api/projects/{pid}/file", params={"path": "shopapp/missing.py"}).status_code == 404
    assert client.get(f"/api/projects/{pid}/file", params={"path": "../../README.md"}).status_code == 400
    assert client.get(f"/api/projects/{pid}/file", params={"path": "/etc/passwd"}).status_code == 400
    assert client.get(f"/api/projects/{pid}/file", params={"path": "C:/Windows/win.ini"}).status_code == 400
    assert client.get(f"/api/projects/{pid}/file").status_code == 422


def test_search_endpoint(client: Any) -> None:
    pid = client.project_id
    response = client.get(f"/api/projects/{pid}/search", params={"q": "order"})
    assert response.status_code == 200
    payload = response.json()
    names = {s["name"] for s in payload["symbols"]}
    assert {"Order", "OrderService", "OrderRepository"} & names or any("Order" in n for n in names)
    assert payload["files"], "file path search should match shopapp/services/order_service.py"
    assert all("order" in f["path"].lower() for f in payload["files"])
    for symbol in payload["symbols"]:
        assert {"id", "name", "qualname", "kind", "file", "line", "complexity"} <= set(symbol)

    only_classes = client.get(f"/api/projects/{pid}/search", params={"q": "order", "kind": "class"}).json()
    assert only_classes["symbols"] and all(s["kind"] == "class" for s in only_classes["symbols"])
    limited = client.get(f"/api/projects/{pid}/search", params={"q": "a", "limit": 3}).json()
    assert len(limited["symbols"]) <= 3 and len(limited["files"]) <= 3
    none = client.get(f"/api/projects/{pid}/search", params={"q": "zzzz-not-found"}).json()
    assert none["symbols"] == [] and none["files"] == []
    assert client.get(f"/api/projects/{pid}/search").status_code == 422


def test_impact_and_dna_compare(client: Any, demo_result: Any) -> None:
    pid = client.project_id
    response = client.post(f"/api/projects/{pid}/impact", json={"files": ["shopapp/models.py"]})
    assert response.status_code == 200
    impact = response.json()
    assert impact["summary"]["impacted_count"] == len(impact["impacted"])
    assert impact["summary"]["risk"] in {"low", "medium", "high", "critical"}
    assert any(item["path"] == "shopapp/services/order_service.py" for item in impact["impacted"])

    limited = client.post(f"/api/projects/{pid}/impact", json={"files": ["shopapp/models.py"], "max_depth": 1}).json()
    assert all(item["depth"] == 1 for item in limited["impacted"])

    assert client.post(f"/api/projects/{pid}/impact", json={"files": []}).status_code == 422
    assert client.post(f"/api/projects/{pid}/impact", json={"files": ["a.py"], "max_depth": 99}).status_code == 422

    same = client.post("/api/dna/compare", json={"analysis_a": demo_result.analysis_id, "analysis_b": demo_result.analysis_id})
    assert same.status_code == 200
    assert same.json()["similarity"] == 100.0
    assert same.json()["fingerprint_a"] == demo_result.dna.fingerprint
    missing = client.post("/api/dna/compare", json={"analysis_a": demo_result.analysis_id, "analysis_b": "missing"})
    assert missing.status_code == 404


# --------------------------------------------------------------------------- #
# Exports, settings, cache
# --------------------------------------------------------------------------- #


def test_export_endpoint_all_formats(client: Any, demo_result: Any) -> None:
    pid = client.project_id
    expected = {
        "json": "application/json",
        "csv": "text/csv",
        "symbols-csv": "text/csv",
        "deadcode-csv": "text/csv",
        "complexity-csv": "text/csv",
        "markdown": "text/markdown",
        "html": "text/html",
        "docs-markdown": "text/markdown",
        "docs-html": "text/html",
        "architecture-markdown": "text/markdown",
        "graph": "application/json",
    }
    for fmt, media_type in expected.items():
        response = client.get(f"/api/projects/{pid}/export", params={"format": fmt})
        assert response.status_code == 200, fmt
        assert response.headers["content-type"].startswith(media_type), fmt
        assert "attachment" in response.headers["content-disposition"], fmt
        assert demo_result.analysis_id[:8] in response.headers["content-disposition"], fmt
        assert len(response.content) > 200, fmt
    assert client.get(f"/api/projects/{pid}/export", params={"format": "pdf"}).status_code == 422
    unknown_project = client.get("/api/projects/99999/export", params={"format": "json"})
    assert unknown_project.status_code in {404}


def test_settings_endpoint_roundtrip_and_validation(client: Any) -> None:
    pid = client.project_id
    settings = client.get("/api/settings").json()
    assert settings["dead_code_threshold"] == 0.5
    assert settings["max_files"] == 20000
    assert set(settings["health_weights"]) == {"coupling", "cohesion", "circular", "complexity", "modularity", "maintainability", "documentation"}
    assert settings["exclude_patterns"]

    settings["dead_code_threshold"] = 0.7
    settings["max_file_size_kb"] = 512
    settings["health_weights"]["coupling"] = 0.5
    updated = client.put("/api/settings", json=settings)
    assert updated.status_code == 200
    assert updated.json()["dead_code_threshold"] == 0.7
    assert client.get("/api/settings").json()["max_file_size_kb"] == 512
    assert client.get("/api/settings").json()["health_weights"]["coupling"] == 0.5

    invalid = dict(settings, dead_code_threshold=1.5)
    assert client.put("/api/settings", json=invalid).status_code == 422
    invalid_max = dict(settings, max_files=0)
    assert client.put("/api/settings", json=invalid_max).status_code == 422
    assert client.put("/api/settings", json={"unexpected": True}).status_code == 422

    # Settings persist in the data dir and affect the next job's options.
    persisted = client.app.state.settings_store.load()
    assert persisted.dead_code_threshold == 0.7

    reset = client.post("/api/settings/reset")
    assert reset.status_code == 200
    assert reset.json()["dead_code_threshold"] == 0.5
    assert reset.json()["max_file_size_kb"] == 1024
    assert client.get("/api/settings").json()["health_weights"]["coupling"] == 0.2


def test_cache_endpoints(client: Any) -> None:
    pid = client.project_id
    initial = client.get("/api/cache").json()
    assert initial["entries"] == 0

    started = client.post(f"/api/projects/{pid}/analyze", json={"compute_git": False})
    job = _wait_for_job(client, started.json()["job"]["id"])
    assert job["status"] == "done"
    after = client.get("/api/cache").json()
    assert after["entries"] > 0

    cleared = client.post("/api/cache/clear")
    assert cleared.status_code == 200
    assert cleared.json()["cleared"] >= 1
    assert client.get("/api/cache").json()["entries"] == 0
