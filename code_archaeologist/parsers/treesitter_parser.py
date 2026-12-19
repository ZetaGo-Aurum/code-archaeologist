"""Multi-language parser built on tree-sitter grammars.

Supported languages: JavaScript, TypeScript, Go, Rust, Java.
The extraction is structural (classes, functions, methods, imports, calls,
inheritance, decision points for complexity). It does not build full type
resolution, so call targets are recorded as written in the source.
"""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache
from typing import Any

from ..logging_utils import get_logger
from ..models import CallSite, DynamicRef, FileImport, FileMetrics, Parameter, SymbolInfo
from .base import ParsedFile, ParserBase, ParserUnavailable, count_text_lines

logger = get_logger(__name__)

PARSER_VERSION = "tree-sitter-1"
SUPPORTED_LANGUAGES = ("javascript", "typescript", "go", "rust", "java")

CALL_FIELDS: dict[str, dict[str, str]] = {
    "javascript": {"call_expression": "function", "new_expression": "constructor"},
    "typescript": {"call_expression": "function", "new_expression": "constructor"},
    "go": {"call_expression": "function"},
    "rust": {"call_expression": "function"},
    "java": {"method_invocation": "name", "object_creation_expression": "type"},
}

DECISION_TYPES: dict[str, set[str]] = {
    "javascript": {
        "if_statement", "for_statement", "for_in_statement", "while_statement", "do_statement",
        "switch_statement", "catch_clause", "ternary_expression", "conditional_expression", "switch_case",
    },
    "typescript": {
        "if_statement", "for_statement", "for_in_statement", "while_statement", "do_statement",
        "switch_statement", "catch_clause", "ternary_expression", "conditional_expression", "switch_case",
    },
    "go": {
        "if_statement", "for_statement", "expression_case", "type_case", "communication_case",
    },
    "rust": {
        "if_expression", "match_arm", "while_expression", "loop_expression", "for_expression",
    },
    "java": {
        "if_statement", "for_statement", "enhanced_for_statement", "while_statement", "do_statement",
        "catch_clause", "ternary_expression", "switch_label", "switch_rule",
    },
}

REF_TYPES: dict[str, set[str]] = {
    "javascript": {"identifier", "property_identifier", "shorthand_property_identifier", "shorthand_property_identifier_pattern"},
    "typescript": {"identifier", "property_identifier", "shorthand_property_identifier", "type_identifier"},
    "go": {"identifier", "field_identifier", "type_identifier", "package_identifier"},
    "rust": {"identifier", "field_identifier", "type_identifier"},
    "java": {"identifier", "type_identifier"},
}

BINARY_OPS = {"&&", "||", "??"}


@lru_cache(maxsize=16)
def _load_parser(language: str) -> Any:
    """Import a prebuilt grammar wheel and return a tree-sitter Parser."""
    try:
        import tree_sitter as ts
    except Exception as exc:  # pragma: no cover - optional dependency
        raise ParserUnavailable("tree-sitter is not installed") from exc
    try:
        if language == "javascript":
            import tree_sitter_javascript as grammar
            lang = ts.Language(grammar.language())
        elif language == "typescript":
            import tree_sitter_typescript as grammar
            lang = ts.Language(grammar.language_typescript())
        elif language == "go":
            import tree_sitter_go as grammar
            lang = ts.Language(grammar.language())
        elif language == "rust":
            import tree_sitter_rust as grammar
            lang = ts.Language(grammar.language())
        elif language == "java":
            import tree_sitter_java as grammar
            lang = ts.Language(grammar.language())
        else:  # pragma: no cover - guarded by caller
            raise ParserUnavailable(f"Unsupported tree-sitter language: {language}")
    except ImportError as exc:  # pragma: no cover - optional grammar
        raise ParserUnavailable(f"Grammar for {language} is not installed: {exc}") from exc
    return ts.Parser(lang)


