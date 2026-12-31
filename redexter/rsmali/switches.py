"""Fold one trailing, immutable switch payload into its dispatch instruction."""
import re

from .model import Instruction, Invalid, Span

SWITCHES = {"packed-switch", "sparse-switch"}


def extract(body):
    kinds = [i for i, (text, _, _) in enumerate(body) if text.split()[0] in SWITCHES]
    if not kinds:
        return body, None
    if len(kinds) != 1:
        raise Invalid("multiple switch tables")
    line, start, row = body[kinds[0]]
    match = re.fullmatch(r"(packed-switch|sparse-switch)\s+([vp]\d+),\s*(:[\w$]+)", line)
    if not match:
        raise Invalid("unsupported switch syntax")
    op, reg, table = match.groups()
    indexes = [i for i, item in enumerate(body) if item[0] == table]
    if len(indexes) != 1 or indexes[0] <= kinds[0] or body[-1][0] != ".end " + op:
        raise Invalid("missing trailing switch table")
    idx = indexes[0]
    payload = [v[0] for v in body[idx+1:-1]]
    if len(payload) < 2:
        raise Invalid("empty switch payload")
    try:
        if op == "packed-switch":
            header = re.fullmatch(r"\.packed-switch\s+(-?(?:0x[0-9a-fA-F]+|[0-9]+))", payload[0])
            if not header:
                raise Invalid("bad packed header")
            pairs = [(int(header[1], 0) + i, target) for i, target in enumerate(payload[1:])]
        else:
            if payload[0] != ".sparse-switch":
                raise Invalid("bad sparse header")
            pairs = []
            for item in payload[1:]:
                m = re.fullmatch(r"(-?(?:0x[0-9a-fA-F]+|[0-9]+))\s*->\s*(:[\w$]+)", item)
                if not m:
                    raise Invalid("invalid sparse entry")
                pairs.append((int(m[1], 0), m[2]))
    except ValueError as exc:
        raise Invalid("invalid switch payload") from exc
    if (len(pairs) > 65535 or any(not -(2**31) <= key < 2**31 for key, _ in pairs)
            or any(a[0] >= b[0] for a, b in zip(pairs, pairs[1:]))):
        raise Invalid("unsorted or out-of-range switch keys")
    if body[idx-1][0] == "nop":
        idx -= 1
    args = (reg, *(s for k, target in pairs for s in (str(k), target)))
    return body[:idx], Instruction(op, args, Span(start, start+len(line.encode()), row), ())
