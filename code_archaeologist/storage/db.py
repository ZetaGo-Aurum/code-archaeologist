"""SQLite storage for projects, analyses and the parse cache (SQLAlchemy 2.x)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, delete, event, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

from ..config import get_data_dir
from ..logging_utils import get_logger
from ..models import AnalysisResult, utcnow
from ..parsers.base import ParsedFile

logger = get_logger(__name__)

MAX_ANALYSES_PER_PROJECT = 20


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200))
    path: Mapped[str] = mapped_column(String(1000), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    analyses: Mapped[list["Analysis"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="Analysis.created_at.desc()"
    )


class Analysis(Base):
    __tablename__ = "analyses"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    tool_version: Mapped[str] = mapped_column(String(30), default="")
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    project: Mapped[Project] = relationship(back_populates="analyses")


class FileCacheEntry(Base):
    __tablename__ = "file_cache"

    sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    parser_signature: Mapped[str] = mapped_column(String(80), primary_key=True)
    language: Mapped[str] = mapped_column(String(30), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class Database:
    """Thin persistence layer. One instance per process; sessions are short-lived."""

    def __init__(self, data_dir: Path | str | None = None, echo: bool = False) -> None:
        self.data_dir = Path(data_dir) if data_dir else get_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "archaeologist.db"
        self.engine: Engine = self._make_engine(self.db_path, echo)
        Base.metadata.create_all(self.engine)
        self._sessionmaker = sessionmaker(bind=self.engine, expire_on_commit=False, class_=Session)

    @staticmethod
    def _make_engine(db_path: Path, echo: bool) -> Engine:
        from sqlalchemy import create_engine

        engine = create_engine(
            f"sqlite:///{db_path.as_posix()}",
            echo=echo,
            future=True,
            connect_args={"check_same_thread": False, "timeout": 30},
        )

        @event.listens_for(engine, "connect")
        def _set_pragmas(dbapi_connection: Any, _record: Any) -> None:  # pragma: no cover - driver callback
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()

        return engine

    # -- sessions ---------------------------------------------------------------- #

    def session(self) -> Session:
        return self._sessionmaker()

    # -- projects ---------------------------------------------------------------- #

    def get_or_create_project(self, path: str, name: str | None = None) -> int:
        normalized = str(Path(path).expanduser().resolve())
        with self.session() as session:
            project = session.scalar(select(Project).where(Project.path == normalized))
            if project is None:
                project = Project(name=name or Path(normalized).name or normalized, path=normalized, created_at=utcnow())
                session.add(project)
                session.commit()
                logger.info("Registered project %s (%s)", project.name, normalized)
            return project.id

    def list_projects(self) -> list[dict[str, Any]]:
        with self.session() as session:
            projects = list(session.scalars(select(Project).order_by(Project.last_analyzed_at.desc().nulls_last(), Project.id.desc())))
            result: list[dict[str, Any]] = []
            for project in projects:
                latest = session.scalar(
                    select(Analysis)
                    .where(Analysis.project_id == project.id)
                    .order_by(Analysis.created_at.desc())
                    .limit(1)
                )
                result.append(
                    {
                        "id": project.id,
                        "name": project.name,
                        "path": project.path,
                        "created_at": _as_utc(project.created_at),
                        "last_analyzed_at": _as_utc(project.last_analyzed_at),
                        "analysis_count": len(project.analyses),
                        "latest_analysis": None
                        if latest is None
                        else {
                            "id": latest.id,
                            "created_at": _as_utc(latest.created_at),
                            "tool_version": latest.tool_version,
                            "duration_seconds": latest.duration_seconds,
                            "summary": latest.summary,
                        },
                    }
                )
            return result

    def get_project(self, project_id: int) -> dict[str, Any] | None:
        for project in self.list_projects():
            if project["id"] == project_id:
                return project
        return None

    def delete_project(self, project_id: int) -> bool:
        """Remove a project and its stored analyses from the database. Never touches project files."""
        with self.session() as session:
            project = session.get(Project, project_id)
            if project is None:
                return False
            session.delete(project)
            session.commit()
            return True

    # -- analyses ---------------------------------------------------------------- #

    def save_analysis(self, project_id: int, result: AnalysisResult) -> None:
        with self.session() as session:
            project = session.get(Project, project_id)
            if project is None:
                raise ValueError(f"Project {project_id} does not exist")
            row = Analysis(
                id=result.analysis_id,
                project_id=project_id,
                created_at=result.generated_at,
                tool_version=result.tool_version,
                duration_seconds=result.duration_seconds,
                summary=result.summary.model_dump(mode="json"),
                settings=result.settings,
                payload=result.model_dump(mode="json"),
            )
            session.add(row)
            project.last_analyzed_at = result.generated_at
            session.commit()
            # prune old analyses
            ids = list(
                session.scalars(
                    select(Analysis.id)
                    .where(Analysis.project_id == project_id)
                    .order_by(Analysis.created_at.desc())
                    .offset(MAX_ANALYSES_PER_PROJECT)
                )
            )
            if ids:
                session.execute(delete(Analysis).where(Analysis.id.in_(ids)))
                session.commit()

    def get_analysis(self, analysis_id: str) -> AnalysisResult | None:
        with self.session() as session:
            row = session.get(Analysis, analysis_id)
            if row is None:
                return None
            return self._row_to_result(session, row)

    def get_latest_analysis(self, project_id: int) -> AnalysisResult | None:
        with self.session() as session:
            row = session.scalar(
                select(Analysis)
                .where(Analysis.project_id == project_id)
                .order_by(Analysis.created_at.desc())
                .limit(1)
            )
            if row is None:
                return None
            return self._row_to_result(session, row)

    @staticmethod
    def _row_to_result(session: Session, row: Analysis) -> AnalysisResult:
        project = session.get(Project, row.project_id)
        payload = dict(row.payload or {})
        payload["project_name"] = project.name if project else payload.get("project_name", "")
        payload["project_path"] = project.path if project else payload.get("project_path", "")
        return AnalysisResult.model_validate(payload)

    def list_analyses(self, project_id: int) -> list[dict[str, Any]]:
        with self.session() as session:
            rows = list(
                session.scalars(
                    select(Analysis).where(Analysis.project_id == project_id).order_by(Analysis.created_at.desc())
                )
            )
            return [
                {
                    "id": row.id,
                    "created_at": _as_utc(row.created_at),
                    "tool_version": row.tool_version,
                    "duration_seconds": row.duration_seconds,
                    "summary": row.summary,
                }
                for row in rows
            ]

    # -- parse cache ------------------------------------------------------------- #

    def cache_get(self, sha256: str, parser_signature: str, language: str) -> ParsedFile | None:
        try:
            with self.session() as session:
                row = session.get(FileCacheEntry, {"sha256": sha256, "parser_signature": parser_signature})
                if row is None:
                    return None
                return ParsedFile.model_validate(row.data)
        except Exception as exc:  # corrupted cache rows are ignored
            logger.debug("Parse cache read failed: %s", exc)
            return None

    def cache_put(self, sha256: str, parser_signature: str, parsed: ParsedFile) -> None:
        try:
            with self.session() as session:
                key = {"sha256": sha256, "parser_signature": parser_signature}
                row = session.get(FileCacheEntry, key)
                if row is None:
                    row = FileCacheEntry(sha256=sha256, parser_signature=parser_signature, language=parsed.language)
                    session.add(row)
                row.data = parsed.model_dump(mode="json")
                row.created_at = utcnow()
                session.commit()
        except Exception as exc:  # caching must never break analysis
            logger.debug("Parse cache write failed: %s", exc)

    def cache_clear(self) -> int:
        with self.session() as session:
            count = session.query(FileCacheEntry).count()
            session.execute(delete(FileCacheEntry))
            session.commit()
            return int(count)

    def cache_stats(self) -> dict[str, int]:
        from sqlalchemy import func

        with self.session() as session:
            count = session.scalar(select(func.count()).select_from(FileCacheEntry)) or 0
            return {"entries": int(count)}
