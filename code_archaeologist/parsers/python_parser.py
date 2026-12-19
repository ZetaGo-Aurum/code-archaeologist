"""Python parser built on the standard library ``ast`` module."""

from __future__ import annotations

import ast
import math
from collections.abc import Iterator

from ..models import CallSite, DynamicRef, FileImport, FileMetrics, Parameter, SymbolInfo
from .base import ParsedFile, ParserBase, count_text_lines

PARSER_VERSION = "python-ast-1"

DYNAMIC_IMPORT_FUNCS = {"import_module", "__import__"}
REFLECTION_FUNCS = {"getattr", "setattr", "hasattr", "delattr", "globals", "locals", "vars", "eval", "exec"}
REGISTRY_FUNCS = {"entry_points", "iter_modules", "register_plugin", "load_plugins"}
DOCSTRING_LIMIT = 4000


def _unparse(node: ast.AST | None, limit: int = 120) -> str | None:
    if node is None:
        return None
    try:
        text = ast.unparse(node)
    except Exception:
        return None
    text = " ".join(text.split())
    return text[:limit] if len(text) > limit else text


def _last_name(dotted: str) -> str:
    parts = [p for p in dotted.split(".") if p]
    return parts[-1] if parts else ""


def _call_name(func: ast.AST) -> str:
    """Normalise a call target expression into a dotted name where possible."""
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        base = _call_name(func.value)
        return f"{base}.{func.attr}" if base else func.attr
    return ""


def _iter_scope_nodes(root: ast.AST) -> Iterator[ast.AST]:
    """Yield descendant nodes of ``root``, not descending into nested scopes."""
    stack: list[ast.AST] = list(ast.iter_child_nodes(root))
    while stack:
        node = stack.pop()
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        stack.extend(ast.iter_child_nodes(node))


def _cyclomatic(root: ast.AST) -> int:
    cc = 1
    for node in _iter_scope_nodes(root):
        if isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp)):
            cc += 1
        elif isinstance(node, ast.BoolOp):
            cc += len(node.values) - 1
        elif isinstance(node, ast.comprehension):
            cc += len(node.ifs)
        elif hasattr(ast, "match_case") and isinstance(node, ast.match_case):
            cc += 1
    return cc


def _halstead(nodes: Iterator[ast.AST]) -> float:
    operators: list[str] = []
    operands: list[str] = []
    for node in nodes:
        if isinstance(node, (ast.operator, ast.unaryop, ast.boolop, ast.cmpop)):
            operators.append(type(node).__name__)
        elif isinstance(node, ast.Name):
            operands.append(node.id)
        elif isinstance(node, ast.Constant):
            operands.append(repr(node.value))
        elif isinstance(node, ast.Attribute):
            operands.append(node.attr)
    n1 = len(set(operators))
    n2 = len(set(operands))
    total = len(operators) + len(operands)
    vocabulary = n1 + n2
    if vocabulary <= 0 or total <= 0:
        return 0.0
    return round(total * math.log2(vocabulary), 2)


def _maintainability_index(volume: float, cc: int, sloc: int) -> float:
    """Maintainability index (Oman & Hagemeister variant), scaled to 0-100."""
    v = max(volume, 1.0)
    c = max(cc, 1)
    s = max(sloc, 1)
    raw = 171 - 5.2 * math.log(v) - 0.23 * c - 16.2 * math.log(s)
    return round(max(0.0, min(100.0, raw * 100 / 171)), 1)


def _nesting_depth(root: ast.AST) -> int:
    block_types = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try)
    match_types: tuple[type, ...] = (ast.match_case,) if hasattr(ast, "match_case") else ()

    def depth(node: ast.AST, current: int) -> int:
        best = current
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                continue
            add = 1 if isinstance(child, block_types + match_types) else 0
            best = max(best, depth(child, current + add))
        return best

    return depth(root, 0)


