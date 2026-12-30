"""Independent expected spellings and integer examples for allowed substitutions."""
import itertools
import operator

import pytest

from redexter.rsmali.edits import compile_view
from redexter.rsmali.model import Invalid
from redexter.rsmali.opcodes import FORMS
from redexter.rsmali.parser import parse
from redexter.rsmali.view import render


def program(body, n=1):
    return parse(f""".class Lexample/Expressions;
.method static f(II)I
.locals {n}
{body}
.end method
""".encode())


def test_encoding_metadata():
    for name, form in FORMS.items():
        assert len(form.registers) == form.shape.count("r"), name
        assert bool(form.literal_bits) == ("n" in form.shape), name
        assert bool(form.branch_bits) == ("t" in form.shape), name
        assert form.width in (1, 2, 3)
        assert not form.reads_dest or form.writes


@pytest.mark.parametrize("op", ["add", "sub", "mul", "and", "or", "xor"])
def test_two_address_requires_initialized_destination(op):
    body = f"{op}-int/2addr v0, p0\nreturn v0"
    assert "undefined" in program(body).methods[0].reason
    assert program("move v0, p1\n" + body).methods[0].code
    branch = "if-ltz p0, :skip\nmove v0, p1\n:skip\n"
    assert "undefined" in program(branch + body).methods[0].reason


@pytest.mark.parametrize("op", ["neg-int", "not-int", "add-int/lit16", "add-int/2addr"])
def test_nibble_limit(op):
    args = "p0, p1" + (", 42" if op.endswith("16") else "")
    body = f"{op} {args}\nreturn p0"
    assert program(body, 14).methods[0].code
    assert "invalid register" in program(body, 15).methods[0].reason


@pytest.mark.parametrize("op", ["move/from16", "move/16"])
def test_larger_move(op):
    doc = program(f"{op} v0, p1\nreturn v0", 254)
    assert b"result = b" in render(doc)
    assert compile_view(doc, render(doc))[0] == doc.source
    with pytest.raises(Invalid):
        compile_view(doc, render(doc).replace(b"result = b", b"result = a"))


@pytest.mark.parametrize("op", ["goto/16", "goto/32"])
def test_jump_beyond_short_range(op):
    body = "if-eqz p0, :start\n" + op + " :end\n:start\n"
    body += "move/from16 v0, p0\n" * 64 + ":end\nreturn p0"
    assert program(body).methods[0].code
    assert "8-bit" in program(body.replace(op, "goto")).methods[0].reason
    with pytest.raises(Invalid):
        compile_view(program(body), render(program(body)).replace(b"goto end", b"goto start"))


@pytest.mark.parametrize("value", [-32769, -32768, 32767, 32768])
def test_lit16_limits(value):
    doc = program("add-int/lit16 v0, p0, 0x1\nreturn v0")
    view = render(doc).replace(b"+ 1", f"* {value}".encode())
    if -32768 <= value <= 32767:
        out, _ = compile_view(doc, view)
        assert out == doc.source.replace(b"add-int", b"mul-int").replace(b"0x1", hex(value).encode())
    else:
        with pytest.raises(Invalid, match="16-bit"):
            compile_view(doc, view)


# Keep this table independent from the renderer and parser opcode dictionaries.
OPS = {"+": ("add", operator.add), "-": ("sub", operator.sub), "*": ("mul", operator.mul),
       "&": ("and", operator.and_), "|": ("or", operator.or_), "^": ("xor", operator.xor)}


def i32(value):
    return (value + 2**31) % (2**32) - 2**31


@pytest.mark.parametrize("suffix,operands,rhs", [
    ("", "v0, p0, p1", "b"), ("/2addr", "p0, p1", "b"),
    ("/lit8", "v0, p0, -3", "-3"), ("/lit16", "v0, p0, -3", "-3")])
def test_all_binary_transitions(suffix, operands, rhs):
    allowed = [k for k in OPS if k != "-" or "lit" not in suffix]
    for before, after in itertools.product(allowed, repeat=2):
        op = OPS[before][0] + "-int" + suffix
        dest = operands.split(",")[0]
        doc = program(f"{op} {operands}\nreturn {dest}")
        expression = f"a {before} {rhs}".encode()
        assert expression in render(doc)
        changed = render(doc).replace(expression, f"a {after} {rhs}".encode())
        out, patches = compile_view(doc, changed)
        assert len(patches) == int(before != after)
        assert out == doc.source.replace(op.encode(), (OPS[after][0] + "-int" + suffix).encode())
        emitted = out.decode().splitlines()[3].split("-")[0]
        fn = next(f for name, f in OPS.values() if name == emitted)
        for a in (-2147483648, -5, 0, 2147483647):
            b = -3 if rhs == "-3" else 12
            expected = {"+": a+b, "-": a-b, "*": a*b, "&": a&b, "|": a|b, "^": a^b}
            assert i32(fn(a, b)) == i32(expected[after])


def test_unary_changes():
    doc = program("neg-int v0, p0\nreturn v0")
    out, _ = compile_view(doc, render(doc).replace(b"-a", b"~a"))
    assert out == doc.source.replace(b"neg-int", b"not-int")
    with pytest.raises(Invalid):
        compile_view(doc, render(doc).replace(b"-a", b"+a"))


@pytest.mark.parametrize("zero", [True, False])
def test_all_comparisons(zero):
    operators = {"==": "eq", "!=": "ne", "<": "lt", "<=": "le", ">": "gt", ">=": "ge"}
    for before, after in itertools.product(operators, repeat=2):
        op = "if-" + operators[before] + ("z" if zero else "")
        args = "p0" if zero else "p0, p1"
        doc = program(f"{op} {args}, :end\nreturn p1\n:end\nreturn p0")
        edited = render(doc).replace(f"a {before} ".encode(), f"a {after} ".encode())
        out, _ = compile_view(doc, edited)
        expected = "if-" + operators[after] + ("z" if zero else "")
        assert out == doc.source.replace(op.encode(), expected.encode())
