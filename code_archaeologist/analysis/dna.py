"""Codebase DNA: a structural fingerprint plus a version-to-version comparison."""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter, defaultdict

from ..logging_utils import get_logger
from ..models import (
    ArchitectureInference,
    CodebaseDNA,
    ComplexityReport,
    DnaChange,
    DnaComparison,
    DependencyData,
    FileInfo,
    HealthReport,
    SymbolInfo,
    utcnow,
)
from .architecture import _module_of

logger = get_logger(__name__)

SOURCE_LANGUAGES = {"python", "javascript", "typescript", "go", "rust", "java"}
LANG_FAMILIES = {
    "python": "python",
    "javascript": "javascript",
    "typescript": "javascript",
    "go": "go",
    "rust": "rust",
    "java": "java",
}

# Ordered feature list. Values are floats; "log" marks count-like features for similarity scaling.
FEATURE_ORDER: list[tuple[str, str, str]] = [
    ("file_count", "Files (all)", "log"),
    ("source_files", "Source files", "log"),
    ("test_share", "Test file share", "unit"),
    ("docs_share", "Docs file share", "unit"),
    ("module_count", "Top-level modules", "log"),
    ("dir_count", "Directories", "log"),
    ("max_depth", "Max directory depth", "log"),
    ("avg_files_per_dir", "Avg files per directory", "log"),
    ("lang_python", "Python files", "log"),
    ("lang_javascript", "JavaScript / TypeScript files", "log"),
    ("lang_go", "Go files", "log"),
    ("lang_rust", "Rust files", "log"),
    ("lang_java", "Java files", "log"),
    ("file_edges", "File dependency edges", "log"),
    ("dep_density", "Dependency density", "unit"),
    ("avg_fan_out", "Average fan-out", "unit"),
    ("avg_fan_in", "Average fan-in", "unit"),
    ("max_fan_out", "Max fan-out", "unit"),
    ("imports_per_file", "Imports per file", "unit"),
    ("cycle_count", "Circular dependency groups", "log"),
    ("cycle_share", "Share of files in cycles", "unit"),
    ("mean_complexity", "Mean complexity", "unit"),
    ("p90_complexity", "P90 complexity", "unit"),
    ("max_complexity", "Max complexity", "unit"),
    ("high_complexity_share", "High-complexity function share", "unit"),
    ("mean_mi", "Mean maintainability index", "unit"),
    ("class_share", "Classes per source file", "unit"),
    ("function_share", "Functions per source file", "unit"),
    ("doc_coverage", "Symbol documentation coverage", "unit"),
    ("pat_layered", "Layered pattern score", "unit"),
    ("pat_mvc", "MVC pattern score", "unit"),
    ("pat_clean", "Clean architecture score", "unit"),
    ("pat_hexagonal", "Hexagonal pattern score", "unit"),
    ("pat_plugin", "Plugin pattern score", "unit"),
    ("pat_microservices", "Microservices pattern score", "unit"),
    ("pat_monolith", "Monolith pattern score", "unit"),
    ("health_overall", "Architecture health score", "unit"),
]
FEATURE_KINDS: dict[str, str] = {key: kind for key, _, kind in FEATURE_ORDER}
FEATURE_LABELS: dict[str, str] = {key: label for key, label, _ in FEATURE_ORDER}

TECH_SIGNATURES: dict[str, list[str]] = {
    "fastapi": ["fastapi"], "flask": ["flask"], "django": ["django"], "starlette": ["starlette"],
    "sqlalchemy": ["sqlalchemy"], "pydantic": ["pydantic"], "pandas": ["pandas"], "numpy": ["numpy"],
    "pytest": ["pytest"], "celery": ["celery"], "click": ["click"], "typer": ["typer"],
    "requests": ["requests"], "httpx": ["httpx"], "torch": ["torch"], "tensorflow": ["tensorflow"],
    "alembic": ["alembic"], "uvicorn": ["uvicorn"],
    "react": ["react", "react-dom"], "vue": ["vue"], "next.js": ["next"], "express": ["express"],
    "angular": ["@angular/core"], "svelte": ["svelte"], "jest": ["jest"], "vitest": ["vitest"],
    "vite": ["vite"], "webpack": ["webpack"],
    "gin": ["gin-gonic/gin"], "echo": ["labstack/echo"], "chi": ["go-chi/chi"], "gorm": ["gorm.io/gorm"],
    "actix-web": ["actix-web"], "axum": ["axum"], "tokio": ["tokio"], "rocket": ["rocket"], "serde": ["serde"],
    "spring": ["springframework"], "junit": ["junit"],
}
MANIFEST_TECH: dict[str, str] = {
    "pyproject.toml": "pyproject", "requirements.txt": "pip requirements", "setup.py": "setuptools",
    "package.json": "npm", "go.mod": "go modules", "cargo.toml": "cargo", "pom.xml": "maven",
    "build.gradle": "gradle", "build.gradle.kts": "gradle", "dockerfile": "docker",
    "docker-compose.yml": "docker compose", "docker-compose.yaml": "docker compose",
}
PATTERN_KEYS = {
    "Layered Architecture": "pat_layered",
    "MVC (Model-View-Controller)": "pat_mvc",
    "Clean Architecture": "pat_clean",
    "Hexagonal Architecture (Ports & Adapters)": "pat_hexagonal",
    "Plugin-Based Architecture": "pat_plugin",
    "Microservices": "pat_microservices",
    "Monolithic Architecture": "pat_monolith",
}


