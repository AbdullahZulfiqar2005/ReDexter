"""Iteration 4 checks using archived failure shapes and fake build results only."""
import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

import pytest

from redexter.analysis.javac_parser import JavacDiagnostic as Diag
from redexter.analysis.smali_aligner import SmaliIndex
from redexter.rebuild import recover_imports
from redexter.repair.agent import _execute_tool, _RepairTrial, run_multi_tool_agent
from redexter.stages.builder import BuildResult
from redexter.stages.library_recovery import library_edits, synthetic_helpers, enum_subclasses
from redexter.stages.pruner import prune_third_party_libraries
from redexter.stages.redecompile import alternate_edits
from scripts import agent_reply, colab_batch

JAVA = Path("app/src/main/java")


def put(file, text):
    file.parent.mkdir(exist_ok=True, parents=True)
    file.write_text(text)
    return file


def build(errors=""):
    return BuildResult("java", int(bool(errors)), 0, "", errors)


def tool(root, call, compile_fn=lambda _: build(), prior=None):
    return _execute_tool(call, project_dir=root, smali_index=SmaliIndex(),
                         compile_fn=compile_fn, prev_error_count=1, prior=prior)


@pytest.mark.parametrize("payload", [{}, {"new_text": "paint();"}, {"new_code": None},
                                      {"new_code": "  "}, {"new_code": 123}])
def test_invalid_replacement_rejected_before_writing(tmp_path, payload):
    f = put(tmp_path / JAVA / "A.java", "class A { void f(){\n paint();\n draw();\n} }")
    data = f.read_bytes()
    call = dict(tool="replace_lines", path=str(JAVA/"A.java"), start_line=2, end_line=2, **payload)
    assert not tool(tmp_path, call, lambda _: pytest.fail("must not compile"))[1]
    assert f.read_bytes() == data
    with pytest.raises(ValueError, match="new_code|new_text"):
        agent_reply.reply(tmp_path, "a"*32, call)


def test_reject_hollow_rendering_branch(tmp_path):
    f = put(tmp_path / JAVA / "A.java", "class A { void f(){ if (api >= 29) { tint(); } draw(); } }")
    call = dict(tool="edit_file", path=str(JAVA/"A.java"), old_snippet="tint();", new_snippet="/* gone */")
    assert "new_empty_block" in tool(tmp_path, call)[0]
    assert "tint();" in f.read_text()


def test_batch_commit_and_rollback(tmp_path):
    files = [put(tmp_path / JAVA / (x+".java"), "class "+x+" { int f(int n) { return missing; } }") for x in "AB"]
    edits = [dict(tool="edit_file", path=str(p.relative_to(tmp_path)), old_snippet="return missing;",
                  new_snippet="return n + 1;") for p in files]
    call = dict(tool="batch_edit", edits=edits)
    edits[1]["new_snippet"] = "return 0;"
    assert not tool(tmp_path, call, lambda _: pytest.fail("invalid batch compiled"))[1]
    assert all("missing" in f.read_text() for f in files)
    edits[1]["new_snippet"] = "return n + 2;"
    assert not tool(tmp_path, call, lambda _: build("Gradle failed"))[1]
    assert all("missing" in f.read_text() for f in files)
    checks = []
    def compile_fn(root):
        checks.append(root)
        assert all("missing" not in f.read_text() for f in files)
        return build()
    assert tool(tmp_path, call, compile_fn)[2]
    assert len(checks) == 1 and all("missing" not in f.read_text() for f in files)


def test_temporary_growth_is_bounded_and_reversible(tmp_path):
    path = put(tmp_path / "A.java", "original")
    initial = [Diag("A.java", 1, "error", "missing lambda")]
    after = [Diag("B.java", i, "error", name) for i, name in enumerate(["missing return statement", "uninitialized"])]
    trial = _RepairTrial()
    assert not trial.stage(path, path.read_bytes(), initial, initial + after[:1])
    assert not trial.stage(path, path.read_bytes(), initial, after + after[:1])
    assert trial.stage(path, path.read_bytes(), initial, after)
    path.write_text("first")
    assert not trial.stage(path, path.read_bytes(), after, [Diag("C.java", i, "error", "error") for i in range(3)])
    trial.finish()
    assert path.read_text() == "original"


def test_agent_logs_dropped_calls(tmp_path):
    f = put(tmp_path / JAVA / "A.java", "class A {\n void f(){ old(); draw(); }\n}")
    put(tmp_path/"smali/A.smali", ".class public LA;\n.method public f()V\n invoke-virtual {p0}, LA;->old()V\n.end method\n")
    def compile_fn(_):
        return build(f"{f}:2: error: cannot find symbol") if "old();" in f.read_text() else build()
    reply = dict(tool="edit_file", path=str(JAVA/"A.java"), old_snippet="old();", new_snippet="fixed();")
    report = run_multi_tool_agent(project_dir=tmp_path, decoded_dir=tmp_path, run_id="audit", toolchain=None,
                                   chat_fn=lambda _: {"text":json.dumps(reply)}, compile_fn=compile_fn,
                                   assemble_on_clean=False)
    assert report.clean_build and report.removed_calls[0]["also_in_smali"] == ["old"]


