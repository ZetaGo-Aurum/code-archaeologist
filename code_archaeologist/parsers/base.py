"""Parser base types and protocol."""

from __future__ import annotations

from pydantic import BaseModel, Field

from ..models import DynamicRef, FileImport, FileMetrics, SymbolInfo


class ParsedFile(BaseModel):
    """Language-independent parse result for one source file.

    Symbol IDs and file paths are attached later by the analysis pipeline, so
    this object can be cached by content hash alone.
    """

    language: str
    parser_version: str = ""
    parse_error: str | None = None
    docstring: str | None = None
    symbols: list[SymbolInfo] = Field(default_factory=list)
    imports: list[FileImport] = Field(default_factory=list)
    exports: list[str] = Field(default_factory=list)
    has_explicit_exports: bool = False
    dynamic_refs: list[DynamicRef] = Field(default_factory=list)
    has_main_guard: bool = False
    referenced_names: list[str] = Field(default_factory=list)
    metrics: FileMetrics = Field(default_factory=FileMetrics)


class ParserBase:
    language: str = ""
    parser_version: str = ""

    def parse(self, source: str, path_hint: str = "") -> ParsedFile:  # pragma: no cover - interface
        raise NotImplementedError


class ParserUnavailable(RuntimeError):
    """Raised when a language grammar / parser is not installed."""


def count_text_lines(source: str) -> tuple[int, int, int]:
    """Return (loc, blank_lines, comment_lines) using a simple lexical rule.

    Comment lines are lines whose first non-space character starts a `#`, `//`
    or `/*` comment (block comments spanning lines are counted line by line).
    """
    lines = source.splitlines()
    loc = len(lines)
    blank = 0
    comment = 0
    in_block = False
    for raw in lines:
        stripped = raw.strip()
        if not stripped:
            blank += 1
            continue
        if in_block:
            comment += 1
            if "*/" in stripped:
                in_block = False
            continue
        if stripped.startswith("#") or stripped.startswith("//"):
            comment += 1
            continue
        if stripped.startswith("/*"):
            comment += 1
            if "*/" not in stripped[2:]:
                in_block = True
            continue
        if stripped.startswith("<!--"):
            comment += 1
            continue
    return loc, blank, comment
