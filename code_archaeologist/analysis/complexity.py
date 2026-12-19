"""Complexity and maintainability metrics.

Cyclomatic complexity is 1 + the number of decision points. The maintainability
index is available for Python (Oman & Hagemeister formula, Halstead volume
estimated from AST operators/operands). Other languages get cyclomatic,
nesting and size metrics only.
"""

from __future__ import annotations

import statistics
from collections import defaultdict

from ..logging_utils import get_logger
from ..models import (
    ComplexityBucket,
    ComplexityReport,
    FileComplexity,
    FileInfo,
    SymbolComplexity,
    SymbolInfo,
)

logger = get_logger(__name__)

HIGH_COMPLEXITY = 10
VERY_HIGH_COMPLEXITY = 20
BUCKETS: list[tuple[str, int, int | None]] = [
    ("1-5 (simple)", 1, 5),
    ("6-10 (moderate)", 6, 10),
    ("11-20 (complex)", 11, 20),
    ("21+ (very complex)", 21, None),
]


def _percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return float(ordered[lower] * (1 - weight) + ordered[upper] * weight)


def analyze_complexity(files: list[FileInfo], symbols: list[SymbolInfo]) -> ComplexityReport:
    file_by_path: dict[str, FileInfo] = {f.path: f for f in files}
    symbols_by_file: dict[str, list[SymbolInfo]] = defaultdict(list)
    for symbol in symbols:
        symbols_by_file[symbol.file].append(symbol)

    callables = [s for s in symbols if s.complexity is not None and s.kind in {"function", "method"}]
    complexities = [float(s.complexity or 0) for s in callables]

    distribution: list[ComplexityBucket] = []
    for label, low, high in BUCKETS:
        count = sum(1 for value in complexities if value >= low and (high is None or value <= high))
        distribution.append(ComplexityBucket(label=label, low=low, high=high, count=count))

    top_symbols = [
        SymbolComplexity(
            symbol_id=s.id,
            name=s.name,
            qualname=s.qualname,
            kind=s.kind,
            file=s.file,
            line=s.start_line,
            complexity=s.complexity or 0,
            loc=s.loc,
            params=len(s.params),
            nesting=s.max_nesting,
            maintainability_index=s.maintainability_index,
        )
        for s in sorted(callables, key=lambda s: (-(s.complexity or 0), -s.loc, s.id))[:25]
    ]

    file_rows: list[FileComplexity] = []
    for file in files:
        if file.language not in {"python", "javascript", "typescript", "go", "rust", "java"}:
            continue
        if file.category not in {"source", "test"} or file.is_parse_error:
            continue
        file_callables = [s for s in symbols_by_file.get(file.path, []) if s.complexity is not None]
        values = [int(s.complexity or 0) for s in file_callables]
        mi_values = [s.maintainability_index for s in file_callables if s.maintainability_index is not None]
        public = [
            s for s in symbols_by_file.get(file.path, [])
            if s.kind in {"class", "function"} and not s.is_private
        ]
        doc_coverage: float | None = None
        if file.language == "python" and public:
            doc_coverage = round(sum(1 for s in public if s.docstring) / len(public), 3)
        file_rows.append(
            FileComplexity(
                path=file.path,
                language=file.language,
                loc=file.metrics.loc,
                code_lines=file.metrics.code_lines,
                functions=len([s for s in symbols_by_file.get(file.path, []) if s.kind == "function"]),
                complexity_sum=sum(values),
                complexity_avg=round(sum(values) / len(values), 2) if values else 0.0,
                complexity_max=max(values, default=0),
                maintainability_index=round(sum(mi_values) / len(mi_values), 1) if mi_values else None,
                doc_coverage=doc_coverage,
            )
        )
    file_rows.sort(key=lambda r: (-r.complexity_max, -r.complexity_sum, r.path))

    mi_all = [s.maintainability_index for s in callables if s.maintainability_index is not None]
    metrics: dict[str, float] = {
        "total_callables": float(len(callables)),
        "mean_complexity": round(sum(complexities) / len(complexities), 3) if complexities else 0.0,
        "median_complexity": round(float(statistics.median(complexities)), 3) if complexities else 0.0,
        "p90_complexity": round(_percentile(complexities, 0.9), 3),
        "max_complexity": float(max(complexities)) if complexities else 0.0,
        "high_complexity_count": float(sum(1 for v in complexities if v > HIGH_COMPLEXITY)),
        "very_high_complexity_count": float(sum(1 for v in complexities if v > VERY_HIGH_COMPLEXITY)),
        "high_complexity_share": round(sum(1 for v in complexities if v > HIGH_COMPLEXITY) / len(complexities), 4) if complexities else 0.0,
        "mean_mi": round(sum(mi_all) / len(mi_all), 2) if mi_all else 0.0,
        "mi_measured_functions": float(len(mi_all)),
        "total_loc": float(sum(r.loc for r in file_rows)),
    }

    notes = [
        "Cyclomatic complexity = 1 + decision points (if/elif, loops, except handlers, boolean operators, comprehensions, ternary, match cases).",
        "Maintainability index (0-100, higher is better) is computed for Python only, from an estimated Halstead volume; other languages show no MI.",
        "Tree-sitter languages count decision nodes syntactically; nested function literals are included in the enclosing function's complexity.",
        "Complexity thresholds are conventional rules of thumb, not objective limits.",
    ]
    logger.info("Complexity: %d callables, mean %.2f, max %.0f", len(callables), metrics["mean_complexity"], metrics["max_complexity"])
    return ComplexityReport(
        distribution=distribution,
        top_symbols=top_symbols,
        files=file_rows,
        metrics=metrics,
        thresholds={"high": HIGH_COMPLEXITY, "very_high": VERY_HIGH_COMPLEXITY},
        notes=notes,
    )
