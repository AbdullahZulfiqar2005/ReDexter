"""Small, evidence-driven Java repairs for recurring JADX control-flow losses."""
from collections import defaultdict
import re

from redexter.analysis.java_parser import parse_java_file
from redexter.analysis.smali_aligner import SmaliIndex, _strip_jadx_pkg_prefix


def _cleanup(source, block):
    """Recognize split catch-all tails with a shared close and rethrow in DEX.

    Only handle the two shapes below. In particular, a call following a successful
    close must remain outside the protected region and must not close twice.
    """
    if "throws Throwable" not in source or not re.search(r"\bth = th\d+;", source):
        return source
    code = "\n".join(ln.strip() for ln in block.body.splitlines()
                     if ln.strip() and not ln.strip().startswith(".line "))
    if code.count(".catchall ") != 2:
        return source
    tail = re.search(
        r"(?m)^:catchall_\w+\nmove-exception (\w+)\n(?:const/4 (\w+), 0x0\n)?"
        r"(:goto_\w+)\ninvoke-static \{(\w+)\}, " + re.escape(block.class_descriptor)
        + r"->(close\w*)\(L[\w/$]+;\)V\nthrow \1$", code)
    if not tail or not re.search(r"(?m)^goto " + re.escape(tail[3]) + "$", code[:tail.start()]):
        return source
    close = tail[5]
    if source.count(close + "(") < 2:
        return source
    head, sep, body = source.partition(" throws Throwable {")
    if not sep:
        return source
    # Resource acquisition and write share the same cleanup; getResponse-like
    # follow-up work occurs outside the catch-all in the bytecode.
    shape = re.fullmatch(
        r"(?s)(?P<prefix>.*?)(?P<type>[\w.]+) (?P<var>\w+);(?P<setup>[^{}]*)"
        r"try \{\s*(?P<acquire>(?P=var) = [^;{}]+;)\s*try \{\s*"
        r"(?P<work>[^{}]+?;)\s*" + close + r"\((?P=var)\);\s*(?P<ret>return [^;{}]+;)\s*"
        r"\} catch \(Throwable th\) \{\s*th = th;\s*" + close + r"\((?P=var)\);\s*throw th;\s*\}"
        r"\s*\} catch \(Throwable (?P<ex>th\d+)\) \{\s*th = (?P=ex);\s*(?P=var) = null;\s*\}\s*\}", body)
    if shape and tail[2] == tail[4] and re.search(
            r"\.annotation system Ldalvik/annotation/Throws;\s*value = \{\s*Ljava/io/IOException;\s*\}\s*\.end annotation", code):
        v = shape.groupdict()
        return (head + " throws java.io.IOException {" + v["prefix"] + v["type"] + " " + v["var"]
                + " = null;" + v["setup"] + "try {\n            " + v["acquire"] + "\n            "
                + v["work"] + "\n        } finally {\n            " + close + "(" + v["var"]
                + ");\n        }\n        " + v["ret"] + "\n    }")
    # A private reader with an explicit IOException fallback on both protected
    # regions. The other handler rethrows the original exception after cleanup.
    if (not head.startswith("private ") or "Ldalvik/annotation/Throws;" in code
            or code.count(".catch Ljava/io/IOException;") != 2 or tail[2]
            or not re.search(r'->' + close + r'\(L[\w/$]+;\)V\nconst-string (\w+), ""\n:\w+\nreturn-object \1', code)):
        return source
    reader = re.fullmatch(
        r"(?s)\s*(?P<typ>[\w.]+) (?P<dst>\w+) = null;\s*try \{\s*(?P=typ) (?P<src>\w+) = "
        r"(?P<acquire>new [^;{}]+;)\s*try \{(?P<work>.*?)" + close + r"\((?P=src)\);\s*"
        r"(?P<ret>return \w+;\s*\}\s*\})\s*\} catch \(IOException \w+\) \{\s*"
        r"(?P=dst) = (?P=src);\s*" + close + r'\((?P=dst)\);\s*return "";\s*\}'
        r"\s*catch \(Throwable th\) \{\s*th = th;\s*(?P=dst) = (?P=src);\s*"
        + close + r"\((?P=dst)\);\s*throw th;\s*\}\s*\} catch \(IOException \w+\) \{\s*\}"
        r"\s*catch \(Throwable (?P<ex>th\d+)\) \{\s*th = (?P=ex);\s*\}\s*\}", body)
    if not reader:
        return source
    v = reader.groupdict()
    return (head + " {\n        " + v["typ"] + " " + v["src"] + " = null;\n        try {\n            "
            + v["src"] + " = " + v["acquire"] + v["work"] + v["ret"]
            + '\n        } catch (IOException unused) {\n            return "";\n        } finally {\n            '
            + close + "(" + v["src"] + ");\n        }\n    }")


def _conditional_index(source, block, variable):
    """A skipped column leaves the output position unchanged at the loop join."""
    assignment = re.compile(r"(?m)^( +)(\w+) = " + re.escape(variable) + r";$")
    matches = list(assignment.finditer(source))
    if len(matches) != 1 or source.count("int " + variable + ";") != 1:
        return source
    match = matches[0]
    pos = match[2]
    if len(re.findall(r"\b" + re.escape(variable) + " = " + pos + r" \+ 1;", source)) != 2:
        return source
    if not re.search(r"\bint " + pos + r" = 0;", source):
        return source
    loop = list(re.finditer(r"(?m)^" + match[1][:-4] + r"for \([^\n]+ : [^\n]+\) \{\n", source[:match.start()]))
    if not loop:
        return source
    body = source[loop[-1].end():match.start()]
    if not body.lstrip().startswith("if (") or body.count("if (") != 2 or body.count(variable + " = ") != 2:
        return source
    # Require both increments to feed the same move and a branch that
    # bypasses it, with both column keys present in the original instructions.
    code = "\n".join(x.strip() for x in block.body.splitlines() if x.strip() and not x.strip().startswith(".line "))
    increments = re.findall(r"add-int/lit8 (\w+), (\w+), 0x1\n", code)
    keys = re.findall(r'"([^"]+)"\.equals\(', body)
    if len(keys) != 2 or any(f', "{k}"' not in code for k in keys):
        return source
    for tmp, index in increments:
        if increments.count((tmp, index)) != 2:
            continue
        if re.search(r"(:goto_\w+)\nmove " + index + ", " + tmp +
                     r"\ngoto (:goto_\w+)\n.*?if-eqz \w+, (:cond_\w+)\n.*?goto \1\n\3\n\2\n", code, re.S):
            start = loop[-1].end()
            return source[:start] + match[1] + variable + " = " + pos + ";\n" + source[start:]
    return source


