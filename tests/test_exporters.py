"""Tests for the export system: JSON, CSV, Markdown, HTML, docs, architecture and graph data."""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime
from typing import Any

import pytest

from code_archaeologist import __version__
from code_archaeologist import exporters as ex


def test_json_export_contains_metadata_and_full_result(demo_result: Any) -> None:
    text = ex.export_json_text(demo_result)
    payload = json.loads(text)
    assert payload["tool"] == "Code Archaeologist"
    assert payload["tool_version"] == __version__
    assert payload["export_kind"]
    datetime.fromisoformat(payload["exported_at"])
    assert payload["project"]["analysis_id"] == demo_result.analysis_id
    assert payload["project"]["name"] == demo_result.project_name
    assert payload["project"]["path"] == demo_result.project_path
    assert payload["settings"]["dead_code_threshold"] == demo_result.settings["dead_code_threshold"]
    assert payload["settings"]["exclude_patterns"]
    assert payload["result"]["analysis_id"] == demo_result.analysis_id
    assert payload["result"]["summary"]["classes"] == demo_result.summary.classes
    assert len(payload["result"]["files"]) == len(demo_result.files)
    assert payload["result"]["dna"]["fingerprint"] == demo_result.dna.fingerprint
    direct = ex.export_json(demo_result)
    assert direct["exported_at"]  # a fresh timestamp is stamped on every export
    payload.pop("exported_at")
    direct.pop("exported_at")
    assert direct == payload


def test_csv_exports_are_valid_and_complete(demo_result: Any) -> None:
    files_csv = ex.export_csv(demo_result, "files")
    rows = list(csv.DictReader(io.StringIO(files_csv)))
    assert len(rows) == len(demo_result.files)
    header = files_csv.splitlines()[0].split(",")
    for column in ("path", "language", "category", "loc", "fan_in", "fan_out", "in_cycle"):
        assert column in header
    models_row = next(row for row in rows if row["path"] == "shopapp/models.py")
    assert models_row["in_cycle"] == "no"
    assert models_row["language"] == "python" and models_row["category"] == "source"
    billing_row = next(row for row in rows if row["path"] == "shopapp/services/billing.py")
    assert billing_row["in_cycle"] == "yes"
    assert int(billing_row["fan_in"]) >= 1 and int(billing_row["fan_out"]) >= 1

    symbols_csv = ex.export_csv(demo_result, "symbols")
    symbol_rows = list(csv.DictReader(io.StringIO(symbols_csv)))
    assert len(symbol_rows) == len(demo_result.symbols)
    assert {"symbol_id", "name", "qualname", "kind", "file", "start_line"} <= set(symbol_rows[0])
    assert any(row["name"] == "OrderService" and row["kind"] == "class" for row in symbol_rows)

    dead_csv = ex.export_csv(demo_result, "deadcode")
    dead_rows = list(csv.DictReader(io.StringIO(dead_csv)))
    assert len(dead_rows) == len(demo_result.dead_code.findings)
    assert {"symbol_id", "name", "kind", "file", "confidence", "tier", "reasons", "evidence"} <= set(dead_rows[0])
    for row in dead_rows:
        assert 0.0 <= float(row["confidence"]) <= 1.0
        assert row["suggestion"]

    complexity_csv = ex.export_csv(demo_result, "complexity")
    complexity_rows = list(csv.DictReader(io.StringIO(complexity_csv)))
    assert len(complexity_rows) == len(demo_result.complexity.files)
    assert {"file", "language", "loc", "complexity_avg", "complexity_max"} <= set(complexity_rows[0])


def test_csv_exports_for_project_without_source_code(make_project: Any, run_pipeline: Any) -> None:
    root = make_project({"README.md": "# empty\n"}, name="emptycsv")
    result = run_pipeline(root)
    # "files" still lists the README, but there are no symbols, findings or complexity rows.
    files_rows = list(csv.DictReader(io.StringIO(ex.export_csv(result, "files"))))
    assert [row["path"] for row in files_rows] == ["README.md"]
    for dataset in ("symbols", "deadcode", "complexity"):
        text = ex.export_csv(result, dataset)
        assert len(text.splitlines()) == 1, dataset
        assert "," in text.splitlines()[0]


