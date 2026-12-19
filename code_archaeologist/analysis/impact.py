"""Change impact prediction.

Given changed files, walk the dependency graph backwards (importers), follow
inheritance and caller edges in the symbol graph, and report which components
are likely affected, with depth, confidence and an explanation.

This is a static estimate: runtime wiring (reflection, configuration, data
formats, database schemas) is not predicted.
"""

from __future__ import annotations

from collections import defaultdict, deque
from pathlib import Path

from ..logging_utils import get_logger
from ..models import (
    DependencyData,
    DependencyEdge,
    EdgeEvidence,
    FileInfo,
    GraphNode,
    ImpactedItem,
    ImpactReport,
    SymbolInfo,
)

logger = get_logger(__name__)

NOTES = [
    "Impact is estimated from static dependencies: reverse import edges, inheritance, direct calls and name-based call inference.",
    "Runtime effects (reflection, dependency injection, configuration, serialized data, database schemas) are not predicted.",
    "Confidence decreases with dependency depth and is lower for name-based 'possible caller' edges.",
]


def _normalize_changed(paths: list[str], project_root: str | None, known: set[str]) -> tuple[list[str], list[str]]:
    root = Path(project_root).resolve() if project_root else None
    known_lower = {p.lower(): p for p in known}
    changed: list[str] = []
    unknown: list[str] = []
    for raw in paths:
        if not raw or not raw.strip():
            continue
        value = raw.strip().replace("\\", "/")
        candidate: str | None = None
        if root is not None:
            try:
                resolved = Path(value)
                if resolved.is_absolute():
                    relative = resolved.resolve().relative_to(root)
                    candidate = relative.as_posix()
            except (ValueError, OSError):
                candidate = None
        if candidate is None:
            while value.startswith("./"):
                value = value[2:]
            candidate = value.lstrip("/")
        matched = known_lower.get(candidate.lower())
        if matched is not None:
            if matched not in changed:
                changed.append(matched)
        else:
            unknown.append(candidate)
    return changed, unknown


