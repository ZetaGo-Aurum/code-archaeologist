"""Command line interface for Code Archaeologist."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

from . import TOOL_NAME, __version__
from .analysis.pipeline import AnalysisCancelled, AnalysisPipeline
from .config import AnalysisConfig, SettingsStore, get_data_dir
from .exporters import (
    export_architecture_markdown,
    export_csv,
    export_docs_html,
    export_docs_markdown,
    export_graph,
    export_html_report,
    export_json_text,
    export_markdown_report,
)
from .logging_utils import configure_logging, get_logger
from .models import AnalysisResult
from .scanner import scan_project
from .storage.db import Database

logger = get_logger(__name__)

EXPORT_FILES = {
    "json": ("analysis.json", lambda r: export_json_text(r), "application/json"),
    "markdown": ("report.md", lambda r: export_markdown_report(r), "text/markdown"),
    "html": ("report.html", lambda r: export_html_report(r), "text/html"),
    "csv": ("metrics.csv", lambda r: export_csv(r, "files"), "text/csv"),
    "symbols-csv": ("symbols.csv", lambda r: export_csv(r, "symbols"), "text/csv"),
    "deadcode-csv": ("deadcode.csv", lambda r: export_csv(r, "deadcode"), "text/csv"),
    "complexity-csv": ("complexity.csv", lambda r: export_csv(r, "complexity"), "text/csv"),
    "docs-markdown": ("documentation.md", lambda r: export_docs_markdown(r), "text/markdown"),
    "docs-html": ("documentation.html", lambda r: export_docs_html(r), "text/html"),
    "architecture-markdown": ("architecture.md", lambda r: export_architecture_markdown(r), "text/markdown"),
    "graph": ("graph.json", lambda r: json.dumps(export_graph(r, level="file"), indent=2), "application/json"),
}
DEFAULT_EXPORTS = ["json", "markdown", "html", "csv", "docs-markdown", "docs-html", "architecture-markdown", "graph"]


def _print_summary(result: AnalysisResult) -> None:
    s = result.summary
    print(f"\n{TOOL_NAME} v{result.tool_version}, analysis {result.analysis_id}")
    print(f"Project : {result.project_name} ({result.project_path})")
    print(f"Duration: {result.duration_seconds:.2f}s    DNA: {result.dna.fingerprint}")
    print("-" * 62)
    print(f"Files               : {s.total_files} total, {s.source_files} source/test, {s.analyzed_files} parsed")
    print(f"Lines of code       : {s.total_loc}")
    print(f"Symbols             : {s.classes} classes, {s.functions} functions, {s.methods} methods")
    print(f"Dependencies        : {s.dependency_edges} file edges, {s.symbol_edges} symbol edges, {s.external_dependencies} external")
    print(f"Circular groups     : {s.circular_dependencies} (files involved: {s.circular_files})")
    print(f"Dead code candidates: {s.dead_code_candidates} (likely {s.dead_code_by_tier.get('likely', 0)}, possible {s.dead_code_by_tier.get('possible', 0)})")
    print(f"Complexity          : avg {s.avg_complexity:.2f}, max {s.max_complexity}, high (>10) {s.high_complexity_functions}")
    print(f"Architecture        : {s.primary_architecture} (heuristic confidence {s.architecture_confidence:.2f})")
    print(f"Health (heuristic)  : {s.health_overall:.1f}/100 ({s.health_grade})")
    if result.warnings:
        print("-" * 62)
        for warning in result.warnings[:5]:
            print(f"Warning: {warning}")
        if len(result.warnings) > 5:
            print(f"...and {len(result.warnings) - 5} more warning(s)")
    print()


def _build_config(args: argparse.Namespace, settings_store: SettingsStore) -> AnalysisConfig:
    config = settings_store.load().to_analysis_config()
    updates: dict = {}
    if getattr(args, "no_git", False):
        updates["compute_git"] = False
    if getattr(args, "no_cache", False):
        updates["use_cache"] = False
    if getattr(args, "exclude", None):
        updates["exclude_patterns"] = list(config.exclude_patterns) + list(args.exclude)
    if getattr(args, "max_files", None):
        updates["max_files"] = args.max_files
    if getattr(args, "dead_code_threshold", None) is not None:
        updates["dead_code_threshold"] = args.dead_code_threshold
    if getattr(args, "workers", None) is not None:
        updates["workers"] = args.workers
    return config.model_copy(update=updates) if updates else config


def _cmd_analyze(args: argparse.Namespace) -> int:
    data_dir = Path(args.data_dir) if args.data_dir else get_data_dir()
    db = Database(data_dir)
    settings_store = SettingsStore(data_dir)
    config = _build_config(args, settings_store)
    target = Path(args.path).expanduser()
    if not target.exists():
        print(f"error: path does not exist: {target}", file=sys.stderr)
        return 2
    if not target.is_dir():
        print(f"error: path is not a directory: {target}", file=sys.stderr)
        return 2

    project_id = db.get_or_create_project(str(target.resolve()), args.name)
    pipeline = AnalysisPipeline(target, config, database=db)

    def progress(percent: float, stage: str, message: str) -> None:
        if not args.quiet:
            print(f"\r[{percent:5.1f}%] {stage:<13} {message[:70]:<70}", end="", file=sys.stderr, flush=True)

    try:
        result = pipeline.run(progress=None if args.quiet else progress)
    except AnalysisCancelled:
        print("\nCancelled.", file=sys.stderr)
        return 130
    except KeyboardInterrupt:  # pragma: no cover - interactive
        print("\nInterrupted.", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"\nerror: analysis failed: {exc}", file=sys.stderr)
        return 1
    if not args.quiet:
        print("\r" + " " * 100 + "\r", end="", file=sys.stderr)
    db.save_analysis(project_id, result)
    _print_summary(result)

    out_dir = Path(args.out_dir).expanduser() if args.out_dir else None
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        formats = args.export or DEFAULT_EXPORTS
        for fmt in formats:
            if fmt not in EXPORT_FILES:
                print(f"warning: unknown export format '{fmt}' skipped", file=sys.stderr)
                continue
            filename, builder, _ = EXPORT_FILES[fmt]
            path = out_dir / filename
            path.write_text(builder(result), encoding="utf-8")
            print(f"Exported {fmt:<22} -> {path}")
    print(f"Stored in database: {data_dir / 'archaeologist.db'} (project id {project_id})")
    return 0


def _cmd_scan(args: argparse.Namespace) -> int:
    config = SettingsStore(Path(args.data_dir) if args.data_dir else get_data_dir()).load().to_analysis_config()
    if args.exclude:
        config = config.model_copy(update={"exclude_patterns": list(config.exclude_patterns) + list(args.exclude)})
    try:
        scan = scan_project(Path(args.path).expanduser(), config)
    except (FileNotFoundError, NotADirectoryError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    categories: dict[str, int] = {}
    languages: dict[str, int] = {}
    for file in scan.files:
        categories[file.category] = categories.get(file.category, 0) + 1
        languages[file.language] = languages.get(file.language, 0) + 1
    if args.json:
        payload = {
            "root": str(scan.root),
            "stats": scan.stats.model_dump(),
            "categories": dict(sorted(categories.items())),
            "languages": dict(sorted(languages.items(), key=lambda kv: -kv[1])),
            "warnings": scan.warnings,
            "files": [{"path": f.rel_path, "category": f.category, "language": f.language, "size_bytes": f.size_bytes} for f in scan.files],
        }
        print(json.dumps(payload, indent=2))
        return 0
    print(f"Scanned {scan.root}")
    print(f"Files: {scan.stats.files_found}   directories: {scan.stats.directories_visited}   excluded entries: {scan.stats.excluded_entries}")
    print(f"Skipped: {scan.stats.skipped_large} large, {scan.stats.skipped_binary} binary, {scan.stats.skipped_symlink} symlinks, {scan.stats.skipped_unreadable} unreadable")
    print("Categories : " + ", ".join(f"{k}={v}" for k, v in sorted(categories.items())))
    print("Languages  : " + ", ".join(f"{k}={v}" for k, v in sorted(languages.items(), key=lambda kv: -kv[1])[:12]))
    for warning in scan.warnings:
        print(f"Warning: {warning}")
    return 0


def is_termux() -> bool:
    """True when running inside Termux on Android."""
    prefix = os.environ.get("PREFIX", "")
    return bool(os.environ.get("TERMUX_VERSION")) or "com.termux" in prefix


def open_browser(url: str) -> None:
    """Open the dashboard. Termux uses termux-open-url (Termux:API not required)."""
    if is_termux():
        opener = shutil.which("termux-open-url") or shutil.which("xdg-open")
        if opener:
            try:
                subprocess.Popen([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603
                return
            except OSError:  # pragma: no cover - device specific
                pass
    try:
        webbrowser.open(url)
    except Exception:  # pragma: no cover - headless environments
        pass


def _cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from .api.app import create_app

    if args.data_dir:
        app = create_app(data_dir=args.data_dir)
    else:
        app = create_app()
    host, port = args.host, args.port
    url_host = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
    url = f"http://{url_host}:{port}"
    print(f"{TOOL_NAME} v{__version__}, local server")
    print(f"Dashboard: {url}")
    print(f"API docs : {url}/api/docs")
    print(f"Data dir : {app.state.data_dir}")
    if host not in {"127.0.0.1", "localhost", "::1"}:
        print("WARNING: you are binding to a non-loopback address. The API has no authentication; use it only on trusted networks.")
    if is_termux():
        print("Termux   : open the dashboard URL in any Android browser on this device.")
    if args.open and not args.no_browser:
        open_browser(url)
    uvicorn.run(app, host=host, port=port, log_level=args.log_level, access_log=False)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="archaeologist",
        description=f"{TOOL_NAME} v{__version__}: codebase archaeology and architecture intelligence platform (local-first, read-only).",
    )
    parser.add_argument("--version", action="version", version=f"{TOOL_NAME} {__version__}")
    parser.add_argument("--verbose", action="store_true", help="enable debug logging")
    sub = parser.add_subparsers(dest="command", required=True)

    p_analyze = sub.add_parser("analyze", help="analyze a project and (optionally) export reports")
    p_analyze.add_argument("path", help="project directory to analyze")
    p_analyze.add_argument("--name", default=None, help="display name for the project")
    p_analyze.add_argument("--out-dir", default=None, help="directory to write report exports into")
    p_analyze.add_argument("--export", nargs="+", choices=sorted(EXPORT_FILES), default=None, help="export formats (default: all)")
    p_analyze.add_argument("--exclude", action="append", default=None, help="extra exclude pattern (repeatable)")
    p_analyze.add_argument("--no-git", action="store_true", help="skip Git history analysis")
    p_analyze.add_argument("--no-cache", action="store_true", help="disable the parse cache")
    p_analyze.add_argument("--max-files", type=int, default=None, help="maximum number of files to scan")
    p_analyze.add_argument("--dead-code-threshold", type=float, default=None, help="dead code confidence threshold (0-1)")
    p_analyze.add_argument("--workers", type=int, default=None, help="parser worker threads (0 = auto)")
    p_analyze.add_argument("--data-dir", default=None, help="directory for the SQLite database and settings")
    p_analyze.add_argument("--quiet", action="store_true", help="suppress progress output")
    p_analyze.set_defaults(func=_cmd_analyze)

    p_scan = sub.add_parser("scan", help="quick structural scan (no parsing)")
    p_scan.add_argument("path", help="project directory to scan")
    p_scan.add_argument("--exclude", action="append", default=None, help="extra exclude pattern (repeatable)")
    p_scan.add_argument("--json", action="store_true", help="print machine-readable JSON")
    p_scan.add_argument("--data-dir", default=None, help="directory for settings")
    p_scan.set_defaults(func=_cmd_scan)

    p_serve = sub.add_parser("serve", help="start the local web dashboard and REST API")
    p_serve.add_argument("--host", default="127.0.0.1", help="bind address (default 127.0.0.1, local only)")
    p_serve.add_argument("--port", type=int, default=8765, help="port (default 8765)")
    p_serve.add_argument("--data-dir", default=None, help="directory for the SQLite database and settings")
    p_serve.add_argument("--open", action="store_true", help="open the dashboard in the default browser")
    p_serve.add_argument("--no-browser", action="store_true", help="never open a browser")
    p_serve.add_argument("--log-level", default="info", choices=["critical", "error", "warning", "info", "debug"])
    p_serve.set_defaults(func=_cmd_serve)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    configure_logging("DEBUG" if getattr(args, "verbose", False) else "INFO")
    try:
        return int(args.func(args))
    except KeyboardInterrupt:  # pragma: no cover - interactive
        print("\nInterrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