def _walk_type(node: Any, types: set[str] | tuple[str, ...]) -> Iterator[Any]:
    """Depth-first walk yielding descendants (and the node itself) of given types."""
    stack = [node]
    while stack:
        current = stack.pop()
        if current.type in types:
            yield current
        stack.extend(reversed(current.named_children))


def _first_type(node: Any, types: set[str] | tuple[str, ...]) -> Any | None:
    for found in _walk_type(node, types):
        return found
    return None


def _has_child_type(node: Any, type_name: str) -> bool:
    return any(child.type == type_name for child in node.children)


def _clean_type(text: str) -> str:
    cleaned = text.strip().lstrip("*&").strip()
    cleaned = cleaned.split("<")[0].split("[")[0].strip()
    cleaned = cleaned.split("::")[-1].strip()
    if "." in cleaned:
        cleaned = cleaned.split(".")[-1]
    return cleaned or text.strip()


class _Extractor:
    def __init__(self, language: str, src: bytes) -> None:
        self.language = language
        self.src = src
        self.symbols: list[SymbolInfo] = []
        self.imports: list[FileImport] = []
        self.dynamic_refs: list[DynamicRef] = []
        self.exports: set[str] = set()
        self.has_explicit_exports = False
        self._qualnames: dict[str, int] = {}
        self._import_keys: set[tuple[str, int, bool]] = set()

    # -- primitives -------------------------------------------------------- #

    def text(self, node: Any) -> str:
        if node is None:
            return ""
        raw = self.src[node.start_byte:node.end_byte]
        return raw.decode("utf-8", errors="replace")

    def line(self, node: Any) -> int:
        return node.start_point[0] + 1

    def end_line(self, node: Any) -> int:
        return max(node.end_point[0] + 1, node.start_point[0] + 1)

    def field_children(self, node: Any, field: str) -> list[Any]:
        out = []
        for index, child in enumerate(node.children):
            try:
                if node.field_name_for_child(index) == field:
                    out.append(child)
            except Exception:
                continue
        return out

    def find_class(self, name: str) -> SymbolInfo | None:
        for symbol in self.symbols:
            if symbol.kind == "class" and symbol.name == name:
                return symbol
        return None

    def note_export(self, name: str) -> None:
        if name:
            self.exports.add(name)
            self.has_explicit_exports = True

    def add_import(self, *, module: str, names: list[str] | None = None, alias: str | None = None,
                   is_from: bool = True, line: int = 0, is_dynamic: bool = False) -> None:
        key = (module, line, is_dynamic)
        if key in self._import_keys:
            return
        self._import_keys.add(key)
        self.imports.append(
            FileImport(module=module, names=names or [], alias=alias, line=line, is_from=is_from, is_dynamic=is_dynamic)
        )
        if is_dynamic:
            self.dynamic_refs.append(DynamicRef(kind="import", target=module, line=line))

    def unique_qualname(self, qualname: str) -> str:
        count = self._qualnames.get(qualname, 0)
        self._qualnames[qualname] = count + 1
        return qualname if count == 0 else f"{qualname}#{count + 1}"

    # -- symbol creation --------------------------------------------------- #

    def add_symbol(
        self,
        name: str,
        qualname: str,
        kind: str,
        node: Any,
        *,
        cls: SymbolInfo | None = None,
        body: Any = None,
        decorators: list[str] | None = None,
        bases: list[str] | None = None,
        params: list[str] | None = None,
        is_async: bool = False,
        is_exported: bool = False,
        class_name: str | None = None,
    ) -> SymbolInfo:
        start = self.line(node)
        end = self.end_line(node)
        loc = max(1, end - start + 1)
        is_private = name.startswith("_") and not (name.startswith("__") and name.endswith("__"))
        symbol = SymbolInfo(
            name=name,
            qualname=self.unique_qualname(qualname),
            kind=kind,  # type: ignore[arg-type]
            start_line=start,
            end_line=end,
            class_name=class_name or (cls.name if cls is not None else None),
            decorators=decorators or [],
            bases=bases or [],
            params=[Parameter(name=p) for p in (params or [])],
            is_async=is_async,
            is_private=is_private,
            is_exported=is_exported,
            loc=loc,
        )
        if body is not None and kind in {"function", "method"}:
            calls, refs, complexity = self._scan_body(body)
            symbol.calls = calls
            symbol.references = refs
            symbol.complexity = complexity
            symbol.max_nesting = None
            symbol.maintainability_index = None
        self.symbols.append(symbol)
        return symbol

    def _scan_body(self, body: Any) -> tuple[list[CallSite], list[str], int]:
        call_fields = CALL_FIELDS.get(self.language, {})
        decision_types = DECISION_TYPES.get(self.language, set())
        ref_types = REF_TYPES.get(self.language, {"identifier"})
        calls: list[CallSite] = []
        refs: set[str] = set()
        complexity = 1
        stack = [body]
        while stack:
            node = stack.pop()
            node_type = node.type
            if node_type in call_fields:
                field = call_fields[node_type]
                target = node.child_by_field_name(field)
                if target is not None:
                    if self.language == "java" and node_type == "method_invocation":
                        obj = node.child_by_field_name("object")
                        name_text = (self.text(obj) + "." if obj is not None else "") + self.text(target)
                    else:
                        name_text = self.text(target)
                    name_text = " ".join(name_text.split())
                    if name_text:
                        calls.append(CallSite(name=name_text[:120], line=self.line(node)))
            if node_type in decision_types:
                complexity += 1
            elif node_type == "binary_expression":
                op = node.child_by_field_name("operator")
                op_text = self.text(op) if op is not None else ""
                if op_text in BINARY_OPS:
                    complexity += 1
            if node_type in ref_types:
                refs.add(self.text(node))
            stack.extend(node.named_children)
        return calls, sorted(refs), complexity

    # -- tree-sitter specific call helpers ---------------------------------- #

    def refs_and_names(self, root: Any) -> list[str]:
        """All identifier-like texts in the file, excluding import statements."""
        ref_types = REF_TYPES.get(self.language, {"identifier"})
        import_types = {"import_statement", "import_declaration", "use_declaration"}
        found: set[str] = set()
        stack: list[tuple[Any, bool]] = [(root, False)]
        while stack:
            node, in_import = stack.pop()
            inside = in_import or node.type in import_types
            if not inside and node.type in ref_types:
                found.add(self.text(node))
            for child in node.named_children:
                stack.append((child, inside))
        return sorted(found)

    def scan_dynamic_imports(self, root: Any) -> None:
        """Record require()/import() calls with literal arguments (JS/TS)."""
        if self.language not in {"javascript", "typescript"}:
            return
        for node in _walk_type(root, ("call_expression",)):
            func = node.child_by_field_name("function")
            if func is None:
                continue
            func_text = self.text(func).strip()
            if func_text not in {"require", "import"}:
                continue
            args = node.child_by_field_name("arguments")
            if args is None:
                continue
            strings = [c for c in args.named_children if c.type in ("string", "template_string")]
            if strings:
                module = self.text(strings[0]).strip("'\"`")
                if module and not module.startswith("$"):
                    self.add_import(module=module, names=["*"], is_from=True, line=self.line(node), is_dynamic=True)