def predict_impact(
    files: list[FileInfo],
    symbols: list[SymbolInfo],
    dependencies: DependencyData,
    changed_paths: list[str],
    project_root: str | None = None,
    max_depth: int = 5,
    max_items: int = 300,
) -> ImpactReport:
    file_graph = dependencies.file_graph
    known = {n.id for n in file_graph.nodes}
    nodes_by_id = {n.id: n for n in file_graph.nodes}
    changed, unknown = _normalize_changed(changed_paths, project_root, known)
    changed_set = set(changed)

    if not changed:
        return ImpactReport(
            changed=[],
            unknown_changed=unknown,
            impacted=[],
            summary={
                "changed_count": 0, "impacted_count": 0, "direct_count": 0, "transitive_count": 0,
                "subclass_affected": 0, "caller_affected": 0, "affected_modules": [], "risk": "none",
            },
            nodes=[],
            edges=[],
            notes=list(NOTES) + ["None of the given paths matched a source file in the dependency graph."],
        )

    # ---- 1) reverse import traversal ---------------------------------------- #
    reverse: dict[str, list[DependencyEdge]] = defaultdict(list)
    forward: dict[str, list[DependencyEdge]] = defaultdict(list)
    for edge in file_graph.edges:
        reverse[edge.target].append(edge)
        forward[edge.source].append(edge)

    best_depth: dict[str, int] = {}
    via_chain: dict[str, list[str]] = {}
    causes: dict[str, list[tuple[str, float, str]]] = defaultdict(list)
    via_edges: set[tuple[str, str]] = set()

    for start in changed:
        queue: deque[tuple[str, int, list[str]]] = deque([(start, 0, [start])])
        seen_depth: dict[str, int] = {start: 0}
        while queue:
            current, depth, chain = queue.popleft()
            if depth >= max_depth:
                continue
            for edge in sorted(reverse.get(current, []), key=lambda e: e.source):
                importer = edge.source
                if importer in changed_set:
                    continue
                new_depth = depth + 1
                if importer in seen_depth and seen_depth[importer] <= new_depth:
                    continue
                seen_depth[importer] = new_depth
                new_chain = chain + [importer]
                confidence = round(0.95 * (0.9 ** (new_depth - 1)) * (0.8 if edge.kind == "dynamic" else 1.0), 3)
                if new_depth == 1:
                    kind = "direct_import"
                    explanation = f"{importer} imports {current}" + (" dynamically" if edge.kind == "dynamic" else "")
                else:
                    kind = "transitive_import"
                    explanation = f"{importer} imports {current}, which depends on {start} (depth {new_depth})"
                causes[importer].append((kind, max(0.3, confidence), explanation))
                via_edges.add((importer, current))
                if importer not in best_depth or new_depth < best_depth[importer]:
                    best_depth[importer] = new_depth
                    via_chain[importer] = chain + [importer]
                queue.append((importer, new_depth, new_chain))

    # ---- 2) symbol-level impacts (inheritance + calls) ---------------------- #
    symbol_by_id = {s.id: s for s in symbols}
    caller_by_file: dict[str, list[str]] = defaultdict(list)
    subclass_by_file: dict[str, list[str]] = defaultdict(list)
    possible_caller_by_file: dict[str, list[str]] = defaultdict(list)
    symbol_edges_for_graph: list[DependencyEdge] = []

    for edge in dependencies.symbol_graph.edges:
        if edge.kind not in {"inherit", "call", "call_inferred"}:
            continue
        target_symbol = symbol_by_id.get(edge.target)
        source_symbol = symbol_by_id.get(edge.source)
        if target_symbol is None or source_symbol is None:
            continue
        if target_symbol.file not in changed_set:
            continue
        if source_symbol.file in changed_set:
            continue
        target_file = source_symbol.file
        if edge.kind == "inherit":
            subclass_by_file[target_file].append(
                f"{source_symbol.qualname} extends {target_symbol.qualname} ({target_symbol.file})"
            )
            causes[target_file].append(("subclass", 0.9, f"{source_symbol.qualname} inherits from {target_symbol.qualname} defined in {target_symbol.file}"))
            kind_label = "inherit"
        elif edge.kind == "call":
            caller_by_file[target_file].append(
                f"{source_symbol.qualname} calls {target_symbol.qualname} ({target_symbol.file})"
            )
            causes[target_file].append(("caller", 0.85, f"{source_symbol.qualname} calls {target_symbol.qualname} defined in {target_symbol.file}"))
            kind_label = "call"
        else:
            possible_caller_by_file[target_file].append(
                f"{source_symbol.qualname} may call {target_symbol.qualname} via name-based inference"
            )
            causes[target_file].append(("possible_caller", 0.45, f"{source_symbol.qualname} may call {target_symbol.qualname} (name-based inference, uncertain)"))
            kind_label = "call_inferred"
        symbol_edges_for_graph.append(
            DependencyEdge(
                source=source_symbol.file,
                target=target_symbol.file,
                kind=kind_label,  # type: ignore[arg-type]
                weight=edge.weight,
                evidence=edge.evidence[:2],
            )
        )
        if target_file not in best_depth:
            best_depth[target_file] = 1
            via_chain[target_file] = [target_symbol.file, target_file] if target_symbol.file != target_file else [target_file]

    # ---- 3) merge ------------------------------------------------------------ #
    impacted: list[ImpactedItem] = []
    changed_modules = {nodes_by_id[p].group for p in changed if p in nodes_by_id}
    for path, depth in best_depth.items():
        path_causes = causes.get(path, [])
        if not path_causes:
            continue
        kinds: list[str] = []
        for kind, _, _ in path_causes:
            if kind not in kinds:
                kinds.append(kind)
        confidence = max(conf for _, conf, _ in path_causes)
        explanations: list[str] = []
        for _, _, text in sorted(path_causes, key=lambda item: -item[1]):
            if text not in explanations:
                explanations.append(text)
        impacted.append(
            ImpactedItem(
                path=path,
                depth=depth,
                kinds=kinds,
                confidence=round(confidence, 3),
                explanation="; ".join(explanations[:3]) + (" ..." if len(explanations) > 3 else ""),
                via=via_chain.get(path, [path]),
                symbols=sorted(set((caller_by_file.get(path, []) + subclass_by_file.get(path, []) + possible_caller_by_file.get(path, []))))[:12],
            )
        )
    impacted.sort(key=lambda item: (item.depth, -item.confidence, item.path))
    total_impacted = len(impacted)
    impacted = impacted[:max_items]

    direct_count = sum(1 for item in impacted if item.depth == 1)
    transitive_count = sum(1 for item in impacted if item.depth > 1)
    subclass_affected = sum(1 for item in impacted if "subclass" in item.kinds)
    caller_affected = sum(1 for item in impacted if "caller" in item.kinds)
    affected_modules = sorted({nodes_by_id[item.path].group for item in impacted if item.path in nodes_by_id})
    other_modules = [m for m in affected_modules if m not in changed_modules]

    if total_impacted == 0:
        risk = "none"
    elif total_impacted >= 10 or direct_count >= 5 or len(other_modules) >= 3 or subclass_affected >= 3:
        risk = "high"
    elif total_impacted >= 4 or direct_count >= 2 or len(other_modules) >= 1:
        risk = "medium"
    else:
        risk = "low"

    # ---- 4) impact subgraph -------------------------------------------------- #
    included = changed_set | {item.path for item in impacted}
    node_depth = {path: 0 for path in changed_set}
    node_depth.update({item.path: item.depth for item in impacted})
    nodes: list[GraphNode] = []
    for path in sorted(included, key=lambda p: (node_depth.get(p, 0), p)):
        base = nodes_by_id.get(path)
        if base is None:
            continue
        clone = base.model_copy()
        clone.in_cycle = path in changed_set
        nodes.append(clone)

    edges: list[DependencyEdge] = []
    used_pairs: set[tuple[str, str, str]] = set()
    for source, target in sorted(via_edges):
        if source in included and target in included and (source, target, "import") not in used_pairs:
            base_edge = next((e for e in reverse.get(target, []) if e.source == source), None)
            if base_edge is not None:
                edges.append(DependencyEdge(
                    source=source, target=target, kind=base_edge.kind, weight=base_edge.weight,
                    evidence=base_edge.evidence[:2],
                ))
                used_pairs.add((source, target, "import"))
    for edge in symbol_edges_for_graph:
        key = (edge.source, edge.target, edge.kind)
        if edge.source in included and edge.target in included and key not in used_pairs:
            edges.append(edge)
            used_pairs.add(key)

    summary = {
        "changed_count": len(changed),
        "impacted_count": total_impacted,
        "returned_count": len(impacted),
        "direct_count": direct_count,
        "transitive_count": transitive_count,
        "subclass_affected": subclass_affected,
        "caller_affected": caller_affected,
        "possible_caller_affected": sum(1 for item in impacted if "possible_caller" in item.kinds),
        "affected_modules": affected_modules,
        "changed_modules": sorted(m for m in changed_modules),
        "risk": risk,
        "max_depth": max_depth,
    }
    notes = list(NOTES)
    if total_impacted > len(impacted):
        notes.append(f"Result list was truncated to {max_items} items; counts reflect the full traversal.")
    if unknown:
        notes.append(f"{len(unknown)} given path(s) did not match any source file in the dependency graph.")
    logger.info("Impact: %d changed file(s), %d impacted file(s), risk=%s", len(changed), total_impacted, risk)
    return ImpactReport(
        changed=changed,
        unknown_changed=unknown,
        impacted=impacted,
        summary=summary,
        nodes=nodes,
        edges=edges,
        notes=notes,
    )
