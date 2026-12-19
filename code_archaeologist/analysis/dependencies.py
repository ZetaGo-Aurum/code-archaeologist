"""Dependency intelligence.

Resolves imports across Python, JavaScript/TypeScript, Go, Rust and Java,
builds file-level and symbol-level directed graphs, detects circular
dependencies and computes basic graph metrics with NetworkX.

Resolution is static and heuristic. Dynamic runtime wiring that is not visible
in import statements or literal dynamic imports will not appear in the graph.
"""

from __future__ import annotations

import posixpath
import sys
from collections import defaultdict
from dataclasses import dataclass, field

import networkx as nx

from ..logging_utils import get_logger
from ..models import (
    CoupledComponent,
    CycleInfo,
    DependencyData,
    DependencyEdge,
    EdgeEvidence,
    ExternalDependency,
    FileImport,
    FileInfo,
    GraphData,
    GraphMetrics,
    GraphNode,
    SymbolInfo,
)
from .layers import layer_for_path

logger = get_logger(__name__)

SOURCE_LANGUAGES = {"python", "javascript", "typescript", "go", "rust", "java"}
PY_STDLIB = set(sys.stdlib_module_names) | {"__future__"}
JS_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts")
RUST_STDLIB = {"std", "core", "alloc", "proc_macro", "test"}
MAX_CYCLE_EDGES = 60
COMMON_METHOD_NAMES = {
    "append", "extend", "get", "keys", "values", "items", "add", "pop", "update", "read",
    "write", "close", "join", "split", "strip", "format", "replace", "encode", "decode",
    "lower", "upper", "sort", "copy", "setdefault", "run", "log", "debug", "info", "warning",
    "error", "exception", "print", "send", "emit", "execute", "commit", "rollback", "start",
    "stop", "open", "load", "loads", "dump", "dumps", "save", "delete", "find", "filter",
}


# --------------------------------------------------------------------------- #
# Index of project files and symbols
# --------------------------------------------------------------------------- #


def _py_candidates(path: str) -> list[str]:
    if not path.endswith((".py", ".pyi")):
        return []
    stem = path[:-4] if path.endswith(".pyi") else path[:-3]
    parts = [p for p in stem.split("/") if p]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    if not parts:
        return []
    return [".".join(parts[i:]) for i in range(len(parts))]


