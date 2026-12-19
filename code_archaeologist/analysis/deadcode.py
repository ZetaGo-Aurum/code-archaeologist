"""Dead code discovery with confidence scoring and supporting evidence.

Nothing is classified as dead just because it has no direct references:
the scorer weighs exports, decorators (framework registration), framework base
classes, dynamic features used by the project, weak name-based references and
name-based inference edges. Every finding carries a confidence and the reasons
behind it.
"""

from __future__ import annotations

import posixpath
from collections import defaultdict

from ..logging_utils import get_logger
from ..models import (
    DeadCodeFinding,
    DeadCodeReport,
    DependencyData,
    FileInfo,
    SymbolInfo,
)

logger = get_logger(__name__)

SOURCE_LANGUAGES = {"python", "javascript", "typescript", "go", "rust", "java"}

# Decorators / attributes that usually mean "the framework calls this".
REGISTRATION_DECORATORS: frozenset[str] = frozenset({
    "route", "get", "post", "put", "delete", "patch", "head", "options", "websocket", "api_view",
    "command", "group", "fixture", "task", "shared_task", "receiver", "on_event", "event",
    "validator", "root_validator", "field_validator", "model_validator", "property", "setter",
    "deleter", "caching", "override", "abstractmethod", "contextmanager", "asynccontextmanager",
    "register", "endpoint", "hook", "exception_handler", "errorhandler", "before_request",
    "after_request", "teardown_request", "mutation", "subscription", "resolver", "on_message",
    "listener", "subscribe", "expose", "impl", "component", "injectable", "controller", "module",
    "bean", "configuration", "rest_controller", "request_mapping", "get_mapping", "post_mapping",
    "test", "bench", "main", "no_mangle", "wasm_bindgen", "pyfunction", "pymodule", "tokio::main",
    "tauri::command",
})

# Base classes whose subclasses are registered or discovered by a framework.
FRAMEWORK_BASES: frozenset[str] = frozenset({
    "Model", "ModelView", "Serializer", "APIView", "ViewSet", "GenericAPIView", "Migration",
    "TestCase", "SimpleTestCase", "TransactionTestCase", "APITestCase", "DeclarativeBase",
    "SQLModel", "Document", "EmbeddedDocument", "BaseSettings", "HTTPException", "Exception",
})

# Base classes that imply implicit/implicit-ish usage but are not conclusive.
FRAMEWORK_BASES_SOFT: frozenset[str] = frozenset({
    "BaseModel", "Schema", "ABC", "Protocol", "Enum", "IntEnum", "StrEnum", "TypedDict",
    "NamedTuple", "Generic", "RootModel",
})

COMMON_NAMES: frozenset[str] = frozenset({
    "get", "set", "run", "load", "save", "init", "main", "data", "config", "settings",
    "logger", "log", "test", "setup", "teardown", "helper", "utils", "default", "index",
    "start", "stop", "close", "open", "read", "write", "parse", "build", "create", "update",
    "delete", "process", "handle", "call", "execute", "apply", "validate", "fetch", "render",
    "view", "list", "detail", "register", "reset", "clear", "check", "clean", "format",
})

ENTRY_FILE_NAMES: frozenset[str] = frozenset({
    "__init__.py", "__main__.py", "main.py", "app.py", "wsgi.py", "asgi.py", "manage.py",
    "setup.py", "conftest.py", "index.js", "index.ts", "index.tsx", "main.js", "main.ts",
    "main.rs", "lib.rs", "mod.rs", "Main.java", "Program.cs",
})

NOT_REPORTED_BELOW = 0.35

LIMITATIONS: list[str] = [
    "Static analysis cannot see calls made through getattr/setattr, globals(), eval, dynamic imports, "
    "dependency-injection containers or framework registries; such projects get a confidence penalty.",
    "Name-based 'call_inferred' edges (for example obj.method()) are guesses. They lower confidence "
    "but never prove that code is used.",
    "Unused import detection and string-annotation matching are implemented for Python only.",
    "Entry points declared in manifests (console_scripts, package.json scripts, Dockerfile CMD) are not "
    "resolved; modules with standard entry file names are skipped from the module-level check.",
    "Confidence scores are heuristics, not proofs. Always review the evidence before deleting code.",
]


