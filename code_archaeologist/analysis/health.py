"""Architectural health score.

Every metric exposes its raw numbers, the formula and a short explanation.
The overall score is a weighted average with this tool's own default weights;
it is explicitly not an industry standard. Metrics that cannot be measured are
excluded and the remaining weights are renormalised.
"""

from __future__ import annotations

import math
from collections import defaultdict

from ..config import DEFAULT_HEALTH_WEIGHTS, HEALTH_METRIC_LABELS
from ..logging_utils import get_logger
from ..models import (
    ArchitectureInference,
    ComplexityReport,
    DependencyData,
    FileInfo,
    HealthMetric,
    HealthReport,
    SymbolInfo,
)
from .architecture import _module_of

logger = get_logger(__name__)

GRADE_THRESHOLDS = [(85.0, "A"), (70.0, "B"), (55.0, "C"), (40.0, "D")]

DISCLAIMER = (
    "Architectural health is a heuristic score computed with Code Archaeologist's own formulas and "
    "configurable weights. It is not an objective industry standard. Metrics that cannot be measured "
    "are excluded and the remaining weights are renormalised."
)


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def _grade(overall: float) -> str:
    for threshold, grade in GRADE_THRESHOLDS:
        if overall >= threshold:
            return grade
    return "E"


def _percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return float(ordered[lower] * (1 - weight) + ordered[upper] * weight)


def _class_cohesion(symbols_by_file: dict[str, list[SymbolInfo]]) -> dict[str, float]:
    """LCOM4-style cohesion: 1 / number of connected components of methods.

    Two methods are connected when they touch a shared instance attribute
    (self.x) or one calls the other via self.other()/this.other().
    """
    scores: dict[str, float] = {}
    for file_path, symbols in symbols_by_file.items():
        methods_by_class: dict[str, list[SymbolInfo]] = defaultdict(list)
        for symbol in symbols:
            if symbol.kind == "method" and symbol.class_name:
                methods_by_class[symbol.class_name].append(symbol)
        for class_name, methods in methods_by_class.items():
            if len(methods) < 2:
                continue
            informative = [m for m in methods if m.attributes or any(
                c.name.split(".")[0] in {"self", "cls", "this"} for c in m.calls
            )]
            if not informative:
                continue
            names = [m.name for m in methods]
            index_of = {name: i for i, name in enumerate(names)}
            parent = list(range(len(methods)))

            def find(x: int) -> int:
                while parent[x] != x:
                    parent[x] = parent[parent[x]]
                    x = parent[x]
                return x

            def union(a: int, b: int) -> None:
                ra, rb = find(a), find(b)
                if ra != rb:
                    parent[rb] = ra

            for i, method in enumerate(methods):
                for call in method.calls:
                    parts = call.name.split(".")
                    if len(parts) == 2 and parts[0] in {"self", "cls", "this"} and parts[1] in index_of:
                        union(i, index_of[parts[1]])
            attribute_owner: dict[str, int] = {}
            for i, method in enumerate(methods):
                for attribute in method.attributes:
                    if attribute in attribute_owner:
                        union(i, attribute_owner[attribute])
                    else:
                        attribute_owner[attribute] = i
            components = len({find(i) for i in range(len(methods))})
            scores[f"{file_path}::{class_name}"] = 1.0 / max(1, components)
    return scores