# --------------------------------------------------------------------------- #
# JavaScript / TypeScript
# --------------------------------------------------------------------------- #


def _js_bases(node: Any, ex: _Extractor) -> list[str]:
    heritage = None
    for candidate in _walk_type(node, ("class_heritage",)):
        heritage = candidate
        break
    if heritage is None:
        return []
    base_types = {"identifier", "member_expression", "type_identifier", "generic_type", "call_expression"}
    # TypeScript puts the base inside an extends_clause; JavaScript keeps it directly.
    for child in heritage.named_children:
        if child.type != "extends_clause":
            continue
        value = child.child_by_field_name("value")
        if value is not None:
            base = _clean_type(ex.text(value))
            return [base] if base else []
        for sub in child.named_children:
            if sub.type in base_types:
                base = _clean_type(ex.text(sub))
                return [base] if base else []
    for child in heritage.named_children:
        if child.type in base_types:
            base = _clean_type(ex.text(child))
            return [base] if base else []
    return []


def _js_params(node: Any, ex: _Extractor) -> list[str]:
    params_node = node.child_by_field_name("parameters")
    if params_node is None:
        return []
    names: list[str] = []
    for child in params_node.named_children:
        if child.type in {"identifier", "required_parameter", "optional_parameter", "rest_pattern"}:
            if child.type == "identifier":
                names.append(ex.text(child))
            else:
                pattern = child.child_by_field_name("pattern")
                names.append(ex.text(pattern) if pattern is not None else ex.text(child))
        elif child.type in {"formal_parameters", "object_pattern", "array_pattern"}:
            names.append(ex.text(child)[:40])
    return names