class ProjectIndex:
    """Lookup tables for module paths and symbols (built once per analysis)."""

    def __init__(self, files: list[FileInfo], symbols: list[SymbolInfo]) -> None:
        self.files = {f.path: f for f in files}
        self.symbols_by_id = {s.id: s for s in symbols}
        self.source_paths = sorted(
            f.path for f in files
            if f.language in SOURCE_LANGUAGES and f.category in {"source", "test"} and not f.is_parse_error
        )
        self.py_map: dict[str, list[str]] = defaultdict(list)
        for path in self.source_paths:
            if path.endswith((".py", ".pyi")):
                for candidate in _py_candidates(path):
                    self.py_map[candidate].append(path)
        self.js_paths = {p for p in self.source_paths if p.endswith(JS_EXTENSIONS)}
        self.go_dirs: dict[str, list[str]] = defaultdict(list)
        for path in self.source_paths:
            if path.endswith(".go"):
                self.go_dirs[posixpath.dirname(path) or "."].append(path)
        self.rs_paths = {p for p in self.source_paths if p.endswith(".rs")}
        self.java_paths = [p for p in self.source_paths if p.endswith(".java")]

        self.symbols_by_file: dict[str, dict[str, SymbolInfo]] = defaultdict(dict)
        self.classes_by_name: dict[str, list[SymbolInfo]] = defaultdict(list)
        self.functions_by_name: dict[str, list[SymbolInfo]] = defaultdict(list)
        self.methods_by_name: dict[str, list[SymbolInfo]] = defaultdict(list)
        self.class_methods: dict[tuple[str, str], dict[str, SymbolInfo]] = defaultdict(dict)
        for symbol in symbols:
            if symbol.kind == "class":
                self.classes_by_name[symbol.name].append(symbol)
                self.symbols_by_file[symbol.file].setdefault(symbol.name, symbol)
            elif symbol.kind == "function":
                self.functions_by_name[symbol.name].append(symbol)
                self.symbols_by_file[symbol.file].setdefault(symbol.name, symbol)
            elif symbol.kind == "method":
                self.methods_by_name[symbol.name].append(symbol)
                if symbol.class_name:
                    self.class_methods[(symbol.file, symbol.class_name)][symbol.name] = symbol

    # -- module lookups ----------------------------------------------------- #

    def py_lookup(self, module: str) -> str | None:
        if not module:
            return None
        hits = self.py_map.get(module)
        if not hits:
            return None
        return sorted(hits, key=lambda p: (p.count("/"), p))[0]

    def js_lookup(self, base: str) -> str | None:
        base = base.strip().lstrip("/")
        if not base or base.startswith("..") or "/../" in base:
            return None
        candidates: list[str] = []
        if base in self.js_paths:
            candidates.append(base)
        if base.endswith((".js", ".jsx", ".mjs", ".cjs")):
            stem = base.rsplit(".", 1)[0]
            for ext in (".ts", ".tsx", ".mts", ".cts"):
                candidates.append(stem + ext)
        for ext in JS_EXTENSIONS:
            candidates.append(base + ext)
            candidates.append(posixpath.join(base, "index" + ext))
        for candidate in candidates:
            if candidate in self.js_paths:
                return candidate
        return None

    def go_lookup(self, module: str) -> list[str]:
        best: str | None = None
        for directory in self.go_dirs:
            if directory == ".":
                continue
            if module == directory or module.endswith("/" + directory):
                if best is None or len(directory) > len(best):
                    best = directory
        if best is None:
            return []
        paths = self.go_dirs[best]
        non_test = [p for p in paths if not p.endswith("_test.go")]
        return sorted(non_test or paths)

    def rs_lookup(self, base: str) -> str | None:
        base = base.strip("/")
        candidates: list[str] = []
        if base:
            candidates.extend([base + ".rs", base + "/mod.rs"])
        candidates.extend(["src/lib.rs", "src/main.rs", "lib.rs", "main.rs"])
        candidates.extend([base + "/lib.rs", base + "/main.rs"] if base else [])
        for candidate in candidates:
            if candidate in self.rs_paths:
                return candidate
        return None

    def java_lookup(self, module: str, wildcard: bool) -> list[str]:
        if wildcard:
            suffix = module.replace(".", "/") + "/"
            return sorted(p for p in self.java_paths if p.startswith(suffix) or ("/" + suffix) in p)[:50]
        suffix = module.replace(".", "/") + ".java"
        hits = [p for p in self.java_paths if p == suffix or p.endswith("/" + suffix)]
        return sorted(hits, key=lambda p: (p.count("/"), p))[:1]


# --------------------------------------------------------------------------- #
# Import resolution
# --------------------------------------------------------------------------- #


@dataclass
class Resolution:
    targets: list[str] = field(default_factory=list)
    external: str | None = None
    stdlib: bool = False
    unresolved: bool = False


@dataclass
class Binding:
    bound: str
    original: str | None = None
    target_files: list[str] = field(default_factory=list)
    is_module: bool = False
    star: bool = False
    module: str = ""
    language: str = ""


@dataclass
class _EdgeAccumulator:
    kind: str
    weight: int = 0
    evidence: list[EdgeEvidence] = field(default_factory=list)

    def add(self, file: str, line: int, detail: str) -> None:
        self.weight += 1
        if len(self.evidence) < 5:
            self.evidence.append(EdgeEvidence(file=file, line=line, detail=detail[:200]))


class _EdgeStore:
    def __init__(self) -> None:
        self._data: dict[tuple[str, str, str], _EdgeAccumulator] = {}

    def add(self, source: str, target: str, kind: str, file: str, line: int, detail: str) -> None:
        if source == target:
            return
        key = (source, target, kind)
        acc = self._data.get(key)
        if acc is None:
            acc = _EdgeAccumulator(kind=kind)
            self._data[key] = acc
        acc.add(file, line, detail)

    def edges(self) -> list[DependencyEdge]:
        out = [
            DependencyEdge(source=s, target=t, kind=k, weight=acc.weight, evidence=acc.evidence)  # type: ignore[arg-type]
            for (s, t, k), acc in sorted(self._data.items())
        ]
        return out


def _resolve_python(importer: FileInfo, imp: FileImport, index: ProjectIndex) -> Resolution:
    res = Resolution()
    module = imp.module or ""
    candidates: list[str] = []
    if imp.is_from:
        if imp.level > 0:
            dir_parts = [p for p in importer.path.split("/")[:-1] if p]
            up = imp.level - 1
            base_parts = dir_parts[: len(dir_parts) - up] if up else dir_parts
            prefix = ".".join(base_parts)
            full = ".".join(p for p in (prefix, module) if p)
        else:
            full = module
        for name in imp.names:
            if name != "*":
                candidates.append(".".join(p for p in (full, name) if p))
        if full:
            candidates.append(full)
    else:
        candidates.append(module)
    for candidate in candidates:
        target = index.py_lookup(candidate)
        if target:
            res.targets = [target]
            return res
    if imp.level > 0 or not module:
        res.unresolved = True
        return res
    top = module.split(".")[0]
    if top in PY_STDLIB:
        res.stdlib = True
    else:
        res.external = top
    return res


