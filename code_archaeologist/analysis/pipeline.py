"""Analysis pipeline: scan → parse (cached, parallel) → analyze → summarize."""

from __future__ import annotations

import hashlib
import os
import threading
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable

from .. import __version__
from ..config import AnalysisConfig
from ..logging_utils import get_logger
from ..models import AnalysisResult, FileInfo, GitEvolutionReport, Summary, SymbolInfo, utcnow
from ..parsers import SUPPORTED_LANGUAGES as PARSER_LANGUAGES
from ..parsers import ParserUnavailable, parse_source, parser_signature
from ..parsers.base import ParsedFile
from ..scanner import ScannedFile, scan_project
from .architecture import _module_of, analyze_architecture
from .complexity import analyze_complexity
from .dependencies import analyze_dependencies
from .deadcode import analyze_dead_code
from .dna import analyze_dna
from .git_history import analyze_git_history
from .health import analyze_health

logger = get_logger(__name__)

ProgressCallback = Callable[[float, str, str], None]


class AnalysisCancelled(Exception):
    """Raised when a running analysis is cancelled."""


def _parse_worker(abs_path: str, rel_path: str, language: str) -> ParsedFile:
    """Parse one file. Never raises: failures become a parse_error on the result."""
    try:
        raw = Path(abs_path).read_bytes()
        source = raw.decode("utf-8", errors="replace")
        return parse_source(language, source, rel_path)
    except ParserUnavailable as exc:
        return ParsedFile(language=language, parse_error=str(exc))
    except OSError as exc:
        return ParsedFile(language=language, parse_error=f"{exc.__class__.__name__}: {exc}")
    except Exception as exc:  # malformed input must never crash the pipeline
        return ParsedFile(language=language, parse_error=f"{exc.__class__.__name__}: {exc}")