def _js_is_async(ex: _Extractor, node: Any) -> bool:
    return any(child.type == "async" for child in node.children) or ex.text(node).lstrip().startswith("async")


def _extract_js(ex: _Extractor, root: Any) -> None:
    def visit(node: Any, cls: SymbolInfo | None, in_fn: bool) -> None:
        node_type = node.type
        if node_type in {"class_declaration", "abstract_class_declaration", "class"}:
            name_node = node.child_by_field_name("name")
            name = ex.text(name_node) if name_node is not None else "<anonymous>"
            decorators = [ex.text(c).lstrip("@") for c in node.children if c.type == "decorator"]
            body = node.child_by_field_name("body")
            symbol = ex.add_symbol(name, name, "class", node, decorators=decorators, bases=_js_bases(node, ex))
            if body is not None:
                for child in body.named_children:
                    visit(child, symbol, True)
            return
        if node_type == "method_definition":
            if cls is not None:
                name_node = node.child_by_field_name("name")
                name = ex.text(name_node) if name_node is not None else "<anonymous>"
                decorators = [ex.text(c).lstrip("@") for c in node.children if c.type == "decorator"]
                ex.add_symbol(
                    name, f"{cls.qualname}.{name}", "method", node, cls=cls,
                    body=node.child_by_field_name("body"), decorators=decorators,
                    params=_js_params(node, ex), is_async=_js_is_async(ex, node),
                )
            return
        if node_type in {"function_declaration", "generator_function_declaration"} and cls is None and not in_fn:
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                name = ex.text(name_node)
                ex.add_symbol(
                    name, name, "function", node, body=node.child_by_field_name("body"),
                    params=_js_params(node, ex), is_async=_js_is_async(ex, node),
                )
            return
        if node_type == "variable_declarator" and cls is None and not in_fn:
            name_node = node.child_by_field_name("name")
            value = node.child_by_field_name("value")
            if name_node is not None and name_node.type == "identifier":
                name = ex.text(name_node)
                if value is not None and value.type in {"arrow_function", "function_expression", "function", "generator_function"}:
                    ex.add_symbol(
                        name, name, "function", node, body=value,
                        params=_js_params(value, ex), is_async=_js_is_async(ex, value),
                    )
                else:
                    ex.add_symbol(name, name, "variable", node)
            return
        if node_type == "import_statement":
            source_node = node.child_by_field_name("source")
            if source_node is not None:
                module = ex.text(source_node).strip("'\"`")
                names: list[str] = []
                has_namespace = False
                for clause in _walk_type(node, ("import_clause",)):
                    for child in clause.named_children:
                        if child.type == "identifier":
                            names.append(ex.text(child))
                        elif child.type == "namespace_import":
                            has_namespace = True
                        elif child.type == "named_imports":
                            for spec in _walk_type(child, ("import_specifier",)):
                                nm = spec.child_by_field_name("name")
                                if nm is not None:
                                    names.append(ex.text(nm))
                            for spec in child.named_children:
                                if spec.type == "import_specifier":
                                    nm = spec.child_by_field_name("name")
                                    if nm is not None and ex.text(nm) not in names:
                                        names.append(ex.text(nm))
                    break
                ex.add_import(module=module, names=names or ["*"], is_from=True, line=ex.line(node))
                if has_namespace and not names:
                    pass
            return
        if node_type == "export_statement":
            ex.has_explicit_exports = True
            declaration = node.child_by_field_name("declaration")
            if declaration is not None:
                name_node = declaration.child_by_field_name("name")
                if name_node is not None:
                    ex.note_export(ex.text(name_node))
                if declaration.type == "lexical_declaration":
                    for declarator in _walk_type(declaration, ("variable_declarator",)):
                        nm = declarator.child_by_field_name("name")
                        if nm is not None:
                            ex.note_export(ex.text(nm))
                visit(declaration, cls, in_fn)
                return
            for spec in _walk_type(node, ("export_specifier",)):
                nm = spec.child_by_field_name("name")
                if nm is not None:
                    ex.note_export(ex.text(nm))
            if node.child_by_field_name("value") is not None and not list(_walk_type(node, ("export_specifier",))):
                ex.note_export("<default>")
            return
        entering_function = node_type in {"function_declaration", "function_expression", "arrow_function", "method_definition", "generator_function_declaration"}
        for child in node.named_children:
            visit(child, cls, in_fn or entering_function)

    visit(root, None, False)


