"""Source recovery based on the decoded APK and explicit javac evidence."""
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path
from collections import defaultdict

from redexter.analysis.java_parser import parse_java_file, _make_parser


def restore_payload(project, decoded):
    main = project / "app/src/main"
    actions = []
    for folder, dest in (("lib", "jniLibs"), ("assets", "assets")):
        source = decoded / folder
        for item in sorted(source.rglob("*")):
            if not item.is_file() or item.is_symlink() or item.suffix in (".dex", ".apk"):
                continue
            target = main / dest / item.relative_to(source)
            if not target.exists():
                target.parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(item, target)
                actions.append(f"restored {target.relative_to(project)}")
    return actions


def recover_ids(java, res, package, decoded):
    """Recover IDs used from code only, requiring original resource table evidence."""
    public = decoded / "res/values/public.xml"
    if not public.exists():
        return 0
    names = {e.get("name") for e in ET.parse(public).getroot().findall("public")
             if e.get("type") == "id" and re.fullmatch(r"[a-zA-Z_]\w*", e.get("name", ""))}
    used = set()
    for f in java.rglob("*.java"):
        if f.name != "R.java":
            used.update(re.findall(r"(?<!android\.)\bR\.id\.(\w+)", f.read_text(errors="replace")))
    required = names & used
    for f in res.rglob("*.xml"):
        if not required:
            return 0
        body = f.read_text(errors="replace")
        required.difference_update(re.findall(r"@\+id/(\w+)", body))
        if f.parent.name.startswith("values"):
            try:
                required.difference_update(node.get("name") for node in ET.fromstring(body)
                                           if node.tag == "item" and node.get("type") == "id")
            except ET.ParseError:
                continue
    if required:
        root = ET.Element("resources")
        for name in sorted(required):
            ET.SubElement(root, "item", name=name, type="id")
        dest = res / "values/redexter_ids.xml"
        dest.parent.mkdir(parents=True, exist_ok=True)
        ET.ElementTree(root).write(dest, encoding="utf-8", xml_declaration=True)
    return len(required)


def repair_locals(java):
    """Replace JADX unknown local types only for initialized, inferable locals."""
    changes = []
    parser = _make_parser()
    pattern = re.compile(rb"(?m)^[ \t]*(\?\?)[ \t]+[a-zA-Z_$][\w$]*\s*=\s*([^;\n]+);")
    for path in sorted(java.rglob("*.java")):
        data = path.read_bytes()
        if b"??" not in data:
            continue
        for match in reversed(list(pattern.finditer(data))):
            expr = match[2].strip()
            if expr.startswith((b"null", b"{")) or b"->" in expr or b"::" in expr:
                continue
            start, end = match.span(1)
            candidate = data[:start] + b"var" + data[end:]
            node = parser.parse(candidate).root_node.descendant_for_byte_range(start, start + 3)
            if node.parent and node.parent.type == "local_variable_declaration" and not node.parent.has_error:
                data = candidate
                changes.append(f"inferred local type {path.relative_to(java)}:{node.start_point.row+1}")
        if data != path.read_bytes():
            path.write_bytes(data)
    return changes


def candidate_imports(project, diagnostics, package):
    """Supply only unambiguous project-local class imports and package R references."""
    root = (project / "app/src/main/java").resolve()
    sources = defaultdict(list)
    for path in root.rglob("*.java"):
        sources[path.stem].append(path)
    additions = defaultdict(set)
    for d in diagnostics:
        path = (project / d.file).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            continue
        symbol = re.fullmatch(r"class ([a-zA-Z_]\w*)", d.symbol)
        if d.message == "package R does not exist":
            additions[path].add(package + ".R")
        elif symbol and len(sources[symbol[1]]) == 1:
            decl = parse_java_file(sources[symbol[1]][0])
            name = decl.package + "." + symbol[1]
            if name in decl.classes:
                additions[path].add(name)
    for path, imports in additions.items():
        text = path.read_text()
        m = re.search(r"(?m)^package\s+([\w.]+);", text)
        if not m:
            continue
        imports = sorted(n for n in imports if n.rsplit(".", 1)[0] != m[1]
                         and not re.search(r"import\s+[\w.]+\." + re.escape(n.split(".")[-1]) + ";", text))
        if imports:
            yield path, text[:m.end()] + "".join(f"\nimport {n};" for n in imports) + text[m.end():]


def _literals_and_comments(text):
    data = text.encode()
    stack = [_make_parser().parse(data).root_node]
    while stack:
        node = stack.pop()
        if node.type in ("string_literal", "character_literal", "line_comment", "block_comment"):
            yield data[node.start_byte:node.end_byte]
        else:
            stack.extend(reversed(node.children))


