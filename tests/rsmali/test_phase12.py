import pytest
from redexter.rsmali.edits import compile_view
from redexter.rsmali.model import Invalid
from redexter.rsmali.parser import parse
from redexter.rsmali.view import render, mapping
from redexter.rsmali.timing import Stages

SOURCE = b'''.class public Ldemo/Example;
.super Ljava/lang/Object;

.method static final model_delegate$lambda$1$lambda$0(Ldemo/text/Content$Builder;)Lkotlin/Unit;
    .registers 2
    .param p0, "$this$content"
    const-string v0, "$this$content"
    invoke-static {p0, v0}, Lkotlin/jvm/internal/Intrinsics;->checkNotNullParameter(Ljava/lang/Object;Ljava/lang/String;)V
    nop
    nop
    const-string v0, "Hello" # keep this
    invoke-virtual {p0, v0}, Ldemo/text/Content$Builder;->addText(Ljava/lang/String;)V
    sget-object v0, Lkotlin/Unit;->INSTANCE:Lkotlin/Unit;
    return-object v0
.end method
'''


def test_kotlin_folds_keep_edit_spans():
    doc = parse(SOURCE)
    view = render(doc)
    assert b"modelLambda1_0(content: ContentBuilder) -> Unit" in view
    assert b'requireNotNull(content, "$this$content")' in view
    assert b'content.addText("Hello")' in view and b"return Unit" in view
    assert b"nop" not in view
    assert compile_view(doc, view) == (SOURCE, [])
    fields = [f for row in mapping(doc)["lines"] for f in row["fields"]]
    assert len(fields) == 2
    for value in (b"", b"demo.SomeClass // nop", "日本語".encode()):
        result, changes = compile_view(doc, view.replace(b"Hello", value))
        assert result == SOURCE.replace(b"Hello", value) and len(changes) == 1
    for old in (b"addText", b"modelLambda1_0", b"return Unit"):
        with pytest.raises(Invalid):
            compile_view(doc, view.replace(old, b"changed"))


def test_live_register_is_not_inlined():
    doc = parse(SOURCE.replace(b"    sget-object", b"    move-object p0, v0\n    sget-object"))
    view = render(doc)
    assert b'content.addText("Hello")' not in view and b'local0 = "Hello"' in view
    assert compile_view(doc, view) == (doc.source, [])


def test_nested_guards():
    source = SOURCE.replace(b"    nop\n    nop", b"    if-eqz p0, :outer\n    if-nez v0, :inner")
    source = source.replace(b"    sget-object", b"    :inner\n    nop\n    :outer\n    sget-object")
    doc = parse(source)
    view = render(doc)
    assert b"goto" not in view and b"\n        if (" in view
    assert compile_view(doc, view) == (source, [])


def test_accumulated_timing(monkeypatch):
    values = iter([0, 1, 4, 6])
    monkeypatch.setattr("redexter.rsmali.timing.perf_counter", lambda: next(values))
    timer = Stages()
    for name in ("read", "parse", "read", None):
        timer.start(name)
    assert timer.durations == {"read": 3, "parse": 3}


def test_long_signature_and_ambiguous_names():
    source = SOURCE.replace(b"Builder;)", b"Builder;Lalpha/Item;Lbeta/Item;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)").replace(b".registers 2", b".locals 1")
    doc = parse(source)
    view = render(doc)
    assert b"modelLambda1_0(\n" in view
    assert b"alpha.Item" in view and b"beta.Item" in view
    assert compile_view(doc, view) == (source, [])


def test_multiple_lines_preserve_call_source():
    doc = parse(SOURCE)
    mapped = mapping(doc)
    instruction = next(line for line in mapped["lines"] if line["fields"] and line["fields"][0]["text"] == '"Hello"')
    span = instruction["source"]
    original = SOURCE[span["start"]:span["end"]]
    assert b"const-string" in original and b"invoke-virtual" in original
