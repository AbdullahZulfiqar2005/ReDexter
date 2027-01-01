"""Validate constrained view edits before splicing any source bytes."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .arithmetic import before_return, eligible, lower
from .references import check_string, QUOTED
from .model import Document, Invalid, Span
from .parser import parse, signed
from .view import Field, Row, rows


@dataclass(frozen=True)
class Patch:
    span: Span
    replacement: bytes


class _ShapeMismatch(Invalid):
    """An edit outside the original operand grammar."""


def _patches(row: Row, line: str, source: bytes):
    if line == row.text:
        return
    fields = []
    pattern = ""
    for part in row.parts:
        if isinstance(part, str):
            pattern += re.escape(part)
        else:
            fields.append(part)
            if not part.bits and not part.choices:
                pattern += "(" + QUOTED + ")"
                continue
            if part.bits:
                pattern += r"(-?(?:0|[1-9][0-9]{0,9}))"
            else:
                pattern += "(" + "|".join(re.escape(k) for k, _ in part.choices) + ")"
    match = re.fullmatch(pattern, line)
    if not match:
        raise _ShapeMismatch("read-only text changed or invalid syntax")
    for field, token in zip(fields, match.groups()):
        if token == field.text:
            continue
        if field.bits:
            value = signed(int(token), field.bits)
            if str(value) != token:
                raise Invalid("use canonical decimal")
            original = source[field.span.start:field.span.end]
            result = hex(value) if b"0x" in original else token
        elif not field.choices:
            result = check_string(token)
        else:
            choices = dict(field.choices)
            if token not in choices:
                raise Invalid("allowed operators " + " ".join(choices))
            result = choices[token]
        yield Patch(field.span, result.encode())


def compile_view(doc: Document, view: bytes) -> tuple[bytes, list[Patch]]:
    try:
        text = view.decode().replace("\r\n", "\n").removesuffix("\n")
    except UnicodeDecodeError as exc:
        raise Invalid("expected UTF-8 view") from exc
    lines = text.split("\n")
    baseline = list(rows(doc))
    if len(lines) < len(baseline):
        raise Invalid("removing lines is unsupported")
    methods = {m.identity: m for m in doc.methods}
    patches = []
    inserted = set()
    i = 0
    for row in baseline:
        if i >= len(lines):
            raise Invalid("missing view lines")
        method = methods.get(row.method)
        try:
            if (row.statement and row.text.startswith("    return ") and len(lines) > len(baseline)
                    and lines[i].removesuffix(";") != row.text and eligible(method)):
                replacement, following = before_return(doc, method, row, lines, i)
                patches.append(Patch(row.span, replacement))
                inserted.update(range(i, following))
                i = following
            if row.statement:
                lines[i] = lines[i].removesuffix(";")
            try:
                patches.extend(_patches(row, lines[i], doc.source))
            except _ShapeMismatch:
                if not row.statement or not eligible(method):
                    raise
                ins = next(ins for ins in method.code if ins.span == row.span)
                patches.append(Patch(row.span, lower(method, lines[i], ins.args[0], ins.op)))
        except Invalid as exc:
            raise Invalid(f"view line {i+1} {row.method} {exc}") from exc
        i += 1
    if i != len(lines):
        raise Invalid("unexpected extra view lines")
    if not patches:
        return doc.source, []
    out = bytearray()
    cursor = 0
    for patch in patches:
        span = patch.span
        if not cursor <= span.start < span.end <= len(doc.source):
            raise Invalid("overlapping or invalid source ranges")
        out.extend(doc.source[cursor:span.start])
        out.extend(patch.replacement)
        cursor = span.end
    out.extend(doc.source[cursor:])
    result = bytes(out)
    updated = parse(result)
    if any(not before.reason and after.reason for before, after in zip(doc.methods, updated.methods, strict=True)):
        raise Invalid("edit broke method verification")
    rebuilt = list(rows(updated))
    # A replacement must not make a unique raw site ambiguous, even when
    # another editable string keeps the method header unchanged.
    def sites(items):
        return [(i, row.method) for i, row in enumerate(items)
                if any(isinstance(p, Field) for p in row.parts)]
    if sites(baseline) != sites([r for i, r in enumerate(rebuilt) if i not in inserted]):
        raise Invalid("edit changed available fields or created an ambiguous string")
    if [row.text for row in rebuilt] != lines:
        raise Invalid("reparsed output differs from requested view")
    return result, patches
