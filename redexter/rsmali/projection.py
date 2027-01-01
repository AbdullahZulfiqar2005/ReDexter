"""Read-only instruction projection for methods outside the verified grammar.

No reconstructed expression is compiled. Edits target only mapped original operands.
"""
import re

from .model import Span
from .partial import _TYPE, _FRAME
from .references import clean_line

PRIMITIVES = dict(V="void", Z="bool", B="byte", C="char", S="short",
                  I="i32", J="i64", F="f32", D="f64")
SIGNATURE = re.compile(rf"([^()\s]+)\(((?:{_TYPE})*)\)(V|{_TYPE})")
FIELD = re.compile(rf"(L[^;\s]+;)->([^:\s]+):({_TYPE})")
CALL = re.compile(rf"invoke-(virtual|static|interface|direct|super)(/range)?\s+"
                  rf"\{{([^}}]*)\}},\s*({_TYPE})->(.+)")
REGISTER = re.compile(r"[vp][0-9]{1,5}")
LABEL = re.compile(r":[\w$-]+")
SKIP = re.compile(r"\.(?:line\s+[0-9]+|(?:end |restart )?(?:local|param)\b.*|prologue|epilogue)")
CONDITIONS = dict(eq="==", ne="!=", gt=">", ge=">=", lt="<", le="<=")
BINARY = dict(add="+", sub="-", mul="*", div="/", rem="%",
              xor="^", shl="<<", shr=">>", ushr=">>>")
BINARY.update({"and": "&", "or": "|"})
WIDE = {"D", "J"}


def typename(t):
    base = t.lstrip("[")
    return PRIMITIVES.get(base, base[1:-1].replace("/", ".")) + "[]" * (len(t) - len(base))


def check(ok):
    if not ok:
        raise ValueError("keep original instruction")


def literal(value):
    check(re.fullmatch(r"-?(?:0x[0-9a-fA-F]{1,16}|[0-9]{1,20})[LlSsTt]?", value))
    return str(int(value.rstrip("LlSsTt"), 0))


