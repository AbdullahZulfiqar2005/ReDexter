"""Parse narrow i32 methods. Any uncertainty makes the entire method opaque."""
from __future__ import annotations

from collections import deque
import re

from .model import Document, Instruction, Invalid, Method, Span

from . import references as ref
from .switches import SWITCHES, extract
from .opcodes import FORMS, JUMPS, SHAPES

LABEL = r":[A-Za-z_][A-Za-z0-9_$]*"
REG = r"[vp](?:0|[1-9][0-9]{0,2})"
NUMBER = r"-?(?:0x[0-9a-fA-F]{1,8}|0|[1-9][0-9]{0,9})"
PATTERNS = {"r": REG, "t": LABEL, "n": NUMBER}


def signed(number: int, bits: int) -> int:
    if not -(1 << (bits - 1)) <= number < 1 << (bits - 1):
        raise Invalid(f"value {number} outside signed {bits}-bit range")
    return number


def _instruction(line: str, start: int, row: int, registers: dict[str, int], *, patterns=ref.PATTERNS) -> Instruction:
    span = Span(start, start + len(line), row)
    if re.fullmatch(LABEL, line):
        return Instruction("label", (line,), span, (span,))
    op = line.split()[0]
    if op in patterns:
        return ref.instruction(line, start, row, patterns=patterns)
    if op not in SHAPES:
        raise Invalid(f"unsupported {op}")
    form = FORMS[op]
    shape = form.shape
    pattern = r"[ \t]*,[ \t]*".join(f"({PATTERNS[k]})" for k in shape)
    match = re.fullmatch(re.escape(op) + r"[ \t]+" + pattern, line)
    if not match:
        raise Invalid(f"invalid operands for {op}")
    args = match.groups()
    spans = []
    for i, (kind, value) in enumerate(zip(shape, args), 1):
        spans.append(Span(start + match.start(i), start + match.end(i), row))
        if kind == "r":
            limit = 1 << form.registers[i-1]
            if value not in registers or registers[value] >= limit:
                raise Invalid(f"invalid register {value} for {op}")
        if kind == "n":
            signed(int(value, 0), form.literal_bits)
    return Instruction(op, args, span, tuple(spans))


def _verify(code: list[Instruction], params: set[str]) -> None:
    """Intersect defined registers at joins. Reject fall-through and dead code."""
    labels = {ins.args[0]: i for i, ins in enumerate(code) if ins.op == "label"}
    if len(labels) != sum(ins.op == "label" for ins in code):
        raise Invalid("duplicate label")
    # Relative branch offsets are measured in 16-bit code units.
    offsets = []
    pc = 0
    for ins in code:
        offsets.append(pc)
        pc += 0 if ins.op == "label" else 3 if ins.op in SWITCHES else FORMS[ins.op].width
    defined = {0: params}
    work = deque([0])
    while work:
        i = work.popleft()
        if i == len(code):
            raise Invalid("missing return or fall-through")
        ins = code[i]
        op, args = ins.op, ins.args
        edges = [] if op == "return" or op in JUMPS else [i + 1]
        form = FORMS.get(op)
        write = bool(form and form.writes)
        if op in SWITCHES:
            for target in args[2::2]:
                if target not in labels:
                    raise Invalid("missing switch case")
                edges.append(labels[target])
        if form and form.branch_bits:
            if args[-1] not in labels:
                raise Invalid(f"missing label {args[-1]}")
            target = labels[args[-1]]
            delta = offsets[target] - offsets[i]
            if not delta:
                raise Invalid("zero branch offset")
            signed(delta, form.branch_bits)
            edges.append(target)
        skip_dest = write and not form.reads_dest
        reads = {v for v in args[int(skip_dest):] if re.fullmatch(REG, v)}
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
    sig = ref.SIG.fullmatch(signature)
    if not sig or any(f not in {"public", "private", "protected", "static", "final"} for f in flags):
        raise Invalid("unsupported signature or modifiers")
    if not body:
        raise Invalid("missing frame")
    frame = re.fullmatch(r"\.(locals|registers)\s+(0|[1-9][0-9]{0,2})", body[0][0])
    if not frame:
        raise Invalid("unsupported frame")
    descriptors = re.findall(ref.TYPE, sig[2])
    argc = len(descriptors)
    receiver = int("static" not in flags)
    nlocals = int(frame[2]) - ((argc + receiver) if frame[1] == "registers" else 0)
    if nlocals < 0 or argc + receiver > 255 or nlocals + argc + receiver > 256:
        raise Invalid("unsupported frame size")
    names = {f"v{i}": "result" if i == 0 else f"temp{i}" for i in range(nlocals)}
    regs = {reg: i for i, reg in enumerate(names)}
    params = set()
    types = {}
    if receiver:
        regs["p0"] = nlocals
        types["p0"] = identity.split("->")[0]
    for i in range(argc):
        reg = f"p{i+receiver}"
        names[reg] = "count" if argc == 1 else chr(97+i) if i < 26 else f"arg{i}"
        regs[reg] = nlocals + i + receiver
        params.add(reg)
        types[reg] = descriptors[i]
        if descriptors[i] != "I":
            names[reg] = f"arg{i}"
    code = []
    body, switch = extract(body[1:])
    for line, start, row in body:
        if switch and switch.span.line == row:
            if switch.args[0] not in regs:
                raise Invalid("invalid switch register")
            code.append(switch)
            continue
        if re.fullmatch(r"\.line\s+[0-9]+", line):
            continue
        try:
            code.append(_instruction(line, start, row, regs))
        except Invalid as exc:
            raise Invalid(f"line {row} {exc}") from exc
    if sig[3] != "I" or "L" in sig[2] or any(ins.op in ref.PATTERNS for ins in code):
        ref.verify(code, regs, types, sig[3])
        if receiver:
            names["p0"] = "this"
    else:
        if receiver and any("p0" in ins.args for ins in code):
            raise Invalid("receiver is not an integer")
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
    parent = ""
    methods = []
    seen = set()
    pending = None
    offset = 0
    for row, raw in enumerate(source.splitlines(keepends=True), 1):
        start = offset
        offset += len(raw)
        clean = ref.clean_line(raw)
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
        elif parts[0] == ".super" and not pending and len(parts) == 2:
            parent = parts[1]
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
                if parent and identity.endswith(")V") and "static" not in flags:
                    from .instance import structured_method
                    try:
                        method = structured_method(identity, span, flags, body, parent, _instruction)
                    except Invalid:
                        method = _method(identity, span, flags, body)
                else:
                    method = _method(identity, span, flags, body)
                methods.append(method)
            except Invalid as exc:
                methods.append(Method(identity, span, reason=str(exc)))
            pending = None
        elif pending:
            body.append((line, start + raw.index(clean), row))
    if pending or not owner:
        raise Invalid("unterminated method" if pending else "missing class")
    return Document(source, owner, tuple(methods), parent)