# --------------------------------------------------------------------------- #
# Go
# --------------------------------------------------------------------------- #


def _go_params(node: Any, ex: _Extractor) -> list[str]:
    params_node = node.child_by_field_name("parameters")
    if params_node is None:
        return []
    names: list[str] = []
    for child in params_node.named_children:
        if child.type == "parameter_declaration":
            name_fields = ex.field_children(child, "name")
            for field in name_fields:
                names.append(ex.text(field))
        elif child.type == "variadic_parameter_declaration":
            name_fields = ex.field_children(child, "name")
            for field in name_fields:
                names.append("..." + ex.text(field))
    return names


def _extract_go(ex: _Extractor, root: Any) -> None:
    def visit(node: Any, top_level: bool) -> None:
        node_type = node.type
        if node_type == "function_declaration":
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                name = ex.text(name_node)
                ex.add_symbol(
                    name, name, "function", node, body=node.child_by_field_name("body"),
                    params=_go_params(node, ex), is_exported=name[:1].isupper(),
                )
            return
        if node_type == "method_declaration":
            name_node = node.child_by_field_name("name")
            receiver = node.child_by_field_name("receiver")
            receiver_type = "<receiver>"
            if receiver is not None:
                for param in _walk_type(receiver, ("parameter_declaration",)):
                    type_node = param.child_by_field_name("type")
                    if type_node is not None:
                        receiver_type = _clean_type(ex.text(type_node))
                    break
            if name_node is not None:
                name = ex.text(name_node)
                ex.add_symbol(
                    name, f"{receiver_type}.{name}", "method", node, body=node.child_by_field_name("body"),
                    class_name=receiver_type, params=_go_params(node, ex), is_exported=name[:1].isupper(),
                )
            return
        if node_type == "type_declaration":
            for spec in _walk_type(node, ("type_spec", "type_alias")):
                name_node = spec.child_by_field_name("name")
                type_node = spec.child_by_field_name("type")
                if name_node is None:
                    continue
                name = ex.text(name_node)
                kind = "class" if type_node is not None and type_node.type in {"struct_type", "interface_type"} else "variable"
                ex.add_symbol(name, name, kind, spec, is_exported=name[:1].isupper())
            return
        if node_type == "import_declaration":
            for spec in _walk_type(node, ("import_spec",)):
                path_node = spec.child_by_field_name("path")
                if path_node is None:
                    continue
                module = ex.text(path_node).strip('"`')
                alias_node = spec.child_by_field_name("name")
                ex.add_import(
                    module=module, alias=ex.text(alias_node) if alias_node is not None else None,
                    is_from=False, line=ex.line(spec),
                )
            return
        if node_type in {"var_declaration", "const_declaration"} and top_level:
            for spec in _walk_type(node, ("var_spec", "const_spec")):
                for name_node in ex.field_children(spec, "name"):
                    name = ex.text(name_node)
                    ex.add_symbol(name, name, "variable", spec, is_exported=name[:1].isupper())
            return
        for child in node.named_children:
            visit(child, top_level and node_type in {"source_file"})

    visit(root, True)