def _resolve_js(importer: FileInfo, imp: FileImport, index: ProjectIndex) -> Resolution:
    res = Resolution()
    module = imp.module or ""
    if module.startswith("."):
        base = posixpath.normpath(posixpath.join(posixpath.dirname(importer.path), module))
        target = index.js_lookup(base)
        if target:
            res.targets = [target]
        else:
            res.unresolved = True
        return res
    if module.startswith(("@/", "~/")):
        for prefix in ("src/", ""):
            target = index.js_lookup(prefix + module[2:])
            if target:
                res.targets = [target]
                return res
        res.unresolved = True
        return res
    if module.startswith("/"):
        res.unresolved = True
        return res
    if module.startswith("node:"):
        res.stdlib = True
        return res
    parts = module.split("/")
    res.external = "/".join(parts[:2]) if module.startswith("@") and len(parts) >= 2 else parts[0]
    return res


def _resolve_go(importer: FileInfo, imp: FileImport, index: ProjectIndex) -> Resolution:
    res = Resolution()
    module = imp.module or ""
    targets = index.go_lookup(module)
    if targets:
        res.targets = targets
        return res
    first = module.split("/")[0]
    if "." in first:
        res.external = module
    else:
        res.stdlib = True
    return res


def _rust_crate_prefix(importer_path: str) -> list[str]:
    prefixes: list[str] = []
    marker = "src/"
    position = importer_path.find(marker)
    while position != -1:
        prefixes.append(importer_path[: position + len(marker)])
        position = importer_path.find(marker, position + 1)
    prefixes.append("")
    return prefixes


def _resolve_rust(importer: FileInfo, imp: FileImport, index: ProjectIndex) -> Resolution:
    res = Resolution()
    module = imp.module or ""
    parts = [p for p in module.split("::") if p]
    if not parts:
        res.unresolved = True
        return res
    head = parts[0]
    if head == "crate":
        rest = parts[1:]
        bases = [_rust_crate_prefix(importer.path)[i] + "/".join(rest[: len(rest)]) for i in range(len(_rust_crate_prefix(importer.path)))]
        bases += [_rust_crate_prefix(importer.path)[i] + "/".join(rest[:-1]) for i in range(len(_rust_crate_prefix(importer.path)))]
        for base in bases:
            target = index.rs_lookup(base)
            if target:
                res.targets = [target]
                return res
        res.unresolved = True
        return res
    if head in {"self", "super"}:
        directory = posixpath.dirname(importer.path)
        supers = 0
        while supers < len(parts) and parts[supers] == "super":
            supers += 1
        for _ in range(max(0, supers - 1)):
            directory = posixpath.dirname(directory)
        rest = parts[supers:]
        for candidate_parts in (rest, rest[:-1]):
            base = posixpath.join(directory, "/".join(candidate_parts)) if candidate_parts else directory
            target = index.rs_lookup(base)
            if target:
                res.targets = [target]
                return res
        res.unresolved = True
        return res
    if head in RUST_STDLIB:
        res.stdlib = True
    else:
        res.external = head
    return res


def _resolve_java(importer: FileInfo, imp: FileImport, index: ProjectIndex) -> Resolution:
    res = Resolution()
    module = imp.module or ""
    wildcard = imp.names == ["*"]
    targets = index.java_lookup(module, wildcard)
    if targets:
        res.targets = targets
        return res
    parts = module.split(".")
    res.external = ".".join(parts[:2]) if len(parts) >= 2 else module
    return res


_RESOLVERS = {
    "python": _resolve_python,
    "javascript": _resolve_js,
    "typescript": _resolve_js,
    "go": _resolve_go,
    "rust": _resolve_rust,
    "java": _resolve_java,
}


def _import_label(imp: FileImport) -> str:
    if imp.is_from:
        names = ", ".join(imp.names) if imp.names else ""
        dots = "." * imp.level
        return f"from {dots}{imp.module} import {names}" if imp.module or dots else f"from {dots} import {names}"
    return f"import {imp.module}" + (f" as {imp.alias}" if imp.alias else "")


