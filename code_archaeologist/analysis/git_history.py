"""Architecture Time Machine: read-only analysis of Git history.

Reconstructs how the project structure changed over recent commits: file
additions/deletions, structural snapshots (source files, LOC, dependency edges,
circular dependency groups, top-level modules) and heuristic flags for
suspicious structural changes. Nothing is fetched from remotes and the working
tree is never modified.
"""

from __future__ import annotations

from datetime import timezone
from pathlib import Path
from typing import Any

import networkx as nx

from ..config import AnalysisConfig
from ..logging_utils import get_logger
from ..models import (
    CommitEntry,
    EvolutionPoint,
    FileInfo,
    GitEvolutionReport,
    SnapshotMetrics,
    StructuralFlag,
)
from ..parsers import parse_source
from ..scanner import PARSEABLE_LANGUAGES, _matches_pattern, classify_file
from .architecture import _module_of
from .dependencies import resolve_file_edges

logger = get_logger(__name__)

SOURCE_EXTENSIONS = (".py", ".pyi", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".go", ".rs", ".java")
SNAPSHOT_MAX_FILES = 800
SNAPSHOT_MAX_FILE_BYTES = 128 * 1024
SNAPSHOT_MAX_TOTAL_BYTES = 8 * 1024 * 1024
SEVERITY_ORDER = {"suspicious": 0, "warning": 1, "notice": 2, "info": 3}

NOTES = [
    "Only the most recent commits are inspected (git_max_commits in settings).",
    "Structural snapshots (source files, LOC, dependency edges, cycles, modules) are rebuilt from the Git tree "
    "for at most git_snapshot_commits commits; other commits show file-change data only.",
    "Module additions/removals and structural flags are measured between profiled snapshots.",
    "Rename detection follows Git's own rename detection; renamed files are reported as modified.",
    "Snapshots ignore files above 128 KB, more than 800 source files, or more than 8 MB of source per snapshot.",
    "Flags are heuristics to invite a closer look; they are not proof of a problem.",
]


def _is_source_path(path: str, exclude_patterns: list[str]) -> bool:
    if not path.endswith(SOURCE_EXTENSIONS):
        return False
    parts = tuple(path.split("/"))
    return not _matches_pattern(parts, parts[-1], exclude_patterns)


def _snapshot(commit: Any, config: AnalysisConfig) -> tuple[SnapshotMetrics | None, set[str]]:
    """Rebuild a lightweight structural snapshot for one commit."""
    try:
        files: list[FileInfo] = []
        total_bytes = 0
        for item in commit.tree.traverse():
            if item.type != "blob":
                continue
            path = item.path
            if not _is_source_path(path, config.exclude_patterns):
                continue
            size = item.size or 0
            category, language = classify_file(path, size)
            if category not in {"source", "test"} or language not in PARSEABLE_LANGUAGES:
                continue
            if size > SNAPSHOT_MAX_FILE_BYTES:
                continue
            if len(files) >= SNAPSHOT_MAX_FILES or total_bytes + size > SNAPSHOT_MAX_TOTAL_BYTES:
                break
            data = item.data_stream.read()
            total_bytes += len(data)
            text = data.decode("utf-8", errors="replace")
            parsed = parse_source(language, text, path)
            files.append(
                FileInfo(
                    path=path,
                    language=language,
                    category=category,
                    size_bytes=len(data),
                    imports=parsed.imports,
                    dynamic_refs=parsed.dynamic_refs,
                    metrics=parsed.metrics,
                    has_main_guard=parsed.has_main_guard,
                    parse_error=parsed.parse_error,
                )
            )
        modules = {_module_of(f.path) for f in files if _module_of(f.path) != "(root)"}
        if not files:
            return SnapshotMetrics(), modules
        edges, _ = resolve_file_edges(files)
        graph = nx.DiGraph()
        graph.add_nodes_from(f.path for f in files)
        pairs = {(e.source, e.target) for e in edges if e.source != e.target}
        graph.add_edges_from(pairs)
        cycles = sum(1 for comp in nx.strongly_connected_components(graph) if len(comp) > 1)
        snapshot = SnapshotMetrics(
            source_files=len(files),
            loc=sum(f.metrics.loc for f in files),
            edges=len(pairs),
            cycles=cycles,
            modules=len(modules),
        )
        return snapshot, modules
    except Exception as exc:  # pragma: no cover - defensive: git tree access can fail on odd repos
        logger.info("Git snapshot failed: %s", exc)
        return None, set()