def _duplicate_handler(source, block, row):
    """Remove an exact copy of a handler tail pasted into a normal loop path."""
    if ".catch Ljava/lang/Exception;" not in block.body:
        return source
    lines = source.splitlines(True)
    if not 0 <= row < len(lines) - 1 or not re.search(r"\be\b", lines[row]):
        return source
    if not any("while (true)" in line for line in lines[:row]):
        return source
    later = [i for i in range(row + 1, len(lines)) if "catch (Exception e) {" in lines[i]]
    if len(later) != 1:
        return source
    catch = later[0]
    end = next((i for i in range(catch + 1, len(lines)) if lines[i].strip() == "}"), catch)
    statements = [ln.strip() for ln in lines[catch + 1:end]]
    if not 2 <= len(statements) <= 4 or not re.fullmatch(r"return \w+;", statements[-1]):
        return source
    if [ln.strip() for ln in lines[row:row+len(statements)]] != statements:
        return source
    call = re.search(r"\.(\w+)\(", statements[0])
    if not call or block.body.count("->" + call[1] + "(") != 1:
        return source
    return "".join(lines[:row] + lines[row+len(statements):])


def _conditional_result(source, block, variable):
    """Restore the object reference carried through a skipped pair of branches."""
    match = re.search(r"(?m)^ +(\w+) = " + re.escape(variable) + ";$", source)
    if not match or block.return_desc.startswith("[") or not block.return_desc.startswith("L"):
        return source
    dest = match[1]
    typ = re.escape(block.return_desc[1:-1].rsplit("/", 1)[-1])
    init = re.search(r"(?m)^( +)" + typ + " " + variable + r";\n +"
                     + typ + " " + dest + " = null;$", source)
    if not init or len(re.findall(r"\b" + dest + r"\s*=(?!=)", source)) != 2:
        return source
    calls = re.findall(r"\b" + variable + r" = [\w.]+\.(\w+)\(", source)
    if len(calls) != 2 or calls[0] != calls[1] or "else if (" not in source[:match.start()]:
        return source
    code = "\n".join(line.strip() for line in block.body.splitlines()
                     if line.strip() and not line.strip().startswith((".line ", ".catch", ":try_")))
    invokes = r"->" + re.escape(calls[0]) + r"\([^\n]*\)" + re.escape(block.return_desc)
    flow = re.search(invokes + r"\nmove-result-object (\w+)\n(:goto_\w+)\nmove-object (\w+), \1\n"
                     r"goto (:goto_\w+)\n:cond_\w+\n.*?if-eqz \w+, (:cond_\w+)\n.*?" + invokes +
                     r"\nmove-result-object \1\ngoto \2\n\5\n\4\n", code, re.S)
    if not flow:
        return source
    register = flow[3]
    writes = re.findall(r"(?m)^([\w/-]+) " + register + r"(?:,|$)", code[:flow.start()])
    if [op for op in writes if op != "return-object"] != ["const/4"] or f"const/4 {register}, 0x0" not in code or f"return-object {register}" not in code:
        return source
    return source[:init.start()] + init[0].replace(variable + ";", variable + " = null;", 1) + source[init.end():]


def bytecode_edits(project, diagnostics, decoded):
    root = (project / "app/src/main/java").resolve()
    files = defaultdict(list)
    for d in diagnostics:
        path = (project / d.file).resolve()
        if path.is_relative_to(root) and path.is_file() and (
                d.symbol in ("variable th", "variable e") or "might not have been initialized" in d.message):
            files[path].append(d)
    for path, errors in files.items():
        index = SmaliIndex()
        data = path.read_bytes()
        for method in reversed(parse_java_file(path).methods):
            group = [d for d in errors if method.start_line <= d.line <= method.end_line]
            if not group:
                continue
            owner = (method.original_owner or method.class_fqn).replace(".", "/")
            for name in dict.fromkeys((owner, _strip_jadx_pkg_prefix(owner))):
                if "L" + name + ";" in index.by_class:
                    continue
                for directory in decoded.glob("smali*"):
                    file = directory / (name + ".smali")
                    if file.is_file() and file.resolve().is_relative_to(decoded.resolve()):
                        index._index_file(file)
            block = index.align(method).smali_block
            if not block:
                continue
            updated = method.source_text
            for d in sorted(group, key=lambda d: -d.line):
                if d.symbol == "variable e":
                    updated = _duplicate_handler(updated, block, d.line - method.start_line)
                if d.symbol == "variable th":
                    updated = _cleanup(updated, block)
                uninit = re.match(r"variable (\w+) might not have been initialized", d.message)
                if uninit:
                    updated = _conditional_index(updated, block, uninit[1])
                    updated = _conditional_result(updated, block, uninit[1])
            data = data[:method.start_byte] + updated.encode() + data[method.end_byte:]
        if data != path.read_bytes():
            yield path, data.decode()
