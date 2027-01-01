import pytest

from redexter.rsmali.edits import compile_view
from redexter.rsmali.model import Invalid
from redexter.rsmali.parser import parse
from redexter.rsmali.view import mapping, render

GETTER = b""".class public Ltest/Store;
.super Ljava/lang/Object;
.method private final getClient()Ldemo/Client;
    .locals 1
    iget-object v0, p0, Ltest/Store;->client$delegate:Lkotlin/Lazy;
    invoke-interface {v0}, Lkotlin/Lazy;->getValue()Ljava/lang/Object;
    move-result-object v0
    check-cast v0, Ldemo/Client;
    return-object v0
.end method
"""

FACTORY = b""".class public Ltest/Store;
.super Ljava/lang/Object;
.method static final create()Ldemo/Client;
    .locals 9
    const/4 v1, 0x0
    :start
    const-string v0, "input"
    move-object v4, v0
    .local v4, "endpoint":Ljava/lang/String;
    move-object v0, v4
    check-cast v0, Ljava/lang/CharSequence;
    invoke-static {v0}, Lkotlin/text/StringsKt;->isBlank(Ljava/lang/CharSequence;)Z
    move-result v0
    if-nez v0, :skip
    new-instance v2, Ldemo/Client;
    const-string v3, "primary"
    const/4 v5, 0x0
    const/4 v6, 0x0
    const/16 v7, 0xc
    const/4 v8, 0x0
    invoke-direct/range {v2 .. v8}, Ldemo/Client;-><init>(Ljava/lang/String;Ljava/lang/String;IIILkotlin/jvm/internal/DefaultConstructorMarker;)V
    :end
    .catch Ljava/lang/Exception; {:start .. :end} :handler
    move-object v1, v2
    goto :finish
    :skip
    :finish
    goto :result
    :handler
    move-exception v0
    invoke-virtual {v0}, Ljava/lang/Exception;->printStackTrace()V
    :result
    return-object v1
.end method
"""


def test_getter():
    doc = parse(GETTER)
    view = render(doc)
    assert b"return this.client$delegate.getValue() as Client" in view
    assert compile_view(doc, view) == (GETTER, [])
    span = mapping(doc)["lines"][1]["source"]
    raw = GETTER[span["start"]:span["end"]]
    assert b"iget-object" in raw and b"return-object" in raw
    with pytest.raises(Invalid):
        compile_view(doc, view.replace(b"getValue()", b"getOther()"))


def test_guarded_factory():
    doc = parse(FACTORY)
    v = render(doc)
    assert b"if (endpoint.isBlank()) return null" in v
    assert b"default " in v and b"catch (error: Exception)" in v
    assert b"error.printStackTrace()" in v and b"goto" not in v
    assert compile_view(doc, v) == (FACTORY, [])
    for original in (b'"input"', b'"primary"'):
        for new in (b'""', b'"new"', '"café"'.encode()):
            out, patches = compile_view(doc, v.replace(original, new))
            assert len(patches) == 1 and out == FACTORY.replace(original, new)
    with pytest.raises(Invalid):
        compile_view(doc, v.replace(b"return null", b"return 1"))


@pytest.mark.parametrize("old,new", [
    (b"if-nez", b"if-eqz"),
    (b"0xc", b"0x4"),
    (b"v5, 0x0", b"v5, 0x1"),
    (b"printStackTrace", b"logFailure"),
    (b"goto :finish", b"goto :handler"),
])
def test_keep_unproved_regions(old, new):
    raw = FACTORY.replace(old, new)
    doc = parse(raw)
    view = render(doc)
    assert b"goto" in view and b"try {" not in view
    assert compile_view(doc, view) == (raw, [])