def _restore_collection_calls(source, group):
    """Turn D8's static dispatch helpers back into Java collection calls."""
    rows = {d.line for d in group if d.symbol in {"variable EL", "variable CC"}}
    if not rows or not re.search(r"java\.util\.\w+\.(EL|CC)\.", source):
        return source
    methods = {
        b"java.util.List.EL": {b"sort": 2},
        b"java.util.Map.EL": {b"computeIfAbsent": 3, b"merge": 4},
        b"java.util.Comparator.EL": {b"thenComparingInt": 2},
        b"java.util.Comparator.CC": {b"comparingInt": 1},
    }
    data = source.encode()
    stack = [_make_parser().parse(data).root_node]
    edits = []
    while stack:
        node = stack.pop()
        stack.extend(node.named_children)
        if node.type != "method_invocation" or node.start_point.row + 1 not in rows or node.has_error:
            continue
        obj = node.child_by_field_name("object")
        name = node.child_by_field_name("name")
        args = node.child_by_field_name("arguments")
        if not obj or not name or not args or obj.text not in methods:
            continue
        items = args.named_children
        if methods[obj.text].get(name.text) != len(items):
            continue
        if obj.text.endswith(b".CC"):
            edits.append((obj.start_byte, obj.end_byte, obj.text[:-3]))
        elif items[0].type in {"method_invocation", "identifier", "field_access"}:
            # Edit spans around the receiver separately. It may contain its own CC call.
            comma = args.children[2]
            if comma.type == ",":
                edits.extend([(node.start_byte, items[0].start_byte, b""),
                              (items[0].end_byte, comma.end_byte, b"." + name.text + b"(")])
    for start, end, replacement in sorted(edits, reverse=True):
        data = data[:start] + replacement + data[end:]
    return data.decode()


def diagnostic_edits(project, diagnostics, package):
    """Suggest localized corrections only for the reported source line, before inference."""
    root = (project / "app/src/main/java").resolve()
    by_file = defaultdict(list)
    for d in diagnostics:
        path = (project / d.file).resolve()
        if path.is_relative_to(root) and path.is_file():
            by_file[path].append(d)
    for path, group in by_file.items():
        source = path.read_text()
        lines = source.splitlines(keepends=True)
        for d in group:
            i = d.line - 1
            if not 0 <= i < len(lines):
                continue
            line = lines[i]
            if d.message == "int cannot be dereferenced":
                line = re.sub(r'\bandroid\.R\.style\.([A-Z]\w*(?:\.\w+)+)',
                              lambda m: "android.R.style." + m[1].replace(".", "_"), line)
            if "Parcelable cannot be converted to" in d.message:
                line = re.sub(r'(for\s*\(\s*(?:final\s+)?([\w.]+)\s+\w+\s*:\s*\w+\.)getParcelableArrayListExtra\(',
                              r'\1<\2>getParcelableArrayListExtra(', line)
            if d.symbol == "variable CC":
                match = re.match(r'\s*(\w+)\.CC\.\$default\$(\w+)\(this(,\s*)?', line)
                if match and re.search(r'\bimplements\s+' + re.escape(match[1]) + r'\s*\{', source):
                    line = line[:match.start(1)] + f"{match[1]}.super.{match[2]}(" + line[match.end():]
            if d.symbol == "variable f$0":
                # Named enclosing classes allow Outer.this. Anonymous owners
                # require an unqualified call to a uniquely declared enclosing method.
                marker = re.findall(r'// from class: [\w.]+\$(\w+)\$\$ExternalSyntheticLambda\d+',
                                    "".join(lines[max(0, i-8):i]))
                call = re.search(r'\bthis\.f\$0\.(\w[\w$]*lambda\$[\w$]*|m\d+x[0-9a-f]{8})\(', line)
                if call and "lambda$" not in call[1] and not re.search(
                        r"JADX INFO: renamed from: lambda\$[^\n]+\n\s*/\* synthetic \*/ [\w.$]+ "
                        + re.escape(call[1]) + r"\(", source):
                    continue
                if marker and call and len(re.findall(r'\b' + re.escape(call[1]) + r'\(', source)) == 2:
                    if marker[-1].isdigit():
                        line = line.replace("this.f$0." + call[1], call[1], 1)
                    elif re.search(r'\bclass\s+' + marker[-1] + r'\b', source):
                        line = line.replace("this.f$0.", marker[-1] + ".this.", 1)
            lines[i] = line
        updated = _restore_collection_calls("".join(lines), group)
        if source != updated and list(_literals_and_comments(source)) == list(_literals_and_comments(updated)):
            yield path, updated


def _infer_missing_locals(lines, rows, original):
    """Parse sibling unknown types together so one cannot hide another."""
    candidates = {}
    masked = lines.copy()
    for row in rows:
        if not 0 <= row < len(lines):
            continue
        match = re.fullmatch(r"([ \t]*)\?\?\s+([A-Za-z_$][\w$]*);[ \t]*\n?", lines[row])
        if match:
            candidates[row] = (len(match[1]), match[2])
            # An equal-width type identifier keeps byte and line offsets stable.
            # It exists only in the parser input, never in the proposed source.
            masked[row] = lines[row].replace("??", "__", 1)
    if not candidates:
        return
    root = _make_parser().parse("".join(masked).encode()).root_node
    for row, (column, name) in candidates.items():
        node = root.descendant_for_point_range((row, column), (row, column + 2))
        if node.type == "type_identifier" and node.text == b"__":
            inferred = _local_type(node.parent, name, original)
            if inferred:
                lines[row] = lines[row].replace("??", inferred, 1)