def _make_bindings(file: FileInfo, imp: FileImport, res: Resolution) -> list[Binding]:
    if not res.targets:
        return []
    language = file.language
    out: list[Binding] = []
    target = res.targets[0]
    if language == "python":
        if imp.is_from:
            for name in imp.names:
                if name == "*":
                    out.append(Binding(bound="*", star=True, target_files=list(res.targets), is_module=True, module=imp.module, language=language))
                    continue
                bound = imp.alias or name
                stem = posixpath.splitext(posixpath.basename(target))[0]
                if stem == name and not target.endswith("__init__.py"):
                    out.append(Binding(bound=bound, target_files=[target], is_module=True, module=imp.module, language=language))
                else:
                    out.append(Binding(bound=bound, original=name, target_files=[target], module=imp.module, language=language))
        else:
            bound = imp.alias or imp.module.split(".")[0]
            out.append(Binding(bound=bound, target_files=list(res.targets), is_module=True, module=imp.module, language=language))
        return out
    if language in {"javascript", "typescript"}:
        if imp.names == ["*"] and not imp.is_dynamic:
            return [Binding(bound="*", star=True, target_files=[target], is_module=True, module=imp.module, language=language)]
        for name in imp.names:
            if name == "*":
                out.append(Binding(bound="*", star=True, target_files=[target], is_module=True, module=imp.module, language=language))
            elif name != "default":
                out.append(Binding(bound=name, original=name, target_files=[target], module=imp.module, language=language))
        return out
    if language == "go":
        bound = imp.alias or imp.module.rstrip("/").split("/")[-1]
        return [Binding(bound=bound, target_files=list(res.targets), is_module=True, module=imp.module, language=language)]
    if language == "rust":
        for name in imp.names:
            if name == "*":
                out.append(Binding(bound="*", star=True, target_files=[target], is_module=True, module=imp.module, language=language))
            else:
                stem = posixpath.splitext(posixpath.basename(target))[0]
                if stem == name and stem not in {"mod", "lib", "main"}:
                    out.append(Binding(bound=name, target_files=[target], is_module=True, module=imp.module, language=language))
                else:
                    out.append(Binding(bound=name, original=name, target_files=[target], module=imp.module, language=language))
        return out
    if language == "java":
        if imp.names == ["*"]:
            return [Binding(bound="*", star=True, target_files=list(res.targets), is_module=True, module=imp.module, language=language)]
        for name in imp.names:
            out.append(Binding(bound=name, original=name, target_files=list(res.targets), module=imp.module, language=language))
        return out
    return out


# --------------------------------------------------------------------------- #
# Symbol-level resolution
# --------------------------------------------------------------------------- #


def _find_symbol_in_files(index: ProjectIndex, files: list[str], name: str) -> SymbolInfo | None:
    for path in files:
        symbol = index.symbols_by_file.get(path, {}).get(name)
        if symbol is not None:
            return symbol
    for path in files:
        methods = [m for m in index.methods_by_name.get(name, []) if m.file == path]
        if len(methods) == 1:
            return methods[0]
    return None


def _resolve_bare(index: ProjectIndex, bindings: list[Binding], file: str, name: str) -> SymbolInfo | None:
    local = index.symbols_by_file.get(file, {}).get(name)
    if local is not None:
        return local
    for binding in bindings:
        if binding.bound == name:
            if binding.original:
                for path in binding.target_files:
                    target = index.symbols_by_file.get(path, {}).get(binding.original)
                    if target is not None:
                        return target
                    candidates = [c for c in index.classes_by_name.get(binding.original, []) if c.file == path]
                    if len(candidates) == 1:
                        return candidates[0]
            if binding.is_module:
                target = _find_symbol_in_files(index, binding.target_files, name)
                if target is not None:
                    return target
        if binding.star:
            target = _find_symbol_in_files(index, binding.target_files, name)
            if target is not None:
                return target
    pool = index.classes_by_name.get(name, []) + index.functions_by_name.get(name, [])
    if len(pool) == 1:
        return pool[0]
    return None


def _find_class(index: ProjectIndex, bindings: list[Binding], file: str, name: str) -> SymbolInfo | None:
    local = index.symbols_by_file.get(file, {}).get(name)
    if local is not None and local.kind == "class":
        return local
    symbol = _resolve_bare(index, bindings, file, name)
    if symbol is not None and symbol.kind == "class":
        return symbol
    hits = index.classes_by_name.get(name, [])
    if len(hits) == 1:
        return hits[0]
    return None