def _doc_coverage(files: list[FileInfo], symbols: list[SymbolInfo]) -> float:
    py_files = {f.path for f in files if f.language == "python"}
    public = [
        s for s in symbols
        if s.file in py_files and s.kind in {"class", "function"} and not s.is_private
    ]
    if not public:
        return 0.0
    return round(sum(1 for s in public if s.docstring) / len(public), 4)


def analyze_dna(
    files: list[FileInfo],
    symbols: list[SymbolInfo],
    dependencies: DependencyData,
    complexity: ComplexityReport,
    architecture: ArchitectureInference,
    health: HealthReport,
) -> CodebaseDNA:
    source_files = [
        f for f in files
        if f.language in SOURCE_LANGUAGES and f.category in {"source", "test"} and not f.is_parse_error
    ]
    language_counts: Counter[str] = Counter(f.language for f in source_files)
    family_counts = Counter(LANG_FAMILIES.get(f.language, f.language) for f in source_files)
    total_source = max(1, len(source_files))
    categories = Counter(f.category for f in files)
    graph = dependencies.file_graph
    nodes = graph.metrics.node_count
    edges = graph.metrics.edge_count
    import_statements = sum(len(f.imports) for f in source_files)

    directories = set()
    max_depth = 0
    for f in files:
        parts = f.path.split("/")[:-1]
        for i in range(1, len(parts) + 1):
            directories.add("/".join(parts[:i]))
        max_depth = max(max_depth, len(parts))
    dir_count = len(directories) + 1  # include project root
    modules = {_module_of(f.path) for f in source_files if _module_of(f.path) != "(root)"}

    fan_in_values = [n.fan_in for n in graph.nodes]
    fan_out_values = [n.fan_out for n in graph.nodes]
    pattern_scores = {PATTERN_KEYS[p.pattern]: p.confidence for p in architecture.patterns if p.pattern in PATTERN_KEYS}
    classes = sum(1 for s in symbols if s.kind == "class" and s.file in {f.path for f in source_files})
    callables = sum(1 for s in symbols if s.kind in {"function", "method"} and s.file in {f.path for f in source_files})

    features: dict[str, float] = {
        "file_count": float(len(files)),
        "source_files": float(len(source_files)),
        "test_share": round(categories.get("test", 0) / max(1, categories.get("source", 0) + categories.get("test", 0)), 4),
        "docs_share": round(categories.get("docs", 0) / max(1, len(files)), 4),
        "module_count": float(len(modules)),
        "dir_count": float(dir_count),
        "max_depth": float(max_depth),
        "avg_files_per_dir": round(len(files) / max(1, dir_count), 3),
        "lang_python": float(family_counts.get("python", 0)),
        "lang_javascript": float(family_counts.get("javascript", 0)),
        "lang_go": float(family_counts.get("go", 0)),
        "lang_rust": float(family_counts.get("rust", 0)),
        "lang_java": float(family_counts.get("java", 0)),
        "file_edges": float(edges),
        "dep_density": float(graph.metrics.density),
        "avg_fan_out": round(sum(fan_out_values) / max(1, nodes), 3),
        "avg_fan_in": round(sum(fan_in_values) / max(1, nodes), 3),
        "max_fan_out": float(max(fan_out_values, default=0)),
        "imports_per_file": round(import_statements / total_source, 3),
        "cycle_count": float(graph.metrics.cycle_count),
        "cycle_share": round(graph.metrics.cycle_node_count / max(1, nodes), 4),
        "mean_complexity": float(complexity.metrics.get("mean_complexity", 0.0)),
        "p90_complexity": float(complexity.metrics.get("p90_complexity", 0.0)),
        "max_complexity": float(complexity.metrics.get("max_complexity", 0.0)),
        "high_complexity_share": float(complexity.metrics.get("high_complexity_share", 0.0)),
        "mean_mi": float(complexity.metrics.get("mean_mi", 0.0)),
        "class_share": round(classes / total_source, 3),
        "function_share": round(callables / total_source, 3),
        "doc_coverage": _doc_coverage(files, symbols),
        "health_overall": float(health.overall),
    }
    for key in PATTERN_KEYS.values():
        features[key] = float(pattern_scores.get(key, 0.0))

    # ---- tech stack ---------------------------------------------------------- #
    tech: Counter[str] = Counter()
    external_names = [(e.name.lower(), e.count) for e in dependencies.external]
    for tech_name, tokens in TECH_SIGNATURES.items():
        hits = sum(count for name, count in external_names if any(token == name or token in name for token in tokens))
        if hits:
            tech[tech_name] += hits
    for f in files:
        base = f.path.split("/")[-1].lower()
        if base in MANIFEST_TECH:
            tech[MANIFEST_TECH[base]] += 1
    if language_counts.get("typescript"):
        tech["typescript"] += language_counts["typescript"]

    feature_order = [key for key, _, _ in FEATURE_ORDER]
    tech_sorted = dict(sorted(tech.items(), key=lambda item: (-item[1], item[0])))
    languages_sorted = dict(sorted(language_counts.items(), key=lambda item: (-item[1], item[0])))

    fingerprint_basis = {
        "features": {k: round(features[k], 3) for k in feature_order},
        "languages": sorted(language_counts.items()),
        "tech": sorted(tech_sorted.items()),
    }
    digest = hashlib.sha256(json.dumps(fingerprint_basis, sort_keys=True).encode("utf-8")).hexdigest()
    fingerprint = f"dna-{digest[:16]}"

    logger.info("Codebase DNA fingerprint: %s", fingerprint)
    return CodebaseDNA(
        fingerprint=fingerprint,
        features=features,
        feature_order=feature_order,
        tech_stack=tech_sorted,
        languages=languages_sorted,
        categories=dict(sorted(categories.items())),
        generated_at=utcnow(),
    )


