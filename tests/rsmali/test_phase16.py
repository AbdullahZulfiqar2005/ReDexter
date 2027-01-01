from pathlib import Path

import pytest

from redexter.rsmali.edits import compile_view
from redexter.rsmali.model import Invalid
from redexter.rsmali.parser import parse
from redexter.rsmali.view import render

SOURCE = (Path(__file__).parents[2]/"fixtures/rsmali/Counter.smali").read_bytes()
DOC = parse(SOURCE)
VIEW = render(DOC)


@pytest.mark.parametrize("n", [-32768, -129, -128, 0, 127, 128, 32767])
def test_expression(n):
    edited = VIEW.replace(b"a + b", f"b * {n}".encode())
    width = 8 if -128 <= n <= 127 else 16
    expected = SOURCE.replace(b"add-int v0, p0, p1", f"mul-int/lit{width} v0, p1, {hex(n)}".encode())
    result, patches = compile_view(DOC, edited)
    assert result == expected and len(patches) == 1
    assert compile_view(parse(result), VIEW)[0] == SOURCE


def test_many_assignments_and_comments():
    source = SOURCE.replace(b"return v0", b"return v0 # keep").replace(b"\n", b"\r\n")
    doc = parse(source)
    assert compile_view(doc, VIEW) == (source, [])
    for n in (1, 8):
        edited = VIEW.replace(b"    return result", b"    result = result * 2;\n"*n + b"    return result", 2)
        result, patches = compile_view(doc, edited)
        assert result == source.replace(b"    return v0", b"    mul-int/lit8 v0, v0, 0x2\r\n"*n + b"    return v0", 2)
        assert len(patches) == 2


@pytest.mark.parametrize("value", [b"b + 32768", b"a + -32769", b"b / 2", b"result + 2",
                                    b"a + 01", b"p1 * 1", b"b - 3", b"b + -0"])
def test_invalid_expression(value):
    with pytest.raises(Invalid):
        compile_view(DOC, VIEW.replace(b'a + b', value))


@pytest.mark.parametrize("extra", [b"    result = result + 1\n"*9, b"    count = result + 1\n",
                                   b"    result = temp1 + 1\n", b"    goto missing\n"])
def test_reject(extra):
    with pytest.raises(Invalid):
        compile_view(DOC, VIEW.replace(b'    return result', extra+b'    return result', 1))


def test_reject_wide_register_and_branch_edits():
    source = SOURCE.replace(b".locals 1", b".locals 16")
    doc = parse(source)
    with pytest.raises(Invalid):
        compile_view(doc, render(doc).replace(b"a + b", b"a + 128"))
    with pytest.raises(Invalid):
        compile_view(DOC, VIEW.replace(b"a - b", b"a * 2"))
    with pytest.raises(Invalid):
        compile_view(DOC, VIEW.replace(b"done:\n", b"done:\n    result = result + 1\n"))


def test_multi_step_tree_export(tmp_path):
    from redexter.rsmali.tree import Tree, create_tree
    src = tmp_path/'src'
    (src/'smali').mkdir(parents=True)
    (src/'smali/Counter.smali').write_bytes(SOURCE)
    create_tree(src, tmp_path/'project')
    tree = Tree(tmp_path/'project')
    view = tree.select('smali/Counter.smali').view
    view.write_bytes(VIEW.replace(b'a + b', b'b * 3\n    result = result + a'))
    out = tmp_path/'export'
    assert tree.write(out) == 2
    tree.verify(out)
    assert (out/'smali/Counter.smali').read_bytes() == SOURCE.replace(
        b'add-int v0, p0, p1', b'mul-int/lit8 v0, p1, 0x3\n    add-int v0, v0, p0')
