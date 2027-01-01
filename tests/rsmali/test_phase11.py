from pathlib import Path

import pytest

from redexter.apk_worker import explain_difference
from redexter.rsmali.edits import compile_view
from redexter.rsmali.model import Invalid
from redexter.rsmali.parser import parse
from redexter.rsmali.view import render

SOURCE = (Path(__file__).parents[2] / "benchmarks/phase11/Counter.smali").read_bytes()


@pytest.mark.parametrize("visible,original,bits", [(b" + 1", b"0x1", 8), (b" = 42", b"0x2a", 16)])
def test_loop_and_call(visible, original, bits):
    doc = parse(SOURCE)
    view = render(doc)
    assert b"while (local0 < limit)" in view and b"argument 1" in view
    assert compile_view(doc, view) == (SOURCE, [])
    for n in (-(1 << (bits-1)), (1 << (bits-1))-1, 0):
        change = view.replace(visible, visible[:3] + str(n).encode())
        result, edits = compile_view(doc, change)
        assert result == SOURCE.replace(original, hex(n).encode()) and len(edits) == 1
    for n in (-(1 << (bits-1))-1, 1 << (bits-1)):
        with pytest.raises(Invalid):
            compile_view(doc, view.replace(visible, visible[:3] + str(n).encode()))
    for old in (b"limit", b"show(", b"while", b"local0 <"):
        with pytest.raises(Invalid):
            compile_view(doc, view.replace(old, b"changed"))


def test_ambiguous_edges_and_non_int():
    source = SOURCE.replace(b":loop\n    if", b"if-eqz p0, :exit\n    :loop\n    if")
    source = source.replace(b"show(I)", b"show(Z)")
    doc = parse(source)
    view = render(doc)
    assert b"goto loop" in view and b"argument 1" not in view
    assert compile_view(doc, view) == (source, [])
    with pytest.raises(Invalid):
        compile_view(doc, view.replace(b" = 42", b" = 43"))


def test_diamond():
    doc = parse(SOURCE.replace(b":loop\n    if-ge v0, p0, :exit", b"if-ge v0, p0, :other")
                .replace(b"goto :loop", b"goto :exit\n    :other\n    const/4 v0, 0x2"))
    view = render(doc)
    assert b"if (local0 < limit)" in view and b"} else {" in view
    assert compile_view(doc, view) == (doc.source, [])


def test_strict_diagnosis():
    a = b".field static test:Z = false\nreturn-void\n"
    assert explain_difference(a, a.replace(b" = false", b"")) == {"omitted_false": 1}
    assert explain_difference(a, a.replace(b"false", b"true")) == {"other_lines": 1}
    assert explain_difference(a, b"") == {"line_count_changed": 1}


@pytest.mark.parametrize("op,bits", [(b"const/4", 4), (b"const", 32)])
def test_call_width(op, bits):
    source = SOURCE.replace(b"const/16 v0, 0x2a", op + b" v0, 0x3")
    doc = parse(source)
    view = render(doc)
    assert compile_view(doc, view) == (source, [])
    bound = 1 << (bits - 1)
    for n in (-bound, bound-1):
        result, edits = compile_view(doc, view.replace(b" = 3 ", f" = {n} ".encode()))
        assert result == source.replace(b"0x3", hex(n).encode()) and len(edits) == 1
    for n in (-bound-1, bound):
        with pytest.raises(Invalid):
            compile_view(doc, view.replace(b" = 3 ", f" = {n} ".encode()))


def test_literal16_and_type_name():
    source = SOURCE.replace(b"count(I)", b"count(ILdemo/Widget;)").replace(b"lit8", b"lit16")
    doc = parse(source)
    view = render(doc)
    assert b"widget: Widget" in view
    assert compile_view(doc, view) == (source, [])
    for n in (-32768, 32767):
        result, edits = compile_view(doc, view.replace(b" + 1", f" + {n}".encode()))
        assert result == source.replace(b"0x1", hex(n).encode()) and len(edits) == 1
    with pytest.raises(Invalid):
        compile_view(doc, view.replace(b" + 1", b" + 32768"))