def _normalize_decorator(raw: str) -> str:
    text = raw.strip().lstrip("@").strip()
    text = text.split("(")[0].strip()
    if "::" in text:
        parts = text.split("::")
        return parts[-1] if parts[-1] not in {"main", "command"} else "::".join(parts[-2:])
    return text.split(".")[-1]


def _is_registered(symbol: SymbolInfo) -> str | None:
    for decorator in symbol.decorators:
        normalized = _normalize_decorator(decorator)
        if normalized in REGISTRATION_DECORATORS or decorator.strip().lstrip("@") in REGISTRATION_DECORATORS:
            return decorator
    return None


def _base_simple_names(symbol: SymbolInfo) -> set[str]:
    names: set[str] = set()
    for base in symbol.bases:
        cleaned = base.split("[")[0].split("<")[0].split("(")[0].strip()
        cleaned = cleaned.replace("::", ".").split(".")[-1]
        if cleaned:
            names.add(cleaned)
    return names


def _is_dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__")


def _protected_export(symbol: SymbolInfo, file: FileInfo) -> bool:
    """True when the symbol is part of a public API surface for its language."""
    if file.language in {"javascript", "typescript", "java", "rust", "go"}:
        return symbol.is_exported and symbol.kind in {"class", "function", "variable"}
    if file.language == "python":
        if file.path.endswith("__init__.py") and not symbol.is_private and symbol.kind in {"class", "function", "variable"}:
            return True
        if file.has_explicit_exports and symbol.name in file.exports:
            return True
    return False


def _tier(confidence: float) -> str:
    if confidence >= 0.75:
        return "likely"
    if confidence >= 0.5:
        return "possible"
    return "review"


