"""Readable lines with explicitly enumerated writable tokens."""
from __future__ import annotations

from dataclasses import asdict, dataclass

import re
from . import references as ref
from .partial import literals
from .switches import SWITCHES
from .model import Document, Instruction, Method, Span, digest
from .opcodes import (BINARY, CONDITIONS, CONSTANTS, JUMPS, LARGE, LITERALS,
                      MOVES, TWO_ADDR, UNARY)


@dataclass(frozen=True)
class Field:
    text: str
    span: Span
    bits: int = 0
    choices: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Row:
    method: str
    span: Span | None
    parts: tuple[str | Field, ...]
    statement: bool = False
    kind: str = ""

    @property
    def text(self):
        if len(self.parts) == 1 and isinstance(self.parts[0], str):
            return self.parts[0]
        return "".join(p if isinstance(p, str) else p.text for p in self.parts)


def _statement(method: Method, ins: Instruction, names: dict[str, str]) -> Row:
    op, args, span = ins.op, ins.args, ins.span
    opcode = Span(span.start, span.start + len(op), span.line)

    def operator(table, suffix=""):
        return Field(table[op.removesuffix(suffix)], opcode,
                     choices=tuple((symbol, key + suffix) for key, symbol in table.items()))

    def literal(bits):
        return Field(str(int(args[-1], 0)), ins.operands[-1], bits)

    if op == "label":
        return Row(method.identity, span, ("    " + args[0][1:] + ":",))
    if op in SWITCHES:
        cases = ", ".join(f"{k} -> {v[1:]}" for k, v in zip(args[1::2], args[2::2]))
        parts = ("switch " + names[args[0]] + " { " + cases + ", default -> next }",)
    elif op == "const-string":
        parts = (names[args[0]] + " = ", Field(args[1], ins.operands[1]))
    elif op in ref.PATTERNS:
        parts = (ref.display(ins, names),)
    elif op in JUMPS:
        parts = ("goto " + args[0][1:],)
    elif op == "return":
        parts = ("return " + names[args[0]],)
    elif op.startswith("if-"):
        zero = op.endswith("z")
        rhs = "0" if zero else names[args[1]]
        parts = ("if " + names[args[0]] + " ", operator(CONDITIONS, "z" if zero else ""),
                 " " + rhs + " goto " + args[-1][1:])
    else:
        dest = names[args[0]] + " = "
        if op in CONSTANTS:
            parts = (dest, literal(CONSTANTS[op]))
        elif op in MOVES:
            parts = (dest + names[args[1]],)
        elif op in TWO_ADDR:
            parts = (dest + names[args[0]] + " ", operator(TWO_ADDR), " " + names[args[1]])
        elif op in UNARY:
            parts = (dest, operator(UNARY), names[args[1]])
        elif op in LARGE:
            parts = (dest + names[args[1]] + " ", operator(LARGE), " ", literal(16))
        elif op in BINARY:
            parts = (dest + names[args[1]] + " ", operator(BINARY), " " + names[args[2]])
        elif op in LITERALS:
            parts = (dest + names[args[1]] + " ", operator(LITERALS), " ", literal(8))
        else:
            raise AssertionError(op)
    return Row(method.identity, span, ("    ", *parts), True)


def rows(doc: Document):
    title = doc.owner
    if doc.parent and any(m.structured or m.reason for m in doc.methods):
        title = ref.typename(doc.owner) + " extends " + ref.typename(doc.parent)
    yield Row("", None, ("// RSmali 1 · " + title,))
    for m in doc.methods:
        key = m.identity
        yield Row(key, None, ("",))
        if m.structured:
            yield from m.structured
        elif m.reason:
            sites = literals(doc, m)
            from .projection import project
            projected = project(doc, m, sites)
            if projected:
                yield from projected
            else:
                mode = "unique strings only" if sites else "read-only"
                yield Row(key, m.span, (f"raw smali {{ // {mode} · " + m.reason,))
                start = m.span.start
                for i, line in enumerate(doc.source[start:m.span.end].splitlines(keepends=True)):
                    span = Span(start, start + len(line), m.span.line + i)
                    raw = line.rstrip(b"\r\n")
                    if span.line in sites:
                        site, token = sites[span.line]
                        parts = ("    | " + raw[:site.start-start].decode(), Field(token, site),
                                 raw[site.end-start:].decode())
                    else:
                        parts = ("    | " + raw.decode(),)
                    yield Row(key, span, parts)
                    start = span.end
        else:
            name = key.split("->", 1)[1].split("(")[0]
            sig = ref.SIG.fullmatch(key.split("->", 1)[1])
            types = re.findall(ref.TYPE, sig[2])
            values = [v for k, v in m.aliases if k.startswith("p") and v != "this"]
            params = ", ".join(v + ": " + ref.typename(t) for v, t in zip(values, types, strict=True))
            header = " ".join((*m.flags, "fn", name)) + f"({params}) -> {ref.typename(sig[3])} {{"
            yield Row(key, m.span, (header,))
            names = dict(m.aliases)
            for ins in m.code:
                yield _statement(m, ins, names)
        end = m.span.end
        last = doc.source.rfind(b"\n", m.span.start, end - 1) + 1
        row_number = m.span.line + doc.source.count(b"\n", m.span.start, last)
        yield Row(key, Span(last, end, row_number), ("}",))


def render(doc: Document) -> bytes:
    return "".join(row.text + "\n" for row in rows(doc)).encode()


def mapping(doc: Document, displayed=None) -> dict:
    methods = {m.identity: {"sha256": digest(doc.source[m.span.start:m.span.end]),
                            "aliases": dict(m.aliases), "blocked": m.reason,
                            "span": vars(m.span).copy()} for m in doc.methods}
    lines = []
    for i, row in enumerate(rows(doc) if displayed is None else displayed, 1):
        if row.span:
            lines.append({"line": i, "method": row.method, "source": vars(row.span).copy(),
                          "fields": [asdict(p) for p in row.parts if isinstance(p, Field)]})
    return {"sha256": digest(doc.source), "methods": methods, "lines": lines}