class _ModuleVisitor:
    """Walks a module AST and builds symbols, imports and metadata."""

    def __init__(self, tree: ast.Module, source: str) -> None:
        self.tree = tree
        self.source = source
        self.symbols: list[SymbolInfo] = []
        self.imports: list[FileImport] = []
        self.dynamic_refs: list[DynamicRef] = []
        self.has_main_guard = False
        self.explicit_all: list[str] | None = None
        self.exports: list[str] = []
        self._qualnames: dict[str, int] = {}
        self._import_bound_names: set[str] = set()

    # -- helpers ----------------------------------------------------------- #

    def _unique_qualname(self, qualname: str) -> str:
        count = self._qualnames.get(qualname, 0)
        self._qualnames[qualname] = count + 1
        return qualname if count == 0 else f"{qualname}#{count + 1}"

    def _add_symbol(self, **kwargs) -> SymbolInfo:
        symbol = SymbolInfo(**kwargs)
        symbol.qualname = self._unique_qualname(symbol.qualname)
        self.symbols.append(symbol)
        return symbol

    def _collect_exports(self) -> None:
        for stmt in self.tree.body:
            target_names: list[str] = []
            value = None
            if isinstance(stmt, ast.Assign):
                for target in stmt.targets:
                    if isinstance(target, ast.Name):
                        target_names.append(target.id)
                value = stmt.value
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                target_names.append(stmt.target.id)
                value = stmt.value
            if "__all__" in target_names and isinstance(value, (ast.List, ast.Tuple)):
                names: list[str] = []
                for elt in value.elts:
                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                        names.append(elt.value)
                self.explicit_all = names

    # -- imports ----------------------------------------------------------- #

    def parse_import(self, node: ast.Import | ast.ImportFrom, *, fallback: bool = False) -> None:
        if isinstance(node, ast.Import):
            for alias in node.names:
                self.imports.append(
                    FileImport(
                        module=alias.name,
                        names=[],
                        alias=alias.asname,
                        line=node.lineno,
                        is_from=False,
                        level=0,
                        is_fallback=fallback,
                    )
                )
                bound = alias.asname or alias.name.split(".")[0]
                self._import_bound_names.add(bound)
            return
        module = node.module or ""
        for alias in node.names:
            self.imports.append(
                FileImport(
                    module=module,
                    names=[alias.name],
                    alias=alias.asname,
                    line=node.lineno,
                    is_from=True,
                    level=node.level,
                    is_fallback=fallback,
                )
            )
            if alias.name != "*":
                self._import_bound_names.add(alias.asname or alias.name)

    # -- functions / classes ----------------------------------------------- #

    def _params(self, args: ast.arguments) -> list[Parameter]:
        params: list[Parameter] = []
        positional = list(args.posonlyargs) + list(args.args)
        defaults: list[ast.expr | None] = [None] * (len(positional) - len(args.defaults)) + list(args.defaults)
        for arg, default in zip(positional, defaults):
            params.append(
                Parameter(name=arg.arg, annotation=_unparse(arg.annotation), default=_unparse(default, 60))
            )
        if args.vararg:
            params.append(Parameter(name=f"*{args.vararg.arg}", annotation=_unparse(args.vararg.annotation)))
        for arg, default in zip(args.kwonlyargs, args.kw_defaults):
            params.append(
                Parameter(name=arg.arg, annotation=_unparse(arg.annotation), default=_unparse(default, 60))
            )
        if args.kwarg:
            params.append(Parameter(name=f"**{args.kwarg.arg}", annotation=_unparse(args.kwarg.annotation)))
        return params

    def _scope_details(self, node: ast.AST) -> tuple[list[CallSite], list[str], list[str], float]:
        calls: list[CallSite] = []
        refs: set[str] = set()
        attrs: set[str] = set()
        nodes = list(_iter_scope_nodes(node))
        for child in nodes:
            if isinstance(child, ast.Call):
                name = _call_name(child.func)
                if name:
                    calls.append(CallSite(name=name[:120], line=getattr(child, "lineno", 0)))
            elif isinstance(child, ast.Name) and isinstance(child.ctx, ast.Load):
                refs.add(child.id)
            elif isinstance(child, ast.Attribute):
                if isinstance(child.ctx, ast.Load):
                    refs.add(child.attr)
                # self.x = ... in __init__ also expresses which state a method uses.
                if isinstance(child.value, ast.Name) and child.value.id in {"self", "cls"}:
                    attrs.add(child.attr)
        volume = _halstead(iter(nodes))
        return calls, sorted(refs), sorted(attrs), volume

    def parse_function(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef, class_qualname: str | None, class_name: str | None
    ) -> SymbolInfo:
        docstring = ast.get_docstring(node, clean=True)
        if docstring and len(docstring) > DOCSTRING_LIMIT:
            docstring = docstring[:DOCSTRING_LIMIT] + "..."
        decorators = [d for d in (_unparse(dec) for dec in node.decorator_list) if d]
        calls, refs, attrs, volume = self._scope_details(node)
        # Names used in annotations, decorators and defaults are references too.
        annotation_nodes: list[ast.AST] = list(node.decorator_list)
        annotation_nodes.extend(node.args.defaults)
        annotation_nodes.extend(d for d in node.args.kw_defaults if d is not None)
        arg_nodes = list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs)
        for arg in arg_nodes:
            if arg.annotation is not None:
                annotation_nodes.append(arg.annotation)
        if node.args.vararg and node.args.vararg.annotation is not None:
            annotation_nodes.append(node.args.vararg.annotation)
        if node.args.kwarg and node.args.kwarg.annotation is not None:
            annotation_nodes.append(node.args.kwarg.annotation)
        if node.returns is not None:
            annotation_nodes.append(node.returns)
        for extra in annotation_nodes:
            for sub in ast.walk(extra):
                if isinstance(sub, ast.Name):
                    refs.append(sub.id)
        refs = sorted(set(refs))
        cc = _cyclomatic(node)
        sloc = max(1, (node.end_lineno or node.lineno) - node.lineno + 1)
        qualname = f"{class_qualname}.{node.name}" if class_qualname else node.name
        is_private = node.name.startswith("_") and not (node.name.startswith("__") and node.name.endswith("__"))
        is_abstract = any(_last_name(dec) in {"abstractmethod", "abstractproperty"} for dec in decorators)
        return self._add_symbol(
            name=node.name,
            qualname=qualname,
            kind="method" if class_name else "function",
            start_line=node.lineno,
            end_line=node.end_lineno or node.lineno,
            class_name=class_name,
            decorators=decorators,
            params=self._params(node.args),
            returns=_unparse(node.returns),
            docstring=docstring,
            is_async=isinstance(node, ast.AsyncFunctionDef),
            is_private=is_private,
            is_abstract=is_abstract,
            loc=sloc,
            complexity=cc,
            halstead_volume=volume,
            maintainability_index=_maintainability_index(volume, cc, sloc),
            max_nesting=_nesting_depth(node),
            calls=calls,
            references=refs,
            attributes=attrs,
        )

    def parse_class(self, node: ast.ClassDef, outer_qualname: str | None = None) -> SymbolInfo:
        docstring = ast.get_docstring(node, clean=True)
        if docstring and len(docstring) > DOCSTRING_LIMIT:
            docstring = docstring[:DOCSTRING_LIMIT] + "..."
        decorators = [d for d in (_unparse(dec) for dec in node.decorator_list) if d]
        bases = [b for b in (_unparse(base, 160) for base in node.bases) if b]
        qualname = f"{outer_qualname}.{node.name}" if outer_qualname else node.name
        sloc = max(1, (node.end_lineno or node.lineno) - node.lineno + 1)
        base_names = {_last_name(base.split("[")[0]) for base in bases}
        symbol = self._add_symbol(
            name=node.name,
            qualname=qualname,
            kind="class",
            start_line=node.lineno,
            end_line=node.end_lineno or node.lineno,
            decorators=decorators,
            bases=bases,
            docstring=docstring,
            is_private=node.name.startswith("_") and not (node.name.startswith("__") and node.name.endswith("__")),
            is_abstract=bool(base_names & {"ABC", "Protocol"}),
            loc=sloc,
            attributes=sorted({s for kw in node.keywords if kw.arg for s in [kw.arg]}),
        )
        for stmt in node.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.parse_function(stmt, qualname, symbol.name)
            elif isinstance(stmt, ast.ClassDef):
                self.parse_class(stmt, qualname)
        return symbol

    # -- module-level walk -------------------------------------------------- #

    def _visit_top_level(self, statements: list[ast.stmt], *, in_try: bool = False) -> None:
        for stmt in statements:
            if isinstance(stmt, (ast.Import, ast.ImportFrom)):
                self.parse_import(stmt, fallback=in_try)
            elif isinstance(stmt, ast.ClassDef):
                self.parse_class(stmt)
            elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.parse_function(stmt, None, None)
            elif isinstance(stmt, ast.Assign):
                names: list[str] = []
                for target in stmt.targets:
                    if isinstance(target, ast.Name):
                        names.append(target.id)
                    elif isinstance(target, (ast.Tuple, ast.List)):
                        names.extend(e.id for e in target.elts if isinstance(e, ast.Name))
                for name in names:
                    self._add_variable(name, stmt)
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                self._add_variable(stmt.target.id, stmt)
            elif isinstance(stmt, ast.Try):
                catches_import = any(
                    h.type is None
                    or (_last_name(_unparse(h.type) or "") in {"ImportError", "ModuleNotFoundError", "Exception"})
                    for h in stmt.handlers
                )
                self._visit_top_level(stmt.body, in_try=in_try or catches_import)
                for handler in stmt.handlers:
                    self._visit_top_level(handler.body, in_try=in_try)
                self._visit_top_level(stmt.orelse, in_try=in_try)
                self._visit_top_level(stmt.finalbody, in_try=in_try)
            elif isinstance(stmt, ast.If):
                if self._is_main_guard(stmt):
                    self.has_main_guard = True
                # Imports inside TYPE_CHECKING blocks or other top-level ifs still count.
                self._visit_top_level(stmt.body, in_try=in_try)
                self._visit_top_level(stmt.orelse, in_try=in_try)
            elif isinstance(stmt, (ast.With, ast.AsyncWith)):
                self._visit_top_level(stmt.body, in_try=in_try)
            elif isinstance(stmt, ast.Match) if hasattr(ast, "Match") else False:
                for case in stmt.cases:
                    self._visit_top_level(case.body, in_try=in_try)

    def _add_variable(self, name: str, stmt: ast.stmt) -> None:
        if name == "__all__":
            return
        self._add_symbol(
            name=name,
            qualname=name,
            kind="variable",
            start_line=stmt.lineno,
            end_line=stmt.end_lineno or stmt.lineno,
            loc=max(1, (stmt.end_lineno or stmt.lineno) - stmt.lineno + 1),
            is_private=name.startswith("_") and not (name.startswith("__") and name.endswith("__")),
        )

    @staticmethod
    def _is_main_guard(node: ast.If) -> bool:
        test = node.test
        if isinstance(test, ast.Compare) and isinstance(test.left, ast.Name) and test.left.id == "__name__":
            for comparator in test.comparators:
                if isinstance(comparator, ast.Constant) and comparator.value == "__main__":
                    return True
        return False

    def visit(self) -> None:
        self._collect_exports()
        self._visit_top_level(self.tree.body)
        for symbol in self.symbols:
            if symbol.kind in {"function", "class", "variable"}:
                symbol.is_exported = symbol.name in self.exports
        self._scan_dynamic_refs()
        public = [
            s.name for s in self.symbols
            if s.kind in {"class", "function", "variable"} and not s.is_private and not s.name.startswith("__")
        ]
        self.exports = list(self.explicit_all) if self.explicit_all is not None else public

    # -- dynamic references -------------------------------------------------- #

    def _scan_dynamic_refs(self) -> None:
        seen: set[tuple[str, str, int]] = set()

        def add(kind: str, target: str, line: int) -> None:
            key = (kind, target, line)
            if key not in seen:
                seen.add(key)
                self.dynamic_refs.append(DynamicRef(kind=kind, target=target[:200], line=line))  # type: ignore[arg-type]

        for node in ast.walk(self.tree):
            if not isinstance(node, ast.Call):
                continue
            name = _call_name(node.func)
            last = _last_name(name)
            line = getattr(node, "lineno", 0)
            if last in DYNAMIC_IMPORT_FUNCS:
                target = "?"
                if node.args:
                    first = node.args[0]
                    if isinstance(first, ast.Constant) and isinstance(first.value, str):
                        target = first.value
                    elif isinstance(first, ast.BinOp) and isinstance(first.left, ast.Constant) and isinstance(first.left.value, str):
                        target = first.left.value + "…"
                add("import", target, line)
            elif last in REFLECTION_FUNCS:
                target = last
                if last in {"getattr", "setattr", "hasattr", "delattr"} and len(node.args) >= 2:
                    attr = node.args[1]
                    if isinstance(attr, ast.Constant) and isinstance(attr.value, str):
                        target = f"{last}:{attr.value}"
                    else:
                        target = f"{last}:?"
                if last in {"globals", "locals", "vars", "eval", "exec"}:
                    add("reflection", target, line)
                else:
                    add("reflection", target, line)
            elif last in REGISTRY_FUNCS or last.endswith("_plugins") or last == "register":
                if last == "register" and not name.startswith(("plugin", "registry", "handler")):
                    continue
                add("registry", name[:120], line)


