"""Tests for the Python AST parser and the tree-sitter multi-language parsers."""

from __future__ import annotations

import pytest

from code_archaeologist.parsers import SUPPORTED_LANGUAGES, parse_source

PYTHON_SOURCE = '''"""Module docstring."""
from __future__ import annotations
import os
import sys as system
from pathlib import Path

CONSTANT = 42
DEFAULT_PATH = Path("data")
__all__ = ["Base", "run"]


def deco(fn):
    return fn


class Base:
    """Base class."""

    def __init__(self, x):
        self.x = x

    def area(self):
        return self.x * 2


@deco
class Square(Base):
    def area(self):
        total = 0
        for i in range(10):
            if i % 2 == 0:
                total += i
        return total


def run(value: int = 1) -> int:
    """Run the demo."""
    sq = Square()
    return sq.area() + value


if __name__ == "__main__":
    run(2)
'''


def _names(parsed: object) -> dict[str, list[object]]:
    grouped: dict[str, list[object]] = {}
    for symbol in parsed.symbols:  # type: ignore[attr-defined]
        grouped.setdefault(symbol.kind, []).append(symbol)
    return grouped


def test_python_parser_extracts_structure() -> None:
    parsed = parse_source("python", PYTHON_SOURCE, "demo.py")
    assert parsed.parse_error is None
    assert parsed.language == "python"
    assert parsed.docstring is not None and "Module docstring" in parsed.docstring
    assert parsed.has_main_guard is True
    assert parsed.has_explicit_exports is True
    assert parsed.exports == ["Base", "run"]

    grouped = _names(parsed)
    classes = {s.name: s for s in grouped.get("class", [])}
    functions = {s.name: s for s in grouped.get("function", [])}
    methods = {s.name: s for s in grouped.get("method", [])}
    assert set(classes) == {"Base", "Square"}
    assert "Base" in classes["Square"].bases
    assert any("deco" in d for d in classes["Square"].decorators)
    assert {"deco", "run"} <= set(functions)
    assert any(s.name == "DEFAULT_PATH" for s in grouped.get("variable", []))
    assert methods["area"].class_name in {"Base", "Square"}
    assert any(m.class_name == "Square" and m.name == "area" for m in methods.values())
    assert any(s.name == "CONSTANT" for s in grouped.get("variable", []))

    run_sym = functions["run"]
    assert run_sym.start_line > 1 and run_sym.end_line >= run_sym.start_line
    assert run_sym.complexity is not None and run_sym.complexity >= 1
    assert "Run the demo." in (run_sym.docstring or "")
    call_names = {c.name for c in run_sym.calls}
    assert "Square" in call_names
    assert run_sym.returns == "int"
    assert any(p.name == "value" for p in run_sym.params)

    # Complexity: Square.area has a loop and a branch.
    square_area = next(m for m in methods.values() if m.class_name == "Square" and m.name == "area")
    assert square_area.complexity is not None and square_area.complexity >= 3

    # Imports: plain, aliased and from-imports.
    modules = {imp.module for imp in parsed.imports}
    assert {"__future__", "os", "sys", "pathlib"} <= modules
    sys_imp = next(imp for imp in parsed.imports if imp.module == "sys")
    assert sys_imp.alias == "system"
    path_imp = next(imp for imp in parsed.imports if imp.module == "pathlib")
    assert path_imp.is_from and "Path" in path_imp.names

    # Referenced names include the used import alias, but not unused imports ("os", "system").
    assert "Path" in parsed.referenced_names
    assert "square" not in parsed.referenced_names
    assert "os" not in parsed.referenced_names
    assert "system" not in parsed.referenced_names
    assert parsed.metrics.loc == len(PYTHON_SOURCE.splitlines())
    assert parsed.metrics.classes == 2
    assert parsed.metrics.functions == 2
    assert parsed.metrics.methods >= 3


def test_python_parser_handles_malformed_source() -> None:
    parsed = parse_source("python", "def broken(:\n    pass\nclass :\n", "broken.py")
    assert parsed.parse_error is not None
    assert parsed.symbols == []


def test_python_parser_detects_dynamic_features() -> None:
    source = (
        "import importlib\n"
        "def loader(name):\n"
        "    return importlib.import_module(name)\n"
        "def attr(obj):\n"
        "    return getattr(obj, 'thing')\n"
    )
    parsed = parse_source("python", source, "dyn.py")
    kinds = {ref.kind for ref in parsed.dynamic_refs}
    assert "import" in kinds
    assert "reflection" in kinds


def test_python_try_except_import_marked_fallback() -> None:
    source = "try:\n    import ujson as json\nexcept ImportError:\n    import json\n"
    parsed = parse_source("python", source, "fallback.py")
    assert any(imp.is_fallback for imp in parsed.imports)
    assert any(imp.module in {"ujson", "json"} for imp in parsed.imports)