def _local_type(decl, name, original):
    """Infer one declaration from assignments in the same lexical block."""
    if not decl or decl.type != "local_variable_declaration" or not decl.parent or decl.parent.type != "block":
        return
    block = decl.parent
    if block.has_error:
        return
    stack = [block]
    types = set()
    while stack:
        node = stack.pop()
        if node.end_byte <= decl.end_byte:
            continue
        if node.type in ("class_declaration", "lambda_expression", "class_body"):
            return
        if node.type == "assignment_expression":
            left = node.child_by_field_name("left")
            right = node.child_by_field_name("right")
            if left and right and left.text.decode() == name:
                if node.child_by_field_name("operator").text != b"=":
                    return
                value = right.text.decode()
                if value == "null":
                    types.add("null")
                elif value in ("true", "false") or (right.type == "binary_expression" and
                        right.child_by_field_name("operator") and right.child_by_field_name("operator").text in (b"==", b"!=", b"<", b">", b"<=", b">=", b"&&", b"||")):
                    types.add("boolean")
                elif re.fullmatch(r"-?\d+", value):
                    types.add("int")
                elif right.type == "string_literal":
                    types.add("String")
                elif right.type in ("object_creation_expression", "cast_expression"):
                    typ = right.child_by_field_name("type")
                    if not typ or not re.fullmatch(rb"[\w.$]+", typ.text):
                        return
                    types.add(typ.text.decode())
                elif value == "Collections.emptyList()" and "import java.util.Collections;" in original:
                    types.add("java.util.List")
                else:
                    return
        stack.extend(node.named_children)
    if "null" in types and types.intersection({"int", "boolean"}):
        return
    types.discard("null")
    if types == {"java.util.List", "ArrayList"} and "import java.util.ArrayList;" in original:
        types = {"java.util.List"}
    if len(types) == 1:
        return types.pop()


def declaration_edits(project, diagnostics, package):
    """Repair declaration errors in batches, subject to a trial compilation."""
    root = (project / "app/src/main/java").resolve()
    by_file = defaultdict(list)
    for d in diagnostics:
        path = (project / d.file).resolve()
        if path.is_relative_to(root) and path.is_file() and (
                "private access in" in d.message or "illegal start" in d.message
                or "already defined in class" in d.message):
            by_file[path].append(d)
    getters = {}
    for path, group in by_file.items():
        original = path.read_text()
        lines = original.splitlines(True)
        _infer_missing_locals(lines, {d.line - 1 for d in group if "illegal start" in d.message}, original)
        for row, message in sorted({(d.line - 1, d.message) for d in group}):
            if not 0 <= row < len(lines):
                continue
            duplicate = re.match(r"method (get\w+)\(\) is already defined in class ", message)
            if duplicate and row:
                alias = re.search(r"JADX INFO: renamed from: (get\w+), reason: from getter", lines[row-1])
                if alias and not re.search(r"\b" + alias[1] + r"\(\)", original):
                    lines[row] = re.sub(r"\b" + duplicate[1] + r"\(\)", alias[1] + "()", lines[row], count=1)
            private = re.fullmatch(r"(\w+) has private access in (\w+)", message)
            if not private or not row:
                continue
            # A Kotlin data class copy expanded by JADX may read inaccessible fields.
            # Only substitute a public final getter that returns that exact field.
            field, owner = private.groups()
            local = re.fullmatch(r"\s*" + owner + r" (\w+) = [^;]+;\s*", lines[row-1])
            cls = path.with_name(owner + ".java")
            if not local or not cls.is_file() or cls.is_symlink() or local[1] + ".copy(" not in lines[row]:
                continue
            if cls not in getters:
                getters[cls] = {}
                for method in parse_java_file(cls).methods:
                    getter = re.fullmatch(
                        r"public final [^({;]+ (get\w+)\(\)\s*\{\s*return this\.(\w+);\s*\}", method.source_text)
                    if getter and method.class_fqn.split(".")[-1] == owner:
                        getters[cls][getter[2]] = getter[1]
            getter = getters[cls].get(field)
            if getter == "get" + field[0].upper() + field[1:]:
                lines[row] = re.sub(r"\b" + local[1] + r"\." + field + r"\b(?=\s*:)",
                                    local[1] + "." + getter + "()", lines[row])
        updated = "".join(lines)
        if original != updated and list(_literals_and_comments(original)) == list(_literals_and_comments(updated)):
            yield path, updated