def test_runtime_replacement_preserves_app_sources(tmp_path):
    apk = tmp_path / "input.apk"
    with zipfile.ZipFile(apk, "w") as z:
        z.writestr("META-INF/androidx.core_core.version", "1.12.0")
    put(tmp_path / "app/build.gradle", "dependencies {\n}")
    retained = [put(tmp_path / JAVA / f, "class Keep {}") for f in [
        "androidx/databinding/DataBindingComponent.java", "android/support/iosched/tabs/View.java",
        "com/google/zxing/client/android/Camera.java", "org/test/App.java"]]
    markers = [put(tmp_path / JAVA / f, "class Marker {}") for f in [
        "com/google/zxing/BarcodeFormat.java", "kotlinx/android/extensions/CacheImplementation.java",
        "kotlinx/android/parcel/Parcelize.java", "android/support/v4/Old.java"]]
    report = prune_third_party_libraries(tmp_path, apk, "org.test")
    assert report.injected_coordinates.count("org.jetbrains.kotlin:kotlin-android-extensions-runtime:1.9.22") == 1
    assert all(p.exists() for p in retained) and all(not p.exists() for p in markers)


def test_public_api_repairs(tmp_path):
    raw = tmp_path / "raw"
    put(raw/JAVA/"x/Helper.java","class Helper { public static final int DELAY = 300; }")
    f = put(tmp_path/JAVA/"A.java", """import kotlinx.coroutines.BuildersKt__Builders_commonKt;
import x.Helper;
class A {
    private final A$listener$1 listener;
    A() {
        this.listener = new Listener() { // from class: pkg.A$listener$1
        };
        int x = Helper.DELAY;
        BuildersKt__Builders_commonKt.launch$default(scope, io(), null, new Worker(a, b), 2, null);
    }
}""")
    ds = [Diag(str(f), 2, "error", "Helper is not public in x; cannot be accessed"),
          Diag(str(f), 4, "error", "cannot find symbol", "class A$listener$1")]
    [(_, updated)] = library_edits(tmp_path, ds, raw)
    assert "final Listener listener;" in updated and "int x = 300;" in updated
    assert "BuildersKt.launch(scope, io(), kotlinx.coroutines.CoroutineStart.DEFAULT, new Worker(a, b))" in updated
    assert "Helper.DELAY" in f.read_text()


def test_restore_only_confirmed_missing_helper_and_rollback(tmp_path):
    raw = tmp_path / "raw"
    name = "A$$ExternalSyntheticOutline0"
    rel = JAVA / "x" / (name+".java")
    put(raw/rel, f"package x;\npublic final /* synthetic */ class {name} {{}}")
    f = put(tmp_path/JAVA/"B.java", f"import x.{name};\nclass B {{}}")
    initial = build(f"{f}:1: error: cannot find symbol\n  symbol: class {name}")
    recover_imports(tmp_path, raw, initial, lambda _: build("bad build"), [], synthetic_helpers)
    assert not (tmp_path/rel).exists()
    recover_imports(tmp_path, raw, initial, lambda _: build(), [], synthetic_helpers)
    assert (tmp_path/rel).read_bytes() == (raw/rel).read_bytes()


def test_enum_subclass_checks_dex_parent(tmp_path):
    path = put(tmp_path/JAVA/"defpackage/Q.java", "package defpackage;\npublic final enum Q extends D {}")
    put(path.with_name("D.java"), "/* Failed to restore enum class */ public class D {}")
    dex = put(tmp_path/"smali/Q.smali", ".class public final enum LQ;\n.super LBad;")
    errors = [Diag(str(path), 2, "error", "'{' expected")]
    assert not list(enum_subclasses(tmp_path, errors, tmp_path))
    dex.write_text(dex.read_text().replace("LBad;", "LD;"))
    [(_, change)] = enum_subclasses(tmp_path, errors, tmp_path)
    assert "final class Q extends D" in change


def test_alternate_source_requires_matching_method_and_retained_calls(tmp_path):
    path = put(tmp_path/JAVA/"C.java", "class C { int f(int n) { int z = read(); return bad; } }")
    other = tmp_path/"alternate"
    f = put(other/"C.java", "class C { int f(int n) { return n; } }")
    errors = [Diag(str(path), 1, "error", "illegal start of expression")]
    assert not list(alternate_edits(tmp_path, errors, other))
    f.write_text("class C { int f(int n) { return read() + n; } }")
    [(_, change)] = alternate_edits(tmp_path, errors, other)
    assert "read() + n" in change and "return bad" in path.read_text()


def test_all_25_run_with_18_prioritized(tmp_path, monkeypatch):
    manifest = json.loads((colab_batch.ROOT/"manifests/development_25.json").read_text())
    calls = []
    def fake(cmd):
        calls.append(Path(cmd[2]).name)
        return SimpleNamespace(returncode=2)
    monkeypatch.setattr(colab_batch.subprocess, "run", fake)
    args = SimpleNamespace(backend="antigravity", resume=True, preflight=False)
    assert colab_batch.run_batch(args, tmp_path, manifest) == 1
    regressions = {"siggen","currency","unitconverterultimate","rpn","diary","editor","notes"}
    assert len(set(calls)) == 25
    assert set(calls[18:]) == {Path(r["apk"]).name for r in manifest if r["app_id"] in regressions}
