"""Tests for SQLite storage: projects, analyses, parse cache and size limits."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from code_archaeologist.models import AnalysisResult
from code_archaeologist.storage.db import MAX_ANALYSES_PER_PROJECT, Database


def test_project_registration_is_idempotent(tmp_path: Path) -> None:
    db = Database(tmp_path / "data")
    folder = tmp_path / "proj"
    folder.mkdir()
    first = db.get_or_create_project(str(folder))
    second = db.get_or_create_project(str(folder), "ignored-name")
    assert first == second
    projects = db.list_projects()
    assert len(projects) == 1
    assert projects[0]["name"] == "proj"
    assert projects[0]["analysis_count"] == 0
    assert projects[0]["latest_analysis"] is None
    assert db.get_project(first) is not None
    assert db.get_project(9999) is None


def test_analysis_roundtrip(tmp_path: Path, demo_result: Any) -> None:
    db = Database(tmp_path / "data")
    pid = db.get_or_create_project(demo_result.project_path, "demo_shop")
    db.save_analysis(pid, demo_result)

    loaded = db.get_latest_analysis(pid)
    assert loaded is not None
    assert loaded.analysis_id == demo_result.analysis_id
    assert loaded.summary == demo_result.summary
    assert loaded.model_dump(mode="json") == demo_result.model_dump(mode="json")
    assert db.get_analysis(demo_result.analysis_id) is not None
    assert db.get_analysis("missing-id") is None

    listed = db.list_analyses(pid)
    assert len(listed) == 1
    assert listed[0]["id"] == demo_result.analysis_id
    assert listed[0]["summary"]["classes"] == demo_result.summary.classes
    project = db.get_project(pid)
    assert project is not None and project["last_analyzed_at"] is not None


def test_analysis_history_is_capped(tmp_path: Path) -> None:
    db = Database(tmp_path / "data")
    pid = db.get_or_create_project(str(tmp_path))
    for index in range(MAX_ANALYSES_PER_PROJECT + 3):
        result = AnalysisResult(
            analysis_id=f"analysis-{index:03d}",
            project_name="cap-test",
            project_path=str(tmp_path),
            tool_version="test",
        )
        db.save_analysis(pid, result)
    listed = db.list_analyses(pid)
    assert len(listed) == MAX_ANALYSES_PER_PROJECT
    assert listed[0]["id"] == f"analysis-{MAX_ANALYSES_PER_PROJECT + 2:03d}"
    assert all(item["id"] != "analysis-000" for item in listed)
    assert db.get_analysis("analysis-000") is None


def test_delete_project_removes_analyses(tmp_path: Path, demo_result: Any) -> None:
    db = Database(tmp_path / "data")
    pid = db.get_or_create_project(demo_result.project_path, "demo_shop")
    db.save_analysis(pid, demo_result)
    assert db.delete_project(pid) is True
    assert db.delete_project(pid) is False
    assert db.get_project(pid) is None
    assert db.get_analysis(demo_result.analysis_id) is None


def test_parse_cache_roundtrip_and_stats(tmp_path: Path) -> None:
    db = Database(tmp_path / "data")
    parsed = db.cache_get("a" * 64, "sig-1", "python")
    assert parsed is None

    from code_archaeologist.parsers import parse_source

    parsed_python = parse_source("python", "def hello():\n    return 'world'\n", "hello.py")
    db.cache_put("a" * 64, "sig-1", parsed_python)
    stats = db.cache_stats()
    assert stats["entries"] == 1
    loaded = db.cache_get("a" * 64, "sig-1", "python")
    assert loaded is not None
    assert loaded.model_dump() == parsed_python.model_dump()

    # A different parser signature must not hit the old entry (cache invalidation).
    assert db.cache_get("a" * 64, "sig-2", "python") is None
    # Overwrite existing entry keeps one row.
    db.cache_put("a" * 64, "sig-1", parsed_python)
    assert db.cache_stats()["entries"] == 1
    cleared = db.cache_clear()
    assert cleared >= 1
    assert db.cache_stats()["entries"] == 0
