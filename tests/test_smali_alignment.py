"""Tests for Java AST parsing and exact Smali method descriptor alignment (Execution Plan §09 & §10)."""

from __future__ import annotations

from pathlib import Path

from redexter.analysis.java_parser import find_enclosing_method, parse_java_file
from redexter.analysis.smali_aligner import SmaliIndex


SAMPLE_JAVA = """\
package com.example.demo;

import android.os.Bundle;

public class MathBox {
    public MathBox(int seed) {
    }

    public int add(int a, int b) {
        return a + b;
    }

    public double add(double a, double b) {
        return a + b;
    }

    public int sumArray(int[] values) {
        int s = 0;
        for (int v : values) s += v;
        return s;
    }

    public void process(Box item) {
    }

    public static class Inner {
        public String label(Bundle b) {
            return "ok";
        }
    }
}
"""

SAMPLE_SMALI = """\
.class public Lcom/example/demo/MathBox;
.super Ljava/lang/Object;

.method public constructor <init>(I)V
    .locals 0
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    return-void
.end method

.method public add(II)I
    .locals 0
    add-int/2addr p1, p2
    return p1
.end method

.method public add(DD)D
    .locals 0
    add-double/2addr p1, p3
    return-wide p1
.end method

.method public sumArray([I)I
    .locals 1
    const/4 v0, 0x0
    return v0
.end method

.method public process(Lcom/example/alpha/Box;)V
    .locals 0
    return-void
.end method

.method public process(Lcom/example/beta/Box;)V
    .locals 0
    return-void
.end method
"""

SAMPLE_INNER_SMALI = """\
.class public Lcom/example/demo/MathBox$Inner;
.super Ljava/lang/Object;

.method public label(Landroid/os/Bundle;)Ljava/lang/String;
    .locals 1
    const-string v0, "ok"
    return-object v0
.end method
"""


def _setup_fixture(tmp_path: Path) -> tuple[Path, SmaliIndex]:
    java_file = tmp_path / "MathBox.java"
    java_file.write_text(SAMPLE_JAVA, encoding="utf-8")

    decoded = tmp_path / "decoded"
    smali_dir = decoded / "smali/com/example/demo"
    smali_dir.mkdir(parents=True)
    (smali_dir / "MathBox.smali").write_text(SAMPLE_SMALI, encoding="utf-8")
    (smali_dir / "MathBox$Inner.smali").write_text(SAMPLE_INNER_SMALI, encoding="utf-8")

    return java_file, SmaliIndex.from_decoded_dir(decoded)


def test_exact_overloads_constructor_arrays_and_nested_class(tmp_path: Path) -> None:
    java_file, idx = _setup_fixture(tmp_path)
    summary = parse_java_file(java_file)
    by_key = {(m.class_fqn, m.name, tuple(m.param_types)): m for m in summary.methods}

    # Constructor <init>(I)V
    ctor_res = idx.align(by_key[("com.example.demo.MathBox", "<init>", ("int",))])
    assert ctor_res.status == "matched"
    assert ctor_res.smali_block is not None
    assert ctor_res.smali_block.method_descriptor == "<init>(I)V"

    # Overloaded add(II)I vs add(DD)D
    add_int = idx.align(by_key[("com.example.demo.MathBox", "add", ("int", "int"))])
    assert add_int.status == "matched"
    assert add_int.smali_block is not None
    assert add_int.smali_block.method_descriptor == "add(II)I"

    add_dbl = idx.align(by_key[("com.example.demo.MathBox", "add", ("double", "double"))])
    assert add_dbl.status == "matched"
    assert add_dbl.smali_block is not None
    assert add_dbl.smali_block.method_descriptor == "add(DD)D"

    # Array parameter sumArray([I)I
    arr_res = idx.align(by_key[("com.example.demo.MathBox", "sumArray", ("int[]",))])
    assert arr_res.status == "matched"
    assert arr_res.smali_block is not None
    assert arr_res.smali_block.method_descriptor == "sumArray([I)I"

    # Nested class MathBox$Inner->label(Landroid/os/Bundle;)Ljava/lang/String;
    inner_res = idx.align(by_key[("com.example.demo.MathBox$Inner", "label", ("Bundle",))])
    assert inner_res.status == "matched"
    assert inner_res.smali_block is not None
    assert inner_res.smali_block.full_signature == "Lcom/example/demo/MathBox$Inner;->label(Landroid/os/Bundle;)Ljava/lang/String;"


def test_ambiguous_overload_is_marked_ambiguous(tmp_path: Path) -> None:
    """Execution Plan §10: Include test for an ambiguous overload (never select by name alone)."""
    java_file, idx = _setup_fixture(tmp_path)
    summary = parse_java_file(java_file)
    process_method = [m for m in summary.methods if m.name == "process"][0]

    res = idx.align(process_method)
    assert res.status == "ambiguous"
    assert res.smali_block is None
    assert len(res.candidates) == 2


def test_find_enclosing_method_by_line(tmp_path: Path) -> None:
    java_file, _ = _setup_fixture(tmp_path)
    m = find_enclosing_method(java_file, 10)  # inside add(int, int)
    assert m is not None
    assert m.name == "add"
    assert m.param_types == ["int", "int"]


def test_jadx_pnnn_package_prefix_alignment(tmp_path: Path) -> None:
    """JADX renames single-letter packages (a -> p000a); aligner maps Lp000a/w; -> La/w;."""
    jf = tmp_path / "w.java"
    jf.write_text("package p000a;\npublic class w {\n    public void cancel() {}\n}\n", encoding="utf-8")
    decoded = tmp_path / "decoded"
    sdir = decoded / "smali/a"
    sdir.mkdir(parents=True)
    (sdir / "w.smali").write_text(
        ".class public La/w;\n.super Ljava/lang/Object;\n.method public cancel()V\n    return-void\n.end method\n",
        encoding="utf-8",
    )
    idx = SmaliIndex.from_decoded_dir(decoded)
    m = parse_java_file(jf).methods[0]
    res = idx.align(m)
    assert res.status == "matched"
    assert res.smali_block is not None
    assert res.smali_block.full_signature == "La/w;->cancel()V"