def _scaled_vector(dna: CodebaseDNA) -> list[float]:
    vector: list[float] = []
    for key in dna.feature_order or [k for k, _, _ in FEATURE_ORDER]:
        value = float(dna.features.get(key, 0.0))
        kind = FEATURE_KINDS.get(key, "unit")
        vector.append(math.log1p(max(0.0, value)) if kind == "log" else max(0.0, value))
    return vector


def compare_dna(a: CodebaseDNA, b: CodebaseDNA) -> DnaComparison:
    """Compare two DNA fingerprints. Similarity is cosine similarity of scaled feature vectors."""
    vec_a, vec_b = _scaled_vector(a), _scaled_vector(b)
    dot = sum(x * y for x, y in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(x * x for x in vec_a))
    norm_b = math.sqrt(sum(y * y for y in vec_b))
    similarity = round((dot / (norm_a * norm_b)) * 100, 2) if norm_a > 0 and norm_b > 0 else 0.0

    changes: list[DnaChange] = []
    keys = a.feature_order or [k for k, _, _ in FEATURE_ORDER]
    for key in keys:
        va = float(a.features.get(key, 0.0))
        vb = float(b.features.get(key, 0.0))
        delta = round(vb - va, 4)
        if abs(delta) < 1e-9:
            continue
        pct = round((delta / abs(va)) * 100, 2) if abs(va) > 1e-9 else None
        changes.append(
            DnaChange(
                key=key,
                label=FEATURE_LABELS.get(key, key),
                a=va,
                b=vb,
                delta=delta,
                pct_change=pct,
                direction="up" if delta > 0 else "down",
            )
        )
    changes.sort(key=lambda c: (-abs(c.delta) / max(1.0, abs(c.a)), c.key))
    return DnaComparison(
        similarity=similarity,
        fingerprint_a=a.fingerprint,
        fingerprint_b=b.fingerprint,
        changed=changes[:30],
        notes=[
            "Similarity is cosine similarity (0-100%) between log-scaled feature vectors; it is a heuristic, not a semantic diff.",
            "Pattern scores and shares dominate the vector because they are already bounded; large count changes have a logarithmic effect.",
        ],
    )