def _resolve_base_class(index: ProjectIndex, bindings: list[Binding], file: str, base_text: str) -> SymbolInfo | None:
    cleaned = base_text.split("[")[0].split("<")[0].strip()
    if not cleaned:
        return None
    parts = [p for p in cleaned.replace("::", ".").split(".") if p]
    if not parts:
        return None
    if len(parts) == 1:
        return _find_class(index, bindings, file, parts[0])
    first, last = parts[0], parts[-1]
    local = index.symbols_by_file.get(file, {}).get(first)
    if local is not None and local.kind == "class":
        nested = index.classes_by_name.get(last, [])
        for candidate in nested:
            if f"{local.qualname}.{last}" == candidate.qualname or candidate.file == file:
                return candidate
    for binding in bindings:
        if binding.is_module and binding.bound == first:
            target = _find_symbol_in_files(index, binding.target_files, last)
            if target is not None and target.kind == "class":
                return target
    return _find_class(index, bindings, file, last)


def _resolve_call(index: ProjectIndex, bindings: list[Binding], symbol: SymbolInfo, raw_name: str) -> list[tuple[SymbolInfo, str]]:
    name = raw_name.strip()
    if not name or name.startswith("?") or name in {"super", "this", "self", "cls"}:
        return []
    if "." not in name and "::" in name:
        name = name.replace("::", ".")
    parts = [p for p in name.split(".") if p]
    if not parts:
        return []
    out: list[tuple[SymbolInfo, str]] = []

    if parts[0] in {"self", "cls", "this"} and len(parts) >= 2:
        method = parts[1]
        if symbol.class_name:
            local = index.class_methods.get((symbol.file, symbol.class_name), {}).get(method)
            if local is not None and local.id != symbol.id:
                return [(local, "call")]
            owner = index.symbols_by_file.get(symbol.file, {}).get(symbol.class_name)
            if owner is not None and owner.kind == "class":
                seen: set[str] = set()
                stack = list(owner.bases)
                while stack and len(seen) < 10:
                    base = stack.pop().split("[")[0].split("<")[0].strip().replace("::", ".").split(".")[-1]
                    if not base or base in seen:
                        continue
                    seen.add(base)
                    base_cls = _find_class(index, bindings, symbol.file, base)
                    if base_cls is None:
                        continue
                    inherited = index.class_methods.get((base_cls.file, base_cls.name), {}).get(method)
                    if inherited is not None and inherited.id != symbol.id:
                        return [(inherited, "call")]
                    stack.extend(base_cls.bases)
            hits = [m for m in index.methods_by_name.get(method, []) if m.id != symbol.id]
            if len(hits) == 1:
                return [(hits[0], "call_inferred")]
        return []

    if len(parts) == 1:
        target = _resolve_bare(index, bindings, symbol.file, parts[0])
        if target is not None and target.id != symbol.id:
            return [(target, "call")]
        return []

    first = parts[0]
    last = parts[-1]

    # 1) imported module / package alias: mod.func() or pkg.mod.func()
    for binding in bindings:
        if binding.is_module and binding.bound == first:
            target = _find_symbol_in_files(index, binding.target_files, last)
            if target is None and len(parts) > 2:
                cls_sym = _find_symbol_in_files(index, binding.target_files, parts[-2])
                if cls_sym is not None and cls_sym.kind == "class":
                    target = index.class_methods.get((cls_sym.file, cls_sym.name), {}).get(last)
            if target is not None and target.id != symbol.id:
                return [(target, "call")]

    # 2) class referenced by name: Class.method() / Enum.MEMBER.value()
    cls_target = _find_class(index, bindings, symbol.file, first)
    if cls_target is not None and len(parts) == 2:
        method = index.class_methods.get((cls_target.file, cls_target.name), {}).get(parts[1])
        if method is not None and method.id != symbol.id:
            return [(method, "call")]

    # 3) absolute Python module path: shopapp.services.billing.charge()
    if symbol.file.endswith((".py", ".pyi")):
        for cut in range(len(parts) - 1, 0, -1):
            module_path = ".".join(parts[:cut])
            target_file = index.py_lookup(module_path)
            if target_file:
                target = _find_symbol_in_files(index, [target_file], last)
                if target is not None and target.id != symbol.id:
                    return [(target, "call")]

    # 4) unknown receiver: obj.method() -> infer only when the method name is unique
    if last not in COMMON_METHOD_NAMES and not last.startswith("__"):
        hits = [m for m in index.methods_by_name.get(last, []) if m.id != symbol.id]
        hits += [f for f in index.functions_by_name.get(last, []) if f.id != symbol.id]
        if len(hits) == 1:
            return [(hits[0], "call_inferred")]
    return out


