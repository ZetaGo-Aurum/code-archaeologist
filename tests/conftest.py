"""Shared pytest fixtures for the Code Archaeologist test-suite."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import pytest

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"
DEMO_SHOP = SAMPLES / "demo_shop"


def write_files(root: Path, files: dict[str, str]) -> Path:
    """Create ``root`` and write ``files`` (relative POSIX path -> text)."""
    root.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return root


@pytest.fixture(scope="session")
def demo_shop_path() -> Path:
    assert DEMO_SHOP.is_dir(), f"sample project missing: {DEMO_SHOP}"
    return DEMO_SHOP


@pytest.fixture(scope="session")
def demo_result() -> Any:
    """One full analysis of the bundled sample project (no Git, no cache)."""
    from code_archaeologist.analysis.pipeline import AnalysisPipeline
    from code_archaeologist.config import AnalysisConfig

    config = AnalysisConfig(compute_git=False, use_cache=False)
    return AnalysisPipeline(DEMO_SHOP, config).run()


@pytest.fixture()
def make_project(tmp_path: Path) -> Callable[..., Path]:
    """Return a factory that creates a temporary project from a file mapping."""

    def _make(files: dict[str, str], name: str = "proj") -> Path:
        return write_files(tmp_path / name, files)

    return _make


@pytest.fixture()
def run_pipeline() -> Callable[..., Any]:
    """Return a helper that runs the full pipeline on a directory (no Git, no cache by default)."""
    from code_archaeologist.analysis.pipeline import AnalysisPipeline
    from code_archaeologist.config import AnalysisConfig

    def _run(path: Path | str, **overrides: Any) -> Any:
        options: dict[str, Any] = {"compute_git": False, "use_cache": False}
        options.update(overrides)
        return AnalysisPipeline(path, AnalysisConfig(**options)).run()

    return _run


@pytest.fixture()
def client(tmp_path: Path, demo_result: Any) -> Any:
    """TestClient with an isolated data dir and the demo sample already analyzed."""
    from fastapi.testclient import TestClient

    from code_archaeologist.api.app import create_app

    app = create_app(data_dir=tmp_path / "data")
    project_id = app.state.db.get_or_create_project(str(DEMO_SHOP.resolve()), "demo_shop")
    app.state.db.save_analysis(project_id, demo_result)
    with TestClient(app) as test_client:
        test_client.project_id = project_id  # type: ignore[attr-defined]
        test_client.demo_result = demo_result  # type: ignore[attr-defined]
        yield test_client
