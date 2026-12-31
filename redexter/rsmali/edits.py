"""Validate constrained view edits before splicing any source bytes."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .references import check_string, QUOTED
from .model import Document, Invalid, Span
from .parser import parse, signed
from .view import Field, Row, rows


@dataclass(frozen=True)
class Patch:
    span: Span
    replacement: bytes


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
            pattern += r"(-?(?:0|[1-9][0-9]{0,9}))" if part.bits else r"([+*^&|<>=!~-]{1,2})"
    match = re.fullmatch(pattern, line)
    if not match:
        raise Invalid("read-only text changed or invalid syntax")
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
    if len(lines) != len(baseline):
        raise Invalid("adding or removing lines is unsupported")
    patches = []
    for i, row in enumerate(baseline):
        if row.statement:
            lines[i] = lines[i].removesuffix(";")
        try:
            patches.extend(_patches(row, lines[i], doc.source))
        except Invalid as exc:
            raise Invalid(f"view line {i+1} {row.method} {exc}") from exc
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
    rebuilt = list(rows(parse(result)))
    # A replacement must not make a unique raw site ambiguous, even when
    # another editable string keeps the method header unchanged.
    def sites(items):
        return [(i, row.method) for i, row in enumerate(items)
                if any(isinstance(p, Field) for p in row.parts)]
    if sites(baseline) != sites(rebuilt):
        raise Invalid("edit changed available fields or created an ambiguous string")
    if [row.text for row in rebuilt] != lines:
        raise Invalid("reparsed output differs from requested view")
    return result, patches
