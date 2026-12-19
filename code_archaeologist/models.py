"""Pydantic data models shared by the analysis engine, API, storage and exporters."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


SymbolKind = Literal["class", "function", "method", "variable"]
FileCategory = Literal[
    "source", "test", "config", "docs", "assets", "build", "manifest", "generated", "other"
]
EdgeKind = Literal["import", "dynamic", "inherit", "call", "call_inferred"]
DeadKind = Literal["function", "method", "class", "variable", "import", "module"]
DeadTier = Literal["likely", "possible", "review"]


# --------------------------------------------------------------------------- #
# Source structure
# --------------------------------------------------------------------------- #


class Parameter(BaseModel):
    name: str
    annotation: str | None = None
    default: str | None = None


class CallSite(BaseModel):
    name: str
    line: int


class SymbolInfo(BaseModel):
    id: str = ""
    name: str
    qualname: str
    kind: SymbolKind
    file: str = ""
    start_line: int = 1
    end_line: int = 1
    class_name: str | None = None
    decorators: list[str] = Field(default_factory=list)
    bases: list[str] = Field(default_factory=list)
    params: list[Parameter] = Field(default_factory=list)
    returns: str | None = None
    docstring: str | None = None
    is_async: bool = False
    is_private: bool = False
    is_exported: bool = False
    is_abstract: bool = False
    is_test: bool = False
    loc: int = 0
    complexity: int | None = None
    halstead_volume: float | None = None
    maintainability_index: float | None = None
    max_nesting: int | None = None
    calls: list[CallSite] = Field(default_factory=list)
    references: list[str] = Field(default_factory=list)
    attributes: list[str] = Field(default_factory=list)


class FileImport(BaseModel):
    module: str
    names: list[str] = Field(default_factory=list)
    alias: str | None = None
    line: int = 0
    is_from: bool = False
    level: int = 0
    is_dynamic: bool = False
    is_fallback: bool = False


class DynamicRef(BaseModel):
    kind: Literal["import", "reflection", "registry", "other"]
    target: str
    line: int = 0


class FileMetrics(BaseModel):
    loc: int = 0
    code_lines: int = 0
    comment_lines: int = 0
    blank_lines: int = 0
    classes: int = 0
    functions: int = 0
    methods: int = 0
    complexity_sum: int = 0
    complexity_max: int = 0


class FileInfo(BaseModel):
    path: str
    language: str = "text"
    category: FileCategory = "other"
    size_bytes: int = 0
    sha256: str = ""
    metrics: FileMetrics = Field(default_factory=FileMetrics)
    imports: list[FileImport] = Field(default_factory=list)
    exports: list[str] = Field(default_factory=list)
    has_explicit_exports: bool = False
    dynamic_refs: list[DynamicRef] = Field(default_factory=list)
    has_main_guard: bool = False
    is_parse_error: bool = False
    parse_error: str | None = None
    is_cached: bool = False
    docstring: str | None = None
    referenced_names: list[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Dependency graph
# --------------------------------------------------------------------------- #


class EdgeEvidence(BaseModel):
    file: str
    line: int = 0
    detail: str = ""


class DependencyEdge(BaseModel):
    source: str
    target: str
    kind: EdgeKind = "import"
    weight: int = 1
    evidence: list[EdgeEvidence] = Field(default_factory=list)


class GraphNode(BaseModel):
    id: str
    label: str
    kind: str = "file"  # file | class | function | method
    language: str = ""
    file: str = ""
    group: str = ""
    layer: str = ""
    loc: int = 0
    complexity: int | None = None
    fan_in: int = 0
    fan_out: int = 0
    instability: float = 0.0
    in_cycle: bool = False
    cycle_group: int | None = None
    is_exported: bool = False
    is_test: bool = False


class CoupledComponent(BaseModel):
    file: str
    fan_in: int
    fan_out: int
    instability: float
    score: float


class GraphMetrics(BaseModel):
    node_count: int = 0
    edge_count: int = 0
    density: float = 0.0
    avg_out_degree: float = 0.0
    max_depth: int = 0
    longest_chain: list[str] = Field(default_factory=list)
    cycle_count: int = 0
    cycle_node_count: int = 0
    coupled: list[CoupledComponent] = Field(default_factory=list)
    top_depths: list[dict[str, Any]] = Field(default_factory=list)


class GraphData(BaseModel):
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[DependencyEdge] = Field(default_factory=list)
    metrics: GraphMetrics = Field(default_factory=GraphMetrics)


class ExternalDependency(BaseModel):
    name: str
    count: int = 1
    files: list[str] = Field(default_factory=list)


class CycleInfo(BaseModel):
    id: str
    level: Literal["file", "class"] = "file"
    nodes: list[str] = Field(default_factory=list)
    length: int = 0
    explanation: str = ""
    edges: list[DependencyEdge] = Field(default_factory=list)


class DependencyData(BaseModel):
    file_graph: GraphData = Field(default_factory=GraphData)
    symbol_graph: GraphData = Field(default_factory=GraphData)
    external: list[ExternalDependency] = Field(default_factory=list)
    unresolved_imports: int = 0
    cycles: list[CycleInfo] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Dead code
# --------------------------------------------------------------------------- #


class DeadCodeFinding(BaseModel):
    symbol_id: str
    name: str
    kind: DeadKind
    file: str
    line: int = 1
    confidence: float = 0.5
    tier: DeadTier = "possible"
    reasons: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    suggestion: str = "Review dynamic usage before removing this code."


class DeadCodeReport(BaseModel):
    findings: list[DeadCodeFinding] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)
    candidate_count: int = 0
    threshold: float = 0.5
    analyzed_symbols: int = 0
    dynamic_signals: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Complexity
# --------------------------------------------------------------------------- #


class ComplexityBucket(BaseModel):
    label: str
    low: int
    high: int | None = None
    count: int = 0


class SymbolComplexity(BaseModel):
    symbol_id: str
    name: str
    qualname: str
    kind: str
    file: str
    line: int
    complexity: int
    loc: int
    params: int = 0
    nesting: int | None = None
    maintainability_index: float | None = None


class FileComplexity(BaseModel):
    path: str
    language: str
    loc: int = 0
    code_lines: int = 0
    functions: int = 0
    complexity_sum: int = 0
    complexity_avg: float = 0.0
    complexity_max: int = 0
    maintainability_index: float | None = None
    doc_coverage: float | None = None


class ComplexityReport(BaseModel):
    distribution: list[ComplexityBucket] = Field(default_factory=list)
    top_symbols: list[SymbolComplexity] = Field(default_factory=list)
    files: list[FileComplexity] = Field(default_factory=list)
    metrics: dict[str, float] = Field(default_factory=dict)
    thresholds: dict[str, int] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Architecture
# --------------------------------------------------------------------------- #


class PatternInference(BaseModel):
    pattern: str
    confidence: float
    evidence: list[str] = Field(default_factory=list)
    description: str = ""


class LayerAssignment(BaseModel):
    layer: str
    label: str
    modules: list[str] = Field(default_factory=list)
    file_count: int = 0
    rationale: str = ""


class ArchitectureComponent(BaseModel):
    name: str
    kind: Literal["package", "module", "directory"] = "package"
    files: int = 0
    loc: int = 0
    layer: str = "other"
    in_edges: int = 0
    out_edges: int = 0


class ArchitectureInference(BaseModel):
    patterns: list[PatternInference] = Field(default_factory=list)
    primary_pattern: str = "Unknown"
    layers: list[LayerAssignment] = Field(default_factory=list)
    components: list[ArchitectureComponent] = Field(default_factory=list)
    module_edges: list[DependencyEdge] = Field(default_factory=list)
    summary: str = ""
    notes: list[str] = Field(default_factory=list)
    is_inference: bool = True


# --------------------------------------------------------------------------- #
# DNA / health
# --------------------------------------------------------------------------- #


class CodebaseDNA(BaseModel):
    fingerprint: str = ""
    features: dict[str, float] = Field(default_factory=dict)
    feature_order: list[str] = Field(default_factory=list)
    tech_stack: dict[str, int] = Field(default_factory=dict)
    languages: dict[str, int] = Field(default_factory=dict)
    categories: dict[str, int] = Field(default_factory=dict)
    generated_at: datetime = Field(default_factory=utcnow)


class DnaChange(BaseModel):
    key: str
    label: str
    a: float
    b: float
    delta: float
    pct_change: float | None = None
    direction: Literal["up", "down", "same"] = "same"


class DnaComparison(BaseModel):
    similarity: float
    fingerprint_a: str
    fingerprint_b: str
    changed: list[DnaChange] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class HealthMetric(BaseModel):
    key: str
    label: str
    weight: float = 0.0
    score: float = 0.0
    measured: bool = True
    raw: dict[str, float] = Field(default_factory=dict)
    formula: str = ""
    detail: str = ""
    notes: list[str] = Field(default_factory=list)


class HealthReport(BaseModel):
    overall: float = 0.0
    grade: str = "N/A"
    metrics: list[HealthMetric] = Field(default_factory=list)
    weights: dict[str, float] = Field(default_factory=dict)
    disclaimer: str = ""
    top_issues: list[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Impact
# --------------------------------------------------------------------------- #


class ImpactedItem(BaseModel):
    path: str
    depth: int = 1
    kinds: list[str] = Field(default_factory=list)
    confidence: float = 0.5
    explanation: str = ""
    via: list[str] = Field(default_factory=list)
    symbols: list[str] = Field(default_factory=list)


class ImpactReport(BaseModel):
    changed: list[str] = Field(default_factory=list)
    unknown_changed: list[str] = Field(default_factory=list)
    impacted: list[ImpactedItem] = Field(default_factory=list)
    summary: dict[str, Any] = Field(default_factory=dict)
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[DependencyEdge] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Git archaeology
# --------------------------------------------------------------------------- #


class StructuralFlag(BaseModel):
    severity: Literal["info", "notice", "warning", "suspicious"] = "notice"
    code: str
    message: str
    commit: str | None = None


class SnapshotMetrics(BaseModel):
    source_files: int = 0
    loc: int = 0
    edges: int = 0
    cycles: int = 0
    modules: int = 0


class CommitEntry(BaseModel):
    hash: str
    short_hash: str
    author: str = ""
    date: datetime = Field(default_factory=utcnow)
    message: str = ""
    files_changed: int = 0
    insertions: int = 0
    deletions: int = 0
    source_files_added: list[str] = Field(default_factory=list)
    source_files_deleted: list[str] = Field(default_factory=list)
    source_files_modified: list[str] = Field(default_factory=list)
    modules_added: list[str] = Field(default_factory=list)
    modules_deleted: list[str] = Field(default_factory=list)
    metrics: SnapshotMetrics | None = None
    metric_deltas: dict[str, float] = Field(default_factory=dict)
    structural_flags: list[StructuralFlag] = Field(default_factory=list)


class EvolutionPoint(BaseModel):
    commit: str
    short_hash: str
    date: datetime
    source_files: int = 0
    loc: int = 0
    edges: int = 0
    cycles: int = 0
    modules: int = 0


class GitEvolutionReport(BaseModel):
    available: bool = False
    reason: str | None = None
    head: str | None = None
    branch: str | None = None
    analyzed_commits: int = 0
    commits: list[CommitEntry] = Field(default_factory=list)
    series: list[EvolutionPoint] = Field(default_factory=list)
    flags: list[StructuralFlag] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Scan + summary + full result
# --------------------------------------------------------------------------- #


class ScanStats(BaseModel):
    directories_visited: int = 0
    files_found: int = 0
    excluded_entries: int = 0
    skipped_large: int = 0
    skipped_binary: int = 0
    skipped_symlink: int = 0
    skipped_unreadable: int = 0
    budget_exhausted: int = 0
    truncated: bool = False
    total_bytes: int = 0


class Summary(BaseModel):
    total_files: int = 0
    source_files: int = 0
    analyzed_files: int = 0
    total_loc: int = 0
    code_lines: int = 0
    modules: int = 0
    classes: int = 0
    functions: int = 0
    methods: int = 0
    variables: int = 0
    import_statements: int = 0
    external_dependencies: int = 0
    dependency_edges: int = 0
    symbol_edges: int = 0
    circular_dependencies: int = 0
    circular_files: int = 0
    dead_code_candidates: int = 0
    dead_code_by_tier: dict[str, int] = Field(default_factory=dict)
    languages: dict[str, int] = Field(default_factory=dict)
    categories: dict[str, int] = Field(default_factory=dict)
    avg_complexity: float = 0.0
    max_complexity: int = 0
    high_complexity_functions: int = 0
    documentation_coverage: float = 0.0
    health_overall: float = 0.0
    health_grade: str = "N/A"
    primary_architecture: str = "Unknown"
    architecture_confidence: float = 0.0
    dna_fingerprint: str = ""


class AnalysisResult(BaseModel):
    analysis_id: str
    project_name: str
    project_path: str
    generated_at: datetime = Field(default_factory=utcnow)
    tool_version: str = ""
    duration_seconds: float = 0.0
    settings: dict[str, Any] = Field(default_factory=dict)
    scan: ScanStats = Field(default_factory=ScanStats)
    summary: Summary = Field(default_factory=Summary)
    files: list[FileInfo] = Field(default_factory=list)
    symbols: list[SymbolInfo] = Field(default_factory=list)
    dependencies: DependencyData = Field(default_factory=DependencyData)
    dead_code: DeadCodeReport = Field(default_factory=DeadCodeReport)
    complexity: ComplexityReport = Field(default_factory=ComplexityReport)
    architecture: ArchitectureInference = Field(default_factory=ArchitectureInference)
    dna: CodebaseDNA = Field(default_factory=CodebaseDNA)
    health: HealthReport = Field(default_factory=HealthReport)
    git_info: GitEvolutionReport | None = None
    warnings: list[str] = Field(default_factory=list)
