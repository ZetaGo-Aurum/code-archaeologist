"""Configuration, default exclusion patterns and persisted app settings."""

from __future__ import annotations

import json
import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator

DATA_DIR_ENV = "CODE_ARCHAEOLOGIST_DATA"

# Directory and file names that are excluded from scanning by default.
# Patterns without "/" are matched against each file/directory name.
# Patterns with "/" are matched against the relative POSIX path.
DEFAULT_EXCLUDE_PATTERNS: list[str] = [
    # VCS / editor metadata
    ".git", ".hg", ".svn", ".idea", ".vscode", ".vs", ".DS_Store", "Thumbs.db",
    # Python caches and virtual environments
    "__pycache__", "*.pyc", "*.pyo", "*.pyd", ".pytest_cache", ".mypy_cache",
    ".ruff_cache", ".tox", ".nox", ".eggs", "*.egg-info", ".venv", "venv", "env",
    ".virtualenv", "site-packages", ".ipynb_checkpoints",
    # JavaScript / frontend build output and dependencies
    "node_modules", "bower_components", "jspm_packages", ".next", ".nuxt",
    ".svelte-kit", ".turbo", ".parcel-cache", ".cache", "dist", "build", "out",
    "coverage", "htmlcov", ".nyc_output", ".angular",
    # Other language build output
    "target", "vendor", "Pods", "DerivedData", ".gradle", ".mvn", "obj", "bin",
    # Lock files and minified bundles (large, generated, no analytical value)
    "*.lock", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock",
    "Cargo.lock", "go.sum", "composer.lock", "*.min.js", "*.min.css", "*.map",
    # Compiled artifacts
    "*.so", "*.dll", "*.dylib", "*.exe", "*.o", "*.a", "*.class", "*.jar", "*.wasm",
    # Logs and local databases
    "*.log", "*.sqlite", "*.sqlite3", "*.db",
]

DEFAULT_HEALTH_WEIGHTS: dict[str, float] = {
    "coupling": 0.20,
    "cohesion": 0.15,
    "circular": 0.20,
    "complexity": 0.15,
    "modularity": 0.15,
    "maintainability": 0.10,
    "documentation": 0.05,
}

HEALTH_METRIC_LABELS: dict[str, str] = {
    "coupling": "Coupling",
    "cohesion": "Cohesion",
    "circular": "Circular Dependencies",
    "complexity": "Complexity",
    "modularity": "Modularity",
    "maintainability": "Maintainability",
    "documentation": "Documentation",
}


class AnalysisConfig(BaseModel):
    """All tunable knobs for one analysis run."""

    exclude_patterns: list[str] = Field(default_factory=lambda: list(DEFAULT_EXCLUDE_PATTERNS))
    max_file_size_kb: int = 1024
    max_files: int = 20000
    max_total_bytes: int = 64 * 1024 * 1024
    follow_symlinks: bool = False
    workers: int = 0  # 0 = choose automatically
    use_cache: bool = True
    compute_git: bool = True
    git_max_commits: int = 40
    git_snapshot_commits: int = 12
    dead_code_threshold: float = 0.5
    health_weights: dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_HEALTH_WEIGHTS))
    graph_max_nodes: int = 300

    @field_validator("max_file_size_kb", "max_files", "max_total_bytes", "git_max_commits", "graph_max_nodes")
    @classmethod
    def _positive_int(cls, value: int) -> int:
        if value < 1:
            raise ValueError("must be a positive integer")
        return value

    @field_validator("dead_code_threshold")
    @classmethod
    def _threshold_range(cls, value: float) -> float:
        if not 0.0 <= value <= 1.0:
            raise ValueError("dead_code_threshold must be between 0 and 1")
        return value

    def to_settings_dict(self) -> dict:
        """Compact settings snapshot stored next to every analysis result."""
        return {
            "exclude_patterns": list(self.exclude_patterns),
            "max_file_size_kb": self.max_file_size_kb,
            "max_files": self.max_files,
            "follow_symlinks": self.follow_symlinks,
            "use_cache": self.use_cache,
            "compute_git": self.compute_git,
            "git_max_commits": self.git_max_commits,
            "git_snapshot_commits": self.git_snapshot_commits,
            "dead_code_threshold": self.dead_code_threshold,
            "health_weights": dict(self.health_weights),
            "graph_max_nodes": self.graph_max_nodes,
        }


class AppSettings(BaseModel):
    """User-editable defaults persisted in data/settings.json."""

    model_config = ConfigDict(extra="forbid")

    exclude_patterns: list[str] = Field(default_factory=lambda: list(DEFAULT_EXCLUDE_PATTERNS))
    max_file_size_kb: int = 1024
    max_files: int = 20000
    dead_code_threshold: float = 0.5
    health_weights: dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_HEALTH_WEIGHTS))
    compute_git: bool = True
    git_max_commits: int = 40
    git_snapshot_commits: int = 12
    graph_max_nodes: int = 300

    @field_validator("max_file_size_kb", "max_files", "git_max_commits", "git_snapshot_commits", "graph_max_nodes")
    @classmethod
    def _positive_int(cls, value: int) -> int:
        if value < 1:
            raise ValueError("must be a positive integer")
        return value

    @field_validator("dead_code_threshold")
    @classmethod
    def _threshold_range(cls, value: float) -> float:
        if not 0.0 <= value <= 1.0:
            raise ValueError("dead_code_threshold must be between 0 and 1")
        return value

    @field_validator("health_weights")
    @classmethod
    def _weights(cls, value: dict[str, float]) -> dict[str, float]:
        cleaned: dict[str, float] = {}
        for key in DEFAULT_HEALTH_WEIGHTS:
            raw = value.get(key, DEFAULT_HEALTH_WEIGHTS[key])
            try:
                num = float(raw)
            except (TypeError, ValueError):
                num = DEFAULT_HEALTH_WEIGHTS[key]
            cleaned[key] = max(0.0, num)
        if sum(cleaned.values()) <= 0:
            cleaned = dict(DEFAULT_HEALTH_WEIGHTS)
        return cleaned

    def to_analysis_config(self) -> AnalysisConfig:
        return AnalysisConfig(
            exclude_patterns=list(self.exclude_patterns),
            max_file_size_kb=self.max_file_size_kb,
            max_files=self.max_files,
            dead_code_threshold=self.dead_code_threshold,
            health_weights=dict(self.health_weights),
            compute_git=self.compute_git,
            git_max_commits=self.git_max_commits,
            git_snapshot_commits=self.git_snapshot_commits,
            graph_max_nodes=self.graph_max_nodes,
        )


def get_data_dir() -> Path:
    """Return the writable data directory (portable next to the project when available)."""
    env = os.environ.get(DATA_DIR_ENV)
    if env:
        path = Path(env).expanduser()
    else:
        root = Path(__file__).resolve().parent.parent
        if (root / "pyproject.toml").exists():
            path = root / "data"
        else:
            path = Path.home() / ".code_archaeologist"
    path.mkdir(parents=True, exist_ok=True)
    return path


class SettingsStore:
    """Small JSON-file backed settings store (no external services)."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = Path(data_dir) if data_dir else get_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.data_dir / "settings.json"

    def load(self) -> AppSettings:
        if not self.path.exists():
            return AppSettings()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return AppSettings.model_validate(raw)
        except Exception:  # malformed settings file: fall back to defaults
            return AppSettings()

    def save(self, settings: AppSettings) -> AppSettings:
        self.path.write_text(settings.model_dump_json(indent=2), encoding="utf-8")
        return settings

    def reset(self) -> AppSettings:
        return self.save(AppSettings())
