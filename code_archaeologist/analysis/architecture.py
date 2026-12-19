"""Architecture reconstruction.

Patterns are inferred from directory/file names, import directions, framework
markers and deployable units. Results are explicitly presented as inferences:
each pattern carries a heuristic confidence score and the evidence behind it.
"""

from __future__ import annotations

import posixpath
from collections import Counter, defaultdict

from ..logging_utils import get_logger
from ..models import (
    ArchitectureComponent,
    ArchitectureInference,
    DependencyData,
    DependencyEdge,
    EdgeEvidence,
    FileInfo,
    LayerAssignment,
    PatternInference,
    SymbolInfo,
)
from .layers import DEFAULT_LAYER_ORDER, LAYER_LABELS, layer_for_path

logger = get_logger(__name__)

SOURCE_LANGUAGES = {"python", "javascript", "typescript", "go", "rust", "java"}

LAYER_RANK = {"presentation": 0, "application": 1, "domain": 2, "data": 3, "shared": 4}
ALLOWED_BACK_EDGES = {("data", "domain")}

MODEL_TOKENS = {"models", "model", "entities", "entity", "schemas", "schema", "domain"}
VIEW_TOKENS = {"views", "view", "templates", "template", "pages", "screens"}
CONTROLLER_TOKENS = {"controllers", "controller", "routes", "route", "handlers", "endpoints"}
USE_CASE_TOKENS = {"usecases", "use_cases", "usecase", "interactors", "application"}
PORT_TOKENS = {"ports", "port", "interfaces", "interface", "contracts", "boundaries"}
ADAPTER_TOKENS = {"adapters", "adapter", "infrastructure", "infra", "drivers", "gateways", "repositories", "repository", "persistence"}
PLUGIN_TOKENS = {"plugins", "plugin", "addons", "addon", "extensions", "extension"}
MANIFEST_NAMES = {
    "pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "package.json", "go.mod",
    "cargo.toml", "pom.xml", "build.gradle", "build.gradle.kts", "composer.json", "gemfile",
    "mix.exs", "pubspec.yaml",
}
ENTRY_FILE_NAMES = {
    "main.py", "app.py", "main.go", "main.rs", "main.ts", "main.js", "index.ts", "index.js",
    "server.ts", "server.js", "main.java", "manage.py", "wsgi.py", "asgi.py",
}
DEPLOYABLE_MARKERS = {"dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}
ABSTRACT_BASES = {"ABC", "Protocol"}

PATTERN_DESCRIPTIONS: dict[str, str] = {
    "Layered Architecture": (
        "Code is grouped in horizontal layers (presentation, application, domain, data) "
        "and imports mostly flow toward lower layers."
    ),
    "MVC (Model-View-Controller)": (
        "Models, views/templates and controllers appear as separate components."
    ),
    "Clean Architecture": (
        "Domain logic sits in the center with use cases and adapters around it; "
        "the domain does not import outer layers."
    ),
    "Hexagonal Architecture (Ports & Adapters)": (
        "The core is isolated behind ports (interfaces) with adapters for infrastructure."
    ),
    "Plugin-Based Architecture": (
        "Functionality is extended through plugins that are registered or discovered at runtime."
    ),
    "Microservices": (
        "Several independently deployable units (own manifest / entry point) live in one repository."
    ),
    "Monolithic Architecture": (
        "A single deployable unit with a root manifest and no multiple deployable sub-units."
    ),
}

NOTES = [
    "Architecture detection is an inference from directory names, file names, import directions, "
    "framework markers and manifest files.",
    "Confidence values are heuristic scores between 0 and 1, not probabilities, and no threshold is an industry standard.",
    "Projects can match several patterns at once; the primary pattern is simply the highest score.",
    "Naming conventions that differ from common keywords reduce detection accuracy.",
]


def _module_of(path: str) -> str:
    """Top-level module / package name used for grouping."""
    candidate = path
    for prefix in ("src/", "lib/"):
        if candidate.startswith(prefix) and candidate.count("/") >= 2:
            candidate = candidate[len(prefix):]
            break
    return candidate.split("/")[0] if "/" in candidate else "(root)"


def _is_allowed_flow(source_layer: str, target_layer: str) -> bool:
    if (source_layer, target_layer) in ALLOWED_BACK_EDGES:
        return True
    return LAYER_RANK[source_layer] < LAYER_RANK[target_layer]


class _Acc:
    def __init__(self, source: str, target: str) -> None:
        self.source = source
        self.target = target
        self.weight = 0
        self.evidence: list[EdgeEvidence] = []

    def add(self, edge: DependencyEdge) -> None:
        self.weight += edge.weight
        for item in edge.evidence[: max(0, 3 - len(self.evidence))]:
            self.evidence.append(EdgeEvidence(file=item.file, line=item.line, detail=item.detail[:160]))


def analyze_architecture(
    files: list[FileInfo],
    symbols: list[SymbolInfo],
    dependencies: DependencyData,
) -> ArchitectureInference:
    source_files = [
        f for f in files
        if f.language in SOURCE_LANGUAGES and f.category in {"source", "test"} and not f.is_parse_error
    ]
    src_by_path = {f.path: f for f in source_files}
    edge_list = [
        e for e in dependencies.file_graph.edges
        if e.source in src_by_path and e.target in src_by_path
    ]
    layers_of = {f.path: layer_for_path(f.path, f.category) for f in source_files}
    module_of = {f.path: _module_of(f.path) for f in source_files}

    dir_tokens: set[str] = set()
    file_stems: set[str] = set()
    for f in source_files:
        for segment in f.path.split("/")[:-1]:
            dir_tokens.add(segment.lower())
        file_stems.add(posixpath.splitext(f.path.split("/")[-1])[0].lower())
    dir_tokens.discard("src")
    dir_tokens.discard("lib")
    tokens = dir_tokens | file_stems

    # ---- layer statistics -------------------------------------------------- #
    layer_counts: Counter[str] = Counter()
    layer_modules: dict[str, set[str]] = defaultdict(set)
    for f in source_files:
        layer = layers_of[f.path]
        layer_counts[layer] += 1
        layer_modules[layer].add(module_of[f.path])

    layer_edges: Counter[tuple[str, str]] = Counter()
    violations: list[str] = []
    cross_total = 0
    consistent = 0
    for edge in edge_list:
        source_layer, target_layer = layers_of[edge.source], layers_of[edge.target]
        if source_layer == target_layer:
            continue
        layer_edges[(source_layer, target_layer)] += 1
        if source_layer in LAYER_RANK and target_layer in LAYER_RANK:
            cross_total += 1
            if _is_allowed_flow(source_layer, target_layer):
                consistent += 1
            else:
                violations.append(f"{edge.source} ({source_layer}) -> {edge.target} ({target_layer})")
    consistency = consistent / cross_total if cross_total else 0.5

    domain_edges_outside = 0
    domain_edges_total = 0
    for edge in edge_list:
        if layers_of[edge.source] == "domain":
            domain_edges_total += 1
            if layers_of[edge.target] not in {"domain", "shared", "test"}:
                domain_edges_outside += 1

    # ---- project tokens for pattern detection ------------------------------ #
    basenames = [posixpath.basename(f.path).lower() for f in files]
    manifest_names = {name for name in basenames if name in MANIFEST_NAMES}
    root_manifests = {name for name in manifest_names if f"/{name}" not in {f.path.lower() for f in files}}
    unit_dirs: set[str] = set()
    root_manifest = False
    for f in files:
        base = posixpath.basename(f.path).lower()
        if base not in MANIFEST_NAMES and base not in DEPLOYABLE_MARKERS:
            continue
        if "/" in f.path:
            unit_dirs.add(f.path.split("/")[0])
        elif base in MANIFEST_NAMES:
            root_manifest = True
    has_compose = any(base.startswith(("docker-compose", "compose.")) for base in basenames)
    entry_dirs = {
        (f.path.split("/")[0] if "/" in f.path else ".")
        for f in source_files
        if posixpath.basename(f.path).lower() in ENTRY_FILE_NAMES
    }
    top_modules = {module_of[f.path] for f in source_files if module_of[f.path] != "(root)"}
    root_source_files = [f for f in source_files if "/" not in f.path]

    abstract_classes = 0
    for symbol in symbols:
        if symbol.kind != "class":
            continue
        base_names = {
            b.split("[")[0].split("<")[0].strip().replace("::", ".").split(".")[-1]
            for b in symbol.bases
        }
        if symbol.is_abstract or (base_names & ABSTRACT_BASES) or symbol.name.endswith(("Port", "Interface")):
            abstract_classes += 1
    registry_refs = sum(
        1 for f in files for ref in f.dynamic_refs if ref.kind == "registry"
    )
    subclass_counts: Counter[str] = Counter()
    for edge in dependencies.symbol_graph.edges:
        if edge.kind == "inherit":
            subclass_counts[edge.target] += 1
    extension_point = any(count >= 2 for count in subclass_counts.values())
    templates_present = any(
        seg in {"views", "view", "templates", "template"}
        for f in files
        for seg in f.path.lower().split("/")[:-1]
    ) or any(f.path.lower().endswith((".html", ".jinja", ".jinja2", ".hbs", ".ejs", ".twig")) for f in files)

    patterns: list[PatternInference] = []

    def add_pattern(name: str, score: float, evidence: list[str]) -> None:
        patterns.append(
            PatternInference(
                pattern=name,
                confidence=round(max(0.0, min(0.9, score)), 2),
                evidence=evidence[:8],
                description=PATTERN_DESCRIPTIONS[name],
            )
        )

    # 1) Layered -------------------------------------------------------------- #
    core_layers = [layer for layer in ("presentation", "application", "domain", "data") if layer_counts.get(layer, 0) > 0]
    layered_evidence: list[str] = []
    if core_layers:
        layered_evidence.append(
            "Layers detected: " + ", ".join(f"{LAYER_LABELS[l]} ({layer_counts[l]} files)" for l in core_layers)
        )
    else:
        layered_evidence.append("No presentation/application/domain/data layer directories or names were found")
    if cross_total:
        layered_evidence.append(f"{consistent}/{cross_total} cross-layer imports follow the expected direction")
        if violations:
            layered_evidence.append("Direction violations: " + "; ".join(violations[:3]))
    else:
        layered_evidence.append("No cross-layer imports to check; direction score is neutral")
    cross_share = min(1.0, cross_total / max(1, len(edge_list))) if edge_list else 0.0
    layered_score = 0.3 * (len(core_layers) / 4.0) + 0.25 * consistency + 0.15 * cross_share + (0.1 if len(core_layers) >= 2 else 0.0)
    add_pattern("Layered Architecture", layered_score, layered_evidence)

    # 2) MVC ------------------------------------------------------------------ #
    model_signal = bool(tokens & MODEL_TOKENS)
    view_signal = templates_present or bool(tokens & VIEW_TOKENS)
    controller_signal = (
        bool(tokens & CONTROLLER_TOKENS)
        or any(symbol.kind == "class" and symbol.name.endswith("Controller") for symbol in symbols)
        or any(stem.endswith("controller") for stem in file_stems)
    )
    mvc_evidence = [
        f"Model component: {'yes' if model_signal else 'no'} (names like models/entities/domain)",
        f"View component: {'yes' if view_signal else 'no'} (views/templates/pages or template files)",
        f"Controller component: {'yes' if controller_signal else 'no'} (controllers/routes/handlers or *Controller classes)",
    ]
    mvc_score = 0.3 * model_signal + 0.3 * view_signal + 0.3 * controller_signal + (0.05 if model_signal and view_signal and controller_signal else 0.0)
    add_pattern("MVC (Model-View-Controller)", mvc_score, mvc_evidence)

    # 3) Clean Architecture --------------------------------------------------- #
    domain_present = layer_counts.get("domain", 0) > 0 or bool(tokens & {"domain", "entities", "entity"})
    use_cases_present = bool(tokens & USE_CASE_TOKENS)
    infra_present = bool(tokens & ADAPTER_TOKENS)
    ports_present = bool(tokens & PORT_TOKENS) or abstract_classes > 0
    domain_pure = domain_present and domain_edges_outside == 0
    clean_evidence = [
        f"Domain/entities component: {'yes' if domain_present else 'no'}",
        f"Use-case/interactor component: {'yes' if use_cases_present else 'no'} (use_cases/application/usecases)",
        f"Adapter/infrastructure component: {'yes' if infra_present else 'no'}",
        f"Ports/interfaces: {'yes' if ports_present else 'no'} ({abstract_classes} abstract/port class(es))",
        f"Inward dependency rule: {'domain files import no outer layers' if domain_pure else ('domain imports outer layers' if domain_present else 'no domain files to check')}",
    ]
    clean_score = 0.2 * domain_present + 0.2 * use_cases_present + 0.15 * infra_present + 0.15 * ports_present + 0.2 * domain_pure
    add_pattern("Clean Architecture", clean_score, clean_evidence)

    # 4) Hexagonal ------------------------------------------------------------ #
    plug_dirs = bool(tokens & PLUGIN_TOKENS)
    hexagonal_evidence = [
        f"Ports (interfaces/contracts directory or abstract classes): {'yes' if ports_present else 'no'}",
        f"Adapters/infrastructure directory: {'yes' if bool(tokens & ADAPTER_TOKENS) else 'no'}",
        f"Core isolated from adapters: {'yes' if domain_pure else 'no'}",
    ]
    hexagonal_score = (
        0.3 * bool(tokens & PORT_TOKENS) + 0.25 * bool(tokens & ADAPTER_TOKENS)
        + 0.2 * (abstract_classes > 0) + 0.2 * domain_pure
    )
    add_pattern("Hexagonal Architecture (Ports & Adapters)", hexagonal_score, hexagonal_evidence)

    # 5) Plugin-based --------------------------------------------------------- #
    plugin_evidence = [
        f"Plugin/addon/extension directories: {'yes' if plug_dirs else 'no'}",
        f"Runtime registry calls (entry points, iter_modules, register): {registry_refs}",
        f"Extension point with 2+ subclasses: {'yes' if extension_point else 'no'}",
    ]
    plugin_score = 0.35 * plug_dirs + 0.25 * (registry_refs > 0) + 0.2 * extension_point + 0.1 * any("plugin" in stem or "registry" in stem for stem in file_stems)
    add_pattern("Plugin-Based Architecture", plugin_score, plugin_evidence)

    # 6) Microservices -------------------------------------------------------- #
    micro_evidence = [
        f"Sub-directories with their own manifest/deploy file: {len(unit_dirs)}" + (f" ({', '.join(sorted(unit_dirs)[:5])})" if unit_dirs else ""),
        f"docker-compose file present: {'yes' if has_compose else 'no'}",
        f"Entry-point files in different directories: {len(entry_dirs - {'.'})}",
    ]
    micro_score = min(0.6, 0.3 * len(unit_dirs)) + (0.2 if has_compose and unit_dirs else 0.0) + (0.15 if len(entry_dirs - {"."}) >= 2 else 0.0)
    add_pattern("Microservices", micro_score, micro_evidence)

    # 7) Monolith ------------------------------------------------------------- #
    monolith_evidence = [
        f"Root manifest present: {'yes' if root_manifest else 'no'}" + (f" ({', '.join(sorted(root_manifests))})" if root_manifests else ""),
        f"Deployable sub-units with own manifest: {len(unit_dirs)}",
        f"Source files: {len(source_files)}; top-level modules: {len(top_modules) or 1 if root_source_files else len(top_modules)}",
    ]
    monolith_score = (
        (0.2 if root_manifest else 0.0) + (0.15 if not unit_dirs else 0.0)
        + (0.1 if len(source_files) >= 5 else 0.0)
        + (0.05 if len(top_modules) <= 1 else 0.0)
    )
    add_pattern("Monolithic Architecture", monolith_score, monolith_evidence)

    patterns.sort(key=lambda p: (-p.confidence, p.pattern))
    primary_pattern = patterns[0].pattern if patterns and patterns[0].confidence >= 0.3 else "Unclear"

    # ---- layers list -------------------------------------------------------- #
    layers: list[LayerAssignment] = []
    for layer in [*DEFAULT_LAYER_ORDER, "other", "test"]:
        count = layer_counts.get(layer, 0)
        if not count:
            continue
        modules = sorted(layer_modules[layer])
        layers.append(
            LayerAssignment(
                layer=layer,
                label=LAYER_LABELS[layer],
                modules=modules,
                file_count=count,
                rationale=(
                    f"{count} file(s) in {len(modules)} module(s) matched {LAYER_LABELS[layer]} directory/file-name keywords"
                    if layer not in {"other", "test"}
                    else ("Test files detected by path/filename conventions" if layer == "test" else "Files whose path matched no layer keyword")
                ),
            )
        )

    # ---- components & module edges ------------------------------------------ #
    module_files: dict[str, list[FileInfo]] = defaultdict(list)
    for f in source_files:
        module_files[module_of[f.path]].append(f)

    module_acc: dict[tuple[str, str], _Acc] = {}
    for edge in edge_list:
        source_module, target_module = module_of[edge.source], module_of[edge.target]
        if source_module == target_module:
            continue
        key = (source_module, target_module)
        acc = module_acc.get(key)
        if acc is None:
            acc = _Acc(source_module, target_module)
            module_acc[key] = acc
        acc.add(edge)
    module_edges = [
        DependencyEdge(
            source=acc.source, target=acc.target, kind="import", weight=acc.weight, evidence=acc.evidence
        )
        for acc in sorted(module_acc.values(), key=lambda a: (a.source, a.target))
    ]
    incoming: Counter[str] = Counter()
    outgoing: Counter[str] = Counter()
    for edge in module_edges:
        outgoing[edge.source] += 1
        incoming[edge.target] += 1

    components: list[ArchitectureComponent] = []
    for module_name in sorted(module_files):
        members = module_files[module_name]
        layer_counter = Counter(layers_of[f.path] for f in members)
        dominant_layer = layer_counter.most_common(1)[0][0] if layer_counter else "other"
        is_directory = any("/" in f.path for f in members) or module_name == "(root)"
        components.append(
            ArchitectureComponent(
                name=module_name,
                kind="directory" if is_directory else "module",
                files=len(members),
                loc=sum(f.metrics.loc for f in members),
                layer=dominant_layer,
                in_edges=incoming.get(module_name, 0),
                out_edges=outgoing.get(module_name, 0),
            )
        )
    components.sort(key=lambda c: (-c.files, c.name))

    if patterns and primary_pattern != "Unclear":
        summary = (
            f"The project most resembles {primary_pattern} (heuristic confidence {patterns[0].confidence:.2f}). "
            f"Detected layers: {', '.join(layer.label for layer in layers) or 'none'}. "
            "This is an inference from structure and naming, not a definitive classification."
        )
    else:
        summary = (
            "No architecture pattern reached the minimum heuristic confidence (0.30). "
            "The project structure may be too small, flat or unconventional for pattern inference."
        )

    logger.info("Architecture inference: %s (%.2f)", primary_pattern, patterns[0].confidence if patterns else 0.0)
    return ArchitectureInference(
        patterns=patterns,
        primary_pattern=primary_pattern,
        layers=layers,
        components=components,
        module_edges=module_edges,
        summary=summary,
        notes=list(NOTES),
        is_inference=True,
    )
