"""Read-only discovery over original Smali. A reviewed location can produce a new plan."""
from __future__ import annotations

import json
from pathlib import Path

from .edits import compile_view
from .model import Invalid, digest
from .parser import parse
from .partial import _STRING
from .project import _file, _json
from .references import check_string, clean_line, decode_string
from .tree import _describe, inventory
from .view import Field, rows


def _load(root, name, checksum):
    source = _file(root, name).read_bytes()
    if digest(source) != checksum:
        raise Invalid("source changed during discovery")
    return parse(source)


def _tokens(lines, literal):
    for index, raw in enumerate(lines):
        if b"const-string" not in raw:
            continue
        match = _STRING.fullmatch(clean_line(raw).decode())
        if not match:
            continue
        try:
            value = decode_string(match[2])
        except Invalid:
            continue
        if value == literal:
            yield index, match[2]


def _matches(doc, literal):
    for method in doc.methods:
        body = doc.source[method.span.start:method.span.end].splitlines()
        found = list(_tokens(body, literal))
        if not found:
            continue
        # Skip debug directives, blank lines and labels when showing neighboring code.
        instructions = [i for i, raw in enumerate(body)
                        if (line := clean_line(raw)) and not line.startswith((b".", b":"))]
        positions = {i: n for n, i in enumerate(instructions)}
        for index, token in found:
            pos = positions[index]
            context = [{"line": method.span.line + i, "text": body[i].decode()}
                       for i in instructions[max(0, pos - 2):pos + 3]]
            yield method, method.span.line + index, token, len(found), context


def discover(root: Path, literal: str, method=None, partition=None, limit=50, *, _reviewed=None):
    """Search all partitions. Hints affect ordering only, never authorization."""
    check_string(json.dumps(literal, ensure_ascii=False))
    if method is not None and ("->" not in method or "(" not in method):
        raise Invalid("expected full owner and method descriptor")
    if not 1 <= limit <= 1000:
        raise Invalid("limit must be between 1 and 1000")
    info = _describe(root)
    snapshot = digest(_json(info))
    candidates = []
    count = 0
    classes = 0
    owner = method.split("->", 1)[0] if method else None
    requested = []
    for name, item in info["files"].items():
        if "view" not in item:
            continue
        classes += 1
        doc = _load(root, name, item["sha256"])
        part = item["partition"]
        if any(m.identity == method for m in doc.methods):
            requested.append(part)
        fields = None
        for m, line, token, instances, context in _matches(doc, literal):
            if fields is None:
                fields = {(r.method, f.span.line, f.text): i
                          for i, r in enumerate(rows(doc), 1) for f in r.parts
                          if isinstance(f, Field) and not f.bits and not f.choices}
            view_line = fields.get((m.identity, line, token))
            scope = ("exact_method" if method == m.identity else "same_class"
                     if owner == doc.owner else "other_class" if owner else "unscoped")
            blocked = ("duplicate literal in method" if instances > 1 else
                       "no mapped string operand" if not view_line else None)
            site = dict(file=name, source_sha256=item["sha256"], partition=part,
                        owner=doc.owner, method=m.identity, source_line=line, view_line=view_line)
            identity = digest(_json([snapshot, literal, site]))
            rank = (scope != "exact_method", scope == "other_class",
                    partition is not None and partition != part, name, line)
            count += 1
            if _reviewed is not None and identity != _reviewed:
                continue
            candidates.append((rank, dict(**site, id=identity, scope=scope, occurrences=instances,
                                          blocked=blocked, context=context)))
            if len(candidates) > 2 * limit:
                candidates = sorted(candidates, key=lambda pair: pair[0])[:limit]
    return dict(schema=1, snapshot=snapshot, literal=literal, method=method, partition=partition,
                requested_method_partitions=requested, classes=classes, total=count,
                truncated=count > limit, candidates=[c for _, c in sorted(
                    candidates, key=lambda pair: pair[0])[:limit]])


def reviewed_plan(root, literal, reviewed, replacement, method=None, partition=None):
    """Rescan the actual source. No candidate report is used as a write instruction."""
    report = discover(root, literal, method, partition, limit=1, _reviewed=reviewed)
    site = next((s for s in report["candidates"] if s["id"] == reviewed), None)
    if not site:
        raise Invalid("stale or unknown reviewed candidate")
    return _plan(root, literal, site, replacement)


def unique_plan(tree, literal, replacement):
    """Search the worker's verified snapshot once. Parse all potential matches."""
    check_string(json.dumps(literal, ensure_ascii=False))
    root = tree.root / "original"
    if inventory(root) != (tree.info["folders"], list(tree.files)):
        report = discover(root, literal, limit=1)
        if report["total"] != 1:
            raise Invalid(f"found {report['total']} matching string literals. Use --project to select a site.")
        raise Invalid("source inventory changed. Reopen the project before matching strings.")
    count = 0
    for name, item in tree.classes.items():
        raw = tree.original(name)
        if b"const-string" not in raw or next(_tokens(raw.splitlines(), literal), None) is None:
            continue
        doc = parse(raw)
        for method, line, token, _, _ in _matches(doc, literal):
            count += 1
            if count == 1:
                view_line = next((i for i, row in enumerate(rows(doc), 1)
                                  if row.method == method.identity and any(
                                      isinstance(f, Field) and not f.bits and not f.choices
                                      and f.span.line == line and f.text == token for f in row.parts)), None)
                site = dict(file=name, source_sha256=item["sha256"], method=method.identity,
                            source_line=line, view_line=view_line,
                            blocked=None if view_line else "no mapped string operand")
    if count != 1:
        raise Invalid(f"found {count} matching string literals. Use --project to select a site.")
    return _plan(tree.root / "original", literal, site, replacement)


def _plan(root, literal, site, replacement):
    if site["blocked"]:
        raise Invalid(site["blocked"])
    if literal == replacement:
        raise Invalid("replacement must change the decoded string")
    token = check_string(json.dumps(replacement, ensure_ascii=False))
    doc = _load(root, site["file"], site["source_sha256"])
    view = list(rows(doc))
    row = view[site["view_line"] - 1]
    fields = [p for p in row.parts if isinstance(p, Field)]
    if len(fields) != 1 or fields[0].span.line != site["source_line"]:
        raise Invalid("inconsistent string mapping")
    after = "".join(token if isinstance(p, Field) else p for p in row.parts)
    lines = [r.text for r in view]
    lines[site["view_line"] - 1] = after
    result, patches = compile_view(doc, ("\n".join(lines) + "\n").encode())
    if len(patches) != 1 or patches[0].span != fields[0].span:
        raise Invalid("unexpected patch")
    if sum(m.identity == site["method"] for m, *_ in _matches(parse(result), replacement)) != 1:
        raise Invalid("replacement would create an ambiguous string")
    return {"schema": 1, "edits": [dict(file=site["file"], source_sha256=site["source_sha256"],
            method=site["method"], line=site["view_line"], before=row.text, after=after)]}