def test_markdown_and_html_reports(demo_result: Any) -> None:
    markdown = ex.export_markdown_report(demo_result)
    assert markdown.startswith("# demo_shop")
    assert "Code Archaeologist" in markdown
    assert __version__ in markdown
    assert demo_result.analysis_id in markdown
    assert "Layered Architecture" in markdown
    assert "inference" in markdown.lower()
    assert "not an industry standard" in markdown.lower() or "heuristic" in markdown.lower()
    assert "shopapp/models.py" in markdown
    assert "## " in markdown

    html = ex.export_html_report(demo_result)
    assert html.lstrip().lower().startswith("<!doctype html>")
    assert "<style" in html
    assert "demo_shop" in html
    assert "Code Archaeologist" in html
    assert __version__ in html
    assert "http://" not in html and "https://" not in html


def test_documentation_and_architecture_exports(demo_result: Any) -> None:
    docs = ex.export_docs_markdown(demo_result)
    assert "# demo_shop — Technical Documentation" in docs
    assert "OrderService" in docs
    assert "shopapp/services/order_service.py" in docs
    assert "## " in docs
    assert "inference" in docs.lower()

    docs_html = ex.export_docs_html(demo_result)
    assert docs_html.lstrip().lower().startswith("<!doctype html>")
    assert "OrderService" in docs_html
    assert "<h1" in docs_html
    assert "http://" not in docs_html and "https://" not in docs_html

    arch = ex.export_architecture_markdown(demo_result)
    assert "Architecture Documentation" in arch
    assert "Layered Architecture" in arch
    assert "inference" in arch.lower()
    assert "## Summary" in arch


def test_graph_export_modes(demo_result: Any) -> None:
    graph = ex.export_graph(demo_result, level="file")
    assert set(graph) >= {"level", "cluster", "nodes", "edges", "meta"}
    assert graph["level"] == "file"
    meta = graph["meta"]
    assert meta["total_nodes"] == len(graph["nodes"]) == len([f for f in demo_result.files if f.category in {"source", "test"} and f.language in {"python"}])
    assert meta["total_edges"] == len(graph["edges"]) == len(demo_result.dependencies.file_graph.edges)
    assert meta["truncated"] is False
    node = next(n for n in graph["nodes"] if n["id"] == "shopapp/services/billing.py")
    assert node["in_cycle"] is True
    assert node["fan_out"] >= 1 and node["fan_in"] >= 1
    assert 0.0 <= node["instability"] <= 1.0
    edge = next(e for e in graph["edges"] if e["source"] == "shopapp/services/billing.py" and e["target"] == "shopapp/services/order_service.py")
    assert edge["kind"] in {"import", "dynamic"}
    assert edge["evidence"]

    cycles = ex.export_graph(demo_result, level="file", only_cycles=True)
    assert {n["id"] for n in cycles["nodes"]} == {"shopapp/services/billing.py", "shopapp/services/order_service.py"}
    assert all(n["in_cycle"] for n in cycles["nodes"])
    assert cycles["meta"]["only_cycles"] is True

    clustered = ex.export_graph(demo_result, level="file", cluster="module")
    assert clustered["meta"]["clustered"] is True
    assert len(clustered["nodes"]) < len(graph["nodes"])
    assert len(clustered["nodes"]) == clustered["meta"]["clusters"]
    assert all(n["kind"] == "module" for n in clustered["nodes"])

    symbols = ex.export_graph(demo_result, level="symbol")
    assert symbols["level"] == "symbol"
    kinds = {n["kind"] for n in symbols["nodes"]}
    assert kinds & {"class", "function", "method"}
    assert any(n["label"] == "OrderService" for n in symbols["nodes"])
    assert symbols["meta"]["total_nodes"] >= len(symbols["nodes"])

    capped = ex.export_graph(demo_result, level="file", max_nodes=10, cluster="auto")
    assert len(capped["nodes"]) <= 10
    assert capped["meta"]["max_nodes"] == 10


def test_build_impact_and_compare(demo_result: Any) -> None:
    impact = ex.build_impact(demo_result, ["shopapp/models.py"], max_depth=4)
    assert impact.summary["risk"] == "high"
    assert impact.summary["impacted_count"] == len(impact.impacted) == impact.summary["returned_count"]
    assert impact.changed == ["shopapp/models.py"]
    assert impact.nodes and impact.edges
    edge_endpoints = {(e.source, e.target) for e in impact.edges}
    assert any("shopapp/models.py" in pair for pair in edge_endpoints)
    assert impact.notes and any("static" in note.lower() for note in impact.notes)

    comparison = ex.compare_results(demo_result, demo_result)
    assert comparison.similarity == 100.0
    assert comparison.fingerprint_a == comparison.fingerprint_b == demo_result.dna.fingerprint
    assert comparison.changed == []
    assert comparison.notes
