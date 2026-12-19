"""Tests for Git archaeology (time machine): snapshots, evolution and structural flags."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

import pytest

from code_archaeologist.analysis.git_history import analyze_git_history
from code_archaeologist.config import AnalysisConfig


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return result.stdout.strip()


def _commit(repo: Path, message: str, files: dict[str, str]) -> None:
    for rel, content in files.items():
        target = repo / rel
        if content is None:  # type: ignore[comparison-overlap]
            if target.exists():
                target.unlink()
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", message)


@pytest.fixture()
def git_repo(tmp_path: Path) -> Path:
    if shutil.which("git") is None:
        pytest.skip("git executable is not available")
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "tester@example.com")
    _git(repo, "config", "user.name", "Test Tester")
    _git(repo, "config", "commit.gpgsign", "false")
    _commit(
        repo,
        "Initial layered package",
        {
            "pkg/__init__.py": "",
            "pkg/domain.py": "class Order:\n    def total(self):\n        return 1\n",
            "pkg/service.py": "from pkg.domain import Order\n\nclass Service:\n    def run(self):\n        return Order().total()\n",
        },
    )
    return repo


def test_non_git_directory_reports_unavailable(make_project: Callable[..., Any]) -> None:
    root = make_project({"app.py": "x = 1\n"}, name="nogit")
    report = analyze_git_history(root, AnalysisConfig())
    assert report.available is False
    assert report.reason


def test_git_history_tracks_evolution(git_repo: Path, run_pipeline: Callable[..., Any]) -> None:
    _commit(
        git_repo,
        "Add circular module and remove domain",
        {
            "pkg/domain.py": None,  # type: ignore[dict-item]
            "pkg/cycle_a.py": "from pkg.cycle_b import B\n\ndef a():\n    return B()\n",
            "pkg/cycle_b.py": "from pkg.cycle_a import A\n\nclass B:\n    def use(self):\n        return A\n",
            "pkg/service.py": "from pkg.cycle_a import a\n\ndef run():\n    return a()\n",
        },
    )
    result = run_pipeline(git_repo, compute_git=True)
    git_info = result.git_info
    assert git_info is not None
    assert git_info.available is True, git_info.reason
    assert git_info.reason is None
    assert git_info.branch == "main"
    assert git_info.head and len(git_info.head) >= 7
    assert git_info.analyzed_commits == 2
    assert len(git_info.commits) == 2
    assert git_info.notes

    newest, oldest = git_info.commits
    assert newest.message == "Add circular module and remove domain"
    assert oldest.message == "Initial layered package"
    assert newest.short_hash and len(newest.short_hash) >= 7
    assert newest.author == "Test Tester"
    assert newest.files_changed >= 1
    assert "pkg/cycle_a.py" in newest.source_files_added
    assert "pkg/domain.py" in newest.source_files_deleted
    assert "pkg/service.py" in newest.source_files_modified
    # Source files include pkg/__init__.py: 3 in the first commit, 4 in the second.
    assert newest.metrics is not None
    assert newest.metrics.source_files == 4
    assert oldest.metrics is not None
    assert oldest.metrics.source_files == 3
    assert newest.metric_deltas.get("source_files") == 1.0
    assert len(git_info.series) == 2
    # Series is chronological and carries snapshot metrics.
    assert git_info.series[0].source_files == 3
    assert git_info.series[1].source_files == 4
    assert git_info.series[0].cycles == 0
    assert git_info.series[1].cycles >= 1
    assert any("circular" in flag.message.lower() or flag.code == "cycles_increased" for flag in newest.structural_flags) or any(
        "circular" in flag.message.lower() for flag in git_info.flags
    )


def test_git_limits_are_respected(git_repo: Path) -> None:
    for index in range(4):
        _commit(git_repo, f"Change {index}", {"pkg/notes.txt": f"note {index}\n"})
    config = AnalysisConfig(compute_git=True, git_max_commits=2, git_snapshot_commits=1)
    report = analyze_git_history(git_repo, config)
    assert report.available is True
    assert report.analyzed_commits == 2
    assert len(report.commits) == 2
    assert len(report.series) <= 1
    assert any("limit" in note.lower() or "most recent" in note.lower() for note in report.notes)


def test_git_analysis_is_read_only(git_repo: Path) -> None:
    before = _git(git_repo, "status", "--porcelain")
    analyze_git_history(git_repo, AnalysisConfig())
    after = _git(git_repo, "status", "--porcelain")
    assert before == after
