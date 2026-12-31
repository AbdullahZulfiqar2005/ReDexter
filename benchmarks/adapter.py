"""Apply a single numeric request via the frozen editor. No Android observations."""
from redexter.rsmali.tree import Tree, create_tree, inventory
from redexter.rsmali.view import Field, rows


class Blocked(ValueError):
    pass


def apply_literal(project, identity, old, new):
    matches = []
    for i, row in enumerate(rows(project.doc)):
        if row.method != identity:
            continue
        for part in row.parts:
            if isinstance(part, Field) and part.bits and part.text == str(old):
                matches.append((i, row, part))
    if len(matches) != 1:
        target = next((m for m in project.doc.methods if m.identity == identity), None)
        reason = target.reason if target else "method absent"
        raise Blocked(reason or f"expected one mapped literal, found {len(matches)}")
    i, row, field = matches[0]
    lines = project.view.read_text().split("\n")
    lines[i] = "".join(str(new) if p is field else p if isinstance(p, str) else p.text
                       for p in row.parts)
    project.view.write_text("\n".join(lines))
    _, changes = project.compile()
    if len(changes) != 1 or changes[0].span != field.span:
        raise ValueError("unexpected source changes")
    return changes[0]


def translate(source, workspace, out, record, owner, request=None):
    record["stage"] = "import"
    create_tree(source, workspace)
    tree = Tree(workspace)
    record["classes"] = len(tree.classes)
    record["methods"] = sum(f["methods"] for f in tree.classes.values())
    record["readable"] = sum(f["readable"] for f in tree.classes.values())
    record["import"] = "passed"
    allowed = {}
    if request:
        record["stage"] = "edit"
        name, = [n for n, item in tree.classes.items() if item["owner"] == owner]
        project = tree.select(name)
        patch = apply_literal(project, owner + "->" + request["method"],
                              request["from"], request["to"])
        before = (source / name).read_bytes()
        a, b = patch.span.start, patch.span.end
        allowed[name] = before[:a] + patch.replacement + before[b:]
        record["edit"] = {"file": name, "line": patch.span.line, "start": a, "end": b,
                          "before": before[a:b].decode(), "after": patch.replacement.decode()}
    record["stage"] = "export"
    count = tree.write(out)
    if count != len(allowed) or inventory(out) != inventory(source):
        raise ValueError("unexpected export inventory or patch count")
    for name in inventory(source)[1]:
        expected = allowed[name] if name in allowed else (source / name).read_bytes()
        if (out / name).read_bytes() != expected:
            raise ValueError(f"unexpected change in {name}")
    record["export"] = "passed"
    record["token_edits"] = count