def analyze_health(
    files: list[FileInfo],
    symbols: list[SymbolInfo],
    dependencies: DependencyData,
    complexity: ComplexityReport,
    architecture: ArchitectureInference,
    weights: dict[str, float] | None = None,
) -> HealthReport:
    raw_weights = weights or DEFAULT_HEALTH_WEIGHTS
    weight_cfg = {key: max(0.0, float(raw_weights.get(key, DEFAULT_HEALTH_WEIGHTS[key]))) for key in DEFAULT_HEALTH_WEIGHTS}
    total_weight = sum(weight_cfg.values())
    if total_weight <= 0.0:  # all weights zero/negative: fall back to the documented defaults
        weight_cfg = dict(DEFAULT_HEALTH_WEIGHTS)
        total_weight = sum(weight_cfg.values())
    weight_cfg = {key: value / total_weight for key, value in weight_cfg.items()}
    metrics: list[HealthMetric] = []

    file_graph = dependencies.file_graph
    graph_nodes = file_graph.nodes
    source_paths = {n.id for n in graph_nodes}

    # ---- coupling ----------------------------------------------------------- #
    degrees = [n.fan_in + n.fan_out for n in graph_nodes]
    if degrees:
        avg_degree = sum(degrees) / len(degrees)
        p90_degree = _percentile([float(d) for d in degrees], 0.9)
        max_degree = max(degrees)
        score = _clamp(100.0 - 7.0 * avg_degree)
        top = file_graph.metrics.coupled[0] if file_graph.metrics.coupled else None
        detail = (
            f"Mean fan-in + fan-out per source file is {avg_degree:.2f} across {len(degrees)} files "
            f"(p90 {p90_degree:.1f}, max {max_degree})."
            + (f" Most coupled: {top.file} (in {top.fan_in} / out {top.fan_out})." if top else "")
        )
        metrics.append(
            HealthMetric(
                key="coupling", label=HEALTH_METRIC_LABELS["coupling"], weight=weight_cfg["coupling"],
                score=round(score, 1), measured=True,
                raw={"avg_degree": round(avg_degree, 3), "p90_degree": round(p90_degree, 3), "max_degree": float(max_degree)},
                formula="100 − 7 × mean(fan_in + fan_out) per source file, clamped to 0–100",
                detail=detail,
            )
        )
    else:
        metrics.append(
            HealthMetric(
                key="coupling", label=HEALTH_METRIC_LABELS["coupling"], weight=weight_cfg["coupling"],
                score=0.0, measured=False, detail="No source dependency graph could be built, so coupling is not measured.",
            )
        )

    # ---- cohesion ----------------------------------------------------------- #
    symbols_by_file: dict[str, list[SymbolInfo]] = defaultdict(list)
    for symbol in symbols:
        if symbol.file in source_paths:
            symbols_by_file[symbol.file].append(symbol)
    cohesion_scores = _class_cohesion(symbols_by_file)
    if cohesion_scores:
        mean_cohesion = sum(cohesion_scores.values()) / len(cohesion_scores)
        low = sorted(cohesion_scores.items(), key=lambda item: item[1])[:3]
        metrics.append(
            HealthMetric(
                key="cohesion", label=HEALTH_METRIC_LABELS["cohesion"], weight=weight_cfg["cohesion"],
                score=round(100.0 * mean_cohesion, 1), measured=True,
                raw={"mean_cohesion": round(mean_cohesion, 3), "classes_measured": float(len(cohesion_scores))},
                formula="Mean of (1 / connected method components) per class (LCOM4-style), × 100",
                detail=(
                    f"{len(cohesion_scores)} class(es) with 2+ methods were measured; mean cohesion ratio is {mean_cohesion:.2f}. "
                    + ("Least cohesive: " + ", ".join(f"{k.split('::')[-1]} ({v:.2f})" for k, v in low) + "." if low else "")
                ),
                notes=[
                    "Python cohesion connects methods through shared self attributes and self.method() calls; "
                    "other languages use attribute/call names visible in the parse.",
                ],
            )
        )
    else:
        metrics.append(
            HealthMetric(
                key="cohesion", label=HEALTH_METRIC_LABELS["cohesion"], weight=weight_cfg["cohesion"],
                score=0.0, measured=False,
                detail="No classes with two or more methods touching instance state were found; cohesion is not measured.",
            )
        )

    # ---- circular dependencies --------------------------------------------- #
    node_count = file_graph.metrics.node_count
    cycle_files = file_graph.metrics.cycle_node_count
    cycle_groups = file_graph.metrics.cycle_count
    if node_count:
        share = cycle_files / node_count
        score = _clamp(100.0 - 200.0 * share - 6.0 * cycle_groups)
        file_cycles = [c for c in dependencies.cycles if c.level == "file"]
        detail = (
            f"{cycle_groups} circular dependency group(s) involve {cycle_files} of {node_count} source files "
            f"({share * 100:.1f}%)."
            + (f" Example: {file_cycles[0].explanation}." if file_cycles else "")
        )
        metrics.append(
            HealthMetric(
                key="circular", label=HEALTH_METRIC_LABELS["circular"], weight=weight_cfg["circular"],
                score=round(score, 1), measured=True,
                raw={"cycle_groups": float(cycle_groups), "cycle_files": float(cycle_files), "file_share": round(share, 4)},
                formula="100 − 200 × share_of_files_in_cycles − 6 × cycle_groups, clamped to 0–100",
                detail=detail,
            )
        )
    else:
        metrics.append(
            HealthMetric(
                key="circular", label=HEALTH_METRIC_LABELS["circular"], weight=weight_cfg["circular"],
                score=0.0, measured=False, detail="No dependency graph nodes, so circular dependencies are not measured.",
            )
        )

    # ---- complexity --------------------------------------------------------- #
    callables = float(complexity.metrics.get("total_callables", 0.0))
    if callables > 0:
        mean_cc = float(complexity.metrics.get("mean_complexity", 0.0))
        high_share = float(complexity.metrics.get("high_complexity_share", 0.0))
        score = _clamp(105.0 - 8.0 * mean_cc - 150.0 * high_share)
        detail = (
            f"{int(callables)} functions/methods have a mean cyclomatic complexity of {mean_cc:.2f}; "
            f"{high_share * 100:.1f}% exceed {complexity.thresholds.get('high', 10)}."
        )
        metrics.append(
            HealthMetric(
                key="complexity", label=HEALTH_METRIC_LABELS["complexity"], weight=weight_cfg["complexity"],
                score=round(score, 1), measured=True,
                raw={"mean_complexity": mean_cc, "high_complexity_share": high_share, "callables": callables},
                formula="105 − 8 × mean_complexity − 150 × share_of_functions_above_threshold, clamped to 0–100",
                detail=detail,
            )
        )
    else:
        metrics.append(
            HealthMetric(
                key="complexity", label=HEALTH_METRIC_LABELS["complexity"], weight=weight_cfg["complexity"],
                score=0.0, measured=False, detail="No parsed functions or methods, so complexity is not measured.",
            )
        )

    # ---- modularity --------------------------------------------------------- #
    source_files = [n for n in graph_nodes]
    if source_files:
        main_modules: dict[str, int] = defaultdict(int)
        for node in source_files:
            if node.is_test:
                continue
            module = _module_of(node.id)
            if module != "(root)":
                main_modules[module] += 1
        non_test_count = sum(main_modules.values())
        god_files = [n.id for n in source_files if n.loc > 1000]
        god_share = len(god_files) / max(1, len(source_files))
        if len(main_modules) <= 1 or non_test_count == 0:
            base = 55.0
            detail = (
                f"Source code sits in {len(main_modules)} top-level module(s); modularity is limited by structure."
            )
        else:
            largest = max(main_modules.values()) / non_test_count
            ideal = 1.0 / len(main_modules)
            base = 100.0 * (1.0 - ((largest - ideal) / (1.0 - ideal + 1e-9)) * 0.6)
            detail = (
                f"{non_test_count} non-test source files are spread across {len(main_modules)} top-level modules "
                f"({', '.join(f'{m}: {c}' for m, c in sorted(main_modules.items(), key=lambda kv: -kv[1])[:5])}); "
                f"largest module holds {largest * 100:.0f}%."
            )
        score = _clamp(base - 200.0 * god_share)
        if god_files:
            detail += f" {len(god_files)} file(s) exceed 1000 LOC ({', '.join(god_files[:3])})."
        metrics.append(
            HealthMetric(
                key="modularity", label=HEALTH_METRIC_LABELS["modularity"], weight=weight_cfg["modularity"],
                score=round(score, 1), measured=True,
                raw={"modules": float(len(main_modules)), "god_file_share": round(god_share, 4)},
                formula="Balance of non-test files across top-level modules (single module = 55) − 200 × share of files over 1000 LOC",
                detail=detail,
            )
        )
    else:
        metrics.append(
            HealthMetric(
                key="modularity", label=HEALTH_METRIC_LABELS["modularity"], weight=weight_cfg["modularity"],
                score=0.0, measured=False, detail="No source files, so modularity is not measured.",
            )
        )

    # ---- maintainability ---------------------------------------------------- #
    mi_measured = float(complexity.metrics.get("mi_measured_functions", 0.0))
    if mi_measured > 0:
        mean_mi = float(complexity.metrics.get("mean_mi", 0.0))
        metrics.append(
            HealthMetric(
                key="maintainability", label=HEALTH_METRIC_LABELS["maintainability"], weight=weight_cfg["maintainability"],
                score=round(_clamp(mean_mi), 1), measured=True,
                raw={"mean_mi": mean_mi, "functions_measured": mi_measured},
                formula="Mean maintainability index (0–100) over Python functions/methods (Oman & Hagemeister variant)",
                detail=f"Mean maintainability index is {mean_mi:.1f} over {int(mi_measured)} Python function(s)/method(s).",
                notes=["Maintainability index is only computed for Python; other languages are not included."],
            )
        )
    else:
        metrics.append(
            HealthMetric(
                key="maintainability", label=HEALTH_METRIC_LABELS["maintainability"], weight=weight_cfg["maintainability"],
                score=0.0, measured=False,
                detail="Maintainability index is only computed for Python; no Python functions were measured.",
            )
        )

    # ---- documentation ------------------------------------------------------ #
    py_files = {f.path for f in files if f.language == "python"}
    public = [s for s in symbols if s.file in py_files and s.kind in {"class", "function"} and not s.is_private]
    doc_ratio = (sum(1 for s in public if s.docstring) / len(public)) if public else None
    has_readme = any(
        f.path.lower().split("/")[-1].startswith("readme") for f in files
    )
    total_loc = sum(f.metrics.loc for f in files)
    total_comments = sum(f.metrics.comment_lines for f in files)
    comment_ratio = (total_comments / total_loc) if total_loc else 0.0
    if public or has_readme or total_loc:
        parts: list[float] = []
        doc_component = (doc_ratio if doc_ratio is not None else 0.0) * 70.0
        parts.append(doc_component)
        parts.append(15.0 if has_readme else 0.0)
        parts.append(15.0 * min(1.0, comment_ratio / 0.10))
        score = _clamp(sum(parts))
        detail = (
            (f"{sum(1 for s in public if s.docstring)}/{len(public)} public Python classes/functions have docstrings. " if public else "No public Python symbols were measured. ")
            + f"README present: {'yes' if has_readme else 'no'}. Comment/code line ratio: {comment_ratio * 100:.1f}%."
        )
        metrics.append(
            HealthMetric(
                key="documentation", label=HEALTH_METRIC_LABELS["documentation"], weight=weight_cfg["documentation"],
                score=round(score, 1), measured=True,
                raw={"doc_ratio": round(doc_ratio or 0.0, 3), "has_readme": 1.0 if has_readme else 0.0, "comment_ratio": round(comment_ratio, 4)},
                formula="70 × docstring ratio (Python) + 15 × README present + 15 × min(1, comment_ratio / 0.10)",
                detail=detail,
                notes=["Docstring coverage is only measured for Python classes/functions; other languages contribute through comments and README only."],
            )
        )
    else:
        metrics.append(
            HealthMetric(
                key="documentation", label=HEALTH_METRIC_LABELS["documentation"], weight=weight_cfg["documentation"],
                score=0.0, measured=False, detail="Nothing to measure for documentation.",
            )
        )

    # ---- overall ------------------------------------------------------------ #
    effective_weight = sum(m.weight for m in metrics if m.measured)
    if effective_weight > 0:
        overall = sum(m.score * m.weight for m in metrics if m.measured) / effective_weight
    else:
        overall = 0.0
    overall = round(overall, 1)
    issues = sorted(
        (m for m in metrics if m.measured and m.score < 60.0),
        key=lambda m: m.score,
    )
    top_issues = [f"{m.label} scored {m.score:.0f}/100 — {m.detail}" for m in issues[:5]]

    report = HealthReport(
        overall=overall,
        grade=_grade(overall) if effective_weight > 0 else "N/A",
        metrics=metrics,
        weights=weight_cfg,
        disclaimer=DISCLAIMER,
        top_issues=top_issues,
    )
    logger.info("Architecture health: %.1f (%s)", report.overall, report.grade)
    return report
