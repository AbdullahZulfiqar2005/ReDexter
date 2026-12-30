"""Parse narrow i32 methods. Any uncertainty makes the entire method opaque."""
from __future__ import annotations

from collections import deque
import re

from .model import Document, Instruction, Invalid, Method, Span

BINARY = {"add-int": "+", "sub-int": "-", "mul-int": "*",
          "and-int": "&", "or-int": "|", "xor-int": "^"}
LITERALS = {op + "/lit8": symbol for op, symbol in BINARY.items() if op != "sub-int"}
CONDITIONS = {"if-eq": "==", "if-ne": "!=", "if-lt": "<",
              "if-le": "<=", "if-gt": ">", "if-ge": ">="}
CONSTANTS = {"const/4": 4, "const/16": 16, "const": 32}
# Each shape is a sequence of register, literal and target operands.
SHAPES = {**dict.fromkeys(BINARY, "rrr"), **dict.fromkeys(LITERALS, "rrn"),
          **dict.fromkeys(CONSTANTS, "rn"), **dict.fromkeys(CONDITIONS, "rrt"),
          **{op + "z": "rt" for op in CONDITIONS},
          "move": "rr", "return": "r", "goto": "t"}
LABEL = r":[A-Za-z_][A-Za-z0-9_$]*"
REG = r"[vp](?:0|[1-9][0-9]{0,2})"
NUMBER = r"-?(?:0x[0-9a-fA-F]{1,8}|0|[1-9][0-9]{0,9})"
PATTERNS = {"r": REG, "t": LABEL, "n": NUMBER}


def signed(number: int, bits: int) -> int:
    if not -(1 << (bits - 1)) <= number < 1 << (bits - 1):
        raise Invalid(f"value {number} outside signed {bits}-bit range")
    return number


def _instruction(line: str, start: int, row: int, registers: dict[str, int]) -> Instruction:
    span = Span(start, start + len(line), row)
    if re.fullmatch(LABEL, line):
        return Instruction("label", (line,), span, (span,))
    op = line.split()[0]
    if op not in SHAPES:
        raise Invalid(f"unsupported {op}")
    shape = SHAPES[op]
    pattern = r"[ \t]*,[ \t]*".join(f"({PATTERNS[k]})" for k in shape)
    match = re.fullmatch(re.escape(op) + r"[ \t]+" + pattern, line)
    if not match:
        raise Invalid(f"invalid operands for {op}")
    args = match.groups()
    spans = []
    for i, (kind, value) in enumerate(zip(shape, args), 1):
        spans.append(Span(start + match.start(i), start + match.end(i), row))
        if kind == "r":
            limit = 16 if op in ("const/4", "move") or op in CONDITIONS else 256
            if value not in registers or registers[value] >= limit:
                raise Invalid(f"invalid register {value} for {op}")
        if kind == "n":
            signed(int(value, 0), CONSTANTS.get(op, 8))
    return Instruction(op, args, span, tuple(spans))


def _verify(code: list[Instruction], params: set[str]) -> None:
    """Intersect defined registers at joins. Reject fall-through and dead code."""
    labels = {ins.args[0]: i for i, ins in enumerate(code) if ins.op == "label"}
    if len(labels) != sum(ins.op == "label" for ins in code):
        raise Invalid("duplicate label")
    # Relative branch offsets are measured in 16-bit code units.
    offsets = []
    pc = 0
    widths = {"label": 0, "const/4": 1, "move": 1, "return": 1, "goto": 1, "const": 3}
    for ins in code:
        offsets.append(pc)
        pc += widths.get(ins.op, 2)
    defined = {0: params}
    work = deque([0])
    while work:
        i = work.popleft()
        if i == len(code):
            raise Invalid("missing return or fall-through")
        ins = code[i]
        op, args = ins.op, ins.args
        edges = [] if op in ("return", "goto") else [i + 1]
        write = op in BINARY or op in LITERALS or op in CONSTANTS or op == "move"
        if op == "goto" or op.startswith("if-"):
            if args[-1] not in labels:
                raise Invalid(f"missing label {args[-1]}")
            target = labels[args[-1]]
            delta = offsets[target] - offsets[i]
            if not delta:
                raise Invalid("zero branch offset")
            signed(delta, 8 if op == "goto" else 16)
            edges.append(target)
        reads = {v for v in args[int(write):] if re.fullmatch(REG, v)}
        if reads - defined[i]:
            raise Invalid(f"line {ins.span.line} reads an undefined register")
        after = defined[i] | ({args[0]} if write else set())
        for j in edges:
            merged = defined[j] & after if j in defined else after
            if merged != defined.get(j):
                defined[j] = merged
                work.append(j)
    if len(defined) != len(code):
        raise Invalid("unreachable instructions")