class Registers:
    def __init__(self, types, static, frame, body, debug):
        self.params = [] if static else ["receiver"]
        self.aliases = {}
        self.static = static
        self.args = []
        reserved = {"this", "receiver", "super", "return", "null", "if", "else", "true", "false",
                    "while", "goto", "new", "var", "zeroOrNull", "caughtException", "throw", "fn"}
        slots = []
        for index, t in enumerate(types):
            slots.append(len(self.params))
            name = f"arg{index + 1}"
            candidate = debug.get("p" + str(len(self.params)))
            if candidate and candidate not in reserved and not re.fullmatch(r"(arg|local)[0-9]+|.*_high", candidate):
                name = candidate
                reserved.add(name)
            self.args.append(f"{name}: {typename(t)}")
            self.params.append(name)
            if t in WIDE:
                self.params.append(name + "_high")
        self.locals = int(frame[2]) - (len(self.params) if frame[1] == "registers" else 0)
        check(0 <= self.locals <= 65535 - len(self.params))
        # Rename only slots with a single defining write. Never substitute text in strings.
        writes = {}
        for i, (_, line) in enumerate(body):
            m = re.match(r"([\w/-]+)\s+([vp][0-9]{1,5})(?:,|$)", line)
            if not m:
                continue
            op, dest = m.groups()
            if op.startswith(("if-", "return", "throw", "iput", "sput", "aput", "monitor-")):
                continue
            pos = self.number(dest)
            hint = ""
            if op.startswith(("iget", "sget")):
                hint = line.rsplit("->", 1)[-1].split(":")[0]
            elif op.startswith("move-result") and i:
                call = CALL.fullmatch(body[i-1][1])
                if call:
                    hint = call[5].split("(")[0].removeprefix("get")
            elif op.startswith("const-string"):
                hint = "text"
            elif op == "new-instance":
                hint = line.split("/")[-1].rstrip(";")
            writes[pos] = "" if pos in writes else hint
        # Only use type hints while the incoming parameter remains in its slot.
        for i, (slot, t) in enumerate(zip(slots, types)):
            if (self.locals + slot in writes or not t.startswith("L")
                    or self.params[slot] != f"arg{i+1}" or types.count(t) != 1):
                continue
            simple = typename(t).split(".")[-1]
            if simple in {"Object", "String", "Class"} or not re.fullmatch(r"[A-Z][a-zA-Z0-9]{2,39}", simple):
                continue
            name = simple[0].lower() + simple[1:]
            if name in reserved or name in self.params or re.fullmatch(r"local[0-9]+", name):
                continue
            self.params[slot] = name
            self.args[i] = f"{name}: {typename(t)}"
        if not static and self.locals not in writes:
            self.params[0] = "this"
        taken = set(self.params) | reserved
        for pos, hint in writes.items():
            if pos >= self.locals or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{1,39}", hint):
                continue
            name = hint[0].lower() + hint[1:]
            if name not in taken and not re.fullmatch(r"local[0-9]+", name):
                self.aliases[pos] = name
                taken.add(name)

    def number(self, reg):
        check(REGISTER.fullmatch(reg))
        pos = int(reg[1:]) + (self.locals if reg[0] == "p" else 0)
        check(pos < self.locals + len(self.params))
        return pos

    def name(self, reg):
        number = self.number(reg)
        if number < self.locals:
            return self.aliases.get(number, f"local{number}")
        return self.params[number - self.locals]

    def call(self, match):
        kind, ranged, group, owner, signature = match.groups()
        sig = SIGNATURE.fullmatch(signature)
        check(sig)
        name, descriptors, ret = sig.groups()
        types = re.findall(_TYPE, descriptors)
        group = group.strip()
        if ranged and group:
            pair = re.split(r"\s*\.\.\s*", group)
            check(len(pair) == 2)
            start, end = map(self.number, pair)
            check(0 <= end - start < 255)
            slots = list(range(start, end + 1))
        else:
            slots = [self.number(r.strip()) for r in group.split(",")] if group else []
            check(len(slots) <= 5 and all(slot < 16 for slot in slots))
        check(len(slots) == (kind != "static") + len(types) + sum(t in WIDE for t in types))
        target = typename(owner)
        if kind != "static":
            target = self.name("v" + str(slots.pop(0)))
        args = []
        offset = 0
        for t in types:
            args.append(self.name("v" + str(slots[offset])))
            if t in WIDE:
                check(slots[offset+1] == slots[offset]+1)
            offset += 1 + (t in WIDE)
        if kind == "super":
            check(not self.static and target == self.params[0])
            target = "super"
        if name == "<init>":
            check(kind == "direct" and ret == "V")
            name = "init"
        return f"{target}.{name}({', '.join(args)})", ret

    def statement(self, line):
        words = line.split(None, 1)
        op = words[0]
        args = [s.strip() for s in words[1].split(",")] if len(words) == 2 else []
        reg = self.name
        if op == "return-void" and not args:
            return "return"
        if op in {"return", "return-wide", "return-object", "throw", "monitor-enter", "monitor-exit"}:
            value, = args
            return op.split("-")[0] + " " + reg(value) if not op.startswith("monitor") else f"{op}({reg(value)})"
        if op == "move-exception":
            value, = args
            return reg(value) + " = caughtException"
        if re.fullmatch(r"move(?:-object|-wide)?(?:/from16|/16)?", op):
            a, b = args
            return reg(a) + " = " + reg(b)
        if op == "const-class":
            dest, t = args
            check(re.fullmatch(_TYPE, t))
            return f"{reg(dest)} = {typename(t)}.class"
        if re.fullmatch(r"const(?:-wide)?(?:/4|/16|/32|/high16)?", op):
            dest, value = args
            return f"{reg(dest)} = {literal(value)}"
        if op in {"new-instance", "check-cast", "instance-of", "new-array"}:
            t = args.pop()
            check(re.fullmatch(_TYPE, t))
            if op in {"instance-of", "new-array"}:
                dest, source = map(reg, args)
                if op == "new-array":
                    check(t.startswith("["))
                    return f"{dest} = new {typename(t[1:])}[{source}]"
                return f"{dest} = {source} is {typename(t)}"
            dest, = map(reg, args)
            if op == "check-cast":
                return f"{dest} = {dest} as {typename(t)}"
            return f"{dest} = allocate {typename(t)}"
        if op == "array-length":
            dest, source = map(reg, args)
            return f"{dest} = {source}.length"
        if re.fullmatch(r"[isa](?:get|put)(?:-object|-boolean|-byte|-char|-short|-wide)?", op):
            if op[0] == "a":
                value, array, index = map(reg, args)
                location = f"{array}[{index}]"
            else:
                field = FIELD.fullmatch(args.pop())
                check(field)
                if op[0] == "s":
                    value, = map(reg, args)
                    target = typename(field[1])
                else:
                    value, target = map(reg, args)
                location = f"{target}.{field[2]}"
            return f"{value} = {location}" if op[1:4] == "get" else f"{location} = {value}"
        if op in {"goto", "goto/16", "goto/32"}:
            target, = args
            check(LABEL.fullmatch(target))
            return "goto " + target[1:]
        if re.fullmatch(r"if-(eq|ne|gt|lt|ge|le)z?", op):
            target = args.pop()
            check(LABEL.fullmatch(target))
            if op.endswith("z"):
                left, = map(reg, args)
                right = "zeroOrNull" if op in {"if-eqz", "if-nez"} else "0"
            else:
                left, right = map(reg, args)
            return f"if {left} {CONDITIONS[op[3:].rstrip('z')]} {right} goto {target[1:]}"
        if op in {"packed-switch", "sparse-switch", "fill-array-data"}:
            value, target = args
            check(LABEL.fullmatch(target))
            return f"{'fill' if op == 'fill-array-data' else 'switch'} {reg(value)} using {target[1:]}"
        if re.fullmatch(r"(int|float|double|long)-to-(int|float|double|long|byte|short|char)", op):
            dest, source = map(reg, args)
            return f"{dest} = {op.split('-')[-1]}({source})"
        if re.fullmatch(r"(neg|not)-(int|long|float|double)", op):
            dest, source = map(reg, args)
            return f"{dest} = {'-' if op.startswith('neg') else '~'}{source}"
        if re.fullmatch(r"cmp(?:g|l)?-(?:float|double|long)", op):
            dest, a, b = map(reg, args)
            return f"{dest} = {op.split('-')[0]}({a}, {b})"
        if re.fullmatch(r"\w+-(?:int|long|float|double)(?:/2addr|/lit8|/lit16)?", op):
            operator = BINARY[op.split("-")[0]]
            if op.endswith("/2addr"):
                dest, b = map(reg, args)
                a = dest
            else:
                dest, a, b = args
                dest, a = reg(dest), reg(a)
                b = literal(b) if "/lit" in op else reg(b)
            return f"{dest} = {a} {operator} {b}"
        raise ValueError("unsupported")