# --------------------------------------------------------------------------- #
# Rust
# --------------------------------------------------------------------------- #


def _rust_params(node: Any, ex: _Extractor) -> list[str]:
    params_node = node.child_by_field_name("parameters")
    if params_node is None:
        return []
    names: list[str] = []
    for child in params_node.named_children:
        if child.type == "parameter":
            pattern = child.child_by_field_name("pattern")
            names.append(ex.text(pattern) if pattern is not None else ex.text(child))
        elif child.type == "self_parameter":
            names.append("self")
    return names


def _rust_attrs(node: Any, ex: _Extractor) -> list[str]:
    """Collect preceding #[attribute_item] siblings as decorator-like strings."""
    attrs: list[str] = []
    prev = node.prev_named_sibling
    while prev is not None and prev.type == "attribute_item":
        text = ex.text(prev).strip()
        if text.startswith("#[") and text.endswith("]"):
            text = text[2:-1]
        attrs.append(text.strip())
        prev = prev.prev_named_sibling
    attrs.reverse()
    return attrs


def _extract_rust(ex: _Extractor, root: Any) -> None:
    def visit(node: Any, cls: SymbolInfo | None) -> None:
        node_type = node.type
        if node_type in {"struct_item", "enum_item", "trait_item", "union_item"}:
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                name = ex.text(name_node)
                ex.add_symbol(
                    name, name, "class", node, bases=[], is_exported=_has_child_type(node, "visibility_modifier"),
                    decorators=_rust_attrs(node, ex),
                )
            return
        if node_type == "impl_item":
            type_node = node.child_by_field_name("type")
            owner = _clean_type(ex.text(type_node)) if type_node is not None else "<impl>"
            owner_symbol = ex.find_class(owner)
            if owner_symbol is None:
                owner_symbol = ex.add_symbol(owner, owner, "class", node)
            body = node.child_by_field_name("body")
            if body is not None:
                for child in body.named_children:
                    visit(child, owner_symbol)
            return
        if node_type == "function_item":
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                name = ex.text(name_node)
                is_pub = _has_child_type(node, "visibility_modifier")
                qualname = f"{cls.qualname}::{name}" if cls is not None else name
                ex.add_symbol(
                    name, qualname, "method" if cls is not None else "function", node, cls=cls,
                    body=node.child_by_field_name("body"), params=_rust_params(node, ex),
                    is_exported=is_pub, decorators=_rust_attrs(node, ex),
                )
            return
        if node_type == "use_declaration":
            arg = node.child_by_field_name("argument")
            if arg is not None:
                _parse_rust_use(ex, ex.text(arg), ex.line(node))
            return
        if node_type in {"const_item", "static_item"}:
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                name = ex.text(name_node)
                ex.add_symbol(name, name, "variable", node, is_exported=_has_child_type(node, "visibility_modifier"))
            return
        for child in node.named_children:
            visit(child, cls)

    visit(root, None)


def _parse_rust_use(ex: _Extractor, raw: str, line: int) -> None:
    text = raw.strip()
    if "{" in text:
        prefix, _, rest = text.partition("{")
        prefix = prefix.rstrip(":").strip()
        inner = rest.split("}", 1)[0]
        entries = [part.strip() for part in inner.split(",") if part.strip()]
        if not entries:
            ex.add_import(module=prefix, names=["*"], is_from=True, line=line)
            return
        for entry in entries:
            name = entry.split(" as ")[0].strip()
            if name == "self":
                ex.add_import(module=prefix, names=["*"], is_from=True, line=line)
            elif name and name != "*":
                ex.add_import(module=f"{prefix}::{name}", names=[name], is_from=True, line=line)
        return
    path = text.split(" as ")[0].strip()
    parts = [p.strip() for p in path.split("::") if p.strip()]
    if not parts:
        return
    if parts[-1] == "*":
        ex.add_import(module="::".join(parts[:-1]), names=["*"], is_from=True, line=line)
        return
    leaf = parts[-1]
    module = path
    if leaf == "self" and len(parts) > 1:
        module = "::".join(parts[:-1])
        leaf = "*"
    ex.add_import(module=module, names=[leaf], is_from=True, line=line)


