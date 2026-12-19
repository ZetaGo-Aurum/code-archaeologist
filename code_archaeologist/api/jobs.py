"""In-process background job manager for analysis runs (progress, cancel, history)."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from ..analysis.pipeline import AnalysisCancelled
from ..logging_utils import get_logger

logger = get_logger(__name__)

MAX_JOB_HISTORY = 50

# runner(job, cancel_event, progress) -> analysis_id
Runner = Callable[["Job", threading.Event, Callable[[float, str, str], None]], str]


@dataclass
class Job:
    id: str
    project_id: int
    kind: str = "analysis"
    status: str = "queued"  # queued | running | done | error | cancelled
    percent: float = 0.0
    stage: str = "queued"
    message: str = ""
    analysis_id: str | None = None
    error: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    finished_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "project_id": self.project_id,
            "kind": self.kind,
            "status": self.status,
            "percent": self.percent,
            "stage": self.stage,
            "message": self.message,
            "analysis_id": self.analysis_id,
            "error": self.error,
            "created_at": self.created_at.isoformat(),
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
        }


class JobManager:
    """Thread-safe, in-memory job registry. One active analysis per project at a time."""

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._order: list[str] = []
        self._cancel_events: dict[str, threading.Event] = {}
        self._active_by_project: dict[int, str] = {}
        self._lock = threading.RLock()

    def submit(self, project_id: int, runner: Runner) -> tuple[Job, bool]:
        """Start a job. Returns (job, created). If a job is already active for the project, returns it."""
        with self._lock:
            active_id = self._active_by_project.get(project_id)
            if active_id and active_id in self._jobs and self._jobs[active_id].status in {"queued", "running"}:
                return self._jobs[active_id], False
            job = Job(id=uuid.uuid4().hex, project_id=project_id)
            self._jobs[job.id] = job
            self._order.append(job.id)
            self._cancel_events[job.id] = threading.Event()
            self._active_by_project[project_id] = job.id
            self._prune_locked()
        thread = threading.Thread(target=self._run, args=(job.id, runner), daemon=True, name=f"ca-job-{job.id[:6]}")
        thread.start()
        return job, True

    def _prune_locked(self) -> None:
        while len(self._order) > MAX_JOB_HISTORY:
            old_id = self._order.pop(0)
            if old_id in self._cancel_events:
                self._order.append(old_id)
                break
            self._jobs.pop(old_id, None)

    def _update(self, job_id: str, **fields: Any) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            for key, value in fields.items():
                setattr(job, key, value)

    def _run(self, job_id: str, runner: Runner) -> None:
        cancel_event = self._cancel_events.get(job_id) or threading.Event()
        self._update(job_id, status="running", stage="starting", message="Analysis started")

        def progress(percent: float, stage: str, message: str) -> None:
            with self._lock:
                job = self._jobs.get(job_id)
                if job is None or job.status != "running":
                    return
                job.percent = float(percent)
                job.stage = stage
                job.message = message

        try:
            analysis_id = runner(self._jobs.get(job_id), cancel_event, progress)  # type: ignore[arg-type]
            self._update(
                job_id, status="done", percent=100.0, stage="done", analysis_id=analysis_id,
                message="Analysis complete", finished_at=datetime.now(timezone.utc),
            )
        except AnalysisCancelled as exc:
            self._update(
                job_id, status="cancelled", stage="cancelled", message=str(exc) or "Analysis cancelled",
                error="Cancelled by user", finished_at=datetime.now(timezone.utc),
            )
        except Exception as exc:  # job failures must be reported, never crash the server
            logger.exception("Analysis job %s failed", job_id)
            self._update(
                job_id, status="error", stage="error", error=f"{exc.__class__.__name__}: {exc}",
                message="Analysis failed", finished_at=datetime.now(timezone.utc),
            )
        finally:
            with self._lock:
                self._cancel_events.pop(job_id, None)
                job = self._jobs.get(job_id)
                if job is not None and self._active_by_project.get(job.project_id) == job_id:
                    del self._active_by_project[job.project_id]

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def active_for_project(self, project_id: int) -> Job | None:
        with self._lock:
            job_id = self._active_by_project.get(project_id)
            return self._jobs.get(job_id) if job_id else None

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job.status not in {"queued", "running"}:
                return False
            event = self._cancel_events.get(job_id)
            if event is not None:
                event.set()
            job.message = "Cancellation requested…"
            return True

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return [self._jobs[job_id].to_dict() for job_id in reversed(self._order) if job_id in self._jobs]
