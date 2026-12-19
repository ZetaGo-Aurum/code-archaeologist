"""Export system: JSON, CSV, Markdown, HTML, graph data and architecture docs."""

from __future__ import annotations

import csv
import io
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import markdown as markdown_lib
from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import TOOL_NAME, __version__
from .analysis.documentation import generate_architecture_documentation, generate_markdown_documentation
from .analysis.dna import compare_dna
from .analysis.impact import predict_impact
from .config import HEALTH_METRIC_LABELS
from .models import (
    AnalysisResult,
    DependencyEdge,
    DnaComparison,
    EdgeEvidence,
    GraphData,
    GraphNode,
    ImpactReport,
)

TEMPLATE_DIR = Path(__file__).resolve().parent / "web" / "templates"
MARKDOWN_EXTENSIONS = ["tables", "fenced_code", "sane_lists", "toc"]
MAX_GRAPH_EDGES = 8000
CsvDataset = Literal["files", "symbols", "deadcode", "complexity"]

_env: Environment | None = None


def _environment() -> Environment:
    global _env
    if _env is None:
        _env = Environment(
            loader=FileSystemLoader(str(TEMPLATE_DIR)),
            autoescape=select_autoescape(["html", "xml"]),
            trim_blocks=True,
            lstrip_blocks=True,
        )
    return _env


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _markdown_to_html(text: str) -> str:
    return markdown_lib.markdown(text, extensions=MARKDOWN_EXTENSIONS)


# --------------------------------------------------------------------------- #
# JSON
# --------------------------------------------------------------------------- #


def export_json(result: AnalysisResult) -> dict[str, Any]:
    """Envelope with tool metadata, settings and the full analysis result."""
    return {
        "tool": TOOL_NAME,
        "tool_version": __version__,
        "export_kind": "analysis-json",
        "exported_at": _now_iso(),
        "project": {
            "name": result.project_name,
            "path": result.project_path,
            "analysis_id": result.analysis_id,
            "generated_at": result.generated_at.isoformat(),
            "tool_version": result.tool_version,
        },
        "settings": result.settings,
        "result": result.model_dump(mode="json"),
    }


def export_json_text(result: AnalysisResult) -> str:
    return json.dumps(export_json(result), indent=2)


# --------------------------------------------------------------------------- #
# CSV
# --------------------------------------------------------------------------- #