def analyze_dead_code(
    files: list[FileInfo],
    symbols: list[SymbolInfo],
    dependencies: DependencyData,
    threshold: float = 0.5,
) -> DeadCodeReport:
    file_by_path: dict[str, FileInfo] = {f.path: f for f in files}
    symbols_by_file: dict[str, list[SymbolInfo]] = defaultdict(list)
    for symbol in symbols:
        symbols_by_file[symbol.file].append(symbol)

    # --- incoming symbol edges ------------------------------------------------ #
    callers: dict[str, list[str]] = defaultdict(list)
    inferred_callers: dict[str, list[str]] = defaultdict(list)
    subclasses: dict[str, list[str]] = defaultdict(list)
    for edge in dependencies.symbol_graph.edges:
        source_label = edge.source
        if edge.kind == "call":
            callers[edge.target].append(source_label)
        elif edge.kind == "call_inferred":
            inferred_callers[edge.target].append(source_label)
        elif edge.kind == "inherit":
            subclasses[edge.target].append(source_label)

    # --- name references (weak evidence) ------------------------------------- #
    ref_files: dict[str, set[str]] = defaultdict(set)
    for file in files:
        if file.language not in SOURCE_LANGUAGES and file.language != "text":
            continue
        names = set(file.referenced_names)
        for symbol in symbols_by_file.get(file.path, []):
            names.update(symbol.references)
        for name in names:
            ref_files[name].add(file.path)

    # --- imports by name ------------------------------------------------------ #
    name_importers: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for file in files:
        if file.language != "python":
            continue
        for imp in file.imports:
            if imp.is_from:
                for name in imp.names:
                    if name != "*":
                        name_importers[file.path][name].add(file.path)
    # Transitive re-exports: a package __init__ importing "name" from module F protects
    # __init__'s own symbol of the same name through _protected_export.
    star_importers: dict[str, set[str]] = defaultdict(set)
    importers_of_file: dict[str, set[str]] = defaultdict(set)
    for edge in dependencies.file_graph.edges:
        if edge.kind in {"import", "dynamic"}:
            importers_of_file[edge.target].add(edge.source)
    for file in files:
        if file.language == "python":
            for imp in file.imports:
                if imp.is_from and "*" in imp.names:
                    # target unknown here; conservatively mark the importer for every imported module target
                    for target, sources in importers_of_file.items():
                        if file.path in sources:
                            star_importers[target].add(file.path)

    # --- dynamic features ----------------------------------------------------- #
    dynamic_names: set[str] = set()
    dynamic_imports: list[str] = []
    reflection_refs = 0
    other_reflection = 0
    registry_refs = 0
    for file in files:
        for ref in file.dynamic_refs:
            if ref.kind == "import":
                dynamic_imports.append(ref.target)
            elif ref.kind == "reflection":
                reflection_refs += 1
                if ref.target.startswith("getattr:") and not ref.target.endswith(":?"):
                    dynamic_names.add(ref.target.split(":", 1)[1])
                elif not ref.target.startswith(("getattr:", "setattr:", "hasattr:", "delattr:")):
                    other_reflection += 1
            elif ref.kind == "registry":
                registry_refs += 1

    signals: list[str] = []
    penalty = 0.0
    if reflection_refs:
        signals.append(f"{reflection_refs} reflection call(s) (getattr/setattr/hasattr/globals/eval)")
        penalty += 0.1
    if other_reflection:
        signals.append(f"{other_reflection} dynamic lookup call(s) (globals/locals/vars/eval/exec)")
        penalty += 0.05
    if dynamic_imports:
        sample = ", ".join(sorted(set(dynamic_imports))[:5])
        signals.append(f"{len(dynamic_imports)} dynamic import(s): {sample}")
        penalty += 0.05
    if registry_refs:
        signals.append(f"{registry_refs} registry/plugin call(s) (entry points, iter_modules, register)")
        penalty += 0.05
    penalty = min(penalty, 0.2)

    findings: list[DeadCodeFinding] = []
    analyzed_symbols = 0
    python_file_with_getattr = bool(reflection_refs)

    for symbol in symbols:
        file = file_by_path.get(symbol.file)
        if file is None or file.language not in SOURCE_LANGUAGES:
            continue
        if file.category not in {"source", "test"}:
            continue
        if symbol.kind not in {"function", "method", "class", "variable"}:
            continue
        analyzed_symbols += 1
        name = symbol.name

        # ---- hard skips (almost certainly used) ----------------------------- #
        if _is_dunder(name):
            continue
        if symbol.is_test:
            continue
        if file.category == "test" and (name.startswith("test") or name in {"setUp", "tearDown", "setUpClass", "tearDownClass"}):
            continue
        if _is_registered(symbol):
            continue
        if _protected_export(symbol, file):
            continue
        if symbol.kind == "function" and name == "main" and file.has_main_guard:
            continue
        if symbol.kind == "class" and subclasses.get(symbol.id):
            continue
        if symbol.kind == "method" and symbol.class_name:
            owner = next((s for s in symbols_by_file.get(file.path, []) if s.kind == "class" and s.name == symbol.class_name), None)
            if owner is not None:
                owner_bases = _base_simple_names(owner)
                if owner_bases & FRAMEWORK_BASES:
                    continue
                if owner.decorators and any(_normalize_decorator(d) in {"controller", "component", "injectable", "configuration", "rest_controller"} for d in owner.decorators):
                    continue

        # ---- strong usage signals ------------------------------------------ #
        if callers.get(symbol.id):
            continue
        if name_importers[file.path].get(name):
            continue
        if name in dynamic_names and symbol.kind in {"function", "method", "class", "variable"}:
            continue
        referenced_names = set(file.referenced_names)
        if symbol.kind in {"function", "method", "variable"} and name in referenced_names:
            continue
        # Classes are also referenced by name when constructed or used as a type.
        if symbol.kind in {"function", "method", "variable", "class"} and name in referenced_names:
            continue

        # ---- scoring --------------------------------------------------------- #
        base = {"function": 0.5, "method": 0.5, "class": 0.55, "variable": 0.4}[symbol.kind]
        confidence = base
        reasons: list[str] = [
            "No incoming call or inheritance edges in the symbol graph",
            f"Name '{name}' is not imported by another file's import statements",
        ]
        evidence: list[str] = [f"{symbol.kind} defined at {file.path}:{symbol.start_line}"]

        if symbol.is_private:
            confidence += 0.2
            reasons.append("Private name (leading underscore) suggests internal-only use")
        elif not symbol.is_exported:
            confidence += 0.05

        weak_files = sorted(ref_files.get(name, set()) - {file.path})
        if weak_files:
            confidence -= min(0.3, 0.1 * len(weak_files))
            reasons.append(
                f"Weak signal: '{name}' also appears as a plain reference in {len(weak_files)} other file(s) "
                f"({', '.join(weak_files[:3])}); it may be a different symbol with the same name"
            )
        if symbol.kind == "method" and weak_files:
            pass
        if star_importers.get(file.path):
            confidence -= 0.15
            reasons.append("Another file uses a wildcard import from this module's importers, so the name may be pulled in dynamically")

        inferred = inferred_callers.get(symbol.id, [])
        if inferred:
            confidence -= min(0.25, 0.1 * len(inferred))
            reasons.append(f"Possibly called through {len(inferred)} name-based inference edge(s) (e.g. obj.method()), which are not reliable")

        if symbol.is_abstract:
            confidence -= 0.15
            reasons.append("Abstract member: it may exist only as an interface to be implemented elsewhere")

        soft_bases = _base_simple_names(symbol) & FRAMEWORK_BASES_SOFT
        if symbol.kind == "class" and soft_bases:
            confidence -= 0.15
            reasons.append(f"Inherits from {', '.join(sorted(soft_bases))}; frameworks or type checkers may use it implicitly")

        if name in COMMON_NAMES:
            confidence -= 0.2
            reasons.append("Generic name; it may be invoked dynamically or by a framework")

        if penalty:
            confidence -= penalty
            reasons.append(f"Project uses dynamic features static analysis cannot follow (penalty -{penalty:.2f})")

        if file.path.endswith("__init__.py"):
            confidence -= 0.1
            reasons.append("Package __init__ file: public names are treated as package API")

        if symbol.kind == "variable" and not symbol.is_private:
            confidence -= 0.05

        confidence = round(max(0.05, min(0.98, confidence)), 2)
        if confidence < NOT_REPORTED_BELOW:
            continue
        findings.append(
            DeadCodeFinding(
                symbol_id=symbol.id,
                name=name,
                kind=symbol.kind,  # type: ignore[arg-type]
                file=file.path,
                line=symbol.start_line,
                confidence=confidence,
                tier=_tier(confidence),  # type: ignore[arg-type]
                reasons=reasons,
                evidence=evidence,
                suggestion="Confirm no dynamic/framework usage (tests, plugins, runtime lookup), then remove or archive.",
            )
        )

    # ---- unused Python imports ---------------------------------------------- #
    for file in files:
        if file.language != "python" or file.category not in {"source", "test"}:
            continue
        referenced = set(file.referenced_names)
        for imp in file.imports:
            if imp.is_dynamic or imp.is_fallback or imp.module == "__future__":
                continue
            if imp.is_from:
                for name in imp.names:
                    if name in {"*", "__future__"}:
                        continue
                    bound = imp.alias or name
                    if bound == "_" or bound in referenced or name in file.exports:
                        continue
                    confidence = 0.9
                    reasons = [f"'{bound}' is imported but never referenced in the file"]
                    if python_file_with_getattr:
                        confidence -= 0.1
                        reasons.append("File uses reflection/dynamic lookups (penalty -0.10)")
                    if file.path.endswith("__init__.py"):
                        confidence -= 0.1
                        reasons.append("Package __init__ file: import may be a deliberate re-export even if not listed in __all__")
                    confidence = round(max(0.05, min(0.98, confidence)), 2)
                    if confidence < NOT_REPORTED_BELOW:
                        continue
                    findings.append(
                        DeadCodeFinding(
                            symbol_id=f"{file.path}::import:{imp.line}:{bound}",
                            name=bound,
                            kind="import",
                            file=file.path,
                            line=imp.line,
                            confidence=confidence,
                            tier=_tier(confidence),  # type: ignore[arg-type]
                            reasons=reasons,
                            evidence=[f"from {imp.module} import {name}" + (f" as {imp.alias}" if imp.alias else "")],
                            suggestion="Remove the import, or keep it if it exists for side effects or dynamic lookups.",
                        )
                    )
            else:
                bound = imp.alias or imp.module.split(".")[0]
                if bound == "_" or bound in referenced:
                    continue
                confidence = 0.9 if imp.alias else 0.75
                reasons = [f"'{bound}' is imported but never referenced in the file"]
                if not imp.alias:
                    reasons.append("Plain 'import module' may exist for side effects (confidence capped at 0.75)")
                if python_file_with_getattr:
                    confidence -= 0.1
                    reasons.append("File uses reflection/dynamic lookups (penalty -0.10)")
                confidence = round(max(0.05, min(0.98, confidence)), 2)
                if confidence < NOT_REPORTED_BELOW:
                    continue
                findings.append(
                    DeadCodeFinding(
                        symbol_id=f"{file.path}::import:{imp.line}:{bound}",
                        name=bound,
                        kind="import",
                        file=file.path,
                        line=imp.line,
                        confidence=confidence,
                        tier=_tier(confidence),  # type: ignore[arg-type]
                        reasons=reasons,
                        evidence=[f"import {imp.module}" + (f" as {imp.alias}" if imp.alias else "")],
                        suggestion="Remove the import if the module has no import side effects.",
                    )
                )

    # ---- unreferenced modules (Python & JS/TS root modules) ------------------ #
    dynamic_targets = [t for t in dynamic_imports if t and t not in {"?", "importlib"}]
    for file in files:
        if file.category != "source" or file.language not in SOURCE_LANGUAGES:
            continue
        if file.is_parse_error or file.parse_error:
            continue
        base_name = posixpath.basename(file.path)
        if base_name in ENTRY_FILE_NAMES:
            continue
        if file.has_main_guard:
            continue
        if importers_of_file.get(file.path):
            continue
        if any(target in file.path or file.path.endswith(target) for target in dynamic_targets):
            continue
        stem = posixpath.splitext(base_name)[0]
        weak = sorted(ref_files.get(stem, set()) - {file.path})
        confidence = 0.55 - penalty
        reasons = [
            "No source file imports this module (no incoming import edges)",
            "No __main__ guard and not a standard entry file name",
        ]
        if file.language == "python":
            candidates = []
            parts = file.path[:-3].split("/") if file.path.endswith((".py", ".pyi")) else []
            if parts and parts[-1] == "__init__":
                parts = parts[:-1]
            candidates = [".".join(parts[i:]) for i in range(len(parts))]
            if any(target in candidates or any(c.startswith(target + ".") for c in candidates) for target in dynamic_targets):
                continue
        if weak:
            confidence -= min(0.2, 0.05 * len(weak))
            reasons.append(f"Module name '{stem}' appears as a plain identifier in {len(weak)} other file(s)")
        confidence = round(max(0.05, min(0.98, confidence)), 2)
        if confidence < NOT_REPORTED_BELOW:
            continue
        findings.append(
            DeadCodeFinding(
                symbol_id=f"{file.path}::<module>",
                name=file.path,
                kind="module",
                file=file.path,
                line=1,
                confidence=confidence,
                tier=_tier(confidence),  # type: ignore[arg-type]
                reasons=reasons,
                evidence=[f"module file {file.path} has no incoming import edge in the dependency graph"],
                suggestion="Check whether this module is loaded via framework config, scripts or string-based imports before removing it.",
            )
        )

    findings.sort(key=lambda f: (-f.confidence, f.file, f.line, f.kind, f.name))
    tier_counts = defaultdict(int)
    kind_counts = defaultdict(int)
    for finding in findings:
        tier_counts[finding.tier] += 1
        kind_counts[finding.kind] += 1
    counts: dict[str, int] = {
        "total": len(findings),
        "candidates": sum(1 for f in findings if f.confidence >= threshold),
        "likely": tier_counts.get("likely", 0),
        "possible": tier_counts.get("possible", 0),
        "review": tier_counts.get("review", 0),
    }
    for kind in ("function", "method", "class", "variable", "import", "module"):
        counts[kind] = kind_counts.get(kind, 0)

    logger.info(
        "Dead code: %d findings (%d candidates at threshold %.2f)", len(findings), counts["candidates"], threshold
    )
    return DeadCodeReport(
        findings=findings,
        counts=counts,
        candidate_count=counts["candidates"],
        threshold=threshold,
        analyzed_symbols=analyzed_symbols,
        dynamic_signals=signals,
        limitations=list(LIMITATIONS),
    )