class PythonParser(ParserBase):
    language = "python"
    parser_version = PARSER_VERSION

    def parse(self, source: str, path_hint: str = "") -> ParsedFile:
        loc, blank, comment = count_text_lines(source)
        result = ParsedFile(language=self.language, parser_version=self.parser_version)
        result.metrics.loc = loc
        result.metrics.blank_lines = blank
        result.metrics.comment_lines = comment
        result.metrics.code_lines = max(0, loc - blank - comment)
        try:
            tree = ast.parse(source, filename=path_hint or "<string>", type_comments=False)
        except SyntaxError as exc:
            result.parse_error = f"{exc.__class__.__name__}: {exc.msg} (line {exc.lineno})"
            return result
        except (ValueError, RecursionError, MemoryError) as exc:
            result.parse_error = f"{exc.__class__.__name__}: {exc}"
            return result

        visitor = _ModuleVisitor(tree, source)
        try:
            visitor.visit()
        except RecursionError:
            result.parse_error = "RecursionError: source nesting is too deep to analyze"
            return result

        result.docstring = ast.get_docstring(tree, clean=True)
        if result.docstring and len(result.docstring) > DOCSTRING_LIMIT:
            result.docstring = result.docstring[:DOCSTRING_LIMIT] + "..."
        result.symbols = visitor.symbols
        result.imports = visitor.imports
        result.dynamic_refs = visitor.dynamic_refs
        result.has_main_guard = visitor.has_main_guard
        result.exports = visitor.exports
        result.has_explicit_exports = visitor.explicit_all is not None

        classes = [s for s in result.symbols if s.kind == "class"]
        functions = [s for s in result.symbols if s.kind == "function"]
        methods = [s for s in result.symbols if s.kind == "method"]
        complexities = [s.complexity for s in result.symbols if s.complexity is not None]
        result.metrics.classes = len(classes)
        result.metrics.functions = len(functions)
        result.metrics.methods = len(methods)
        result.metrics.complexity_sum = sum(complexities)
        result.metrics.complexity_max = max(complexities, default=0)

        bound = visitor._import_bound_names
        referenced: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                referenced.add(node.id)
            elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
                referenced.add(node.attr)
        # Type annotations written as strings ("Order") reference names too.
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                value = node.value.strip()
                if value.isidentifier():
                    referenced.add(value)
        result.referenced_names = sorted(referenced)
        return result
