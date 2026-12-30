"""Repair source references exposed by replacing decompiled libraries with their public APIs."""
from collections import defaultdict
import re

from redexter.analysis.java_parser import _make_parser
from redexter.stages.recovery import _literals_and_comments


def _walk(node):
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        stack.extend(reversed(current.named_children))


def _launch_calls(source):
    """Decode Kotlin's default-argument mask for a coroutine launch."""
    owner = "BuildersKt__Builders_commonKt"
    if "import kotlinx.coroutines." + owner + ";" not in source:
        return source
    data = source.encode()
    replacements = []
    for node in _walk(_make_parser().parse(data).root_node):
        if node.type != "method_invocation" or not node.text.startswith(b"BuildersKt__Builders_commonKt.launch$default("):
            continue
        args = node.child_by_field_name("arguments").named_children
        if len(args) != 6 or args[5].text != b"null" or args[4].text not in (b"1", b"2", b"3"):
            continue
        scope, ctx, start, body = [v.text for v in args[:4]]
        mask = int(args[4].text)
        if mask & 1:
            if ctx != b"null":
                continue
            ctx = b"kotlin.coroutines.EmptyCoroutineContext.INSTANCE"
        if mask & 2:
            if start != b"null":
                continue
            start = b"kotlinx.coroutines.CoroutineStart.DEFAULT"
        call = b"kotlinx.coroutines.BuildersKt.launch(" + b", ".join([scope, ctx, start, body]) + b")"
        if replacements and replacements[-1][1] > node.start_byte:
            return source  # overlapping nested calls must be resolved as a unit
        replacements.append((node.start_byte, node.end_byte, call))
    for start, end, replacement in reversed(replacements):
        data = data[:start] + replacement + data[end:]
    source = data.decode()
    if source.count(owner) == 1:
        source = source.replace("import kotlinx.coroutines." + owner + ";", "")
    return source


def _formatter_api(text):
    package = "com.github.mikephil.charting.formatter."
    for name in ("AxisValueFormatter", "ValueFormatter"):
        if f"import {package}{name};" not in text or f"implements {name} {{" not in text:
            continue
        text = text.replace(f"import {package}{name};", "import " + package + "ValueFormatter;")
        text = text.replace(f"implements {name} {{", "extends ValueFormatter {")
        if name == "AxisValueFormatter":
            text = re.sub(r"@Override(\s*//[^\n]*\n\s*public int getDecimalDigits\()", r"\1", text)
    return text


def library_edits(project, diagnostics, raw):
    root = (project / "app/src/main/java").resolve()
    original = (raw / "app/src/main/java").resolve()
    by_file = defaultdict(list)
    for d in diagnostics:
        path = (project / d.file).resolve()
        if path.is_relative_to(root) and path.is_file():
            by_file[path].append(d)
    for path, errors in by_file.items():
        before = path.read_text()
        source = _launch_calls(before)
        if "com.github.mikephil.charting.formatter." in source:
            source = _formatter_api(source)
        lines = source.splitlines(True)
        for d in errors:
            if not 1 <= d.line <= len(lines):
                continue
            line = lines[d.line-1]
            missing = re.fullmatch(r"class ([\w$]+)", d.symbol)
            if missing:
                name = missing[1]
                # An anonymous ServiceConnection, listener, etc. often has an
                # unnameable type, but its initializer identifies the interface.
                if "$" in name:
                    field = re.fullmatch(r"(\s*private (?:final )?)" + re.escape(name) + r" (\w+);\s*", line)
                    if field:
                        bases = re.findall(r"this\." + field[2] + r" = new ([\w.]+)\(\) \{ // from class: "
                                           r"(?:[\w$]+\.)*" + re.escape(name) + r"\s*$", source, re.M)
                        if len(bases) == 1:
                            line = line.replace(name, bases[0], 1)
                # A nested holder in a superclass argument needs its enclosing type.
                if (f"extends RecyclerView.Adapter<{name}>" in line and
                        re.search(r"\bclass " + name + r" extends RecyclerView\.ViewHolder\b", source)):
                    line = line.replace(f"Adapter<{name}>", f"Adapter<{path.stem}.{name}>")
            if d.symbol.startswith("method findChildViewById(") and "import androidx.tracing.Trace;" in source:
                trace = original / "androidx/tracing/Trace.java"
                if (trace.is_file() and "static View findChildViewById(View " in trace.read_text()
                        and "androidx.databinding:viewbinding" in (project / "app/build.gradle").read_text()):
                    line = line.replace("Trace.findChildViewById(", "androidx.viewbinding.ViewBindings.findChildViewById(")
            lines[d.line-1] = line
        source = "".join(lines)
        # JADX substitutes unrelated constants with the same numeric value.
        # Recover the exact decimal value from this APK before dropping the import.
        for d in errors:
            inaccessible = re.match(r"(\w+) is not public in ([\w.]+);", d.message)
            if not inaccessible:
                continue
            name, pkg = inaccessible.groups()
            statement = f"import {pkg}.{name};"
            ref = original / pkg.replace(".", "/") / (name + ".java")
            if statement not in source or not ref.is_file() or not ref.resolve().is_relative_to(original):
                continue
            for const, value in re.findall(r"public static final int ([A-Z_0-9]+) = (-?\d+);", ref.read_text()):
                source = re.sub(r"\b" + name + r"\." + const + r"\b", value, source)
            if not re.search(r"\b" + name + r"\b", source.replace(statement, "")):
                source = source.replace(statement, "")
        if source != before and list(_literals_and_comments(before)) == list(_literals_and_comments(source)):
            if _make_parser().parse(source.encode()).root_node.has_error:
                continue
            yield path, source


