"""Tests for architecture inference (layers, patterns, inference disclaimers)."""

from __future__ import annotations

from typing import Any, Callable


def test_demo_shop_is_inferred_layered(demo_result: Any) -> None:
    arch = demo_result.architecture
    assert arch.is_inference is True
    assert arch.primary_pattern == "Layered Architecture"
    assert arch.patterns, "all candidate patterns must be listed with their scores"
    assert arch.patterns[0].pattern == arch.primary_pattern
    assert 0.0 <= arch.patterns[0].confidence <= 1.0
    assert arch.patterns[0].evidence
    assert arch.patterns[0].description
    assert arch.notes, "inference notes/disclaimers must be present"
    assert any("inference" in note.lower() for note in arch.notes)
    assert arch.summary
    assert arch.layers, "layer assignment must be reported"
    layer_keys = {layer.layer for layer in arch.layers}
    assert {"presentation", "application", "domain", "data"} & layer_keys
    assert all(layer.file_count > 0 for layer in arch.layers)
    assert arch.components and arch.module_edges
    assert any("shopapp" in component.name for component in arch.components)


def test_pattern_scores_are_bounded_and_sorted(demo_result: Any) -> None:
    patterns = demo_result.architecture.patterns
    assert len(patterns) >= 6
    known = {
        "Layered Architecture", "MVC (Model-View-Controller)", "Clean Architecture",
        "Hexagonal Architecture (Ports & Adapters)", "Plugin-Based Architecture", "Microservices",
        "Monolithic Architecture",
    }
    assert {p.pattern for p in patterns} <= known
    scores = [p.confidence for p in patterns]
    assert scores == sorted(scores, reverse=True)
    assert all(0.0 <= score <= 0.9 for score in scores)


def test_mvc_project_signals(make_project: Callable[..., Any], run_pipeline: Callable[..., Any]) -> None:
    root = make_project(
        {
            "app/__init__.py": "",
            "app/models/user.py": "class User:\n    def __init__(self, name):\n        self.name = name\n",
            "app/models/post.py": "class Post:\n    def __init__(self, title):\n        self.title = title\n",
            "app/controllers/user_controller.py": (
                "from app.models.user import User\n\n"
                "class UserController:\n"
                "    def show(self, name):\n"
                "        return User(name).name\n"
            ),
            "app/views/templates.py": "def render(user):\n    return str(user)\n",
            "app/views/user_view.py": "from app.models.user import User\n\ndef profile(name):\n    return User(name).name\n",
        }
    )
    result = run_pipeline(root)
    arch = result.architecture
    mvc = next(p for p in arch.patterns if p.pattern == "MVC (Model-View-Controller)")
    assert mvc.confidence >= 0.9
    assert any("Model component: yes" in line for line in mvc.evidence)
    assert any("View component: yes" in line for line in mvc.evidence)
    assert any("Controller component: yes" in line for line in mvc.evidence)
    assert arch.primary_pattern == "MVC (Model-View-Controller)"
    assert arch.is_inference is True


def test_plugin_and_microservice_signals(make_project: Callable[..., Any], run_pipeline: Callable[..., Any]) -> None:
    plug_root = make_project(
        {
            "app/__init__.py": "",
            "app/plugins/__init__.py": "",
            "app/plugins/csv_export.py": (
                "from app.base import Plugin\n\n"
                "class CsvExport(Plugin):\n"
                "    def run(self):\n"
                "        return 'csv'\n"
            ),
            "app/plugins/json_export.py": (
                "from app.base import Plugin\n\n"
                "class JsonExport(Plugin):\n"
                "    def run(self):\n"
                "        return 'json'\n"
            ),
            "app/base.py": (
                "class Plugin:\n"
                "    def run(self):\n"
                "        raise NotImplementedError\n\n"
                "def load_all():\n"
                "    import importlib\n"
                "    return importlib.import_module('app.plugins')\n"
            ),
        },
        name="plugin_proj",
    )
    plugin_arch = run_pipeline(plug_root).architecture
    plugin = next(p for p in plugin_arch.patterns if p.pattern == "Plugin-Based Architecture")
    assert plugin.confidence > 0.35
    assert any("directories: yes" in line for line in plugin.evidence)

    micro_root = make_project(
        {
            "users/pyproject.toml": "[project]\nname='users'\n",
            "users/main.py": "from fastapi import FastAPI\n\napp = FastAPI()\n",
            "orders/pyproject.toml": "[project]\nname='orders'\n",
            "orders/main.py": "from fastapi import FastAPI\n\napp = FastAPI()\n",
            "docker-compose.yml": "services:\n  users: {}\n  orders: {}\n",
        },
        name="micro_proj",
    )
    micro_arch = run_pipeline(micro_root).architecture
    micro = next(p for p in micro_arch.patterns if p.pattern == "Microservices")
    assert micro.confidence >= 0.6
    assert any("Sub-directories with their own manifest" in line for line in micro.evidence)
    assert "(orders, users)" in " ".join(micro.evidence)
    assert micro_arch.primary_pattern == "Microservices"


def test_empty_project_returns_unclear_inference(make_project: Callable[..., Any], run_pipeline: Callable[..., Any]) -> None:
    root = make_project({"README.md": "# nothing here\n"}, name="empty_proj")
    result = run_pipeline(root)
    arch = result.architecture
    assert arch.is_inference is True
    assert arch.primary_pattern in {"Unclear", "Monolithic Architecture", "Layered Architecture"}
    assert arch.notes
    assert all(0.0 <= p.confidence <= 0.9 for p in arch.patterns)
