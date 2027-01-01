"""Structured projection for short instance methods ending in return-void.

Only fold a field read or call into its next consumer. A pending expression
may cross literal loads but never another effect or a control-flow join.
"""
import re

from . import references as ref
from .model import Invalid, Method
from .opcodes import CONSTANTS, JUMPS
from .view import Field, Row

TYPE = rf"(?:Z|{ref.TYPE})"
SIGNATURE = re.compile(rf"(<init>|[A-Za-z_$][\w$]*)\(((?:{TYPE})*)\)V")
PATTERNS = dict(ref.PATTERNS)
for kind in ("invoke-direct", "invoke-virtual", "invoke-interface", "invoke-static", "invoke-super"):
    PATTERNS[kind] = ref.PATTERNS["invoke-virtual"].replace(ref.TYPE, TYPE)


def require(condition):
    if not condition:
        raise Invalid("unsupported instance flow")


def call_regs(ins):
    return [reg.strip() for reg in ins.args[0].split(",")] if ins.args[0] else []


def structured_method(identity, span, flags, body, parent, instruction):
    owner, signature = identity.split("->", 1)
    sig = SIGNATURE.fullmatch(signature)
    require(sig and body and len(body) <= 1024 and re.fullmatch(ref.OBJ, parent))
    require(set(flags) <= {"public", "protected", "private", "final", "constructor"})
    constructor = sig[1] == "<init>"
    require(constructor == ("constructor" in flags) and (not constructor or not sig[2]))
    params = re.findall(TYPE, sig[2])
    frame = re.fullmatch(r"\.(locals|registers)\s+(0|[1-9]\d{0,2})", body[0][0])
    require(frame)
    count = len(params) + 1
    local = int(frame[2]) - (count if frame[1] == "registers" else 0)
    require(0 <= local and local + count <= 256)
    regs = {f"v{i}": i for i in range(local)}
    regs.update({f"p{i}": local + i for i in range(count)})
    code = tuple(instruction(line, start, number, regs, patterns=PATTERNS)
                 for line, start, number in body[1:] if not re.fullmatch(r"\.line\s+[0-9]+", line))
    require(code and code[-1].op == "return-void")
    require(any(i.op.startswith("invoke-") for i in code))
    names = {"p0": "this"}
    types = {"p0": owner}
    args = []
    for i, desc in enumerate(params, 1):
        reg = f"p{i}"
        name = f"arg{i}"
        if len(params) == 1:
            name = {"Z": "flag", "Landroid/os/Bundle;": "state"}.get(desc, name)
            if signature == "onWindowFocusChanged(Z)V" and parent == "Landroid/app/Activity;":
                name = "hasFocus"
        names[reg], types[reg] = name, desc
        args.append(name + ": " + ("bool" if desc == "Z" else ref.typename(desc)))
    prefix = " ".join(f for f in flags if f != "constructor")
    term = "constructor" if constructor else "fn " + sig[1]
    header = f"{prefix} {term}({', '.join(args)})".strip()
    lines = [Row(identity, span, (header + (" {" if constructor else " -> void {"),))]

    def emit(ins, *parts, indent="    "):
        fields = [p for p in parts if isinstance(p, Field)]
        # Preserve one source line per mapped literal for discovery and the editor.
        require(len(fields) <= 1)
        lines.append(Row(identity, fields[0].span if fields else ins.span, (indent, *parts), True))

    if constructor:
        require(len(code) == 2 and code[0].op == "invoke-direct" and
                code[0].args == ("p0", parent, "<init>", "", "V"))
        emit(code[0], "super()")
    else:
        _body(code[:-1], owner, parent, regs, types, names, emit)
    return Method(identity, span, code, flags, tuple(names.items()), structured=tuple(lines))


def _body(code, owner, parent, regs, types, names, emit):
    # A single terminal guard, optionally followed by an else arm.
    jumps = [i for i, ins in enumerate(code) if ins.op.startswith("if-")]
    if not jumps:
        require(_block(code, owner, parent, regs, types, names, emit) is None)
        return
    require(len(jumps) == 1)
    pos = jumps[0]
    branch = code[pos]
    require(branch.op in ("if-eqz", "if-nez"))
    reg, label = branch.args
    labels = [i for i, ins in enumerate(code) if ins.op == "label"]
    require(len(labels) in (1, 2) and pos + 1 < labels[0] and labels[-1] == len(code)-1)
    split = labels[0]
    require(code[split].args == (label,))
    # Branch taken on zero means the fall-through block handles nonzero.
    test = _block(code[:pos], owner, parent, regs, types, names, emit, guard=reg)
    nonzero = branch.op == "if-eqz"
    if types[reg] == "Z":
        condition = ("" if nonzero else "!") + test
    else:
        zero = "null" if types[reg].startswith("L") else "0"
        condition = test + (" != " if nonzero else " == ") + zero
    emit(branch, "if " + condition + " {")
    end = split
    if len(labels) == 2:
        end -= 1
        require(code[end].op in JUMPS and code[end].args == code[-1].args and
                code[-1].args != (label,) and split + 1 < labels[1])
    require(pos + 1 < end)
    def nested(ins, *parts):
        emit(ins, *parts, indent="        ")

    _block(code[pos+1:end], owner, parent, regs, types.copy(), names.copy(), nested)
    if len(labels) == 2:
        emit(code[split], "} else {")
        _block(code[split+1:-1], owner, parent, regs, types.copy(), names.copy(), nested)
    emit(code[-1], "}")


