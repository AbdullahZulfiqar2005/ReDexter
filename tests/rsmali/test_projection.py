"""Instruction projections preserve original bytes, even when only part is understood."""
import pytest

from redexter.rsmali.cli import coverage
from redexter.rsmali.edits import compile_view
from redexter.rsmali.model import Invalid
from redexter.rsmali.parser import parse
from redexter.rsmali.view import mapping, render


def sample(body, signature="public static synthetic task$1(Ljava/lang/Object;J[I)Z", frame=".locals 5"):
    raw = f""".class public Ldemo/Task;
.super Ljava/lang/Object;

.method {signature}
    {frame}
{body}
.end method
""".replace("\n", "\r\n").encode()
    doc = parse(raw)
    text = render(doc)
    assert compile_view(doc, text) == (raw, [])
    assert doc.methods[0].reason
    return doc, text


def test_mixed_opcodes():
    doc, text = sample("""    check-cast p0, Ldemo/Thing;
    const-string v0, "café" # preserve
    mystery-op v4, v0
    sget-object v2, Ldemo/Palette;->blue:Ldemo/Color;
    invoke-static {v0, v2}, Ldemo/Display;->paint(Ljava/lang/String;Ldemo/Color;)Z
    move-result v1
    return v1""")
    assert b"arg2: i64, arg3: i32[]) -> bool" in text
    assert b"arg1 as demo.Thing" in text and b"demo.Palette.blue" in text
    assert b"smali | mystery-op v4, v0" in text and b"demo.Display.paint(text, blue)" in text
    assert coverage(doc)["projection"]["mixed"] == 1
    assert coverage(doc)["readable"] == 0
    assert len([p for row in mapping(doc)["lines"] for p in row["fields"]]) == 1
    original = "café".encode()
    for candidate in (b"", "日本".encode(), b"literal # label"):
        result, patches = compile_view(doc, text.replace(original, candidate))
        assert len(patches) == 1 and result == doc.source.replace(original, candidate)
    for before in (b"mystery-op", b"paint(", b"as demo.Thing", b"i64", b"text ="):
        assert before in text
        with pytest.raises(Invalid):
            compile_view(doc, text.replace(before, b"changed"))


def test_range_and_wide_result():
    doc, text = sample("""    invoke-static/range {p0 .. p3}, Ldemo/X;->time(Ljava/lang/Object;J[I)J
    move-result-wide v0
    long-to-int v2, v0
    return v2""")
    assert b"demo.X.time(arg1, arg2, arg3)" in text
    assert b"move-result" not in text and b"i64" in text
    assert coverage(doc)["projection"]["projected"] == 1


@pytest.mark.parametrize("operands", ["p0 .. p2", "p3 .. p0", "p1 .. p65534", "p0 .. v0"])
def test_untrusted_range(operands):
    doc, text = sample(f"""    invoke-static/range {{{operands}}}, Ldemo/X;->time(Ljava/lang/Object;J[I)V
    return p0""")
    assert b"smali | invoke-static/range" in text
    assert coverage(doc)["projection"]["mixed"] + coverage(doc)["projection"]["raw"] == 1


def test_exception_metadata():
    doc, text = sample("""    .annotation runtime Ldemo/Meta;
        value = "fixed"
    .end annotation
    :start
    aget v0, p3, v1
    :end
    .catch Ljava/lang/Exception; {:start .. :end} :fail
    return v0
    :fail
    move-exception v2
    throw v2""")
    assert b"catch java.lang.Exception from start to end goto fail" in text
    assert b"arg3[local1]" in text and b"caughtException" in text
    assert b"fixed" not in text and b"fixed" in doc.source


def test_native_declaration():
    doc, text = sample("", "public native read([[B)D", "")
    assert b"read(arg1: byte[][]) -> f64" in text
    assert coverage(doc)["projection"]["declarations"] == 1


def test_old_plan_cannot_silently_retarget(tmp_path):
    from pathlib import Path
    from benchmarks.colab.inputs import digest
    from redexter.rsmali.experiment import run_experiment
    root = Path(__file__).resolve().parents[2]
    src = tmp_path / "src/smali"
    src.mkdir(parents=True)
    (src / "Label.smali").write_bytes((root / "benchmarks/phase3/Label.smali").read_bytes())
    plan = root / "benchmarks/phase3/plan.json"
    before = digest(plan)
    with pytest.raises(Invalid, match="stale"):
        run_experiment(src.parent, plan, tmp_path / "bundle")
    assert digest(plan) == before