def test_supported_languages_parse_cleanly() -> None:
    samples = {
        "javascript": (
            "import { helper } from './helper.js';\n"
            "export function greet(name) { return helper(name); }\n"
            "export class Greeter extends Base {\n"
            "  constructor() { super(); }\n"
            "  hello() { return greet('x'); }\n"
            "}\n"
            "const secret = 1;\n"
        ),
        "typescript": (
            "import { helper } from './helper';\n"
            "export interface Named { name: string }\n"
            "export function greet(name: string): string { return helper(name); }\n"
            "export class Greeter extends Base {\n"
            "  private label: string = 'x';\n"
            "  hello(): string { return greet(this.label); }\n"
            "}\n"
        ),
        "go": (
            "package main\n"
            'import "fmt"\n'
            "type Server struct { Port int }\n"
            "func (s *Server) Start() { fmt.Println(s.Port) }\n"
            "func main() { s := &Server{}; s.Start() }\n"
        ),
        "rust": (
            "struct Point { x: i32, y: i32 }\n"
            "impl Point {\n"
            "    fn new(x: i32, y: i32) -> Self { Point { x, y } }\n"
            "    fn sum(&self) -> i32 { self.x + self.y }\n"
            "}\n"
            "fn main() { let p = Point::new(1, 2); println!(\"{}\", p.sum()); }\n"
        ),
        "java": (
            "package demo;\n"
            "import java.util.List;\n"
            "public class Greeter extends Base {\n"
            "    private String name;\n"
            "    public Greeter(String name) { this.name = name; }\n"
            "    public String greet() { return \"hi \" + name; }\n"
            "    public static void main(String[] args) { new Greeter(\"a\").greet(); }\n"
            "}\n"
        ),
    }
    assert set(samples) <= set(SUPPORTED_LANGUAGES)
    for language, source in samples.items():
        parsed = parse_source(language, source, f"sample.{language}")
        assert parsed.parse_error is None, f"{language}: {parsed.parse_error}"
        assert parsed.symbols, f"{language}: no symbols extracted"
        names = {s.name for s in parsed.symbols}
        assert len(names) >= 2, f"{language}: too few symbols {names}"


def test_javascript_exports_inheritance_and_methods() -> None:
    source = (
        "import { helper } from './helper.js';\n"
        "export function greet(name) { return helper(name); }\n"
        "export class Greeter extends Base {\n"
        "  constructor() { super(); }\n"
        "  hello() { return greet('x'); }\n"
        "}\n"
    )
    parsed = parse_source("javascript", source, "app.js")
    assert parsed.parse_error is None
    grouped = _names(parsed)
    classes = {s.name: s for s in grouped.get("class", [])}
    functions = {s.name: s for s in grouped.get("function", [])}
    methods = {s.name: s for s in grouped.get("method", [])}
    assert "Greeter" in classes
    assert any("Base" in b for b in classes["Greeter"].bases)
    assert classes["Greeter"].is_exported is True
    assert "greet" in functions and functions["greet"].is_exported is True
    assert "hello" in methods
    assert any("helper" in imp.module for imp in parsed.imports)


def test_go_rust_java_symbol_kinds() -> None:
    go = parse_source("go", "package main\nfunc Run() {}\nfunc (s *Server) Start() {}\n", "main.go")
    go_names = {s.name for s in go.symbols}
    assert {"Run", "Start"} <= go_names
    assert any(s.kind == "method" and s.name == "Start" for s in go.symbols)

    rust = parse_source(
        "rust",
        "struct Point { x: i32 }\nimpl Point { fn sum(&self) -> i32 { self.x } }\nfn main() {}\n",
        "main.rs",
    )
    rust_names = {s.name for s in rust.symbols}
    assert {"Point", "sum", "main"} <= rust_names

    java = parse_source(
        "java",
        "package demo;\npublic class Greeter extends Base {\n  public String greet() { return \"x\"; }\n}\n",
        "Greeter.java",
    )
    classes = [s for s in java.symbols if s.kind == "class"]
    assert classes and classes[0].name == "Greeter"
    assert any("Base" in b for b in classes[0].bases)
    assert any(s.kind == "method" and s.name == "greet" for s in java.symbols)


def test_parser_is_deterministic_for_same_source() -> None:
    first = parse_source("python", PYTHON_SOURCE, "demo.py")
    second = parse_source("python", PYTHON_SOURCE, "demo.py")
    assert [s.model_dump() for s in first.symbols] == [s.model_dump() for s in second.symbols]
    assert first.metrics == second.metrics


@pytest.mark.parametrize("language,source", [("javascript", "function ( {"), ("go", "package"), ("rust", "fn {{{"), ("java", "class {")])
def test_treesitter_parsers_survive_malformed_source(language: str, source: str) -> None:
    parsed = parse_source(language, source, f"broken.{language}")
    # Malformed input must never raise; symbols may be empty or partial.
    assert parsed.language == language
    assert isinstance(parsed.symbols, list)
