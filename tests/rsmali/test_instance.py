"""Owned examples for structured instance projections and reversible token edits."""
import pytest

from redexter.rsmali.edits import compile_view
from redexter.rsmali.model import Invalid
from redexter.rsmali.parser import parse
from redexter.rsmali.view import render


def sample(code, signature="show()V"):
    return (f""".class public Ldemo/Panel;
.super Ldemo/Base;
.method public {signature}
.locals 3
{code}
return-void
.end method
""").encode()


START = """invoke-super {p0, p1}, Ldemo/Base;->open(Ldemo/State;)V
invoke-direct {p0}, Ldemo/Panel;->setup()V
new-instance p1, Ldemo/Widget;
invoke-direct {p1, p0}, Ldemo/Widget;-><init>(Ldemo/Panel;)V
iput-object p1, p0, Ldemo/Panel;->widget:Ldemo/Widget;
iget-object p1, p0, Ldemo/Panel;->widget:Ldemo/Widget;
invoke-virtual {p1}, Ldemo/Widget;->options()Ldemo/Options;
move-result-object p1
const/4 v0, 0x1
invoke-virtual {p1, v0}, Ldemo/Options;->setA(Z)V
invoke-virtual {p1, v0}, Ldemo/Options;->setB(Z)V"""
# The options result needs two reads. Re-fetch it explicitly for a chain.
GET = """iget-object p1, p0, Ldemo/Panel;->widget:Ldemo/Widget;
invoke-virtual {p1}, Ldemo/Widget;->options()Ldemo/Options;
move-result-object p1"""
BODY = START.replace("setA(Z)V\n", "setA(Z)V\n" + GET + "\n")
SIG = "open(Ldemo/State;)V"
GUARD = """iget-object v0, p0, Ldemo/Panel;->widget:Ldemo/Widget;
if-eqz v0, :end
iget-object v0, p0, Ldemo/Panel;->widget:Ldemo/Widget;
const-string v1, "café #1" # retained
const/4 v2, 0x0
invoke-virtual {v0, v1, v2}, Ldemo/Widget;->text(Ljava/lang/String;Ldemo/Callback;)V
:end"""
BRANCH = """invoke-super {p0, p1}, Ldemo/Base;->toggle(Z)V
if-eqz p1, :off
invoke-direct {p0}, Ldemo/Panel;->start()V
goto :done
:off
invoke-direct {p0}, Ldemo/Panel;->stop()V
:done"""


def checked(data):
    doc = parse(data)
    assert doc.methods[0].structured
    view = render(doc)
    assert b"raw smali" not in view
    assert compile_view(doc, view) == (data, [])
    return doc, view


def test_construct_chain_and_shared_flag():
    data = sample(BODY, SIG)
    doc, view = checked(data)
    assert b"super.open(arg1)" in view and b"this.setup()" in view
    assert b"this.widget = new demo.Widget(this)" in view
    assert b"this.widget.options().setA(enabled)" in view
    assert b"this.widget.options().setB(enabled)" in view
    changed, patches = compile_view(doc, view.replace(b"true", b"false"))
    assert len(patches) == 1 and changed == data.replace(b"0x1", b"0x0")
    for old, new in [(b"true", b"2"), (b"super.", b"this."), (b"setA", b"setB"),
                     (b"new demo.Widget", b"new demo.Other"), (b"enabled)", b"false)")]:
        with pytest.raises(Invalid):
            compile_view(doc, view.replace(old, new))


def test_guard_and_callback():
    data = sample(GUARD).replace(b"\n", b"\r\n")
    doc, view = checked(data)
    assert b"if this.widget != null {" in view
    assert 'this.widget.text("café #1", null)' in view.decode()
    result, patches = compile_view(doc, view.replace("café #1".encode(), "سلام".encode()))
    assert len(patches) == 1 and result == data.replace("café #1".encode(), "سلام".encode())
    with pytest.raises(Invalid):
        compile_view(doc, view.replace(b", null", b", 1"))


@pytest.mark.parametrize("op,condition", [("if-eqz", "flag"), ("if-nez", "!flag")])
def test_branch_direction(op, condition):
    doc, view = checked(sample(BRANCH.replace("if-eqz", op), "toggle(Z)V"))
    assert f"if {condition} {{\n        this.start()\n    }} else {{\n        this.stop()".encode() in view
    with pytest.raises(Invalid):
        compile_view(doc, view.replace(b"this.stop()", b"this.start()"))


def test_integer_boundary_and_no_implicit_null():
    data = sample("const/4 v0, 0x0\ninvoke-virtual {p0, v0}, Ldemo/Panel;->size(I)V")
    doc, view = checked(data)
    assert b"this.size(0)" in view
    for value in (-8, 7):
        changed, _ = compile_view(doc, view.replace(b"size(0)", f"size({value})".encode()))
        assert changed == data.replace(b"0x0", hex(value).encode())
    for value in (-9, 8):
        with pytest.raises(Invalid):
            compile_view(doc, view.replace(b"size(0)", f"size({value})".encode()))


@pytest.mark.parametrize("code,sig", [
    (START, SIG), (BODY.replace("0x1", "0x2"), SIG),
    (BODY.replace("Ldemo/Base;", "Ldemo/Unknown;"), SIG),
    (BODY.replace("move-result-object p1", "move-result p1"), SIG),
    (BODY.replace("new-instance p1", "new-instance v1"), SIG),
    (BRANCH.replace("goto :done", "goto :off"), "toggle(Z)V"),
    (BRANCH.replace("if-eqz p1", "if-eqz v0"), "toggle(Z)V"),
    (GUARD.replace("0x0", "0x1"), "show()V"),
    (GUARD.replace("v2}", "v7}"), "show()V"),
    (GUARD.replace(":end", ":bad", 1), "show()V"),
])
def test_uncertain_flows_remain_raw(code, sig):
    data = sample(code, sig)
    doc = parse(data)
    assert doc.methods[0].reason
    assert compile_view(doc, render(doc)) == (data, [])