# --------------------------------------------------------------------------- #
# Graph finalisation
# --------------------------------------------------------------------------- #


def _finalise_graph(nodes: list[GraphNode], edges: list[DependencyEdge], level: str) -> tuple[GraphData, list[set[str]], dict[tuple[str, str], DependencyEdge]]:
    graph = nx.DiGraph()
    for node in nodes:
        graph.add_node(node.id)
    edge_lookup: dict[tuple[str, str], DependencyEdge] = {}
    for edge in edges:
        if edge.source == edge.target:
            continue
        if not graph.has_node(edge.source) or not graph.has_node(edge.target):
            continue
        graph.add_edge(edge.source, edge.target)
        existing = edge_lookup.get((edge.source, edge.target))
        if existing is None:
            edge_lookup[(edge.source, edge.target)] = edge
        else:
            existing.weight += edge.weight
            existing.evidence.extend(edge.evidence[: max(0, 5 - len(existing.evidence))])

    sccs = [set(c) for c in nx.strongly_connected_components(graph) if len(c) > 1]
    sccs.sort(key=lambda c: sorted(c)[0])
    cycle_group: dict[str, int] = {}
    for group_id, component in enumerate(sccs):
        for node_id in component:
            cycle_group[node_id] = group_id

    fan_in: dict[str, int] = defaultdict(int)
    fan_out: dict[str, int] = defaultdict(int)
    for (source, target) in edge_lookup:
        fan_out[source] += 1
        fan_in[target] += 1
    for node in nodes:
        node.fan_in = fan_in.get(node.id, 0)
        node.fan_out = fan_out.get(node.id, 0)
        total = node.fan_in + node.fan_out
        node.instability = round(node.fan_out / total, 3) if total else 0.0
        node.in_cycle = node.id in cycle_group
        node.cycle_group = cycle_group.get(node.id)

    node_count = len(nodes)
    edge_count = len(edge_lookup)
    metrics = GraphMetrics(
        node_count=node_count,
        edge_count=edge_count,
        density=round(edge_count / (node_count * (node_count - 1)), 5) if node_count > 1 else 0.0,
        avg_out_degree=round(edge_count / node_count, 3) if node_count else 0.0,
        cycle_count=len(sccs),
        cycle_node_count=len(cycle_group),
    )

    if node_count:
        condensation = nx.condensation(graph)
        mapping = condensation.graph["mapping"]
        depth_by_scc: dict[int, int] = {}
        for scc in reversed(list(nx.topological_sort(condensation))):
            children = list(condensation.successors(scc))
            depth_by_scc[scc] = 0 if not children else 1 + max(depth_by_scc[c] for c in children)
        node_depth = {node: depth_by_scc[mapping[node]] for node in graph.nodes}
        metrics.max_depth = max(node_depth.values(), default=0)
        deepest = sorted([n for n, d in node_depth.items() if d == metrics.max_depth])
        if deepest:
            chain = [deepest[0]]
            current = deepest[0]
            while node_depth[current] > 0:
                successors = [
                    s for s in graph.successors(current)
                    if node_depth[s] == node_depth[current] - 1 and mapping[s] != mapping[current]
                ]
                if not successors:
                    break
                current = sorted(successors)[0]
                chain.append(current)
            metrics.longest_chain = chain
        metrics.top_depths = [
            {"node": n, "depth": d}
            for n, d in sorted(node_depth.items(), key=lambda item: (-item[1], item[0]))[:10]
        ]

    coupled: list[CoupledComponent] = []
    if level == "file":
        for node in nodes:
            if node.fan_in + node.fan_out == 0:
                continue
            coupled.append(
                CoupledComponent(
                    file=node.id,
                    fan_in=node.fan_in,
                    fan_out=node.fan_out,
                    instability=node.instability,
                    score=float(node.fan_in * node.fan_out),
                )
            )
        coupled.sort(key=lambda c: (-c.score, -(c.fan_in + c.fan_out), c.file))
        metrics.coupled = coupled[:10]

    data = GraphData(nodes=nodes, edges=list(edge_lookup.values()), metrics=metrics)
    return data, sccs, edge_lookup


