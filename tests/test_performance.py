"""Performance and scalability tests: incremental cache, parallel parsing, cancellation, graph limits."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

import pytest

from code_archaeologist.analysis.pipeline import AnalysisCancelled, AnalysisPipeline
from code_archaeologist.config import AnalysisConfig
from code_archaeologist.exporters import export_graph
from code_archaeologist.storage.db import Database


def _build_synthetic_repo(root: Path, modules: int = 10, files_per_module: int = 15) -> Path:
    for module in range(modules):
        pkg = root / f"pkg{module}"
        pkg.mkdir(parents=True, exist_ok=True)
        (pkg / "__init__.py").write_text("", encoding="utf-8")
        for index in range(files_per_module):
            previous = f"pkg{module}.mod{index - 1}" if index > 0 else f"pkg{(module - 1) % modules}.mod{files_per_module - 1}"
            previous_class = f"Service{index - 1}" if index > 0 else f"Service{files_per_module - 1}"
            body = [
                "from __future__ import annotations",
                f"from {previous} import {previous_class}",
                "",
                f"class Service{index}:",
                f'    """Service number {index} in package {module}."""',
                "",
                "    def __init__(self, value: int = 0) -> None:",
                "        self.value = value",
                "",
                "    def compute(self, items: list[int]) -> int:",
                "        total = self.value",
                "        for item in items:",
                "            if item > 0:",
                "                total += item",
                "        return total",
                "",
                "    def combine(self) -> int:",
                f"        return self.compute([1, 2, 3]) + {previous_class}(1).compute([])",
                "",
                f"def helper_{index}(value: int) -> int:",
                f"    return Service{index}(value).combine()",
                "",
            ]
            (pkg / f"mod{index}.py").write_text("\n".join(body), encoding="utf-8")
    return root


@pytest.fixture(scope="module")
def synthetic_repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("synthetic") / "bigapp"
    root.mkdir()
    return _build_synthetic_repo(root)


def test_large_repo_analysis_completes_within_budget(synthetic_repo: Path) -> None:
    started = time.perf_counter()
    result = AnalysisPipeline(synthetic_repo, AnalysisConfig(compute_git=False, use_cache=False)).run()
    elapsed = time.perf_counter() - started
    # 10 packages x (15 modules + 1 __init__.py) = 160 source files.
    assert result.summary.source_files == 160
    assert result.summary.analyzed_files == 160
    assert result.summary.classes == 150
    assert result.summary.functions == 150
    assert result.summary.dependency_edges >= 140
    assert result.duration_seconds == pytest.approx(elapsed, abs=1.5)
    assert elapsed < 30.0, f"150-file analysis took too long: {elapsed:.1f}s"
    assert result.warnings == [] or all("could not" not in w for w in result.warnings)


def test_incremental_cache_skips_unchanged_files(synthetic_repo: Path, tmp_path: Path) -> None:
    db = Database(tmp_path / "data")
    config = AnalysisConfig(compute_git=False, use_cache=True)

    first = AnalysisPipeline(synthetic_repo, config, database=db).run()
    assert all(not f.is_cached for f in first.files if f.language == "python")
    # Cache key is (content sha256, parser signature): 150 unique modules + 1 shared entry for the 10 empty __init__.py files.
    assert db.cache_stats()["entries"] == 151

    second = AnalysisPipeline(synthetic_repo, config, database=db).run()
    python_files = [f for f in second.files if f.language == "python"]
    assert len(python_files) == 160
    assert all(f.is_cached for f in python_files)
    assert second.summary == first.summary
    assert second.dna.fingerprint == first.dna.fingerprint
    assert db.cache_stats()["entries"] == 151

    # Change exactly one file: only that file is re-parsed.
    changed_file = synthetic_repo / "pkg3" / "mod7.py"
    original = changed_file.read_text(encoding="utf-8")
    try:
        changed_file.write_text(original + "\n\ndef added_later() -> int:\n    return 42\n", encoding="utf-8")
        third = AnalysisPipeline(synthetic_repo, config, database=db).run()
        flags = {f.path: f.is_cached for f in third.files if f.language == "python"}
        assert len(flags) == 160
        assert flags["pkg3/mod7.py"] is False
        assert sum(1 for cached in flags.values() if not cached) == 1
        assert sum(1 for cached in flags.values() if cached) == 159
        assert third.summary.functions == first.summary.functions + 1
    finally:
        changed_file.write_text(original, encoding="utf-8")


def test_cancellation_stops_analysis(synthetic_repo: Path) -> None:
    cancel = threading.Event()
    seen: list[str] = []

    def progress(percent: float, stage: str, message: str) -> None:
        seen.append(stage)
        if stage == "dependencies":
            cancel.set()

    pipeline = AnalysisPipeline(synthetic_repo, AnalysisConfig(compute_git=False, use_cache=False))
    with pytest.raises(AnalysisCancelled):
        pipeline.run(progress=progress, cancel_event=cancel)
    assert "dependencies" in seen


def test_progress_reports_monotonic_percent(synthetic_repo: Path) -> None:
    events: list[tuple[float, str]] = []
    AnalysisPipeline(synthetic_repo, AnalysisConfig(compute_git=False, use_cache=False)).run(
        progress=lambda percent, stage, message: events.append((percent, stage))
    )
    percents = [percent for percent, _ in events]
    assert events and percents[0] <= 10.0
    assert percents[-1] == 100.0
    assert percents == sorted(percents)
    assert {"scan", "parse", "dependencies", "complexity", "deadcode", "architecture", "health", "dna", "summary"} <= {stage for _, stage in events}


def test_resource_limits_apply_to_huge_repos(synthetic_repo: Path) -> None:
    config = AnalysisConfig(compute_git=False, use_cache=False, max_files=20)
    result = AnalysisPipeline(synthetic_repo, config).run()
    assert result.summary.source_files <= 20
    assert result.scan.truncated is True
    assert any("limit" in warning.lower() for warning in result.warnings)


def test_graph_export_stays_usable_on_large_repo(synthetic_repo: Path) -> None:
    result = AnalysisPipeline(synthetic_repo, AnalysisConfig(compute_git=False, use_cache=False)).run()
    full = export_graph(result, level="file", max_nodes=3000, cluster="none")
    assert len(full["nodes"]) == 160
    assert full["edges"]

    clustered = export_graph(result, level="file", max_nodes=30, cluster="auto")
    assert len(clustered["nodes"]) <= 30

    symbol_graph = export_graph(result, level="symbol", max_nodes=40, cluster="none")
    assert len(symbol_graph["nodes"]) <= 40
    assert symbol_graph.get("truncated") is True or symbol_graph.get("meta", {}).get("truncated") is True
