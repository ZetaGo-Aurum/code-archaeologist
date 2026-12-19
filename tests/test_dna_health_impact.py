"""Tests for Codebase DNA, the architectural health score and change impact prediction."""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any, Callable

from code_archaeologist.analysis import dna as dna_module
from code_archaeologist.analysis.health import analyze_health
from code_archaeologist.analysis.impact import predict_impact
from code_archaeologist.config import DEFAULT_HEALTH_WEIGHTS
from code_archaeologist.exporters import build_impact, compare_results


def test_dna_fingerprint_is_stable_and_descriptive(demo_result: Any, demo_shop_path: Path, run_pipeline: Callable[..., Any]) -> None:
    dna = demo_result.dna
    assert re.fullmatch(r"dna-[0-9a-f]{16}", dna.fingerprint), dna.fingerprint
    assert dna.feature_order and set(dna.feature_order) == set(dna.features)
    assert len(dna.feature_order) == len(set(dna.feature_order))
    assert set(dna.feature_order) == set(dna.features)
    assert all(isinstance(v, (int, float)) for v in dna.features.values())
    assert dna.features["source_files"] == 11.0
    assert dna.features["file_count"] == 13.0
    assert dna.features["file_edges"] == 19.0
    assert dna.features["cycle_count"] == 1.0
    assert 0.0 <= dna.features["doc_coverage"] <= 1.0
    assert 0.0 <= dna.features["test_share"] <= 1.0
    assert dna.languages.get("python", 0) > 0
    assert dna.tech_stack, "tech stack markers should be detected"
    assert dna.categories.get("source", 0) > 0

    again = run_pipeline(demo_shop_path)
    assert again.dna.fingerprint == dna.fingerprint
    assert again.dna.features == dna.features


def test_dna_changes_when_structure_changes(demo_result: Any, demo_shop_path: Path, tmp_path: Path, run_pipeline: Callable[..., Any]) -> None:
    copy = tmp_path / "demo_copy"
    shutil.copytree(demo_shop_path, copy)
    (copy / "shopapp" / "extra.py").write_text(
        "from shopapp.models import Order\n\n\nclass ExtraService:\n"
        "    def handle(self, order: Order) -> str:\n"
        "        return str(order)\n",
        encoding="utf-8",
    )
    changed = run_pipeline(copy)
    assert changed.dna.fingerprint != demo_result.dna.fingerprint, "new file must change the fingerprint"
    comparison = compare_results(demo_result, changed)
    assert comparison.fingerprint_a == demo_result.dna.fingerprint
    assert comparison.fingerprint_b == changed.dna.fingerprint
    assert 0.0 <= comparison.similarity <= 100.0, "similarity is a 0-100 score"
    assert comparison.changed
    assert comparison.notes
    for change in comparison.changed:
        assert change.key and change.label
        assert change.direction in {"up", "down"}
        assert abs(change.delta - (change.b - change.a)) < 1e-4  # delta is rounded to 4 decimals
    assert any(change.key == "file_count" and change.delta == 1.0 for change in comparison.changed)

    # Removing most of the modules is a large structural change and lowers similarity.
    shrunk = tmp_path / "demo_shrunk"
    shutil.copytree(demo_shop_path, shrunk)
    shutil.rmtree(shrunk / "shopapp" / "services")
    shutil.rmtree(shrunk / "shopapp" / "api")
    shutil.rmtree(shrunk / "shopapp" / "repositories")
    smaller = run_pipeline(shrunk)
    assert smaller.dna.fingerprint != demo_result.dna.fingerprint
    smaller_comparison = compare_results(demo_result, smaller)
    assert 0.0 < smaller_comparison.similarity < 100.0
    assert len(smaller_comparison.changed) > len(comparison.changed)

    identical = compare_results(demo_result, demo_result)
    assert identical.similarity == 100.0
    assert identical.changed == []
    assert identical.fingerprint_a == identical.fingerprint_b


def test_health_score_structure_and_disclaimer(demo_result: Any) -> None:
    health = demo_result.health
    assert 0.0 <= health.overall <= 100.0
    assert health.grade in {"A", "B", "C", "D", "F"}
    assert health.disclaimer and "standard" in health.disclaimer.lower()
    metric_keys = [m.key for m in health.metrics]
    assert set(metric_keys) == set(DEFAULT_HEALTH_WEIGHTS)
    assert health.weights == DEFAULT_HEALTH_WEIGHTS
    for metric in health.metrics:
        assert 0.0 <= metric.score <= 100.0, metric
        assert metric.label
        assert metric.formula, "each metric must explain how it is computed"
        assert metric.detail or metric.notes
    assert health.top_issues
    # Weighted average of metric scores reproduces the overall score.
    total_weight = sum(m.weight for m in health.metrics if m.measured)
    expected = sum(m.score * m.weight for m in health.metrics if m.measured) / total_weight
    assert abs(health.overall - round(expected, 1)) <= 0.11


