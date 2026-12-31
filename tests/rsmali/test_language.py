from pathlib import Path
import re

import pytest

from redexter.rsmali.cli import coverage
from redexter.rsmali.edits import compile_view
from redexter.rsmali.model import Invalid
from redexter.rsmali.parser import parse, SHAPES
from redexter.rsmali.view import mapping, render

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures/rsmali"
COUNTER = (FIXTURES / "Counter.smali").read_bytes()
VIEW = (FIXTURES / "Counter.rsm").read_bytes()


def sample(body, frame=".locals 1"):
    return parse(f""".class Ldemo/Test;
.method static f(II)I
{frame}
{body}
.end method
""".encode())


def test_golden_and_map():
    doc = parse(COUNTER)
    assert render(doc) == VIEW
    assert compile_view(doc, VIEW) == (COUNTER, [])
    report = coverage(doc)
    assert (report["methods"], report["readable"], report["recognized_instructions"]) == (5, 5, 14)
    data = mapping(doc)
    line = next(line for line in data["lines"] if line["line"] == 4)
    assert line["method"] == "Ldemo/Counter;->next(I)I"
    assert data["methods"][line["method"]]["aliases"] == {"p0": "count", "v0": "result"}
    for field, expected in zip(line["fields"], [b"add-int/lit8", b"0x1"], strict=True):
        span = field["span"]
        assert COUNTER[span["start"]:span["end"]] == expected


def test_edit_and_independent_arithmetic():
    # Independent tiny oracle for these two straight-line fixture expressions.
    def observe(data):
        literal = re.search(rb"add-int/lit8 v0, p0, (0x\w+)", data)[1]
        operation = re.search(rb"(add|sub)-int v0, p0, p1", data)[1]
        return 2 * int(literal, 16), {b"add": 9 + 4, b"sub": 9 - 4}[operation]

    edits = VIEW.replace(b"count + 1", b"count + 2;").replace(b"a + b", b"a - b")
    out, patches = compile_view(parse(COUNTER), edits)
    assert len(patches) == 2
    assert out == COUNTER.replace(b"0x1", b"0x2").replace(b"add-int ", b"sub-int ")
    assert observe(COUNTER) == (2, 13)
    assert observe(out) == (4, 5)


def test_bytes_and_signed_changes():
    source = ("# اردو 🌙\n".encode() + COUNTER.rstrip()).replace(b"\n", b"\r\n")
    source = source.replace(b"0x1 ", b"0x01 ").replace(b"v0, p0", b"v0,\tp0")
    doc = parse(source)
    assert compile_view(doc, VIEW.replace(b"\n", b"\r\n")) == (source, [])
    for token in (b"-128", b"127"):
        out, _ = compile_view(doc, VIEW.replace(b"+ 1", b"^ " + token))
        assert out == source.replace(b"0x01", hex(int(token)).encode()).replace(b"add-int/", b"xor-int/")


@pytest.mark.parametrize("old,new", [
    (b"+ 1", b"+ 128"), (b"+ 1", b"+ -129"), (b"+ 1", b"- 1"),
    (b"+ 1", b"+ 01"), (b"count", b"p0"), (b"i32", b"i64"),
    (b"reverse", b"done"), (b"Counter #1", b'missing"quote'),
    (b"a + b", b"a / b"), (b"a + b", b"b + a"), (b"temp1", b"result"),
    (b"return result", b"return result;;"), (b"return result", b"return result\n"),
])
def test_invalid_edits(old, new):
    with pytest.raises(Invalid):
        compile_view(parse(COUNTER), VIEW.replace(old, new, 1))