def _diff_commit(commit: Any) -> tuple[list[str], list[str], list[str]]:
    """Return (added, deleted, modified) paths for a commit relative to its first parent."""
    added: list[str] = []
    deleted: list[str] = []
    modified: list[str] = []
    parents = commit.parents
    if not parents:
        for item in commit.tree.traverse():
            if item.type == "blob":
                added.append(item.path)
        return added, deleted, modified
    parent = parents[0]
    try:
        diffs = parent.diff(commit, find_renames=True)
    except Exception:
        diffs = parent.diff(commit)
    for diff in diffs:
        change = diff.change_type
        b_path = diff.b_path
        a_path = diff.a_path
        if change == "A":
            if b_path:
                added.append(b_path)
        elif change == "D":
            if a_path:
                deleted.append(a_path)
        else:
            if b_path:
                modified.append(b_path)
    return added, deleted, modified


def _to_utc(dt: Any) -> Any:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def analyze_git_history(root: Path, config: AnalysisConfig) -> GitEvolutionReport:
    """Analyze local Git history for architecture evolution. Never raises for non-Git paths."""
    try:
        from git import InvalidGitRepositoryError, NoSuchPathError, Repo
    except Exception as exc:  # pragma: no cover - optional dependency
        return GitEvolutionReport(available=False, reason=f"GitPython is not installed: {exc}")

    root = Path(root)
    try:
        repo = Repo(root, search_parent_directories=False)
    except (InvalidGitRepositoryError, NoSuchPathError):
        return GitEvolutionReport(available=False, reason="The analyzed directory is not a Git repository root.")
    except Exception as exc:
        return GitEvolutionReport(available=False, reason=f"Could not open Git repository: {exc}")

    try:
        if not repo.head.is_valid():
            return GitEvolutionReport(available=False, reason="Repository has no commits yet.")
        try:
            branch = repo.active_branch.name
        except TypeError:
            branch = "HEAD (detached)"
        head_commit = repo.head.commit
        commits = list(repo.iter_commits(head_commit, max_count=max(1, config.git_max_commits)))
    except Exception as exc:
        return GitEvolutionReport(available=False, reason=f"Could not read Git history: {exc}")

    entries: list[CommitEntry] = []
    for commit in commits:
        try:
            added, deleted, modified = _diff_commit(commit)
            try:
                totals = commit.stats.total
            except Exception:
                totals = {"files": 0, "insertions": 0, "deletions": 0}
            added_src = sorted({p for p in added if _is_source_path(p, config.exclude_patterns)})
            deleted_src = sorted({p for p in deleted if _is_source_path(p, config.exclude_patterns)})
            modified_src = sorted({p for p in modified if _is_source_path(p, config.exclude_patterns)})
            message = (commit.message or "").strip()
            if len(message) > 600:
                message = message[:600] + "..."
            entries.append(
                CommitEntry(
                    hash=commit.hexsha,
                    short_hash=commit.hexsha[:7],
                    author=str(commit.author.name or commit.author.email or ""),
                    date=_to_utc(commit.authored_datetime),
                    message=message,
                    files_changed=int(totals.get("files", 0)),
                    insertions=int(totals.get("insertions", 0)),
                    deletions=int(totals.get("deletions", 0)),
                    source_files_added=added_src,
                    source_files_deleted=deleted_src,
                    source_files_modified=modified_src,
                )
            )
        except Exception as exc:  # pragma: no cover - defensive
            logger.info("Skipping commit %s: %s", getattr(commit, "hexsha", "?"), exc)

    if not entries:
        return GitEvolutionReport(available=False, reason="No commits could be read from the repository.")

    # ---- pick commits to profile (evenly spaced, newest & oldest included) ---- #
    with_source_changes = [
        index for index, entry in enumerate(entries)
        if entry.source_files_added or entry.source_files_deleted or entry.source_files_modified
    ]
    profile_count = max(1, config.git_snapshot_commits)
    selected: list[int] = []
    if len(with_source_changes) <= profile_count:
        selected = list(with_source_changes)
    else:
        last = len(with_source_changes) - 1
        positions = sorted({round(i * last / (profile_count - 1)) for i in range(profile_count)}) if profile_count > 1 else [last]
        selected = [with_source_changes[p] for p in positions]

    # chronological order: oldest first (largest index in the newest-first list)
    chronological = sorted(set(selected), reverse=True)
    prev_snapshot: SnapshotMetrics | None = None
    prev_modules: set[str] | None = None
    series_points: list[EvolutionPoint] = []

    for index in chronological:
        entry = entries[index]
        snapshot, modules = _snapshot(commits[index], config)
        flags: list[StructuralFlag] = []
        short = entry.short_hash
        if snapshot is not None:
            entry.metrics = snapshot
            if prev_snapshot is not None:
                entry.metric_deltas = {
                    "source_files": float(snapshot.source_files - prev_snapshot.source_files),
                    "loc": float(snapshot.loc - prev_snapshot.loc),
                    "edges": float(snapshot.edges - prev_snapshot.edges),
                    "cycles": float(snapshot.cycles - prev_snapshot.cycles),
                    "modules": float(snapshot.modules - prev_snapshot.modules),
                }
                if snapshot.cycles > prev_snapshot.cycles:
                    severity = "suspicious" if prev_snapshot.cycles == 0 else "warning"
                    flags.append(
                        StructuralFlag(
                            severity=severity, code="cycle_introduced", commit=short,
                            message=f"Circular dependency groups increased from {prev_snapshot.cycles} to {snapshot.cycles} (commit {short})",
                        )
                    )
                if prev_snapshot.source_files > 0 and len(entry.source_files_deleted) >= 3 and len(entry.source_files_deleted) > 0.3 * prev_snapshot.source_files:
                    share = 100.0 * len(entry.source_files_deleted) / prev_snapshot.source_files
                    flags.append(
                        StructuralFlag(
                            severity="warning", code="mass_deletion", commit=short,
                            message=f"{len(entry.source_files_deleted)} source files deleted in one commit (~{share:.0f}% of {prev_snapshot.source_files} source files) (commit {short})",
                        )
                    )
                if prev_snapshot.loc > 0 and (prev_snapshot.loc - snapshot.loc) / prev_snapshot.loc > 0.25 and snapshot.source_files >= 3:
                    drop = 100.0 * (prev_snapshot.loc - snapshot.loc) / prev_snapshot.loc
                    flags.append(
                        StructuralFlag(
                            severity="notice", code="structure_shrink", commit=short,
                            message=f"Total LOC dropped {drop:.0f}% ({prev_snapshot.loc} to {snapshot.loc}) (commit {short})",
                        )
                    )
                if prev_snapshot.edges > 0 and snapshot.edges > prev_snapshot.edges * 1.25 and snapshot.edges - prev_snapshot.edges >= 5:
                    flags.append(
                        StructuralFlag(
                            severity="notice", code="dependency_spike", commit=short,
                            message=f"File dependency edges jumped from {prev_snapshot.edges} to {snapshot.edges} (commit {short})",
                        )
                    )
                if prev_snapshot.edges > 0 and snapshot.edges < prev_snapshot.edges * 0.75 and prev_snapshot.edges - snapshot.edges >= 5:
                    flags.append(
                        StructuralFlag(
                            severity="notice", code="dependency_drop", commit=short,
                            message=f"File dependency edges fell from {prev_snapshot.edges} to {snapshot.edges} (commit {short})",
                        )
                    )
            if prev_modules is not None:
                added_modules = sorted(modules - prev_modules)
                removed_modules = sorted(prev_modules - modules)
                entry.modules_added = added_modules
                entry.modules_deleted = removed_modules
                if added_modules:
                    flags.append(
                        StructuralFlag(
                            severity="info", code="module_added", commit=short,
                            message=f"New top-level module(s): {', '.join(added_modules)} (commit {short})",
                        )
                    )
                if removed_modules:
                    flags.append(
                        StructuralFlag(
                            severity="warning", code="module_removed", commit=short,
                            message=f"Top-level module(s) no longer present: {', '.join(removed_modules)} (commit {short})",
                        )
                    )
            entry.structural_flags = flags
            series_points.append(
                EvolutionPoint(
                    commit=entry.hash, short_hash=short, date=entry.date,
                    source_files=snapshot.source_files, loc=snapshot.loc, edges=snapshot.edges,
                    cycles=snapshot.cycles, modules=snapshot.modules,
                )
            )
            prev_snapshot = snapshot
            prev_modules = modules

    all_flags: list[StructuralFlag] = []
    for entry in entries:
        all_flags.extend(entry.structural_flags)
    all_flags.sort(key=lambda flag: (SEVERITY_ORDER.get(flag.severity, 9), flag.code))

    notes = list(NOTES) + [
        f"Profiled {len(series_points)} of {len(entries)} inspected commits structurally; "
        f"{len(with_source_changes)} commit(s) touched source files."
    ]
    logger.info("Git archaeology: %d commits, %d snapshots, %d flags", len(entries), len(series_points), len(all_flags))
    return GitEvolutionReport(
        available=True,
        reason=None,
        head=head_commit.hexsha,
        branch=branch,
        analyzed_commits=len(entries),
        commits=entries,
        series=series_points,
        flags=all_flags[:30],
        notes=notes,
    )