# --------------------------------------------------------------------------- #
# Java
# --------------------------------------------------------------------------- #


def _java_modifiers(ex: _Extractor, node: Any) -> str:
    for child in node.children:
        if child.type == "modifiers":
            return ex.text(child)
    return ""


def _java_annotations(ex: _Extractor, node: Any) -> list[str]:
    annotations: list[str] = []
    for child in node.children:
        if child.type == "modifiers":
            for sub in child.children:
                if sub.type in {"marker_annotation", "annotation"}:
                    text = ex.text(sub).lstrip("@")
                    annotations.append(text.split("(")[0].strip())
    return annotations


def _java_params(node: Any, ex: _Extractor) -> list[str]:
    params_node = node.child_by_field_name("parameters")
    if params_node is None:
        return []
    names: list[str] = []
    for child in params_node.named_children:
        if child.type in {"formal_parameter", "spread_parameter"}:
            name_node = child.child_by_field_name("name")
            if name_node is not None:
                names.append(ex.text(name_node))
            elif child.type == "spread_parameter":
                for ident in _walk_type(child, ("identifier",)):
                    names.append("..." + ex.text(ident))
                    break
    return names


def _extract_java(ex: _Extractor, root: Any) -> None:
    def visit(node: Any, cls: SymbolInfo | None) -> None:
        node_type = node.type
        if node_type in {
            "class_declaration", "interface_declaration", "enum_declaration",
            "record_declaration", "annotation_type_declaration",
        }:
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                name = ex.text(name_node)
                bases: list[str] = []
                superclass = node.child_by_field_name("superclass")
                if superclass is not None:
                    found = _first_type(superclass, {"type_identifier", "generic_type", "scoped_type_identifier"})
                    if found is not None:
                        bases.append(_clean_type(ex.text(found)))
                interfaces = node.child_by_field_name("interfaces")
                if interfaces is not None:
                    for type_node in _walk_type(interfaces, ("type_identifier", "generic_type", "scoped_type_identifier")):
                        bases.append(_clean_type(ex.text(type_node)))
                        break
                modifiers = _java_modifiers(ex, node)
                is_public = "public" in modifiers or node_type == "interface_declaration"
                symbol = ex.add_symbol(
                    name, name, "class", node, bases=[b for b in bases if b],
                    decorators=_java_annotations(ex, node), is_exported=is_public,
                )
                body = node.child_by_field_name("body")
                if body is not None:
                    for child in body.named_children:
                        visit(child, symbol)
            return
        if node_type in {"method_declaration", "constructor_declaration", "compact_constructor_declaration"}:
            name_node = node.child_by_field_name("name")
            if name_node is not None and cls is not None:
                name = ex.text(name_node)
                modifiers = _java_modifiers(ex, node)
                ex.add_symbol(
                    name, f"{cls.qualname}.{name}", "method", node, cls=cls,
                    body=node.child_by_field_name("body"), params=_java_params(node, ex),
                    decorators=_java_annotations(ex, node), is_exported="public" in modifiers,
                )
            return
        if node_type == "field_declaration" and cls is not None:
            modifiers = _java_modifiers(ex, node)
            for child in node.children:
                if child.type == "variable_declarator":
                    name_node = child.child_by_field_name("name")
                    if name_node is not None:
                        name = ex.text(name_node)
                        ex.add_symbol(
                            name, f"{cls.qualname}.{name}", "variable", child, cls=cls,
                            is_exported="public" in modifiers,
                        )
            return
        if node_type == "import_declaration":
            raw = ex.text(node).strip()
            inner = raw[len("import"):].strip() if raw.startswith("import") else raw
            if inner.startswith("static"):
                inner = inner[len("static"):].strip()
            inner = inner.rstrip(";").strip()
            if inner:
                is_wild = inner.endswith(".*")
                if is_wild:
                    ex.add_import(module=inner[:-2], names=["*"], is_from=True, line=ex.line(node))
                else:
                    parts = inner.split(".")
                    ex.add_import(module=inner, names=[parts[-1]], is_from=True, line=ex.line(node))
            return
        for child in node.named_children:
            visit(child, cls)

    visit(root, None)