def test_health_weights_are_configurable(demo_result: Any) -> None:
    result = demo_result
    skew = {key: 0.0 for key in DEFAULT_HEALTH_WEIGHTS}
    skew["circular"] = 1.0
    report = analyze_health(
        result.files, result.symbols, result.dependencies, result.complexity, result.architecture, weights=skew
    )
    assert report.weights["circular"] == 1.0
    assert report.weights["coupling"] == 0.0
    circular = next(m for m in report.metrics if m.key == "circular")
    assert abs(report.overall - circular.score) <= 0.11
    assert report.overall != result.health.overall


def test_health_all_zero_weights_fall_back_to_defaults(demo_result: Any) -> None:
    zero = {key: 0.0 for key in DEFAULT_HEALTH_WEIGHTS}
    report = analyze_health(
        demo_result.files, demo_result.symbols, demo_result.dependencies, demo_result.complexity,
        demo_result.architecture, weights=zero,
    )
    assert report.overall == demo_result.health.overall


def test_impact_prediction_explains_affected_components(demo_result: Any) -> None:
    report = build_impact(demo_result, ["shopapp/models.py"], max_depth=5)
    assert report.changed == ["shopapp/models.py"]
    assert report.unknown_changed == []
    assert report.impacted, "changing models.py must affect importers"
    paths = [item.path for item in report.impacted]
    assert "shopapp/services/order_service.py" in paths
    assert "shopapp/api/routes.py" in paths
    assert "shopapp/models.py" not in paths
    depths = [item.depth for item in report.impacted]
    assert depths == sorted(depths)
    assert all(item.depth >= 1 for item in report.impacted)
    for item in report.impacted:
        assert item.kinds, f"{item.path} must list the relationship kinds"
        assert item.explanation
        assert 0.0 <= item.confidence <= 1.0
        assert item.via
    order_service = next(item for item in report.impacted if item.path == "shopapp/services/order_service.py")
    assert "direct_import" in order_service.kinds
    assert order_service.depth == 1
    assert order_service.confidence >= 0.8
    assert report.summary["impacted_count"] == len(report.impacted)
    assert report.summary["risk"] in {"low", "medium", "high", "critical"}
    assert report.nodes and report.edges
    assert report.notes

    shallow = build_impact(demo_result, ["shopapp/models.py"], max_depth=1)
    assert all(item.depth == 1 for item in shallow.impacted)
    assert len(shallow.impacted) <= len(report.impacted)


def test_impact_handles_unknown_and_multiple_files(demo_result: Any) -> None:
    report = build_impact(demo_result, ["does/not/exist.py", "shopapp/models.py", "shopapp/services/billing.py"])
    assert "does/not/exist.py" in report.unknown_changed
    assert set(report.changed) == {"shopapp/models.py", "shopapp/services/billing.py"}
    paths = {item.path for item in report.impacted}
    assert "shopapp/models.py" not in paths and "shopapp/services/billing.py" not in paths
    assert paths

    direct = predict_impact(
        demo_result.files, demo_result.symbols, demo_result.dependencies, ["shopapp/services/billing.py"], max_depth=3
    )
    assert direct.impacted
    assert direct.summary["impacted_count"] == len(direct.impacted)


def test_dna_feature_labels_and_ratios(demo_result: Any) -> None:
    features = demo_result.dna.features
    assert set(dna_module.FEATURE_LABELS) == set(demo_result.dna.feature_order)
    # Ratio features are normalised to [0, 1]; count features are raw values.
    for key in ("test_share", "docs_share", "cycle_share", "high_complexity_share", "doc_coverage"):
        assert 0.0 <= features[key] <= 1.0, key
    for key in ("pat_layered", "pat_mvc", "pat_clean", "pat_hexagonal", "pat_plugin", "pat_microservices", "pat_monolith"):
        assert 0.0 <= features[key] <= 0.9, key
    assert features["pat_layered"] == demo_result.architecture.patterns[0].confidence
    assert features["health_overall"] == demo_result.health.overall
