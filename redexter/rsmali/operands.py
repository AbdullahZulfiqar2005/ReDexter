"""Map narrow integer operands in otherwise projected methods."""
import re

from .model import Span
from .opcodes import CONSTANTS, LARGE, LITERALS
from .partial import _TYPE
from .view import Field


def argument(regs, body, index, slot):
    from .projection import CALL, SIGNATURE
    # Only a terminal call with no further register uses or exception successors.
    if index + 3 != len(body) or body[-1][1] != "return-void":
        return None
    match = CALL.fullmatch(body[index + 1][1])
    if not match or match[2] or match[1] not in {"static", "virtual", "interface"}:
        return None
    regs.call(match)  # validate descriptors, frame, register count and pairs
    signature = SIGNATURE.fullmatch(match[5])
    slots = [regs.number(s.strip()) for s in match[3].split(",") if s.strip()]
    if slots.count(slot) != 1:
        return None
    offset = int(match[1] != "static")
    for i, t in enumerate(re.findall(_TYPE, signature[2]), 1):
        if t == "I" and slots[offset] == slot:
            return i
        offset += 2 if t in ("J", "D") else 1
    return None


def integer(doc, regs, body, index, text):
    span, line = body[index]
    op = line.split()[0]
    if op not in CONSTANTS and op not in LARGE and op not in LITERALS:
        return None
    args = [s.strip() for s in line.split(None, 1)[1].split(",")]
    token = args[-1]
    if not re.fullmatch(r"-?(?:0x[\da-fA-F]+|[0-9]+)", token):
        return None
    value = int(token, 0)
    position = regs.number(args[0])
    suffix = ""
    if op in CONSTANTS:
        bits = CONSTANTS[op]
        if position >= (16 if bits == 4 else 256):
            return None
        number = argument(regs, body, index, position)
        if not number:
            return None
        suffix = f"  // argument {number} of next call"
    else:
        bits = 16 if op in LARGE else 8
        if max(position, regs.number(args[1])) >= (16 if bits == 16 else 256):
            return None
    if not -(1 << (bits-1)) <= value < 1 << (bits-1):
        return None
    raw = doc.source[span.start:span.end]
    end = span.start + raw.index(line.encode()) + len(line.encode())
    field = Field(str(value), Span(end-len(token), end, span.line), bits)
    if op in CONSTANTS:
        return ("    " + text.removesuffix(str(value)), field, suffix)
    table = LARGE if bits == 16 else LITERALS
    symbol = table[op]
    tail = f" {symbol} {value}"
    if not text.endswith(tail):
        return None
    start = end - len(line.encode())
    operator = Field(symbol, Span(start, start + len(op), span.line),
                     choices=tuple((sign, code) for code, sign in table.items()))
    return ("    " + text[:-len(tail)] + " ", operator, " ", field)