def synthetic_helpers(project, diagnostics, raw):
    """Reinstate imported D8 helpers that javac could not find in Maven libraries."""
    root = (project / "app/src/main/java").resolve()
    original = (raw / "app/src/main/java").resolve()
    imports = set()
    for d in diagnostics:
        if not d.symbol.startswith("class ") or "$$ExternalSynthetic" not in d.symbol:
            continue
        src = (project / d.file).resolve()
        if not src.is_relative_to(root) or not src.is_file():
            continue
        name = d.symbol[6:]
        imports.update(re.findall(r"(?m)^import ([\w.]+\." + re.escape(name) + r");", src.read_text()))
    seen = set()
    while imports and len(seen) < 60:
        fqn = min(imports)
        imports.remove(fqn)
        if fqn in seen or not re.fullmatch(r"(?:[\w$]+\.)+[\w$]+\$\$ExternalSynthetic\w+", fqn):
            continue
        seen.add(fqn)
        relative = fqn.replace(".", "/") + ".java"
        src = original / relative
        dst = root / relative
        if dst.exists() or not src.is_file() or not src.resolve().is_relative_to(original):
            continue
        if not dst.resolve().is_relative_to(root) or dst.is_symlink():
            continue
        text = src.read_text()
        pkg, _, name = fqn.rpartition(".")
        if (not text.startswith(f"package {pkg};") or f"class {name} " not in text
                or ("D8$$SyntheticClass" not in text and "/* synthetic */ class " + name not in text)
                or "Method not decompiled:" in text
                or _make_parser().parse(text.encode()).root_node.has_error):
            continue
        imports.update(re.findall(r"(?m)^import ([\w.$]+\$\$ExternalSynthetic\w+);", text))
        yield dst, text


def enum_subclasses(project, diagnostics, decoded):
    """Repair illegal 'enum extends' only where JADX lowered the parent to a class."""
    root = (project / "app/src/main/java").resolve()
    for path in sorted({(project / d.file).resolve() for d in diagnostics if "'{' expected" in d.message}):
        if not path.is_relative_to(root) or not path.is_file():
            continue
        text = path.read_text()
        match = re.search(r"(?m)^public final enum (\w+) extends (\w+) \{", text)
        if not match or match[1] != path.stem:
            continue
        parent = path.with_name(match[2] + ".java")
        if not parent.is_file() or parent.is_symlink():
            continue
        base = parent.read_text()
        if "Failed to restore enum class" not in base or not re.search(r"\bclass " + match[2] + r"\b", base):
            continue
        pkg = path.relative_to(root).parent.as_posix()
        prefix = "" if pkg in ("defpackage", ".") else pkg + "/"
        for directory in decoded.glob("smali*"):
            smali = directory / (prefix + match[1] + ".smali")
            if not smali.is_file() or not smali.resolve().is_relative_to(decoded.resolve()):
                continue
            header = smali.read_text()[:500].splitlines()
            if (header and header[0].endswith(" enum L" + prefix + match[1] + ";")
                    and ".super L" + prefix + match[2] + ";" in header):
                yield path, text[:match.start()] + match[0].replace(" enum ", " class ") + text[match.end():]
                break
