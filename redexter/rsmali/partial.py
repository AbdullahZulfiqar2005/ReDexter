"""Map only unambiguous string operands in otherwise opaque method bodies."""
from collections import Counter
import re

from . import references as ref
from .model import Invalid, Span

_TYPE = r"\[*(?:[ZBCSIJFD]|L[\w$/-]+;)"
_SIGNATURE = re.compile(rf"(?:[\w$-]+|<init>)\(((?:{_TYPE})*)\)(?:V|{_TYPE})")
_FRAME = re.compile(r"\.(locals|registers)[ \t]+(0|[1-9][0-9]{0,4})")
_STRING = re.compile(rf'const-string(?:/jumbo)?[ \t]+({ref.REG}),[ \t]*({ref.QUOTED})')
_BLOCKS = {".annotation": "annotation", ".subannotation": "subannotation",
           ".packed-switch": "packed-switch", ".sparse-switch": "sparse-switch",
           ".array-data": "array-data"}


def literals(doc, method, *, for_review=False):
    """Return physical line -> (absolute byte span, token). Fail closed per method."""
    if (not for_review and not method.reason) or "->" not in method.identity:
        return {}
    signature = _SIGNATURE.fullmatch(method.identity.split("->", 1)[1])
    if not signature:
        return {}
    start = method.span.start
    lines = doc.source[start:method.span.end].splitlines(keepends=True)
    flags = ref.clean_line(lines[0]).split()[1:-1]
    if signature[0].startswith("<init>("):
        if flags.count(b"constructor") != 1 or b"static" in flags or not signature[0].endswith(")V"):
            return {}
        flags.remove(b"constructor")
    if set(flags) - set(b"public private protected static final synchronized bridge varargs strictfp synthetic declared-synchronized".split()):
        return {}
    params = int(b"static" not in flags) + sum(
        2 if t in ("J", "D") else 1 for t in re.findall(_TYPE, signature[1]))
    start += len(lines[0])
    frame = None
    blocks = []
    sites = {}
    counts = Counter()
    for number, raw in enumerate(lines[1:-1], method.span.line + 1):
        offset = start
        start += len(raw)
        clean = ref.clean_line(raw)
        if not clean:
            continue
        line = clean.decode()
        words = line.split()
        if not words:
            return {}
        op = words[0]
        if frame is None:
            match = _FRAME.fullmatch(line)
            if not match:
                return {}
            frame = int(match[2]) + (params if match[1] == "locals" else 0)
            if not params <= frame <= 65535:
                return {}
        elif op in _BLOCKS:
            if blocks:
                return {}
            blocks.append(_BLOCKS[op])
        elif op == ".end" and len(words) >= 2 and words[1] in _BLOCKS.values():
            if not blocks or blocks.pop() != words[1] or len(words) != 2:
                return {}
        elif op.startswith("const-string"):
            match = _STRING.fullmatch(line)
            if blocks or not match:
                return {}
            reg, token = match.groups()
            index = int(reg[1:]) + (frame - params if reg[0] == "p" else 0)
            if index >= min(frame, 256):
                return {}
            try:
                value = ref.decode_string(token)
            except Invalid:
                return {}
            pos = offset + raw.index(clean) + len(line[:match.start(2)].encode())
            sites[number] = (Span(pos, pos + len(token.encode()), number), token, value)
            counts[value] += 1
        elif op.startswith(".") and op not in {
                ".line", ".local", ".param", ".prologue", ".epilogue", ".restart",
                ".catch", ".catchall", ".end"}:
            return {}
        elif op == ".end" and words[1:2] not in (["local"], ["param"]):
            return {}
        elif "const-string" in line and not op.startswith("."):
            return {}
    if blocks:
        return {}
    return {n: (span, token) for n, (span, token, value) in sites.items() if for_review or counts[value] == 1}
