"""Architectural layer heuristics shared by dependency and architecture analysis."""

from __future__ import annotations

import posixpath

LAYER_LABELS: dict[str, str] = {
    "presentation": "Presentation",
    "application": "Application / Service",
    "domain": "Domain / Model",
    "data": "Data / Infrastructure",
    "shared": "Shared / Utility",
    "test": "Tests",
    "other": "Unclassified",
}

# Checked in this order for each path segment (deepest segment first).
LAYER_KEYWORDS: list[tuple[str, set[str]]] = [
    ("presentation", {
        "api", "apis", "routes", "route", "controllers", "controller", "views", "view",
        "handlers", "handler", "endpoints", "endpoint", "rest", "graphql", "web", "ui",
        "pages", "screens", "components", "component", "http", "resources", "endpoints",
        "middleware", "middlewares",
    }),
    ("application", {
        "services", "service", "usecases", "use_cases", "usecase", "application", "app",
        "actions", "workflows", "orchestration", "billing", "payments", "orders", "commands",
        "queries", "interactors",
    }),
    ("domain", {
        "domain", "entities", "entity", "models", "model", "schemas", "schema", "core",
        "dto", "dtos", "types", "value_objects", "aggregates", "policies", "rules",
    }),
    ("data", {
        "repositories", "repository", "repos", "repo", "dao", "db", "database", "persistence",
        "infrastructure", "infra", "adapters", "adapter", "migrations", "storage", "store",
        "clients", "client", "providers", "provider", "gateways", "gateway", "external",
    }),
    ("shared", {
        "utils", "util", "common", "shared", "helpers", "helper", "lib", "libs", "config",
        "configs", "settings", "constants", "errors", "exceptions", "logging", "auth",
        "security", "plugins", "plugin", "extensions", "scripts", "tools",
    }),
]

DEFAULT_LAYER_ORDER = ["presentation", "application", "domain", "data", "shared"]


def _stem_tokens(filename: str) -> list[str]:
    stem = posixpath.splitext(filename)[0].lower()
    tokens: list[str] = []
    for part in stem.replace("-", "_").split("_"):
        if part:
            tokens.append(part)
            if part.endswith("s") and len(part) > 3:
                tokens.append(part[:-1])
    return tokens


def layer_for_path(path: str, category: str = "source") -> str:
    """Heuristically assign a file to an architectural layer based on its path."""
    if category == "test":
        return "test"
    directories = path.split("/")[:-1]
    filename = path.split("/")[-1]
    for segment in reversed(directories):
        lowered = segment.lower()
        for layer, keywords in LAYER_KEYWORDS:
            if lowered in keywords:
                return layer
    for token in _stem_tokens(filename):
        for layer, keywords in LAYER_KEYWORDS:
            if token in keywords:
                return layer
    return "other"
