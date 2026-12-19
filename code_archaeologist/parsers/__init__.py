"""Parser registry: returns a thread-local parser for a supported language."""

from __future__ import annotations

import threading

from .base import ParsedFile, ParserBase, ParserUnavailable
from .python_parser import PARSER_VERSION as PYTHON_VERSION
from .python_parser import PythonParser
from .treesitter_parser import PARSER_VERSION as TREESITTER_VERSION
from .treesitter_parser import SUPPORTED_LANGUAGES, TreeSitterParser

SUPPORTED_LANGUAGES: tuple[str, ...] = ("python", *SUPPORTED_LANGUAGES)

# Tree-sitter Parser objects are not safe to share across threads, so each
# worker thread keeps its own parser instances.
_local = threading.local()


def _create_parser(language: str) -> ParserBase:
    if language == "python":
        return PythonParser()
    if language in SUPPORTED_LANGUAGES:
        return TreeSitterParser(language)
    raise ParserUnavailable(f"Unsupported language: {language}")


def get_parser(language: str) -> ParserBase:
    cache: dict[str, ParserBase] | None = getattr(_local, "parsers", None)
    if cache is None:
        cache = {}
        _local.parsers = cache
    parser = cache.get(language)
    if parser is None:
        parser = _create_parser(language)
        cache[language] = parser
    return parser


def parser_signature(language: str) -> str:
    """Version string used in the parse cache key."""
    if language == "python":
        return PYTHON_VERSION
    if language in SUPPORTED_LANGUAGES:
        return f"{TREESITTER_VERSION}:{language}"
    return "none"


def parse_source(language: str, source: str, path_hint: str = "") -> ParsedFile:
    return get_parser(language).parse(source, path_hint)


__all__ = [
    "ParsedFile",
    "ParserBase",
    "ParserUnavailable",
    "PythonParser",
    "TreeSitterParser",
    "SUPPORTED_LANGUAGES",
    "get_parser",
    "parser_signature",
    "parse_source",
]
