import pytest

from redexter.rsmali.edits import compile_view
from redexter.rsmali.model import Invalid
from redexter.rsmali.parser import parse
from redexter.rsmali.view import render

HEADER = b'.class public Ldemo/X;\n.super Ljava/lang/Object;\n'
PICK = HEADER + b'''.method public static pick(ILdemo/X;)Ljava/lang/String;
    .locals 1
    if-eqz p0, :alt
    const-string v0, "abc"
    return-object v0
    :alt
    const-string v0, "def"
    return-object v0
.end method
'''
LOOP = HEADER + b'''.method public static loop(ILdemo/X;)I
    .locals 1
    :start
    add-int/lit8 p0, p0, 0x1 # keep
    if-ltz p0, :start
    return p0
.end method
'''
INIT = HEADER + b'''.method public constructor <init>()V
    .locals 1
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    const-string/jumbo v0, "Hello" # note
    invoke-static {v0}, Ldemo/X;->show(Ljava/lang/String;)V
    return-void
.end method
'''


def test_return_arms():
    doc = parse(PICK)
    view = render(doc)
    assert b' ? "abc" : "def"' in view
    assert compile_view(doc, view) == (PICK, [])
    result, edits = compile_view(doc, view.replace(b'abc', b'').replace(b'def', b'xyz'))
    assert result == PICK.replace(b'abc', b'').replace(b'def', b'xyz') and len(edits) == 2
    for old, new in [(b'!=', b'=='), (b'abc', b'def')]:
        with pytest.raises(Invalid):
            compile_view(doc, view.replace(old, new))
    ambiguous = parse(PICK.replace(b'    if-eqz', b'    if-nez p0, :alt\n    if-eqz'))
    assert b' ? ' not in render(ambiguous)


@pytest.mark.parametrize('bits', [8, 16])
def test_loop_and_same_width_operator(bits):
    source = LOOP.replace(b'lit8', f'lit{bits}'.encode())
    doc = parse(source)
    view = render(doc)
    assert b'do {' in view and b'} while (arg1 < 0)' in view
    assert compile_view(doc, view) == (source, [])
    for sign, opcode in [(b'*', b'mul'), (b'&', b'and'), (b'|', b'or'), (b'^', b'xor')]:
        for n in (-(1 << (bits-1)), (1 << (bits-1))-1):
            result, edits = compile_view(doc, view.replace(b'+ 1', sign + f' {n}'.encode()))
            assert len(edits) == 2
            assert result == source.replace(b'add-int', opcode+b'-int').replace(b'0x1', hex(n).encode())
    for rep in (b'/ 0', b'- 1', b'+ 32768', b'* arg1'):
        with pytest.raises(Invalid):
            compile_view(doc, view.replace(b'+ 1', rep))
    shared = parse(source.replace(b'    :start', b'    if-ltz p0, :start\n    :start'))
    assert b'do {' not in render(shared)


def test_constructor_sites():
    doc = parse(INIT)
    view = render(doc)
    assert compile_view(doc, view) == (INIT, [])
    for token in (b'', 'سلام'.encode(), b'new text'):
        result, edits = compile_view(doc, view.replace(b'Hello', token))
        assert result == INIT.replace(b'Hello', token) and len(edits) == 1
    for source in (INIT.replace(b'public constructor', b'public static constructor'),
                   INIT.replace(b'public constructor', b'public'),
                   INIT.replace(b'    return-void', b'    const-string v0, "Hello"\n    return-void')):
        other = parse(source)
        with pytest.raises(Invalid):
            compile_view(other, render(other).replace(b'Hello', b'changed'))