def _csv_text(headers: list[str], rows: list[list[Any]]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(headers)
    for row in rows:
        writer.writerow(["" if value is None else value for value in row])
    return buffer.getvalue()


def export_csv(result: AnalysisResult, dataset: CsvDataset = "files") -> str:
    """CSV export. ``dataset`` selects files, symbols, deadcode or complexity metrics."""
    if dataset == "symbols":
        headers = ["symbol_id", "name", "qualname", "kind", "file", "start_line", "end_line", "class_name", "complexity", "loc", "params", "documented"]
        rows = [
            [
                s.id, s.name, s.qualname, s.kind, s.file, s.start_line, s.end_line, s.class_name or "",
                s.complexity if s.complexity is not None else "", s.loc, len(s.params), "yes" if s.docstring else "no",
            ]
            for s in result.symbols
        ]
        return _csv_text(headers, rows)
    if dataset == "deadcode":
        headers = ["symbol_id", "name", "kind", "file", "line", "confidence", "tier", "reasons", "evidence", "suggestion"]
        rows = [
            [f.symbol_id, f.name, f.kind, f.file, f.line, f.confidence, f.tier, " ; ".join(f.reasons), " ; ".join(f.evidence), f.suggestion]
            for f in result.dead_code.findings
        ]
        return _csv_text(headers, rows)
    if dataset == "complexity":
        headers = ["file", "language", "loc", "code_lines", "functions", "complexity_sum", "complexity_avg", "complexity_max", "maintainability_index", "doc_coverage"]
        rows = [
            [r.path, r.language, r.loc, r.code_lines, r.functions, r.complexity_sum, r.complexity_avg, r.complexity_max, r.maintainability_index, r.doc_coverage]
            for r in result.complexity.files
        ]
        return _csv_text(headers, rows)

    nodes = {n.id: n for n in result.dependencies.file_graph.nodes}
    headers = [
        "path", "language", "category", "size_bytes", "loc", "code_lines", "comment_lines", "blank_lines",
        "classes", "functions", "methods", "complexity_sum", "complexity_max", "fan_in", "fan_out", "instability", "in_cycle",
    ]
    rows = []
    for file in result.files:
        node = nodes.get(file.path)
        rows.append(
            [
                file.path, file.language, file.category, file.size_bytes, file.metrics.loc, file.metrics.code_lines,
                file.metrics.comment_lines, file.metrics.blank_lines, file.metrics.classes, file.metrics.functions,
                file.metrics.methods, file.metrics.complexity_sum, file.metrics.complexity_max,
                node.fan_in if node else "", node.fan_out if node else "", node.instability if node else "",
                ("yes" if node.in_cycle else "no") if node else "",
            ]
        )
    return _csv_text(headers, rows)


# --------------------------------------------------------------------------- #
# Markdown / HTML reports
# --------------------------------------------------------------------------- #


def export_markdown_report(result: AnalysisResult) -> str:
    """Executive analysis report in Markdown (metadata, health, architecture, findings)."""
    summary = result.summary
    lines: list[str] = []
    add = lines.append
    add(f"# {result.project_name} — Code Archaeology Report")
    add("")
    add(f"- **Tool:** {TOOL_NAME} v{result.tool_version or __version__}")
    add(f"- **Report generated:** {_now_iso()}")
    add(f"- **Project:** `{result.project_name}` (`{result.project_path}`)")
    add(f"- **Analysis ID:** `{result.analysis_id}` (analyzed {result.generated_at.isoformat()} in {result.duration_seconds:.2f} s)")
    add(f"- **DNA fingerprint:** `{result.dna.fingerprint}`")
    settings = result.settings or {}
    add(
        "- **Settings:** "
        + ", ".join(
            f"{key}={settings[key]}"
            for key in ("max_file_size_kb", "max_files", "use_cache", "compute_git", "dead_code_threshold")
            if key in settings
        )
        + f", exclude_patterns={len(settings.get('exclude_patterns', []))}"
    )
    add("")
    add("## Headline metrics")
    add("")
    lines.append("| Metric | Value |")
    lines.append("| --- | --- |")
    for label, value in [
        ("Files (total / source)", f"{summary.total_files} / {summary.source_files}"),
        ("Parsed source files", summary.analyzed_files),
        ("Lines of code", summary.total_loc),
        ("Top-level modules", summary.modules),
        ("Classes", summary.classes),
        ("Functions / methods", f"{summary.functions} / {summary.methods}"),
        ("Dependency edges (file / symbol)", f"{summary.dependency_edges} / {summary.symbol_edges}"),
        ("External dependencies", summary.external_dependencies),
        ("Circular dependency groups", summary.circular_dependencies),
        ("Dead code candidates", summary.dead_code_candidates),
        ("Average / max complexity", f"{summary.avg_complexity:.2f} / {summary.max_complexity}"),
        ("Documentation coverage", f"{summary.documentation_coverage * 100:.1f}%"),
        ("Architecture health", f"{summary.health_overall:.1f}/100 ({summary.health_grade})"),
        ("Primary architecture (inference)", f"{summary.primary_architecture} ({summary.architecture_confidence:.2f})"),
    ]:
        add(f"| {label} | {value} |")
    add("")
    add("## Architectural health")
    add("")
    add(f"> {result.health.disclaimer}")
    add("")
    lines.append("| Metric | Score | Weight | Measured | Detail |")
    lines.append("| --- | --- | --- | --- | --- |")
    for metric in result.health.metrics:
        detail = (metric.detail or "").replace("|", "\\|").replace("\n", " ")
        add(f"| {metric.label} | {metric.score:.1f} | {metric.weight:.2f} | {'yes' if metric.measured else 'no'} | {detail} |")
    add("")
    add(f"**Overall:** {result.health.overall:.1f}/100 (grade {result.health.grade})")
    add("")
    add("## Architecture (inference)")
    add("")
    add(result.architecture.summary)
    add("")
    lines.append("| Pattern | Confidence | Evidence (top 2) |")
    lines.append("| --- | --- | --- |")
    for pattern in result.architecture.patterns:
        evidence = " / ".join(pattern.evidence[:2]).replace("|", "\\|")
        add(f"| {pattern.pattern} | {pattern.confidence:.2f} | {evidence} |")
    add("")
    if result.architecture.components:
        add("### Components")
        add("")
        lines.append("| Component | Files | LOC | Layer | In | Out |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for component in result.architecture.components:
            add(f"| {component.name} | {component.files} | {component.loc} | {component.layer} | {component.in_edges} | {component.out_edges} |")
        add("")
    add("## Dead code candidates")
    add("")
    counts = result.dead_code.counts
    add(
        f"{counts.get('total', 0)} finding(s) — {counts.get('likely', 0)} likely, {counts.get('possible', 0)} possible, "
        f"{counts.get('review', 0)} for review. Dynamic signals: {'; '.join(result.dead_code.dynamic_signals) or 'none detected'}."
    )
    add("")
    if result.dead_code.findings:
        lines.append("| Name | Kind | Location | Confidence | Tier | Reason |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for finding in result.dead_code.findings[:30]:
            reason = (finding.reasons[0] if finding.reasons else "").replace("|", "\\|")
            add(f"| `{finding.name}` | {finding.kind} | {finding.file}:{finding.line} | {finding.confidence:.2f} | {finding.tier} | {reason} |")
        if len(result.dead_code.findings) > 30:
            add("")
            add(f"_{len(result.dead_code.findings) - 30} more finding(s) are in the JSON/CSV exports._")
        add("")
    add("**Limitations:**")
    add("")
    for item in result.dead_code.limitations:
        add(f"- {item}")
    add("")
    add("## Dependencies")
    add("")
    graph = result.dependencies.file_graph
    add(
        f"- File graph: {graph.metrics.node_count} nodes, {graph.metrics.edge_count} edges, density {graph.metrics.density}, "
        f"average out-degree {graph.metrics.avg_out_degree}, maximum dependency depth {graph.metrics.max_depth}."
    )
    if graph.metrics.longest_chain:
        add("- Longest chain: `" + " → ".join(graph.metrics.longest_chain) + "`")
    file_cycles = [c for c in result.dependencies.cycles if c.level == "file"]
    class_cycles = [c for c in result.dependencies.cycles if c.level == "class"]
    if file_cycles:
        for cycle in file_cycles:
            add(f"- Circular dependency: `{cycle.explanation}`")
    else:
        add("- No file-level circular dependencies detected.")
    for cycle in class_cycles:
        add(f"- Inheritance cycle: `{cycle.explanation}`")
    if result.dependencies.external:
        add("- External dependencies: " + ", ".join(f"{e.name} ({e.count})" for e in result.dependencies.external[:15]))
    add("")
    add("## Complexity")
    add("")
    metrics = result.complexity.metrics
    add(
        f"- Callables measured: {int(metrics.get('total_callables', 0))}; mean {metrics.get('mean_complexity', 0):.2f}, "
        f"p90 {metrics.get('p90_complexity', 0):.2f}, max {metrics.get('max_complexity', 0):.0f}; "
        f"{int(metrics.get('high_complexity_count', 0))} above threshold {result.complexity.thresholds.get('high', 10)}."
    )
    if result.complexity.top_symbols:
        add("")
        lines.append("| Symbol | Location | Complexity | LOC |")
        lines.append("| --- | --- | --- | --- |")
        for symbol in result.complexity.top_symbols[:10]:
            add(f"| `{symbol.qualname}` | {symbol.file}:{symbol.line} | {symbol.complexity} | {symbol.loc} |")
    add("")
    add("## Git archaeology")
    add("")
    git = result.git_info
    if git is not None and git.available:
        add(f"- Branch `{git.branch}` at `{(git.head or '')[:7]}`, {git.analyzed_commits} commit(s) inspected, {len(git.series)} structural snapshot(s).")
        if git.flags:
            for flag in git.flags[:10]:
                add(f"- **[{flag.severity}]** {flag.message}")
        else:
            add("- No structural flags were raised for the inspected commits.")
    else:
        add(f"- Git history not available: {git.reason if git is not None else 'not analyzed'}")
    add("")
    add("## Warnings and limitations")
    add("")
    for warning in result.warnings:
        add(f"- Warning: {warning}")
    add("- Architecture inference, dead code findings, health scores and impact prediction are heuristics, not proofs. See sections above and the limitations in the generated documentation.")
    add("")
    return "\n".join(lines)


def _render_html(title: str, body_html: str, result: AnalysisResult) -> str:
    template = _environment().get_template("document.html.j2")
    return template.render(
        title=title,
        body_html=body_html,
        tool_name=TOOL_NAME,
        tool_version=result.tool_version or __version__,
        project_name=result.project_name,
        project_path=result.project_path,
        analysis_id=result.analysis_id,
        generated_at=_now_iso(),
        duration=f"{result.duration_seconds:.2f}",
    )


def export_html_report(result: AnalysisResult) -> str:
    body = _markdown_to_html(export_markdown_report(result))
    return _render_html(f"{result.project_name} — Code Archaeology Report", body, result)


def export_docs_markdown(result: AnalysisResult) -> str:
    return generate_markdown_documentation(result)


def export_docs_html(result: AnalysisResult) -> str:
    body = _markdown_to_html(generate_markdown_documentation(result))
    return _render_html(f"{result.project_name} — Technical Documentation", body, result)


def export_architecture_markdown(result: AnalysisResult) -> str:
    return generate_architecture_documentation(result)


# --------------------------------------------------------------------------- #
# Graph data
# --------------------------------------------------------------------------- #


def _cluster_graph(graph: GraphData, max_nodes: int) -> dict[str, Any]:
    """Aggregate file nodes by top-level module for very large graphs."""
    group_of = {n.id: n.group or "(root)" for n in graph.nodes}
    loc_by_group: Counter[str] = Counter()
    files_by_group: Counter[str] = Counter()
    cycles_by_group: dict[str, bool] = defaultdict(bool)
    for node in graph.nodes:
        group = group_of[node.id]
        loc_by_group[group] += node.loc
        files_by_group[group] += 1
        cycles_by_group[group] = cycles_by_group[group] or node.in_cycle

    edge_acc: dict[tuple[str, str], dict[str, Any]] = {}
    for edge in graph.edges:
        source = group_of.get(edge.source)
        target = group_of.get(edge.target)
        if source is None or target is None or source == target:
            continue
        acc = edge_acc.setdefault((source, target), {"weight": 0, "evidence": []})
        acc["weight"] += edge.weight
        for evidence in edge.evidence:
            if len(acc["evidence"]) < 3:
                acc["evidence"].append(evidence)

    groups = sorted(files_by_group, key=lambda g: (-files_by_group[g], g))[:max_nodes]
    keep = set(groups)
    fan_in: Counter[str] = Counter()
    fan_out: Counter[str] = Counter()
    edges: list[DependencyEdge] = []
    for (source, target), data in sorted(edge_acc.items()):
        if source not in keep or target not in keep:
            continue
        fan_out[source] += 1
        fan_in[target] += 1
        edges.append(
            DependencyEdge(
                source=source, target=target, kind="import", weight=int(data["weight"]),
                evidence=data["evidence"][:3],
            )
        )
    nodes: list[GraphNode] = []
    for group in groups:
        total = fan_in[group] + fan_out[group]
        nodes.append(
            GraphNode(
                id=group, label=group, kind="module", file="", group=group, loc=loc_by_group[group],
                fan_in=fan_in[group], fan_out=fan_out[group],
                instability=round(fan_out[group] / total, 3) if total else 0.0,
                in_cycle=cycles_by_group[group],
            )
        )
    return {
        "level": "file",
        "cluster": "module",
        "nodes": [n.model_dump() for n in nodes],
        "edges": [e.model_dump() for e in edges[:MAX_GRAPH_EDGES]],
        "meta": {
            "total_nodes": graph.metrics.node_count,
            "total_edges": graph.metrics.edge_count,
            "returned_nodes": len(nodes),
            "returned_edges": min(len(edges), MAX_GRAPH_EDGES),
            "clusters": len(files_by_group),
            "truncated": len(files_by_group) > len(groups) or len(edges) > MAX_GRAPH_EDGES,
            "max_nodes": max_nodes,
            "clustered": True,
            "only_cycles": False,
        },
    }


def export_graph(
    result: AnalysisResult,
    level: Literal["file", "symbol"] = "file",
    max_nodes: int = 300,
    cluster: Literal["none", "auto", "module"] = "auto",
    only_cycles: bool = False,
) -> dict[str, Any]:
    """Return graph nodes/edges for visualization with progressive loading limits."""
    max_nodes = max(10, min(int(max_nodes or 300), 3000))
    graph = result.dependencies.file_graph if level == "file" else result.dependencies.symbol_graph
    if level == "file" and cluster in {"auto", "module"}:
        if cluster == "module" or graph.metrics.node_count > max_nodes:
            if graph.metrics.node_count > 0:
                return _cluster_graph(graph, max_nodes)
    nodes = list(graph.nodes)
    edges = list(graph.edges)
    if only_cycles:
        nodes = [n for n in nodes if n.in_cycle]
        keep = {n.id for n in nodes}
        edges = [e for e in edges if e.source in keep and e.target in keep]
    total_nodes, total_edges = len(nodes), len(edges)
    truncated = False
    if len(nodes) > max_nodes:
        truncated = True
        nodes.sort(key=lambda n: (not n.in_cycle, -(n.fan_in + n.fan_out), -(n.loc or 0), n.id))
        nodes = nodes[:max_nodes]
        keep = {n.id for n in nodes}
        edges = [e for e in edges if e.source in keep and e.target in keep]
    else:
        nodes.sort(key=lambda n: (n.group, n.id))
    if len(edges) > MAX_GRAPH_EDGES:
        truncated = True
        edges.sort(key=lambda e: -e.weight)
        edges = edges[:MAX_GRAPH_EDGES]
    return {
        "level": level,
        "cluster": "none",
        "nodes": [n.model_dump() for n in nodes],
        "edges": [e.model_dump() for e in edges],
        "meta": {
            "total_nodes": total_nodes,
            "total_edges": total_edges,
            "returned_nodes": len(nodes),
            "returned_edges": len(edges),
            "truncated": truncated,
            "max_nodes": max_nodes,
            "clustered": False,
            "only_cycles": only_cycles,
        },
    }


# --------------------------------------------------------------------------- #
# Derived exports
# --------------------------------------------------------------------------- #


def build_impact(result: AnalysisResult, changed_files: list[str], max_depth: int = 5) -> ImpactReport:
    return predict_impact(
        result.files, result.symbols, result.dependencies, changed_files,
        project_root=result.project_path, max_depth=max_depth,
    )


def compare_results(a: AnalysisResult, b: AnalysisResult) -> DnaComparison:
    return compare_dna(a.dna, b.dna)
