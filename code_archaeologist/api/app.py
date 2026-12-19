"""FastAPI application: REST API + static web dashboard.

Local-first and read-only: the API never writes to analyzed projects, never
executes scanned code, and serves file content only through path-traversal
protected routes.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .. import TOOL_NAME, __version__
from ..analysis.pipeline import AnalysisPipeline
from ..config import AppSettings, SettingsStore, get_data_dir
from ..exporters import (
    build_impact,
    compare_results,
    export_architecture_markdown,
    export_csv,
    export_docs_html,
    export_docs_markdown,
    export_graph,
    export_html_report,
    export_json_text,
    export_markdown_report,
)
from ..logging_utils import configure_logging, get_logger
from ..models import AnalysisResult, DnaComparison, ImpactReport
from ..storage.db import Database
from .jobs import JobManager

logger = get_logger(__name__)

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
MAX_SOURCE_VIEW_BYTES = 512 * 1024
SECTION_NAMES = {
    "summary", "architecture", "deadcode", "complexity", "dna", "health", "git",
    "dead_code", "dependencies", "documentation", "warnings",
}


# --------------------------------------------------------------------------- #
# Request models
# --------------------------------------------------------------------------- #


class ProjectCreate(BaseModel):
    path: str = Field(min_length=1, max_length=1000)
    name: str | None = Field(default=None, max_length=200)


class AnalyzeRequest(BaseModel):
    compute_git: bool | None = None
    use_cache: bool | None = None
    dead_code_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    exclude_patterns: list[str] | None = Field(default=None, max_length=500)
    max_files: int | None = Field(default=None, ge=1, le=200000)
    max_file_size_kb: int | None = Field(default=None, ge=1, le=20480)
    git_max_commits: int | None = Field(default=None, ge=1, le=500)
    git_snapshot_commits: int | None = Field(default=None, ge=1, le=60)
    graph_max_nodes: int | None = Field(default=None, ge=10, le=3000)


class ImpactRequest(BaseModel):
    files: list[str] = Field(min_length=1, max_length=200)
    max_depth: int = Field(default=5, ge=1, le=8)


class DnaCompareRequest(BaseModel):
    analysis_a: str = Field(min_length=1, max_length=64)
    analysis_b: str = Field(min_length=1, max_length=64)


# --------------------------------------------------------------------------- #
# Security helpers
# --------------------------------------------------------------------------- #


def _validate_project_path(raw: str) -> Path:
    if not raw or "\x00" in raw or len(raw) > 1000:
        raise HTTPException(status_code=400, detail="Invalid project path.")
    path = Path(raw).expanduser()
    try:
        resolved = path.resolve(strict=True)
    except (OSError, RuntimeError):
        raise HTTPException(status_code=400, detail="Project path does not exist or cannot be resolved.")
    if not resolved.is_dir():
        raise HTTPException(status_code=400, detail="Project path is not a directory.")
    # Refuse obvious non-project locations to avoid accidental huge scans.
    forbidden: list[Path] = [Path(resolved.anchor), Path.home().resolve()]
    if os.name == "nt":
        for env_name in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)"):
            value = os.environ.get(env_name)
            if value:
                forbidden.append(Path(value).resolve())
    if resolved in forbidden:
        raise HTTPException(
            status_code=400,
            detail="Refusing to analyze a filesystem root, the user's home directory, or a system directory. Select a project folder.",
        )
    return resolved


def _safe_subpath(root: Path, relative: str) -> Path:
    """Resolve a project-relative path safely inside ``root`` (rejects traversal and symlink escapes)."""
    if not relative or "\x00" in relative or len(relative) > 2000:
        raise HTTPException(status_code=400, detail="Invalid file path.")
    value = relative.replace("\\", "/")
    if value.startswith("/") or (len(value) > 1 and value[1] == ":"):
        raise HTTPException(status_code=400, detail="Absolute paths are not allowed. Use a project-relative path.")
    parts = [part for part in value.split("/") if part not in {"", "."}]
    if not parts or any(part == ".." for part in parts):
        raise HTTPException(status_code=400, detail="Path traversal is not allowed.")
    try:
        candidate = (root / "/".join(parts)).resolve(strict=True)
    except (OSError, RuntimeError):
        raise HTTPException(status_code=404, detail="File not found in project.")
    try:
        candidate.relative_to(root)
    except ValueError:
        raise HTTPException(status_code=400, detail="Resolved path escapes the project root.")
    if not candidate.is_file():
        raise HTTPException(status_code=404, detail="Not a file.")
    return candidate


def _media_type(fmt: str) -> tuple[str, str]:
    mapping = {
        "json": ("application/json", "json"),
        "csv": ("text/csv; charset=utf-8", "csv"),
        "symbols-csv": ("text/csv; charset=utf-8", "symbols.csv"),
        "deadcode-csv": ("text/csv; charset=utf-8", "deadcode.csv"),
        "complexity-csv": ("text/csv; charset=utf-8", "complexity.csv"),
        "markdown": ("text/markdown; charset=utf-8", "report.md"),
        "html": ("text/html; charset=utf-8", "report.html"),
        "docs-markdown": ("text/markdown; charset=utf-8", "docs.md"),
        "docs-html": ("text/html; charset=utf-8", "docs.html"),
        "architecture-markdown": ("text/markdown; charset=utf-8", "architecture.md"),
        "graph": ("application/json", "graph.json"),
    }
    return mapping[fmt]


# --------------------------------------------------------------------------- #
# App factory
# --------------------------------------------------------------------------- #


def create_app(data_dir: str | Path | None = None, database: Database | None = None) -> FastAPI:
    """Create the FastAPI app. Pass ``data_dir`` or ``database`` for tests/custom deployments."""
    configure_logging()
    resolved_data_dir = Path(data_dir) if data_dir else get_data_dir()
    db = database or Database(resolved_data_dir)
    settings_store = SettingsStore(resolved_data_dir)
    jobs = JobManager()

    app = FastAPI(
        title=TOOL_NAME,
        version=__version__,
        description="Local-first codebase archaeology and architecture intelligence platform.",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.db = db
    app.state.settings_store = settings_store
    app.state.jobs = jobs
    app.state.data_dir = resolved_data_dir

    @app.middleware("http")
    async def security_headers(request: Request, call_next: Any) -> Response:
        response: Response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'self'",
        )
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    if (WEB_DIR / "static").is_dir():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR / "static")), name="static")

    # -- helpers -------------------------------------------------------------- #

    def require_project(project_id: int) -> dict[str, Any]:
        project = db.get_project(project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found.")
        return project

    def require_latest(project_id: int) -> tuple[dict[str, Any], AnalysisResult]:
        project = require_project(project_id)
        result = db.get_latest_analysis(project_id)
        if result is None:
            raise HTTPException(status_code=404, detail="This project has not been analyzed yet.")
        return project, result

    # -- pages ---------------------------------------------------------------- #

    @app.get("/", include_in_schema=False)
    def index() -> Response:
        index_file = WEB_DIR / "index.html"
        if not index_file.exists():  # pragma: no cover - packaged app always has it
            return JSONResponse({"tool": TOOL_NAME, "version": __version__, "docs": "/api/docs"})
        return FileResponse(str(index_file), media_type="text/html; charset=utf-8")

    # -- system --------------------------------------------------------------- #

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "tool": TOOL_NAME,
            "version": __version__,
            "data_dir": str(resolved_data_dir),
            "local_only": True,
            "external_calls": "none",
            "ai_integration": "not included",
        }

    @app.get("/api/jobs")
    def list_jobs() -> dict[str, Any]:
        return {"jobs": jobs.list()}

    # -- projects ------------------------------------------------------------- #

    @app.get("/api/projects")
    def list_projects() -> dict[str, Any]:
        return {"projects": db.list_projects()}

    @app.post("/api/projects", status_code=201)
    def create_project(payload: ProjectCreate) -> dict[str, Any]:
        path = _validate_project_path(payload.path)
        project_id = db.get_or_create_project(str(path), payload.name)
        project = db.get_project(project_id)
        assert project is not None
        return project

    @app.get("/api/projects/{project_id}")
    def get_project(project_id: int) -> dict[str, Any]:
        return require_project(project_id)

    @app.delete("/api/projects/{project_id}")
    def delete_project(project_id: int) -> dict[str, Any]:
        require_project(project_id)
        active = jobs.active_for_project(project_id)
        if active is not None:
            raise HTTPException(status_code=409, detail="A job is still running for this project. Cancel it first.")
        if not db.delete_project(project_id):
            raise HTTPException(status_code=404, detail="Project not found.")
        return {"deleted": True, "note": "Only the database record and stored analyses were removed. Project files were not touched."}

    @app.get("/api/projects/{project_id}/analyses")
    def list_analyses(project_id: int) -> dict[str, Any]:
        require_project(project_id)
        return {"analyses": db.list_analyses(project_id)}

    # -- analysis jobs -------------------------------------------------------- #

    @app.post("/api/projects/{project_id}/analyze", status_code=202)
    def start_analysis(project_id: int, payload: AnalyzeRequest | None = None) -> dict[str, Any]:
        project = require_project(project_id)
        active = jobs.active_for_project(project_id)
        if active is not None:
            return {"job": active.to_dict(), "created": False}

        settings = settings_store.load()
        config_data = settings.to_analysis_config().model_dump()
        overrides = payload.model_dump(exclude_none=True) if payload is not None else {}
        if overrides:
            try:
                from ..config import AnalysisConfig

                config = AnalysisConfig.model_validate({**config_data, **overrides})
            except Exception as exc:
                raise HTTPException(status_code=422, detail=f"Invalid analysis options: {exc}") from exc
        else:
            from ..config import AnalysisConfig

            config = AnalysisConfig.model_validate(config_data)
        project_path = Path(project["path"])

        def runner(job: Any, cancel_event: Any, progress: Any) -> str:
            pipeline = AnalysisPipeline(project_path, config, database=db)
            result = pipeline.run(progress=progress, cancel_event=cancel_event)
            db.save_analysis(project_id, result)
            return result.analysis_id

        job, created = jobs.submit(project_id, runner)
        return {"job": job.to_dict(), "created": created}

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str) -> dict[str, Any]:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        return job.to_dict()

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str) -> dict[str, Any]:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        cancelled = jobs.cancel(job_id)
        return {"cancelled": cancelled, "job": job.to_dict()}

    # -- analysis results ----------------------------------------------------- #

    @app.get("/api/projects/{project_id}/analysis", response_model=AnalysisResult)
    def latest_analysis(project_id: int) -> AnalysisResult:
        _, result = require_latest(project_id)
        return result

    @app.get("/api/projects/{project_id}/analyses/{analysis_id}", response_model=AnalysisResult)
    def get_analysis(project_id: int, analysis_id: str) -> AnalysisResult:
        require_project(project_id)
        result = db.get_analysis(analysis_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Analysis not found.")
        # The project id embedded in the analysis id check keeps analyses scoped to their project
        with db.session() as session:
            from sqlalchemy import select

            from ..storage.db import Analysis

            row = session.get(Analysis, analysis_id)
            if row is None or row.project_id != project_id:
                raise HTTPException(status_code=404, detail="Analysis not found for this project.")
        return result

    @app.get("/api/projects/{project_id}/section/{name}")
    def analysis_section(project_id: int, name: str) -> dict[str, Any]:
        if name not in SECTION_NAMES:
            raise HTTPException(status_code=404, detail=f"Unknown section. Valid: {', '.join(sorted(SECTION_NAMES))}")
        _, result = require_latest(project_id)
        mapping: dict[str, Any] = {
            "summary": result.summary.model_dump(mode="json"),
            "architecture": result.architecture.model_dump(mode="json"),
            "deadcode": result.dead_code.model_dump(mode="json"),
            "dead_code": result.dead_code.model_dump(mode="json"),
            "complexity": result.complexity.model_dump(mode="json"),
            "dna": result.dna.model_dump(mode="json"),
            "health": result.health.model_dump(mode="json"),
            "git": result.git_info.model_dump(mode="json") if result.git_info else {"available": False, "reason": "not analyzed"},
            "dependencies": result.dependencies.model_dump(mode="json"),
            "documentation": {"markdown": export_docs_markdown(result)},
            "warnings": {"warnings": result.warnings},
        }
        return {"section": name, "analysis_id": result.analysis_id, "data": mapping[name]}

    @app.get("/api/projects/{project_id}/graph")
    def graph(
        project_id: int,
        level: Literal["file", "symbol"] = "file",
        max_nodes: int = Query(default=300, ge=10, le=3000),
        cluster: Literal["none", "auto", "module"] = "auto",
        only_cycles: bool = False,
    ) -> dict[str, Any]:
        _, result = require_latest(project_id)
        return export_graph(result, level=level, max_nodes=max_nodes, cluster=cluster, only_cycles=only_cycles)

    @app.get("/api/projects/{project_id}/file")
    def file_detail(project_id: int, path: str = Query(min_length=1, max_length=2000)) -> dict[str, Any]:
        project = require_project(project_id)
        root = Path(project["path"]).resolve()
        candidate = _safe_subpath(root, path)
        relative = candidate.relative_to(root).as_posix()
        _, result = require_latest(project_id)

        info = next((f for f in result.files if f.path == relative), None)
        symbols = [s.model_dump(mode="json") for s in result.symbols if s.file == relative]
        outgoing = [e.model_dump(mode="json") for e in result.dependencies.file_graph.edges if e.source == relative]
        incoming = [e.model_dump(mode="json") for e in result.dependencies.file_graph.edges if e.target == relative]

        content: str | None = None
        truncated = False
        size = candidate.stat().st_size
        if size <= MAX_SOURCE_VIEW_BYTES:
            raw = candidate.read_bytes()
            if b"\x00" in raw[:8192]:
                content = None
            else:
                content = raw.decode("utf-8", errors="replace")
        else:
            truncated = True
        return {
            "path": relative,
            "name": candidate.name,
            "size_bytes": size,
            "content": content,
            "truncated": truncated,
            "binary": content is None and not truncated,
            "info": info.model_dump(mode="json") if info else None,
            "symbols": symbols,
            "imports": [i.model_dump(mode="json") for i in info.imports] if info else [],
            "dependencies": {"outgoing": outgoing, "incoming": incoming},
            "analysis_id": result.analysis_id,
        }

    @app.get("/api/projects/{project_id}/search")
    def search(
        project_id: int,
        q: str = Query(min_length=1, max_length=120),
        kind: str | None = Query(default=None, max_length=20),
        limit: int = Query(default=60, ge=1, le=500),
    ) -> dict[str, Any]:
        _, result = require_latest(project_id)
        needle = q.strip().lower()
        symbols = []
        for symbol in result.symbols:
            if kind and symbol.kind != kind:
                continue
            if needle in symbol.name.lower() or needle in symbol.qualname.lower():
                symbols.append(
                    {
                        "id": symbol.id, "name": symbol.name, "qualname": symbol.qualname, "kind": symbol.kind,
                        "file": symbol.file, "line": symbol.start_line, "complexity": symbol.complexity,
                    }
                )
            if len(symbols) >= limit:
                break
        files = [
            {"path": f.path, "language": f.language, "category": f.category, "loc": f.metrics.loc}
            for f in result.files
            if needle in f.path.lower()
        ][:limit]
        return {"query": q, "symbols": symbols, "files": files}

    @app.post("/api/projects/{project_id}/impact", response_model=ImpactReport)
    def impact(project_id: int, payload: ImpactRequest) -> ImpactReport:
        _, result = require_latest(project_id)
        return build_impact(result, payload.files, max_depth=payload.max_depth)

    @app.post("/api/dna/compare", response_model=DnaComparison)
    def dna_compare(payload: DnaCompareRequest) -> DnaComparison:
        a = db.get_analysis(payload.analysis_a)
        b = db.get_analysis(payload.analysis_b)
        if a is None or b is None:
            raise HTTPException(status_code=404, detail="One or both analyses were not found.")
        return compare_results(a, b)

    # -- exports -------------------------------------------------------------- #

    @app.get("/api/projects/{project_id}/export")
    def export(
        project_id: int,
        format: Literal[
            "json", "csv", "symbols-csv", "deadcode-csv", "complexity-csv", "markdown", "html", "docs-markdown",
            "docs-html", "architecture-markdown", "graph",
        ] = "json",
        level: Literal["file", "symbol"] = "file",
        max_nodes: int = Query(default=300, ge=10, le=3000),
        cluster: Literal["none", "auto", "module"] = "auto",
        analysis_id: str | None = Query(default=None, max_length=64),
    ) -> Response:
        project = require_project(project_id)
        result: AnalysisResult | None
        if analysis_id:
            result = db.get_analysis(analysis_id)
        else:
            result = db.get_latest_analysis(project_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Analysis not found.")
        import json as _json

        if format == "json":
            content = export_json_text(result)
        elif format == "csv":
            content = export_csv(result, "files")
        elif format == "symbols-csv":
            content = export_csv(result, "symbols")
        elif format == "deadcode-csv":
            content = export_csv(result, "deadcode")
        elif format == "complexity-csv":
            content = export_csv(result, "complexity")
        elif format == "markdown":
            content = export_markdown_report(result)
        elif format == "html":
            content = export_html_report(result)
        elif format == "docs-markdown":
            content = export_docs_markdown(result)
        elif format == "docs-html":
            content = export_docs_html(result)
        elif format == "architecture-markdown":
            content = export_architecture_markdown(result)
        else:  # graph
            content = _json.dumps(export_graph(result, level=level, max_nodes=max_nodes, cluster=cluster), indent=2)
        media_type, extension = _media_type(format)
        safe_name = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in result.project_name).strip("-") or "project"
        filename = f"{safe_name}-{result.analysis_id[:8]}-{extension}"
        return Response(
            content=content,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    # -- settings ------------------------------------------------------------- #

    @app.get("/api/settings", response_model=AppSettings)
    def get_settings() -> AppSettings:
        return settings_store.load()

    @app.put("/api/settings", response_model=AppSettings)
    def put_settings(settings: AppSettings) -> AppSettings:
        return settings_store.save(settings)

    @app.post("/api/settings/reset", response_model=AppSettings)
    def reset_settings() -> AppSettings:
        return settings_store.reset()

    @app.post("/api/cache/clear")
    def clear_cache() -> dict[str, Any]:
        cleared = db.cache_clear()
        return {"cleared": cleared}

    @app.get("/api/cache")
    def cache_info() -> dict[str, Any]:
        return db.cache_stats()

    @app.exception_handler(Exception)
    async def unhandled_exception(request: Request, exc: Exception) -> JSONResponse:  # pragma: no cover - fallback
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": f"Internal server error: {exc.__class__.__name__}"})

    return app


def get_app() -> FastAPI:
    """Uvicorn factory (``uvicorn code_archaeologist.api.app:get_app --factory``)."""
    return create_app()


_default_app: FastAPI | None = None


def __getattr__(name: str) -> Any:
    # Lazy module-level ``app`` so ``uvicorn code_archaeologist.api.app:app`` also works.
    if name == "app":
        global _default_app
        if _default_app is None:
            _default_app = create_app()
        return _default_app
    raise AttributeError(name)