def project(doc, method, sites):
    """Return mapped display rows or None when frame or signature boundaries are unclear."""
    from .view import Row, Field
    from .readability import signature, simplify, joined, wrap_header
    from .expressions import expressions
    key = method.identity
    sig = SIGNATURE.fullmatch(key.split("->", 1)[1])
    if not sig:
        return None
    start = method.span.start
    lines = doc.source[start:method.span.end].splitlines(keepends=True)
    flags = clean_line(lines[0]).decode().split()[1:-1]
    mode = "unique strings only" if sites else "read-only"
    body = []
    debug = {}
    offset = start + len(lines[0])
    for i, raw in enumerate(lines[1:-1], method.span.line + 1):
        span = Span(offset, offset + len(raw), i)
        offset += len(raw)
        line = clean_line(raw).decode()
        param = re.fullmatch(r'\.param\s+(p[0-9]+),\s*"(?:\$this\$)?([A-Za-z][A-Za-z0-9_]{0,63})"', line)
        if param:
            debug[param[1]] = None if param[1] in debug else param[2]
        if line and not SKIP.fullmatch(line):
            body.append((span, line))
    declaration = "abstract" in flags or "native" in flags
    frame = _FRAME.fullmatch(body[0][1]) if body else None
    if not frame and not declaration:
        return None
    try:
        regs = Registers(re.findall(_TYPE, sig[2]), "static" in flags, frame or ("", "locals", "0"), body, debug)
    except ValueError:
        return None
    if frame:
        body.pop(0)
    name = {"<init>": "constructor", "<clinit>": "classInit"}.get(sig[1], "fn " + sig[1])
    modifiers = " ".join(f for f in flags if f != "constructor")
    header = f"{modifiers} {name}({', '.join(regs.args)}) -> {typename(sig[3])}".strip()
    header = signature(header, sig[1])
    out = [Row(key, method.span, (header + " {  // projected · " + mode,), kind="header")]
    if regs.params and regs.params[0] == "receiver":
        out.append(Row(key, None, ("    var receiver = this",), kind="metadata"))
    from .operands import integer
    from .blocks import structure
    numbers = operators = False
    skip, block = False, None
    for j, (span, line) in enumerate(body):
        if skip:
            skip = False
            continue
        if block:
            if line == ".end " + block:
                block = None
            elif block != "annotation":
                out.append(Row(key, span, ("        " + line,), kind="data"))
            continue
        if line.startswith(".annotation "):
            block = "annotation"
            out.append(Row(key, span, ("    // annotation " + line.split()[-1],), kind="metadata"))
            continue
        if line in (".sparse-switch",) or line.startswith((".packed-switch ", ".array-data ")):
            block = line.split()[0][1:]
            out.append(Row(key, span, ("    " + line[1:],), kind="data"))
            continue
        if line == "nop":
            continue
        kind = "projected"
        try:
            if LABEL.fullmatch(line):
                text = line[1:] + ":"
                kind = "label"
            elif line.startswith(".catch"):
                match = re.fullmatch(r"\.catch(?:all| (L[^;]+;)) \{:(\S+) \.\. :(\S+)\} :(\S+)", line)
                check(match)
                text = f"catch {typename(match[1]) if match[1] else 'all'} from {match[2]} to {match[3]} goto {match[4]}"
            elif line.startswith(("const-string ", "const-string/jumbo ", "const-string\t", "const-string/jumbo\t")):
                dest, token = line.split(None, 1)[1].split(",", 1)
                reg = regs.name(dest.strip())
                if span.line in sites:
                    site, spelling = sites[span.line]
                    out.append(Row(key, span, ("    " + reg + " = ", Field(spelling, site)), kind=kind))
                    continue
                text = reg + " = " + token.strip()
            elif line.startswith("new-instance ") and j+1 < len(body):
                text = regs.statement(line)
                dest, cls = line.split(None, 1)[1].split(",")
                call = CALL.fullmatch(body[j+1][1])
                if call and call[1] == "direct" and call[4] == cls.strip() and call[5].startswith("<init>("):
                    invocation, _ = regs.call(call)
                    name = regs.name(dest.strip())
                    if invocation.startswith(name + ".init("):
                        text = name + " = new " + typename(cls.strip()) + invocation[len(name)+5:]
                        skip = True
            elif line.startswith("invoke-"):
                match = CALL.fullmatch(line)
                check(match)
                text, result = regs.call(match)
                if result != "V" and j + 1 < len(body):
                    following = body[j+1][1].split()
                    op = "move-result" + ("-wide" if result in WIDE else "-object" if result[0] in "L[" else "")
                    if len(following) == 2 and following[0] == op:
                        text = regs.name(following[1]) + " = " + text
                        skip = True
            else:
                text = regs.statement(line)
                parts = integer(doc, regs, body, j, text)
                if parts:
                    numbers = True
                    operators |= any(isinstance(p, Field) and bool(p.choices) for p in parts)
                    out.append(Row(key, span, parts, kind=kind))
                    continue
        except (ValueError, KeyError, IndexError):
            kind, text = "raw", "smali | " + line
        if skip:
            span = joined(span, body[j+1][0])
        out.append(Row(key, span, ("    " + text,), kind=kind))
    if block or not sites.keys() <= {r.span.line for r in out if any(isinstance(p, Field) for p in r.parts)}:
        return None
    if numbers:
        mode = "integers and unique strings" if sites else "integer literals only"
        if operators:
            mode = "integer literals and operators" + (" and unique strings" if sites else "")
        out[0] = Row(key, method.span, (header + " {  // projected · " + mode,), kind="header")
    simple = simplify(out, body, sig[3])
    folded = expressions(simple, body, doc, sig[3])
    if folded is not out:
        def fields(items):
            return [p for r in items for p in r.parts if isinstance(p, Field)]
        if fields(out) != fields(folded):
            folded = out
    return wrap_header(structure(folded))


def metrics(doc, displayed):
    """Classify methods separately from the type-checked compiler and token edits."""
    kinds = {m.identity: set() for m in doc.methods}
    counts = dict(verified=0, projected=0, mixed=0, declarations=0, raw=0)
    for row in displayed:
        if row.kind:
            kinds[row.method].add(row.kind)
    for m in doc.methods:
        seen = kinds[m.identity]
        if not m.reason:
            bucket = "verified"
        elif "projected" in seen:
            bucket = "mixed" if "raw" in seen else "projected"
        elif "header" in seen and "raw" not in seen:
            bucket = "declarations"
        else:
            bucket = "raw"
        counts[bucket] += 1
    return counts
