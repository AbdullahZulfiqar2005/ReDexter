"""Tree-sitter Java parser: extract classes, methods, exact signatures, and dependency graph."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import tree_sitter_java as tsjava
from tree_sitter import Language, Node, Parser


JAVA_LANGUAGE = Language(tsjava.language())


@dataclass
class JavaMethodInfo:
    file_path: Path
    package: str
    class_fqn: str          # e.g., com.redexter.counter.MainActivity or Outer$Inner
    name: str               # method name, or "<init>" for constructors
    return_type: str        # e.g., "int", "void", "String", "int[]"
    param_types: list[str]  # e.g., ["int", "String[]"]
    is_constructor: bool
    start_line: int         # 1-indexed inclusive
    end_line: int           # 1-indexed inclusive
    start_byte: int
    end_byte: int
    source_text: str
    imports: list[str] = field(default_factory=list)
    invoked_methods: list[str] = field(default_factory=list)
    original_owner: str = ""
    original_name: str = ""


@dataclass
class JavaFileSummary:
    file_path: Path
    package: str
    imports: list[str]
    classes: list[str]
    methods: list[JavaMethodInfo]
    referenced_types: set[str]


def _make_parser() -> Parser:
    return Parser(JAVA_LANGUAGE)


def _node_text(node: Node, src: bytes) -> str:
    return src[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _strip_generics(type_str: str) -> str:
    """Erase generic type parameters while keeping array brackets."""
    out: list[str] = []
    depth = 0
    for ch in type_str:
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth = max(0, depth - 1)
        elif depth == 0:
            out.append(ch)
    return "".join(out).strip()


def _extract_param_types(params_node: Node | None, src: bytes) -> list[str]:
    if params_node is None:
        return []
    result: list[str] = []
    for child in params_node.children:
        if child.type == "formal_parameter":
            type_node = child.child_by_field_name("type")
            dims = sum(_node_text(c, src).count("[") for c in child.children if c.type == "dimensions")
            if type_node is not None:
                t = _strip_generics(_node_text(type_node, src)) + ("[]" * dims)
                result.append(t)
        elif child.type == "spread_parameter":
            # varargs T... -> T[]
            type_node = None
            for c in child.children:
                if c.type not in ("modifiers", "...", "variable_declarator"):
                    type_node = c
                    break
            if type_node is not None:
                t = _strip_generics(_node_text(type_node, src)) + "[]"
                result.append(t)
    return result


def _extract_invocations(method_node: Node, src: bytes) -> list[str]:
    names: list[str] = []
    stack = [method_node]
    while stack:
        cur = stack.pop()
        if cur.type == "method_invocation":
            name_node = cur.child_by_field_name("name")
            if name_node is not None:
                names.append(_node_text(name_node, src))
        stack.extend(reversed(cur.children))
    return names


def parse_java_file(file_path: Path) -> JavaFileSummary:
    """Parse a Java file and return its package, imports, classes, methods, and type refs."""
    return parse_java_source(file_path.read_bytes(), file_path)


def parse_java_source(src: bytes, file_path: Path) -> JavaFileSummary:
    parser = _make_parser()
    tree = parser.parse(src)
    root = tree.root_node

    package = ""
    imports: list[str] = []
    classes: list[str] = []
    methods: list[JavaMethodInfo] = []
    referenced_types: set[str] = set()

    for child in root.children:
        if child.type == "package_declaration":
            for c in child.children:
                if c.type in ("scoped_identifier", "identifier"):
                    package = _node_text(c, src)
        elif child.type == "import_declaration":
            raw = _node_text(child, src).strip()
            raw = raw.removeprefix("import ").removeprefix("static ").rstrip(";").strip()
            imports.append(raw)

    def renamed(node):
        # Only adjacent JADX metadata, never arbitrary text inside the declaration.
        previous = node.prev_named_sibling
        while previous and previous.type in ("block_comment", "line_comment"):
            match = re.match(r"/\* JADX INFO: renamed from: ([\w$-]+(?:\.[\w$-]+)*), reason:", _node_text(previous, src))
            if match:
                return match[1]
            previous = previous.prev_named_sibling
        return ""

    def walk_type(node: Node, enclosing_fqn: str) -> None:
        name_node = node.child_by_field_name("name")
        if name_node is None:
            return
        simple_name = _node_text(name_node, src)
        if enclosing_fqn:
            fqn = f"{enclosing_fqn}${simple_name}"
        elif package:
            fqn = f"{package}.{simple_name}"
        else:
            fqn = simple_name
        classes.append(fqn)
        owner = renamed(node) if not enclosing_fqn else ""
        if owner and "." not in owner and package and package != "defpackage":
            owner = package + "." + owner

        body = node.child_by_field_name("body")
        if body is None:
            return
        for member in body.children:
            if member.type in ("class_declaration", "interface_declaration", "enum_declaration", "record_declaration"):
                walk_type(member, fqn)
            elif member.type == "method_declaration":
                m_name_node = member.child_by_field_name("name")
                m_type_node = member.child_by_field_name("type")
                m_params_node = member.child_by_field_name("parameters")
                if m_name_node is None or m_type_node is None:
                    continue
                m_name = _node_text(m_name_node, src)
                ret_type = _strip_generics(_node_text(m_type_node, src))
                param_types = _extract_param_types(m_params_node, src)
                methods.append(
                    JavaMethodInfo(
                        file_path=file_path,
                        package=package,
                        class_fqn=fqn,
                        name=m_name,
                        return_type=ret_type,
                        param_types=param_types,
                        is_constructor=False,
                        start_line=member.start_point[0] + 1,
                        end_line=member.end_point[0] + 1,
                        start_byte=member.start_byte,
                        end_byte=member.end_byte,
                        source_text=_node_text(member, src),
                        imports=list(imports),
                        invoked_methods=_extract_invocations(member, src),
                        original_owner=owner,
                        original_name=renamed(member) if member.type == "method_declaration" else "",
                    )
                )
            elif member.type == "constructor_declaration":
                m_params_node = member.child_by_field_name("parameters")
                param_types = _extract_param_types(m_params_node, src)
                methods.append(
                    JavaMethodInfo(
                        file_path=file_path,
                        package=package,
                        class_fqn=fqn,
                        name="<init>",
                        return_type="void",
                        param_types=param_types,
                        is_constructor=True,
                        start_line=member.start_point[0] + 1,
                        end_line=member.end_point[0] + 1,
                        start_byte=member.start_byte,
                        end_byte=member.end_byte,
                        source_text=_node_text(member, src),
                        imports=list(imports),
                        invoked_methods=_extract_invocations(member, src),
                        original_owner=owner,
                        original_name=renamed(member) if member.type == "method_declaration" else "",
                    )
                )

    for child in root.children:
        if child.type in ("class_declaration", "interface_declaration", "enum_declaration", "record_declaration"):
            walk_type(child, "")

    # Collect type identifiers for lightweight dependency graph construction
    stack = [root]
    while stack:
        cur = stack.pop()
        if cur.type == "type_identifier":
            referenced_types.add(_node_text(cur, src))
        stack.extend(cur.children)

    return JavaFileSummary(
        file_path=file_path,
        package=package,
        imports=imports,
        classes=classes,
        methods=methods,
        referenced_types=referenced_types,
    )


def find_enclosing_method(file_path: Path, line: int) -> JavaMethodInfo | None:
    """Find the innermost Java method or constructor enclosing a 1-indexed line number."""
    summary = parse_java_file(file_path)
    candidates = [m for m in summary.methods if m.start_line <= line <= m.end_line]
    if not candidates:
        return None
    # Pick innermost span (for nested classes)
    candidates.sort(key=lambda m: (m.end_line - m.start_line, m.start_line))
    return candidates[0]


def build_dependency_graph(java_root: Path) -> dict[str, set[str]]:
    """Build a file-level dependency graph (file_str -> set of dependency file_strs)."""
    summaries: list[JavaFileSummary] = []
    class_to_file: dict[str, str] = {}
    simple_to_files: dict[str, set[str]] = {}

    for path in sorted(java_root.rglob("*.java")):
        try:
            s = parse_java_file(path)
        except Exception:
            continue
        summaries.append(s)
        fstr = str(path.resolve())
        for cls in s.classes:
            class_to_file[cls] = fstr
            simple = cls.rsplit(".", 1)[-1].rsplit("$", 1)[-1]
            simple_to_files.setdefault(simple, set()).add(fstr)

    graph: dict[str, set[str]] = {}
    for s in summaries:
        fstr = str(s.file_path.resolve())
        deps: set[str] = set()
        for imp in s.imports:
            if imp in class_to_file and class_to_file[imp] != fstr:
                deps.add(class_to_file[imp])
        for ref in s.referenced_types:
            for target in simple_to_files.get(ref, set()):
                if target != fstr:
                    deps.add(target)
        graph[fstr] = deps
    return graph
