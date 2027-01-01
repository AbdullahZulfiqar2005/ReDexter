"""Separate the requested change from UI expectations. Work only on mapped tokens."""
from collections import Counter
import json
import re

from redexter.rsmali.model import Invalid
from redexter.rsmali.references import decode_string
from redexter.rsmali.view import Field, rows
from redexter.rsmali.tree import inventory

from .inputs import Blocked, partition


def coverage(tree):
    reasons, opcodes = Counter(), Counter()
    counts = Counter()
    partitions = Counter()
    for name, info in tree.classes.items():
        partitions[info["partition"]] += 1
        doc = tree.select(name).doc
        for method in doc.methods:
            counts["methods"] += 1
            if method.reason:
                reason = re.sub(r"^line \d+ ", "", method.reason)
                reasons[reason] += 1
            else:
                counts["readable"] += 1
                opcodes.update(i.op for i in method.code if i.op != "label")
        editable = {row.method for row in rows(doc) if any(isinstance(p, Field) for p in row.parts)}
        counts["editable"] += len(editable)
        counts["partial"] += sum(bool(m.reason) and m.identity in editable for m in doc.methods)
    return dict(classes=len(tree.classes), methods=counts["methods"], readable=counts["readable"],
                editable=counts["editable"], partial=counts["partial"], partitions=dict(partitions),
                blocked_methods=sum(reasons.values()), reasons=dict(reasons.most_common(30)),
                readable_opcodes=dict(opcodes))


def select_edit(tree, request):
    identity = request["method"]
    owner = identity.split("->", 1)[0]
    targets = [name for name, m in tree.classes.items()
               if m["owner"] == owner and m["partition"] == partition(request["dex"])]
    if len(targets) != 1:
        raise Blocked("owner absent or ambiguous in requested partition")
    project = tree.select(targets[0])
    method = next((m for m in project.doc.methods if m.identity == identity), None)
    if not method:
        raise Blocked("method absent")
    candidates = []
    before, after = request["from"], request["to"]
    for i, row in enumerate(rows(project.doc)):
        if row.method != identity:
            continue
        for field in row.parts:
            if not isinstance(field, Field) or field.choices:
                continue
            value = int(field.text) if field.bits else decode_string(field.text)
            if type(value) is type(before) and value == before:
                candidates.append((i, row, field))
    if method.reason and not candidates:
        from redexter.rsmali.partial import literals
        if not literals(project.doc, method):
            raise Blocked(method.reason)
    if len(candidates) != 1:
        raise Blocked(f"expected one editable literal, found {len(candidates)}")
    index, row, field = candidates[0]
    replacement = json.dumps(after, ensure_ascii=False)
    changed = "".join(replacement if p is field else p if isinstance(p, str) else p.text
                      for p in row.parts)
    lines = project.view.read_bytes().decode().split("\n")
    lines[index] = changed
    project.view.write_bytes("\n".join(lines).encode())
    try:
        _, patches = project.compile()
    except Invalid as exc:
        raise Blocked(str(exc)) from exc
    if len(patches) != 1 or patches[0].span != field.span:
        raise Invalid("unexpected patch range")
    return project, patches[0]


def export(source, tree, dest, request=None):
    if request and "review" in request:
        from redexter.rsmali.context import apply_context
        if request["review"].get("partition") != partition(request["dex"]):
            raise Blocked("reviewed partition mismatch")
        plan = {k: request[k] for k in ("from", "to", "method", "review")}
        try:
            return apply_context(source, dict(plan, schema=1), dest)
        except Invalid as exc:
            raise Blocked(str(exc)) from exc
    project = patch = None
    try:
        if request:
            project, patch = select_edit(tree, request)
        count = tree.write(dest)
        if count != int(bool(request)) or inventory(source) != inventory(dest):
            raise Invalid("file inventory or edit count changed")
        evidence = {"token_edits": count}
        for name in tree.files:
            expected = (source / name).read_bytes()
            if project and name == project.name:
                a, b = patch.span.start, patch.span.end
                evidence["change"] = dict(file=name, start=a, end=b, line=patch.span.line,
                                           before=expected[a:b].decode(), after=patch.replacement.decode())
                expected = expected[:a] + patch.replacement + expected[b:]
            if (dest / name).read_bytes() != expected:
                raise Invalid(f"unexpected bytes in {name}")
        return evidence
    finally:
        if request:
            # Restore even a rejected candidate before the next independent arm.
            from redexter.rsmali.view import render
            for name, item in tree.classes.items():
                if (item["owner"] == request["method"].split("->", 1)[0]
                        and item["partition"] == partition(request["dex"])):
                    original = tree.select(name)
                    original.view.write_bytes(render(original.doc))