class AnalysisPipeline:
    """Runs one analysis of a project directory. Read-only towards the project."""

    def __init__(
        self,
        project_path: str | Path,
        config: AnalysisConfig | None = None,
        database: object | None = None,
        analysis_id: str | None = None,
    ) -> None:
        self.root = Path(project_path).expanduser().resolve()
        self.config = config or AnalysisConfig()
        self.database = database  # Database | None (duck-typed to avoid a hard import cycle)
        self.analysis_id = analysis_id or uuid.uuid4().hex

    # -- helpers ---------------------------------------------------------------- #

    def _emit(self, progress: ProgressCallback | None, percent: float, stage: str, message: str) -> None:
        if progress is not None:
            try:
                progress(round(max(0.0, min(100.0, percent)), 1), stage, message)
            except Exception:  # a broken progress callback must not stop the analysis
                logger.debug("Progress callback failed", exc_info=True)

    @staticmethod
    def _check_cancelled(cancel_event: threading.Event | None) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise AnalysisCancelled("Analysis cancelled by user")

    def _cache_get(self, sha: str, signature: str, language: str) -> ParsedFile | None:
        if not self.config.use_cache or self.database is None:
            return None
        getter = getattr(self.database, "cache_get", None)
        return getter(sha, signature, language) if getter else None

    def _cache_put(self, sha: str, signature: str, parsed: ParsedFile) -> None:
        if not self.config.use_cache or self.database is None:
            return
        putter = getattr(self.database, "cache_put", None)
        if putter:
            putter(sha, signature, parsed)

    # -- main ------------------------------------------------------------------- #

    def run(
        self,
        progress: ProgressCallback | None = None,
        cancel_event: threading.Event | None = None,
    ) -> AnalysisResult:
        started = time.perf_counter()
        self._emit(progress, 1.0, "scan", f"Scanning {self.root}")
        scan = scan_project(self.root, self.config)
        self._check_cancelled(cancel_event)

        warnings: list[str] = list(scan.warnings)
        parsed_map: dict[str, ParsedFile] = {}
        sha_map: dict[str, str] = {}
        cached_map: dict[str, bool] = {}

        targets: list[ScannedFile] = [
            f for f in scan.files
            if f.category in {"source", "test"}
            and f.language in PARSER_LANGUAGES
            and not f.content_skipped
            and not f.is_binary
        ]
        self._emit(progress, 8.0, "parse", f"{len(scan.files)} files scanned, {len(targets)} source files to parse")

        # ---- hash + cache lookup (main thread) --------------------------------- #
        to_parse: list[ScannedFile] = []
        for index, target in enumerate(targets):
            self._check_cancelled(cancel_event)
            sha = ""
            try:
                sha = hashlib.sha256(target.abs_path.read_bytes()).hexdigest()
            except OSError as exc:
                warnings.append(f"Could not read {target.rel_path}: {exc}")
                parsed_map[target.rel_path] = ParsedFile(language=target.language, parse_error=f"OSError: {exc}")
                continue
            sha_map[target.rel_path] = sha
            signature = parser_signature(target.language)
            cached = self._cache_get(sha, signature, target.language)
            if cached is not None:
                parsed_map[target.rel_path] = cached
                cached_map[target.rel_path] = True
            else:
                to_parse.append(target)
            if index % 25 == 0:
                self._emit(progress, 8.0 + 6.0 * (index + 1) / max(1, len(targets)), "parse", f"Checking cache: {index + 1}/{len(targets)}")

        # ---- parse missing files (thread pool) --------------------------------- #
        total = len(to_parse)
        done = 0
        if total:
            workers = self.config.workers or min(4, os.cpu_count() or 2)
            workers = max(1, min(workers, total))
            with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="ca-parse") as pool:
                futures = {
                    pool.submit(_parse_worker, str(target.abs_path), target.rel_path, target.language): target
                    for target in to_parse
                }
                for future in as_completed(futures):
                    if cancel_event is not None and cancel_event.is_set():
                        for pending in futures:
                            pending.cancel()
                        raise AnalysisCancelled("Analysis cancelled by user")
                    target = futures[future]
                    try:
                        parsed = future.result()
                    except Exception as exc:  # pragma: no cover - worker already guards
                        parsed = ParsedFile(language=target.language, parse_error=f"{exc.__class__.__name__}: {exc}")
                    parsed_map[target.rel_path] = parsed
                    cached_map[target.rel_path] = False
                    if parsed.parse_error is None and sha_map.get(target.rel_path):
                        self._cache_put(sha_map[target.rel_path], parser_signature(target.language), parsed)
                    done += 1
                    if done % 10 == 0 or done == total:
                        self._emit(progress, 14.0 + 41.0 * done / max(1, total), "parse", f"Parsed {done}/{total} changed files")
        self._check_cancelled(cancel_event)
        self._emit(progress, 55.0, "parse", "Parsing finished")

        # ---- assemble FileInfo + SymbolInfo ------------------------------------ #
        files: list[FileInfo] = []
        symbols: list[SymbolInfo] = []
        parse_errors: list[str] = []
        for target in scan.files:
            parsed = parsed_map.get(target.rel_path)
            if parsed is None:
                files.append(
                    FileInfo(
                        path=target.rel_path,
                        language=target.language,
                        category=target.category,
                        size_bytes=target.size_bytes,
                    )
                )
                continue
            file_symbols: list[SymbolInfo] = []
            for symbol in parsed.symbols:
                symbol.file = target.rel_path
                symbol.id = f"{target.rel_path}::{symbol.qualname}"
                if target.category == "test" and symbol.kind in {"function", "method"} and symbol.name.startswith("test"):
                    symbol.is_test = True
                file_symbols.append(symbol)
            symbols.extend(file_symbols)
            if parsed.parse_error:
                parse_errors.append(f"{target.rel_path}: {parsed.parse_error}")
            files.append(
                FileInfo(
                    path=target.rel_path,
                    language=parsed.language or target.language,
                    category=target.category,
                    size_bytes=target.size_bytes,
                    sha256=sha_map.get(target.rel_path, ""),
                    metrics=parsed.metrics,
                    imports=parsed.imports,
                    exports=parsed.exports,
                    has_explicit_exports=parsed.has_explicit_exports,
                    dynamic_refs=parsed.dynamic_refs,
                    has_main_guard=parsed.has_main_guard,
                    is_parse_error=parsed.parse_error is not None,
                    parse_error=parsed.parse_error,
                    is_cached=cached_map.get(target.rel_path, False),
                    docstring=parsed.docstring,
                    referenced_names=parsed.referenced_names,
                )
            )
        if parse_errors:
            sample = "; ".join(parse_errors[:5])
            more = f" (+{len(parse_errors) - 5} more)" if len(parse_errors) > 5 else ""
            warnings.append(f"{len(parse_errors)} file(s) could not be parsed and were skipped for symbols: {sample}{more}")

        cached_count = sum(1 for v in cached_map.values() if v)
        logger.info(
            "Parsed %d files (%d from cache, %d errors) in %.2fs",
            len(parsed_map), cached_count, len(parse_errors), time.perf_counter() - started,
        )

        # ---- analysis stages --------------------------------------------------- #
        self._check_cancelled(cancel_event)
        self._emit(progress, 58.0, "dependencies", "Resolving dependencies and building graphs")
        dependencies = analyze_dependencies(files, symbols)

        self._emit(progress, 68.0, "complexity", "Computing complexity metrics")
        complexity = analyze_complexity(files, symbols)

        self._emit(progress, 74.0, "deadcode", "Scoring dead code candidates")
        dead_code = analyze_dead_code(files, symbols, dependencies, threshold=self.config.dead_code_threshold)

        self._emit(progress, 80.0, "architecture", "Inferring architecture patterns")
        architecture = analyze_architecture(files, symbols, dependencies)

        self._emit(progress, 85.0, "health", "Scoring architectural health")
        health = analyze_health(files, symbols, dependencies, complexity, architecture, weights=self.config.health_weights)

        self._emit(progress, 89.0, "dna", "Fingerprinting codebase DNA")
        dna = analyze_dna(files, symbols, dependencies, complexity, architecture, health)

        self._emit(progress, 92.0, "git", "Reading Git history")
        if self.config.compute_git:
            git_info = analyze_git_history(self.root, self.config)
        else:
            git_info = GitEvolutionReport(available=False, reason="Git analysis is disabled in settings.")
        self._check_cancelled(cancel_event)

        self._emit(progress, 98.0, "summary", "Assembling report")
        summary = build_summary(files, symbols, dependencies, dead_code, complexity, dna, health, architecture)
        duration = round(time.perf_counter() - started, 3)
        result = AnalysisResult(
            analysis_id=self.analysis_id,
            project_name=self.root.name or str(self.root),
            project_path=str(self.root),
            generated_at=utcnow(),
            tool_version=__version__,
            duration_seconds=duration,
            settings={**self.config.to_settings_dict(), "project_root": str(self.root)},
            scan=scan.stats,
            summary=summary,
            files=files,
            symbols=symbols,
            dependencies=dependencies,
            dead_code=dead_code,
            complexity=complexity,
            architecture=architecture,
            dna=dna,
            health=health,
            git_info=git_info,
            warnings=warnings,
        )
        self._emit(progress, 100.0, "done", f"Analysis finished in {duration:.2f}s")
        logger.info("Analysis %s finished in %.2fs", self.analysis_id, duration)
        return result