def _method(identity, span, flags, body):
    signature = identity.split("->", 1)[1]
    sig = re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$]*\((I*)\)I", signature)
    if not sig or any(f not in {"public", "private", "protected", "static", "final"} for f in flags):
        raise Invalid("unsupported signature or modifiers")
    if not body:
        raise Invalid("missing frame")
    frame = re.fullmatch(r"\.(locals|registers)\s+(0|[1-9][0-9]{0,2})", body[0][0])
    if not frame:
        raise Invalid("unsupported frame")
    argc = len(sig[1])
    receiver = int("static" not in flags)
    nlocals = int(frame[2]) - ((argc + receiver) if frame[1] == "registers" else 0)
    if nlocals < 0 or argc + receiver > 255 or nlocals + argc + receiver > 256:
        raise Invalid("unsupported frame size")
    names = {f"v{i}": "result" if i == 0 else f"temp{i}" for i in range(nlocals)}
    regs = {reg: i for i, reg in enumerate(names)}
    params = set()
    for i in range(argc):
        reg = f"p{i+receiver}"
        names[reg] = "count" if argc == 1 else chr(97+i) if i < 26 else f"arg{i}"
        regs[reg] = nlocals + i + receiver
        params.add(reg)
    code = []
    for line, start, row in body[1:]:
        if re.fullmatch(r"\.line\s+[0-9]+", line):
            continue
        try:
            code.append(_instruction(line, start, row, regs))
        except Invalid as exc:
            raise Invalid(f"line {row} {exc}") from exc
    _verify(code, params)
    return Method(identity, span, tuple(code), flags, tuple(names.items()))


def parse(source: bytes) -> Document:
    """Recognize structural directives on physical lines, keeping every input byte."""
    try:
        source.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise Invalid("expected UTF-8 Smali") from exc
    if b"\0" in source or re.search(rb"\r(?!\n)", source):
        raise Invalid("expected LF or CRLF Smali text")
    owner = ""
    methods = []
    seen = set()
    pending = None
    offset = 0
    for row, raw in enumerate(source.splitlines(keepends=True), 1):
        start = offset
        offset += len(raw)
        # Only ASCII instruction shapes with numeric operands can be editable.
        # Opaque methods always retain their full bytes, including quoted '#'.
        clean = raw.split(b"#", 1)[0].strip(b" \t\r\n")
        if not clean:
            continue
        line = clean.decode("utf-8")
        parts = line.split()
        if not parts:
            continue
        if parts[0] == ".class":
            if owner or pending or not re.fullmatch(r"L[^;\s]+;", parts[-1]):
                raise Invalid(f"line {row} invalid class declaration")
            owner = parts[-1]
        elif parts[0] == ".method":
            if not owner or pending or not re.fullmatch(r"[^()]+\([^()]*\).+", parts[-1]):
                raise Invalid(f"line {row} invalid method boundary")
            identity = owner + "->" + parts[-1]
            if identity in seen:
                raise Invalid(f"duplicate {identity}")
            seen.add(identity)
            pending = (identity, start, row, tuple(parts[1:-1]))
            body = []
        elif parts == [".end", "method"]:
            if not pending:
                raise Invalid(f"line {row} unexpected .end method")
            identity, opening, first, flags = pending
            span = Span(opening, offset, first)
            try:
                methods.append(_method(identity, span, flags, body))
            except Invalid as exc:
                methods.append(Method(identity, span, reason=str(exc)))
            pending = None
        elif pending:
            body.append((line, start + raw.index(clean), row))
    if pending or not owner:
        raise Invalid("unterminated method" if pending else "missing class")
    return Document(source, owner, tuple(methods))