@pytest.mark.parametrize("body", [
    "return v0", "return v1", "return p2", "goto :missing",
    ":x\n:x\nreturn p0", ":x\ngoto :x", "return p0\nreturn p0",
    "const/4 v0, 8\nreturn v0", "move v0, p0", "if-eqz p0, :skip\nmove v0, p0\n:skip\nreturn v0",
    ".annotation runtime Ldemo/Foo;\n.end annotation\nreturn p0",
    ".catchall {:a .. :b} :c\nreturn p0", "invoke-static {}, Ldemo/T;->f()I\nreturn p0",
    "goto :far\n" + "move v0, p0\n" * 127 + ":far\nreturn p0",
])
def test_opaque(body):
    doc = sample(body)
    assert doc.methods[0].reason
    assert compile_view(doc, render(doc)) == (doc.source, [])


@pytest.mark.parametrize("source", [b"", b"\xff", b".class LX;\r", COUNTER + b".end method",
                                     COUNTER + b".method static next(I)I\n.end method",
                                     COUNTER + b".method static y()I"])
def test_structural_errors(source):
    with pytest.raises(Invalid):
        parse(source)


def test_frames_and_overloads():
    assert sample("return p0", ".registers 1").methods[0].reason
    assert sample("move v0, p0\nreturn v0", ".locals 16").methods[0].reason
    assert sample("move v0, p0\nreturn v0", ".locals 15").methods[0].code
    doc = parse(COUNTER.replace(b"calculate", b"next"))
    assert len(mapping(doc)["methods"]) == 5


def test_second_class_loop_and_receiver():
    data = (FIXTURES / "Score.smali").read_bytes()
    doc = parse(data)
    assert coverage(doc)["readable"] == 2
    assert dict(doc.methods[0].aliases) == {"p1": "count", "v0": "result"}
    assert parse(data.replace(b"p1", b"p0")).methods[0].reason
    out, _ = compile_view(doc, render(doc).replace(b"* 2", b"* 3").replace(b"<= 0", b"< 0"))
    assert out == data.replace(b"0x2", b"0x3").replace(b"if-lez", b"if-ltz")


@pytest.mark.parametrize("op,bits", [("const/4", 4), ("const/16", 16), ("const", 32)])
def test_constants(op, bits):
    doc = sample(f"{op} v0, 0\nreturn v0")
    bound = 1 << (bits - 1)
    for value in (-bound, bound-1):
        out, _ = compile_view(doc, render(doc).replace(b"= 0", f"= {value}".encode()))
        assert out == doc.source.replace(b", 0", f", {value}".encode())
    for value in (-bound-1, bound):
        with pytest.raises(Invalid, match="range"):
            compile_view(doc, render(doc).replace(b"= 0", f"= {value}".encode()))


@pytest.mark.parametrize("op", sorted(SHAPES))
def test_every_supported_form(op):
    operands = {"rrr": "v0, p0, p1", "rrn": "v0, p0, -1", "rn": "v0, 0",
                "rr": "v0, p0", "rrt": "p0, p1, :x", "rt": "p0, :x",
                "r": "p0", "t": ":x"}
    body = op + " " + operands[SHAPES[op]]
    if op.endswith("/2addr"):
        body = body.replace("v0, p0", "p0, p1")
    if op.endswith("/2addr"):
        body += "\nreturn p0"
    elif op != "return":
        body += "\n:x\nreturn p0" if body.endswith(":x") else "\nreturn v0"
    doc = sample(body)
    assert doc.methods[0].code[0].op == op
    assert compile_view(doc, render(doc)) == (doc.source, [])


@pytest.mark.parametrize("before,after,old,new", [
    ("add-int", "xor-int", "+", "^"),
    ("add-int/lit8", "and-int/lit8", "+", "&"),
    ("if-le", "if-ne", "<=", "!="),
    ("if-le", "if-gt", "<=", ">"),
])
def test_operator_families(before, after, old, new):
    source = COUNTER.decode()
    index = source.index(before + " ")
    target = source[:index] + source[index:].replace(before, after, 1)
    line = source[:index].count("\n") + 1
    doc = parse(COUNTER)
    i = next(r["line"] for r in mapping(doc)["lines"] if r["source"]["line"] == line)
    lines = VIEW.decode().splitlines(True)
    lines[i-1] = lines[i-1].replace(old, new)
    assert compile_view(doc, "".join(lines).encode())[0] == target.encode()