def _cycles_from_sccs(
    sccs: list[set[str]], edge_lookup: dict[tuple[str, str], DependencyEdge], level: str,
) -> list[CycleInfo]:
    infos: list[CycleInfo] = []
    budget = MAX_CYCLE_EDGES
    for index, component in enumerate(sccs):
        sub = nx.DiGraph()
        sub.add_nodes_from(component)
        for (source, target) in edge_lookup:
            if source in component and target in component:
                sub.add_edge(source, target)
        cycle: list[str] | None = None
        try:
            cycle = next(nx.simple_cycles(sub, length_bound=len(component) + 1), None)
        except Exception:  # pragma: no cover - defensive
            cycle = None
        if not cycle:
            cycle = sorted(component)
        start = min(range(len(cycle)), key=lambda i: cycle[i])
        cycle = cycle[start:] + cycle[:start]
        edges: list[DependencyEdge] = []
        if budget > 0:
            for a, b in zip(cycle, cycle[1:] + cycle[:1]):
                edge = edge_lookup.get((a, b))
                if edge is not None and budget > 0:
                    edges.append(edge.model_copy(update={"evidence": edge.evidence[:2]}))
                    budget -= 1
        labels = [n.split("::")[-1].replace("::", ".") if level == "class" else n for n in cycle]
        infos.append(
            CycleInfo(
                id=f"{level}-cycle-{index + 1}",
                level="file" if level == "file" else "class",  # type: ignore[arg-type]
                nodes=cycle,
                length=len(cycle),
                explanation=" -> ".join(labels + labels[:1]),
                edges=edges,
            )
        )
    return infos


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #


def analyze_dependencies(files: list[FileInfo], symbols: list[SymbolInfo]) -> DependencyData:
    """Build file & symbol dependency graphs, cycles, metrics and external dependencies."""
    index = ProjectIndex(files, symbols)
    parsed_files = [f for f in files if f.path in set(index.source_paths)]
    edge_store = _EdgeStore()
    symbol_edges = _EdgeStore()
    bindings_by_file: dict[str, list[Binding]] = defaultdict(list)
    external_counts: dict[str, dict[str, object]] = {}
    unresolved_imports = 0

    def note_external(name: str, file_path: str) -> None:
        entry = external_counts.get(name)
        if entry is None:
            entry = {"count": 0, "files": set()}
            external_counts[name] = entry
        entry["count"] = int(entry["count"]) + 1
        files_set = entry["files"]
        assert isinstance(files_set, set)
        if len(files_set) < 12:
            files_set.add(file_path)

    def handle_import(file: FileInfo, imp: FileImport, dynamic: bool = False) -> None:
        nonlocal unresolved_imports
        resolver = _RESOLVERS.get(file.language)
        if resolver is None:
            return
        res = resolver(file, imp, index)
        label = _import_label(imp)
        if res.targets:
            kind = "dynamic" if (dynamic or imp.is_dynamic) else "import"
            for target in res.targets:
                edge_store.add(file.path, target, kind, file.path, imp.line, label)
            bindings_by_file[file.path].extend(_make_bindings(file, imp, res))
        elif res.external:
            note_external(res.external, file.path)
        elif res.unresolved:
            unresolved_imports += 1

    # 1) imports & dynamic imports ------------------------------------------ #
    for file in parsed_files:
        for imp in file.imports:
            handle_import(file, imp)
        for dyn in file.dynamic_refs:
            if dyn.kind != "import" or not dyn.target or dyn.target in {"?", "importlib"} or "…" in dyn.target:
                continue
            handle_import(file, FileImport(module=dyn.target, names=["*"] if file.language in {"javascript", "typescript"} else [], is_from=file.language in {"javascript", "typescript"}, is_dynamic=True, line=dyn.line))

    # 2) symbol edges: inheritance + calls ----------------------------------- #
    for symbol in symbols:
        bindings = bindings_by_file.get(symbol.file, [])
        if symbol.kind == "class":
            for base in symbol.bases:
                target = _resolve_base_class(index, bindings, symbol.file, base)
                if target is not None and target.id != symbol.id:
                    symbol_edges.add(symbol.id, target.id, "inherit", symbol.file, symbol.start_line, f"class {symbol.name}({base})")
        elif symbol.kind in {"function", "method"}:
            for call in symbol.calls:
                for target, kind in _resolve_call(index, bindings, symbol, call.name):
                    if target.id != symbol.id:
                        symbol_edges.add(symbol.id, target.id, kind, symbol.file, call.line, f"{call.name}()")

    # 3) graph nodes --------------------------------------------------------- #
    file_nodes: list[GraphNode] = []
    source_set = set(index.source_paths)
    for path in index.source_paths:
        file = index.files[path]
        file_nodes.append(
            GraphNode(
                id=path,
                label=path.split("/")[-1],
                kind="file",
                language=file.language,
                file=path,
                group=path.split("/")[0] if "/" in path else ".",
                layer=layer_for_path(path, file.category),
                loc=file.metrics.loc,
                complexity=file.metrics.complexity_max or None,
                is_test=file.category == "test",
            )
        )
    file_graph, file_sccs, file_edge_lookup = _finalise_graph(file_nodes, edge_store.edges(), "file")

    symbol_nodes: list[GraphNode] = []
    for symbol in symbols:
        if symbol.kind not in {"class", "function", "method"}:
            continue
        if symbol.file not in source_set:
            continue
        file = index.files[symbol.file]
        symbol_nodes.append(
            GraphNode(
                id=symbol.id,
                label=symbol.qualname,
                kind=symbol.kind,
                language=file.language,
                file=symbol.file,
                group=symbol.file.split("/")[0] if "/" in symbol.file else ".",
                layer=layer_for_path(symbol.file, file.category),
                loc=symbol.loc,
                complexity=symbol.complexity,
                is_exported=symbol.is_exported,
                is_test=file.category == "test" or symbol.is_test,
            )
        )
    symbol_graph, _, _ = _finalise_graph(symbol_nodes, symbol_edges.edges(), "symbol")

    # 4) cycles -------------------------------------------------------------- #
    cycles: list[CycleInfo] = []
    cycles.extend(_cycles_from_sccs(file_sccs, file_edge_lookup, "file"))
    class_nodes = [s for s in symbols if s.kind == "class" and s.file in source_set]
    class_store = _EdgeStore()
    inherit_by_pair: dict[tuple[str, str], DependencyEdge] = {}
    for edge in symbol_edges.edges():
        if edge.kind == "inherit":
            class_store.add(edge.source, edge.target, "inherit", edge.evidence[0].file if edge.evidence else "", edge.evidence[0].line if edge.evidence else 0, edge.evidence[0].detail if edge.evidence else "inheritance")
    class_lookup: dict[str, SymbolInfo] = {s.id: s for s in class_nodes}
    class_inherit_edges = []
    for edge in symbol_edges.edges():
        if edge.kind == "inherit" and edge.source in class_lookup and edge.target in class_lookup:
            class_inherit_edges.append(edge)
            inherit_by_pair[(edge.source, edge.target)] = edge
    class_graph_nodes = [GraphNode(id=s.id, label=s.qualname, kind="class", file=s.file) for s in class_nodes]
    _, class_sccs, _ = _finalise_graph(class_graph_nodes, class_inherit_edges, "class")
    cycles.extend(_cycles_from_sccs(class_sccs, inherit_by_pair, "class"))

    external = sorted(
        (
            ExternalDependency(name=name, count=int(data["count"]), files=sorted(data["files"]))  # type: ignore[arg-type]
            for name, data in external_counts.items()
        ),
        key=lambda e: (-e.count, e.name),
    )

    if unresolved_imports:
        logger.info("Unresolved imports: %d", unresolved_imports)

    return DependencyData(
        file_graph=file_graph,
        symbol_graph=symbol_graph,
        external=external,
        unresolved_imports=unresolved_imports,
        cycles=cycles,
    )


