"""Lower explicit integer expressions only in verified, straight-line static methods."""
import re

from .model import Invalid
from .opcodes import BINARY, FORMS, LARGE, LITERALS
from .parser import signed

ASSIGN = re.compile(r"    (\w+) = (\w+) ([+*^&|-]) (\w+|-\d+)")


def eligible(method):
    return ("static" in method.flags and re.search(r"\(I*\)I$", method.identity)
            and method.code and method.code[-1].op == "return"
            and all(ins.op in FORMS and FORMS[ins.op].writes for ins in method.code[:-1]))


def lower(method, line, dest, original=None):
    match = ASSIGN.fullmatch(line)
    if not match or not eligible(method):
        raise Invalid("expected a verified straight-line integer assignment")
    names = {alias: register for register, alias in method.aliases}
    target, left, sign, right = match.groups()
    if names.get(target) != dest or left not in names:
        raise Invalid("changed destination or unknown integer input")
    literal = re.fullmatch(r"-?(?:0|[1-9][0-9]{0,4})", right)
    if original is not None:
        # Same-form replacements still use the narrower, byte-preserving field path.
        if (original not in BINARY and original not in LITERALS and original not in LARGE
                or (original in BINARY) != bool(literal)):
            raise Invalid("expected a register to literal or literal to register rewrite")
    if literal:
        value = signed(int(right), 16)
        table = LITERALS if -128 <= value <= 127 else LARGE
        operand = hex(value)
    elif right in names:
        table, operand = BINARY, names[right]
    else:
        raise Invalid("invalid integer expression operand")
    opcode = next((op for op, symbol in table.items() if sign == symbol), None)
    if not opcode:
        raise Invalid("operator has no matching encoding")
    return f"{opcode} {dest}, {names[left]}, {operand}".encode()


def before_return(doc, method, row, lines, index):
    """Insert up to eight explicit assignments to the returned local before its return."""
    ins = method.code[-1]
    dest = ins.args[0]
    if not dest.startswith("v") or ins.span != row.span:
        raise Invalid("expected a return of an existing local")
    start = ins.span.start
    indent = doc.source[doc.source.rfind(b"\n", 0, start)+1:start]
    end = doc.source.find(b"\n", start)
    newline = b"\r\n" if doc.source[end-1:end] == b"\r" else b"\n"
    emitted = []
    while index < len(lines) and lines[index].removesuffix(";") != row.text:
        if len(emitted) >= 8:
            raise Invalid("at most eight assignments per return")
        lines[index] = lines[index].removesuffix(";")
        emitted.append(lower(method, lines[index], dest))
        index += 1
    if index == len(lines):
        raise Invalid("missing original return")
    emitted.append(doc.source[start:ins.span.end])
    return (newline + indent).join(emitted), index
