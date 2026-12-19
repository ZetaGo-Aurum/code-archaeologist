"""Tests for dead code discovery: confidence, evidence and protection rules."""

from __future__ import annotations

from typing import Any, Callable


def _findings(result: Any) -> list[Any]:
    return result.dead_code.findings


def _finding(result: Any, name: str, kind: str | None = None) -> Any | None:
    for finding in _findings(result):
        if finding.name == name and (kind is None or finding.kind == kind):
            return finding
    return None


def test_dead_code_flags_unused_function_and_import(make_project: Callable[..., Any], run_pipeline: Callable[..., Any]) -> None:
    root = make_project(
        {
            "app/__init__.py": "",
            "app/core.py": (
                "def used():\n    return 1\n\n"
                "def orphan():\n    return 2\n\n"
                "def _secret():\n    return 3\n"
            ),
            "app/api.py": (
                "import os\n"
                "from app.core import used\n\n"
                "def handler():\n"
                "    return used()\n\n"
                "if __name__ == '__main__':\n"
                "    handler()\n"
            ),
        }
    )
    result = run_pipeline(root)
    report = result.dead_code
    limits = report.limitations
    assert limits and any("heuristic" in item.lower() or "confidence" in item.lower() for item in limits)

    orphan = _finding(result, "orphan", "function")
    assert orphan is not None and orphan.file == "app/core.py"
    assert 0.0 <= orphan.confidence <= 1.0
    assert orphan.tier in {"likely", "possible", "review"}
    assert orphan.reasons and orphan.evidence
    assert "app/core.py:" in orphan.evidence[0]

    private = _finding(result, "_secret", "function")
    assert private is not None
    assert private.confidence >= orphan.confidence

    unused_import = _finding(result, "os", "import")
    assert unused_import is not None and unused_import.file == "app/api.py"
    assert unused_import.confidence >= 0.75
    assert any("never referenced" in reason for reason in unused_import.reasons)

    # Used symbols and their files must not be reported.
    assert _finding(result, "used", "function") is None
    assert _finding(result, "handler", "function") is None
    assert _finding(result, "core.py", "module") is None
    assert _finding(result, "api.py", "module") is None

    assert report.counts["total"] == len(report.findings)
    assert report.counts["likely"] + report.counts["possible"] + report.counts["review"] == len(report.findings)
    assert report.candidate_count == sum(1 for f in report.findings if f.confidence >= report.threshold)
    confidences = [f.confidence for f in report.findings]
    assert confidences == sorted(confidences, reverse=True)


def test_entry_points_decorators_and_exports_are_not_flagged(make_project: Callable[..., Any], run_pipeline: Callable[..., Any]) -> None:
    root = make_project(
        {
            "svc/__init__.py": "from svc.engine import Engine\n\n__all__ = [\"Engine\"]\n",
            "svc/engine.py": (
                "def public_api():\n    return 1\n\n"
                "class Engine:\n"
                "    def boot(self):\n"
                "        return public_api()\n\n"
                "def main():\n"
                "    return Engine().boot()\n\n"
                "if __name__ == \"__main__\":\n"
                "    main()\n"
            ),
            "svc/routes.py": (
                "from framework import get\n\n"
                "@get('/items')\n"
                "def list_items():\n"
                "    return []\n\n"
                "@register\n"
                "def plugin_hook():\n"
                "    return 1\n"
            ),
        }
    )
    result = run_pipeline(root)
    names = {(f.name, f.kind) for f in _findings(result)}
    assert ("main", "function") not in names
    assert ("Engine", "class") not in names
    assert ("list_items", "function") not in names
    assert ("plugin_hook", "function") not in names
    assert ("public_api", "function") not in names


