"""Tests for dependency extraction, cycles, depth and coupled components."""

from __future__ import annotations

from typing import Any, Callable


def _edge_pairs(edges: list[Any], kinds: set[str] | None = None) -> set[tuple[str, str]]:
    return {(e.source, e.target) for e in edges if kinds is None or e.kind in kinds}


def test_file_edges_and_cycle_detection(make_project: Callable[..., Any], run_pipeline: Callable[..., Any]) -> None:
    root = make_project(
        {
            "pkg/__init__.py": "",
            "pkg/a.py": (
                "from pkg.b import B\n\n"
                "class A(B):\n"
                "    def go(self):\n"
                "        return B().work()\n"
            ),
            "pkg/b.py": (
                "from pkg.a import A\n\n"
                "class B:\n"
                "    def work(self):\n"
                "        return 1\n\n"
                "def make():\n"
                "    return A\n"
            ),
            "pkg/c.py": "from pkg.a import A\nfrom pkg.b import B\n\nUSE = (A, B)\n",
        }
    )
    result = run_pipeline(root)
    deps = result.dependencies
    edges = _edge_pairs(deps.file_graph.edges, {"import", "dynamic"})

    assert ("pkg/a.py", "pkg/b.py") in edges
    assert ("pkg/b.py", "pkg/a.py") in edges
    assert ("pkg/c.py", "pkg/a.py") in edges

    file_cycles = [c for c in deps.cycles if c.level == "file"]
    assert len(file_cycles) == 1
    cycle = file_cycles[0]
    assert set(cycle.nodes) == {"pkg/a.py", "pkg/b.py"}
    assert cycle.length == 2
    assert cycle.explanation
    assert cycle.edges

    metrics = deps.file_graph.metrics
    assert metrics.cycle_count == 1
    assert metrics.cycle_node_count == 2
    assert metrics.max_depth >= 1
    assert metrics.longest_chain
    in_cycle = {n.id for n in deps.file_graph.nodes if n.in_cycle}
    assert in_cycle == {"pkg/a.py", "pkg/b.py"}
    assert "pkg/c.py" not in in_cycle
    # c depends on a and b but nothing depends on c: fan_in 0, fan_out 2.
    node_c = next(n for n in deps.file_graph.nodes if n.id == "pkg/c.py")
    assert node_c.fan_in == 0
    assert node_c.fan_out == 2
    assert result.summary.circular_dependencies == 1


def test_acyclic_chain_depth_and_external_dependencies(make_project: Callable[..., Any], run_pipeline: Callable[..., Any]) -> None:
    root = make_project(
        {
            "chain/__init__.py": "",
            "chain/top.py": "import json\nimport os\nfrom chain.mid import mid\n\ndef top():\n    return mid(), json.dumps(os.name)\n",
            "chain/mid.py": "from chain.leaf import leaf\n\ndef mid():\n    return leaf()\n",
            "chain/leaf.py": "import requests\n\ndef leaf():\n    return requests.get('https://example.invalid')\n",
        }
    )
    result = run_pipeline(root)
    deps = result.dependencies
    edges = _edge_pairs(deps.file_graph.edges, {"import"})
    assert ("chain/top.py", "chain/mid.py") in edges
    assert ("chain/mid.py", "chain/leaf.py") in edges

    file_cycles = [c for c in deps.cycles if c.level == "file"]
    assert file_cycles == []
    assert deps.file_graph.metrics.max_depth >= 2
    chain = deps.file_graph.metrics.longest_chain
    assert chain.index("chain/top.py") < chain.index("chain/leaf.py")

    external = {e.name: e for e in deps.external}
    assert "requests" in external
    assert "chain.mid" not in external  # internal module must not be listed as external
    assert "chain.leaf" not in external
    assert "chain/leaf.py" in external["requests"].files
    assert result.summary.circular_dependencies == 0


def test_symbol_edges_inheritance_and_calls(make_project: Callable[..., Any], run_pipeline: Callable[..., Any]) -> None:
    root = make_project(
        {
            "app/__init__.py": "",
            "app/base.py": "class Base:\n    def handle(self):\n        return 1\n",
            "app/child.py": (
                "from app.base import Base\n\n"
                "class Child(Base):\n"
                "    def handle(self):\n"
                "        return super().handle() + 1\n\n"
                "def use():\n"
                "    c = Child()\n"
                "    return c.handle()\n"
            ),
        }
    )
    result = run_pipeline(root)
    sym_edges = result.dependencies.symbol_graph.edges
    inherit = {(e.source, e.target) for e in sym_edges if e.kind == "inherit"}
    assert ("app/child.py::Child", "app/base.py::Base") in inherit

    call_edges = [e for e in sym_edges if e.kind in {"call", "call_inferred"}]
    assert any(e.source == "app/child.py::use" for e in call_edges)
    assert any(e.target == "app/child.py::Child" and e.kind == "call" for e in call_edges)
    # Every symbol-graph edge must carry evidence with a file.
    assert all(e.evidence and all(ev.file for ev in e.evidence) for e in sym_edges)


def test_demo_shop_known_dependency_facts(run_pipeline: Callable[..., Any], demo_shop_path: Any) -> None:
    result = run_pipeline(demo_shop_path)
    deps = result.dependencies
    assert result.summary.circular_dependencies == 1
    cycle_nodes = next(c.nodes for c in deps.cycles if c.level == "file")
    assert set(cycle_nodes) == {"shopapp/services/billing.py", "shopapp/services/order_service.py"}
    coupled = deps.file_graph.metrics.coupled
    assert coupled
    assert all(0.0 <= c.instability <= 1.0 and 0.0 <= c.score for c in coupled)
    # The most coupled component is ranked first and actually has both fan-in and fan-out.
    top = coupled[0]
    assert top.fan_in >= 1 and top.fan_out >= 1 and top.score > 0
    assert [c.score for c in coupled] == sorted((c.score for c in coupled), reverse=True)
    assert deps.file_graph.metrics.edge_count == result.summary.dependency_edges
    assert result.summary.symbol_edges == deps.symbol_graph.metrics.edge_count


def test_unresolved_relative_imports_are_counted(make_project: Callable[..., Any], run_pipeline: Callable[..., Any]) -> None:
    root = make_project(
        {
            "pkg/__init__.py": "",
            "pkg/a.py": "from .nowhere import missing\nfrom .b import b\n\nVALUE = (missing, b)\n",
            "pkg/b.py": "def b():\n    return 1\n",
        }
    )
    result = run_pipeline(root)
    assert result.dependencies.unresolved_imports == 1
    external_names = {e.name for e in result.dependencies.external}
    assert "nowhere" not in external_names
    assert "b" not in external_names
    assert ("pkg/a.py", "pkg/b.py") in _edge_pairs(result.dependencies.file_graph.edges, {"import"})