def build_summary(
    files: list[FileInfo],
    symbols: list[SymbolInfo],
    dependencies: object,
    dead_code: object,
    complexity: object,
    dna: object,
    health: object,
    architecture: object,
) -> Summary:
    """Aggregate headline numbers for dashboards, lists and reports."""
    source = [
        f for f in files
        if f.category in {"source", "test"} and f.language in PARSER_LANGUAGES
    ]
    analyzed = [f for f in source if not f.is_parse_error]
    languages = Counter(f.language for f in analyzed)
    categories = Counter(f.category for f in files)
    dependency_data = dependencies  # DependencyData
    modules = {_module_of(f.path) for f in analyzed}
    doc_coverage = float(dna.features.get("doc_coverage", 0.0))  # type: ignore[attr-defined]
    file_cycles = [c for c in dependency_data.cycles if c.level == "file"]  # type: ignore[attr-defined]
    arch_patterns = architecture.patterns  # type: ignore[attr-defined]
    return Summary(
        total_files=len(files),
        source_files=len(source),
        analyzed_files=len(analyzed),
        total_loc=sum(f.metrics.loc for f in analyzed),
        code_lines=sum(f.metrics.code_lines for f in analyzed),
        modules=len(modules),
        classes=sum(1 for s in symbols if s.kind == "class"),
        functions=sum(1 for s in symbols if s.kind == "function"),
        methods=sum(1 for s in symbols if s.kind == "method"),
        variables=sum(1 for s in symbols if s.kind == "variable"),
        import_statements=sum(len(f.imports) for f in analyzed),
        external_dependencies=len(dependency_data.external),  # type: ignore[attr-defined]
        dependency_edges=dependency_data.file_graph.metrics.edge_count,  # type: ignore[attr-defined]
        symbol_edges=dependency_data.symbol_graph.metrics.edge_count,  # type: ignore[attr-defined]
        circular_dependencies=len(file_cycles),
        circular_files=dependency_data.file_graph.metrics.cycle_node_count,  # type: ignore[attr-defined]
        dead_code_candidates=dead_code.candidate_count,  # type: ignore[attr-defined]
        dead_code_by_tier={
            "likely": dead_code.counts.get("likely", 0),  # type: ignore[attr-defined]
            "possible": dead_code.counts.get("possible", 0),  # type: ignore[attr-defined]
            "review": dead_code.counts.get("review", 0),  # type: ignore[attr-defined]
        },
        languages=dict(sorted(languages.items(), key=lambda item: (-item[1], item[0]))),
        categories=dict(sorted(categories.items())),
        avg_complexity=float(complexity.metrics.get("mean_complexity", 0.0)),  # type: ignore[attr-defined]
        max_complexity=int(complexity.metrics.get("max_complexity", 0.0)),  # type: ignore[attr-defined]
        high_complexity_functions=int(complexity.metrics.get("high_complexity_count", 0.0)),  # type: ignore[attr-defined]
        documentation_coverage=doc_coverage,
        health_overall=float(health.overall),  # type: ignore[attr-defined]
        health_grade=health.grade,  # type: ignore[attr-defined]
        primary_architecture=architecture.primary_pattern,  # type: ignore[attr-defined]
        architecture_confidence=float(arch_patterns[0].confidence) if arch_patterns else 0.0,
        dna_fingerprint=dna.fingerprint,  # type: ignore[attr-defined]
    )