def resolve_file_edges(files: list[FileInfo]) -> tuple[list[DependencyEdge], int]:
    """Resolve imports into file-level edges only (no symbols). Used for Git snapshots."""
    index = ProjectIndex(files, [])
    store = _EdgeStore()
    source_paths = set(index.source_paths)
    parsed = [f for f in files if f.path in source_paths]
    unresolved = 0

    def handle(file: FileInfo, imp: FileImport, dynamic: bool = False) -> None:
        nonlocal unresolved
        resolver = _RESOLVERS.get(file.language)
        if resolver is None:
            return
        res = resolver(file, imp, index)
        if res.targets:
            kind = "dynamic" if (dynamic or imp.is_dynamic) else "import"
            for target in res.targets:
                store.add(file.path, target, kind, file.path, imp.line, _import_label(imp))
        elif res.unresolved:
            unresolved += 1

    for file in parsed:
        for imp in file.imports:
            handle(file, imp)
        for dyn in file.dynamic_refs:
            if dyn.kind != "import" or not dyn.target or dyn.target in {"?", "importlib"} or "…" in dyn.target:
                continue
            is_js = file.language in {"javascript", "typescript"}
            handle(
                file,
                FileImport(
                    module=dyn.target, names=["*"] if is_js else [], is_from=is_js, is_dynamic=True, line=dyn.line
                ),
                dynamic=True,
            )
    return store.edges(), unresolved