_EXTRACTORS = {
    "javascript": _extract_js,
    "typescript": _extract_js,
    "go": _extract_go,
    "rust": _extract_rust,
    "java": _extract_java,
}


class TreeSitterParser(ParserBase):
    def __init__(self, language: str) -> None:
        if language not in SUPPORTED_LANGUAGES:
            raise ParserUnavailable(f"No tree-sitter parser for language: {language}")
        self.language = language
        self.parser_version = PARSER_VERSION
        self._parser = _load_parser(language)

    def parse(self, source: str, path_hint: str = "") -> ParsedFile:
        loc, blank, comment = count_text_lines(source)
        result = ParsedFile(language=self.language, parser_version=self.parser_version)
        result.metrics.loc = loc
        result.metrics.blank_lines = blank
        result.metrics.comment_lines = comment
        result.metrics.code_lines = max(0, loc - blank - comment)
        src = source.encode("utf-8", errors="replace")
        try:
            tree = self._parser.parse(src)
        except Exception as exc:  # pragma: no cover - grammar failure
            result.parse_error = f"{exc.__class__.__name__}: {exc}"
            return result
        root = tree.root_node
        if root is None:  # pragma: no cover
            result.parse_error = "Parser returned an empty tree"
            return result
        ex = _Extractor(self.language, src)
        try:
            _EXTRACTORS[self.language](ex, root)
            ex.scan_dynamic_imports(root)
            if self.language in {"javascript", "typescript"} and ex.exports:
                for symbol in ex.symbols:
                    if symbol.name in ex.exports:
                        symbol.is_exported = True
            result.referenced_names = ex.refs_and_names(root)
        except RecursionError:
            result.parse_error = "RecursionError: source nesting is too deep to analyze"
            return result
        except Exception as exc:  # malformed trees should never crash the pipeline
            result.parse_error = f"{exc.__class__.__name__}: {exc}"
            return result

        result.symbols = ex.symbols
        result.imports = ex.imports
        result.dynamic_refs = ex.dynamic_refs
        result.exports = sorted(ex.exports) if ex.exports else [
            s.name for s in ex.symbols if s.kind in {"class", "function", "variable"} and not s.is_private and s.is_exported
        ]
        if self.language in {"go", "java"}:
            result.exports = sorted({s.name for s in ex.symbols if s.is_exported and s.kind in {"class", "function"}})
        if self.language == "rust":
            result.exports = sorted({s.name for s in ex.symbols if s.is_exported and s.kind in {"class", "function"}})
        result.has_explicit_exports = ex.has_explicit_exports or self.language in {"rust"}
        if root.has_error and any(child.type == "ERROR" for child in root.children) and not ex.symbols:
            result.parse_error = "Tree-sitter recovered from syntax errors (no symbols extracted)"

        classes = [s for s in result.symbols if s.kind == "class"]
        functions = [s for s in result.symbols if s.kind == "function"]
        methods = [s for s in result.symbols if s.kind == "method"]
        complexities = [s.complexity for s in result.symbols if s.complexity is not None]
        result.metrics.classes = len(classes)
        result.metrics.functions = len(functions)
        result.metrics.methods = len(methods)
        result.metrics.complexity_sum = sum(complexities)
        result.metrics.complexity_max = max(complexities, default=0)
        return result