def test_dynamic_features_lower_confidence_and_are_reported(make_project: Callable[..., Any], run_pipeline: Callable[..., Any]) -> None:
    static_root = make_project(
        {
            "pkg/__init__.py": "",
            "pkg/lib.py": "def lonely_helper():\n    return 1\n",
            "pkg/view.py": "from pkg.lib import lonely_helper\n\nVALUE = 1\n",
        },
        name="static_proj",
    )
    dynamic_root = make_project(
        {
            "pkg/__init__.py": "",
            "pkg/lib.py": "def lonely_helper():\n    return 1\n",
            "pkg/view.py": (
                "import importlib\n\n"
                "def load(name):\n"
                "    getattr(importlib, 'import_module')(name)\n\n"
                "VALUE = 1\n"
            ),
        },
        name="dynamic_proj",
    )
    static_result = run_pipeline(static_root)
    dynamic_result = run_pipeline(dynamic_root)

    static_finding = _finding(static_result, "lonely_helper", "function")
    dynamic_finding = _finding(dynamic_result, "lonely_helper", "function")
    assert static_finding is not None
    assert dynamic_result.dead_code.dynamic_signals, "dynamic signals should be listed"
    if dynamic_finding is not None:
        assert dynamic_finding.confidence < static_finding.confidence
        assert any("dynamic" in reason.lower() for reason in dynamic_finding.reasons)


def test_module_level_checks(make_project: Callable[..., Any], run_pipeline: Callable[..., Any]) -> None:
    root = make_project(
        {
            "pkg/__init__.py": "",
            "pkg/used.py": "VALUE = 1\n",
            "pkg/consumer.py": "from pkg.used import VALUE\n\nOUT = VALUE + 1\n",
            "pkg/orphan_module.py": "def thing():\n    return 1\n",
            "main.py": "print('entry point')\n",
            "pkg/dynamic_target.py": "def loaded_at_runtime():\n    return 1\n",
            "pkg/loader.py": "import importlib\n\ndef load():\n    return importlib.import_module('pkg.dynamic_target')\n",
        }
    )
    result = run_pipeline(root)
    module_findings = {f.file for f in _findings(result) if f.kind == "module"}
    assert "pkg/orphan_module.py" in module_findings
    assert "pkg/used.py" not in module_findings
    assert "main.py" not in module_findings  # standard entry file name
    assert "pkg/dynamic_target.py" not in module_findings  # referenced by dynamic import


def test_threshold_controls_candidate_count(make_project: Callable[..., Any], run_pipeline: Callable[..., Any]) -> None:
    root = make_project(
        {
            "pkg/__init__.py": "",
            "pkg/stuff.py": "def orphan_one():\n    return 1\n\ndef orphan_two():\n    return 2\n",
            "pkg/other.py": "X = 1\n",
        }
    )
    low = run_pipeline(root, dead_code_threshold=0.0)
    high = run_pipeline(root, dead_code_threshold=0.99)
    assert low.dead_code.threshold == 0.0
    assert high.dead_code.threshold == 0.99
    assert len(low.dead_code.findings) == len(high.dead_code.findings)
    assert low.dead_code.candidate_count == len(low.dead_code.findings)
    assert high.dead_code.candidate_count == 0
    assert high.dead_code.counts["candidates"] == 0


def test_demo_shop_known_dead_code(demo_result: Any) -> None:
    report = demo_result.dead_code
    assert report.candidate_count >= 6
    unused_order_service = [
        f for f in report.findings
        if f.kind == "import" and f.file == "shopapp/services/billing.py" and f.name == "OrderService"
    ]
    assert unused_order_service, "billing.py imports OrderService for a circular dependency but never uses it"
    module_finding = next((f for f in report.findings if f.kind == "module" and f.file == "shopapp/api/routes.py"), None)
    assert module_finding is not None
    assert any(f.file == "shopapp/utils.py" for f in report.findings)
    assert report.counts["total"] == len(report.findings)
    assert all(f.evidence for f in report.findings), "every finding must carry evidence"
    assert all(f.reasons for f in report.findings), "every finding must carry reasons"
    assert all(f.suggestion for f in report.findings)