def _block(code, owner, parent, regs, types, aliases, emit, guard=None):
    values = dict(aliases)
    pending = None
    constants = {}
    skip = False

    def take(reg, expected):
        nonlocal pending
        if reg in constants:
            literal = constants.pop(reg)
            token = literal.args[1]
            loc = literal.operands[1]
            if literal.op == "const-string":
                require(expected.startswith("L"))
                return Field(token, loc)
            number = int(token, 0)
            if expected.startswith("L"):
                require(number == 0)
                return "null"
            if expected == "Z":
                require(number in (0, 1))
                choices = (("false", "0x0"), ("true", "0x1"))
                return Field("true" if number else "false", loc, choices=choices)
            require(expected == "I")
            return Field(str(number), loc, CONSTANTS[literal.op])
        actual = types.get(reg)
        require(reg in values and (actual == expected or
                (actual.startswith("L") and expected.startswith("L"))))
        if reg == pending:
            pending = None
            return values.pop(reg)
        return values[reg]

    for index, ins in enumerate(code):
        if skip:
            skip = False
            continue
        op, a = ins.op, ins.args
        nxt = code[index+1] if index+1 < len(code) else None
        if op in CONSTANTS or op == "const-string":
            reg = a[0]
            require(reg in regs and reg != "p0" and reg != pending and reg not in constants)
            if op == "const-string":
                ref.check_string(a[1])
            values.pop(reg, None)
            constants[reg] = ins
            continue
        if op == "iget-object":
            dest, receiver, cls, field, desc = a
            require(pending is None and not constants and receiver == "p0" and cls == owner
                    and desc.startswith("L") and dest != "p0" and regs.get(dest, 16) < 16 and regs["p0"] < 16)
            values[dest], types[dest], pending = "this." + field, desc, dest
            continue
        if op == "iput-object":
            src, receiver, cls, field, desc = a
            require(src == pending and receiver == "p0" and cls == owner and desc == types[src]
                    and regs[src] < 16 and regs["p0"] < 16 and not constants)
            emit(ins, "this." + field + " = ", take(src, desc))
            continue
        new = op == "new-instance"
        if new:
            require(nxt and nxt.op == "invoke-direct" and pending is None and not constants)
            dest, allocated = a
            require(dest != "p0")
            ins, op, a, skip = nxt, nxt.op, nxt.args, True
        require(op.startswith("invoke-"))
        _, cls, name, descriptors, result = a
        operands = call_regs(ins)
        formal = re.findall(TYPE, descriptors)
        require(len(operands) == len(formal) + int(op != "invoke-static")
                and len(operands) <= 5 and all(regs.get(r, 16) < 16 for r in operands))
        if new:
            require(operands.pop(0) == dest and dest not in operands and cls == allocated
                    and name == "<init>" and result == "V")
            callee = "new " + ref.typename(cls)
        else:
            require(name != "<init>")
            if op == "invoke-static":
                receiver = ref.typename(cls)
            else:
                reg = operands.pop(0)
                require(reg not in constants)
                if op in ("invoke-super", "invoke-direct"):
                    require(reg == "p0" and cls == (parent if op == "invoke-super" else owner))
                if op == "invoke-virtual":
                    require(types.get(reg) == cls or (reg == "p0" and cls == parent))
                receiver = "super" if op == "invoke-super" else take(reg, cls)
            callee = receiver + "." + name
        parts = [callee + "("]
        for i, (reg, desc) in enumerate(zip(operands, formal)):
            if i:
                parts.append(", ")
            value = take(reg, desc)
            # A constant can feed several calls. Bind it once, never duplicate a writable span.
            if isinstance(value, Field) and _used_again(code, index, reg):
                var = {"Z": "enabled", "I": "number"}.get(desc, "text")
                if var in values.values():
                    var += str(index)
                emit(ins, "val " + var + " = ", value)
                values[reg], types[reg] = var, desc
                value = var
            parts.append(value)
        parts.append(")")
        require(pending is None and not constants)
        if new or result != "V":
            require(all(isinstance(p, str) for p in parts))
            if not new:
                require(result.startswith("L") and nxt and nxt.op == "move-result-object")
                dest, skip = nxt.args[0], True
                require(dest in regs and dest != "p0")
            values[dest], types[dest], pending = "".join(parts), cls if new else result, dest
        else:
            emit(ins, *parts)
    require(not constants and (pending is None or pending == guard))
    if guard is not None:
        require(guard in values and guard != "p0")
        aliases.clear()
        aliases.update(values)
        if pending:
            aliases.pop(pending)
        return values[guard]


def _used_again(code, index, reg):
    for ins in code[index+1:]:
        if ins.op.startswith("invoke-"):
            if reg in call_regs(ins):
                return True
        elif ins.args and ins.args[0] == reg:
            return ins.op == "iput-object"
    return False
