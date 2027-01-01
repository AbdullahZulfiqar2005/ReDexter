"""Small descriptor-checked, straight-line subset for objects and calls."""
import json
import re

from .model import Instruction, Invalid, Span

OBJ = r"L[A-Za-z_$][A-Za-z0-9_$/]*;"
TYPE = rf"(?:I|{OBJ})"
STRING = "Ljava/lang/String;"
SIG = re.compile(rf"([A-Za-z_$][\w$]*)\(((?:{TYPE})*)\)({TYPE}|V)")
QUOTED = r'"(?:[^"\\\x00-\x1f]|\\(?:["\'\\bfnrt]|u[0-9a-fA-F]{4}))*"'
REG = r"[vp](?:0|[1-9][0-9]{0,2})"
PATTERNS = {
    "const-string": rf"({REG}),\s*({QUOTED})",
    "new-instance": rf"({REG}),\s*({OBJ})",
    "move-object": rf"({REG}),\s*({REG})",
    "return-object": rf"({REG})",
    "return-void": "",
    "move-result": rf"({REG})",
    "move-result-object": rf"({REG})",
}
for kind in ("iget", "iput", "iget-object", "iput-object"):
    PATTERNS[kind] = rf"({REG}),\s*({REG}),\s*({OBJ})->([A-Za-z_$][\w$]*):({TYPE})"
for kind in ("invoke-static", "invoke-virtual", "invoke-direct", "invoke-interface"):
    PATTERNS[kind] = (rf"\{{\s*((?:{REG}(?:\s*,\s*{REG})*)?)\s*\}},\s*"
                      rf"({OBJ})->(<init>|[A-Za-z_$][\w$]*)\(((?:{TYPE})*)\)({TYPE}|V)")


def clean_line(raw):
    """A hash in a quoted string is data, even following an escaped quote."""
    if b'"' not in raw:
        return raw.partition(b"#")[0].strip(b" \t\r\n")
    quoted = escaped = False
    for i, value in enumerate(raw):
        if escaped:
            escaped = False
        elif quoted and value == 92:
            escaped = True
        elif value == 34:
            quoted = not quoted
        elif not quoted and value == 35:
            raw = raw[:i]
            break
    return raw.strip(b" \t\r\n")


def decode_string(token):
    if not re.fullmatch(QUOTED, token):
        raise Invalid("use a double-quoted string with supported escapes")
    # Smali accepts escaped apostrophes. Consume escapes in pairs so that
    # a literal backslash followed by an apostrophe stays a backslash.
    if "\\'" in token:
        token = re.sub(r"\\.", lambda m: "'" if m[0] == "\\'" else m[0], token)
    decoded = json.loads(token)
    if any(0xD800 <= ord(c) <= 0xDFFF or ord(c) == 0 for c in decoded):
        raise Invalid("unsupported NUL or unpaired surrogate")
    return decoded


def check_string(token):
    decode_string(token)
    return token


def typename(t):
    return {"I": "i32", STRING: "String", "V": "void"}.get(t, t[1:-1].replace("/", "."))


def instruction(line, start, row, *, patterns=PATTERNS):
    op = line.split()[0]
    suffix = patterns[op]
    match = re.fullmatch(op + (r"[ \t]+" + suffix if suffix else ""), line)
    if not match:
        raise Invalid(f"invalid {op} operands or string escapes")
    def offset(index):
        return start + len(line[:index].encode())
    spans = tuple(Span(offset(match.start(i)), offset(match.end(i)), row)
                  for i in range(1, len(match.groups()) + 1))
    return Instruction(op, match.groups(), Span(start, offset(len(line)), row), spans)


def verify(code, registers, types, result_type):
    from .opcodes import FORMS

    def require(reg, expected, bits=8):
        if registers.get(reg, 65536) >= (1 << bits) or types.get(reg) != expected:
            raise Invalid(f"expected {expected} in {reg} within {bits}-bit register range")

    def write(reg, descriptor, bits=8):
        if registers.get(reg, 65536) >= (1 << bits):
            raise Invalid(f"invalid destination {reg}")
        types[reg] = descriptor

    pending = fresh = None
    returned = False
    for ins in code:
        op, a = ins.op, ins.args
        if returned:
            raise Invalid("unreachable code after return")
        if pending and not op.startswith("move-result"):
            raise Invalid("call requires adjacent result")
        if fresh and op != "invoke-direct":
            raise Invalid("expected constructor")
        if op == "const-string":
            check_string(a[1])
            write(a[0], STRING)
        elif op == "new-instance":
            fresh = (a[0], a[1])
            write(a[0], "uninitialized")
        elif op == "move-object":
            t = types.get(a[1], "")
            if not t.startswith("L"):
                raise Invalid("expected object")
            require(a[1], t, 4)
            write(a[0], t, 4)
        elif op.startswith(("iget", "iput")):
            reg, obj, owner, _, t = a
            require(obj, owner, 4)
            if op.endswith("-object") != t.startswith("L"):
                raise Invalid("wrong field encoding")
            if op.startswith("iget"):
                write(reg, t, 4)
            else:
                require(reg, t, 4)
        elif op.startswith("invoke-"):
            operands, owner, name, params, ret = a
            regs = operands.replace(" ", "").replace("\t", "").split(",") if operands else []
            args = re.findall(TYPE, params)
            if len(regs) > 5 or len(regs) != len(args) + int(op != "invoke-static"):
                raise Invalid("call arity or encoding")
            if op == "invoke-direct":
                if name != "<init>" or ret != "V" or fresh != (regs[0], owner):
                    raise Invalid("expected matching constructor")
                require(regs[0], "uninitialized", 4)
            elif name == "<init>":
                raise Invalid("wrong constructor invocation")
            elif op != "invoke-static":
                require(regs[0], owner, 4)
            for reg, t in zip(regs[int(op != "invoke-static"):], args):
                require(reg, t, 4)
            if fresh:
                write(*fresh)
                fresh = None
            pending = None if ret == "V" else ret
        elif op.startswith("move-result"):
            if not pending or pending.startswith("L") != op.endswith("-object"):
                raise Invalid("wrong or missing call result")
            write(a[0], pending)
            pending = None
        elif op.startswith("return"):
            want = {"V": "return-void", "I": "return"}.get(result_type, "return-object")
            if op != want:
                raise Invalid("wrong return type")
            if a:
                require(a[0], result_type)
            returned = True
        elif op in FORMS and FORMS[op].writes:
            form = FORMS[op]
            for i, kind in enumerate(form.shape):
                if kind == "r" and (i or form.reads_dest):
                    require(a[i], "I", form.registers[i])
            write(a[0], "I")
        else:
            raise Invalid("mixed reference and branch flow is read-only")
    if not returned:
        raise Invalid("missing return")


def display(ins, names):
    op, a = ins.op, ins.args
    if op == "return-void":
        return "return"
    if op == "return-object":
        return "return " + names[a[0]]
    if op == "move-object":
        return names[a[0]] + " = " + names[a[1]]
    if op == "new-instance":
        return names[a[0]] + " = allocate " + typename(a[1])
    if op.startswith("move-result"):
        return names[a[0]] + " = callResult"
    if op.startswith(("iget", "iput")):
        field = names[a[1]] + "." + a[3]
        pair = [names[a[0]], field]
        return " = ".join(pair if op.startswith("iget") else reversed(pair))
    operands, owner, name, _, _ = a
    args = [names[r.strip()] for r in operands.split(",")] if operands else []
    target = typename(owner) if op == "invoke-static" else args.pop(0)
    return target + "." + ("init" if name == "<init>" else name) + "(" + ", ".join(args) + ")"
