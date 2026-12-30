"""Iteration 3 regressions. All compiler and repair responses are synthetic."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

import pytest

from redexter.analysis.java_parser import parse_java_file, _make_parser
from redexter.analysis.javac_parser import JavacDiagnostic
from redexter.analysis.smali_aligner import SmaliIndex
from redexter.config import Toolchain
from redexter.repair.agent import run_multi_tool_agent, _execute_tool
from redexter.stages.builder import BuildResult
from redexter.stages.bytecode_recovery import bytecode_edits
from redexter.stages.pruner import prune_third_party_libraries
from redexter.stages.recovery import declaration_edits
from scripts import colab_batch


def put(path, text):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(text)
    return path


def example(tmp_path, name):
    return put(tmp_path / f"app/src/main/java/{name}.java",
               f"class {name} {{\n int f(int n) {{ return missing; }}\n}}\n")


def edit(name):
    return dict(tool="edit_file", path=f"app/src/main/java/{name}.java",
                old_snippet="return missing;", new_snippet="return n + 1;")


def simulate(root, files, replies, history):
    """Expose only the first error so a fixed diagnostic reveals a new one."""
    def compile_fn(_):
        for path in files:
            if "missing" in path.read_text():
                return BuildResult("java", 1, 0, "", f"{path}:2: error: cannot find symbol\n  symbol: variable missing")
        return BuildResult("java", 0, 0, "", "")

    def answer(messages):
        history.append(messages[-1]["content"])
        response = next(replies)
        if isinstance(response, Exception):
            raise response
        if "error" in response:
            return response
        return {"text": json.dumps(response)}

    return run_multi_tool_agent(project_dir=root, decoded_dir=root, run_id="offline",
                                toolchain=Toolchain(), chat_fn=answer, max_steps=8,
                                compile_fn=compile_fn, assemble_on_clean=False)


def test_three_edits_commit_only_after_net_progress(tmp_path):
    files = [example(tmp_path, x) for x in "ABC"]
    history = []
    report = simulate(tmp_path, files, iter(map(edit, "ABC")), history)
    assert report.clean_build and report.edits_applied == 3
    assert report.staged_committed == 2 and report.remaining_errors == 0
    assert "STAGED 1" in history[1] and "B.java" in history[1]
    assert "STAGED 2" in history[2] and "C.java" in history[2]
    assert all("missing" not in f.read_text() for f in files)


@pytest.mark.parametrize("end", [{"error": "antigravity_timeout"}, {"tool": "blocked"}, RuntimeError("lost session")])
def test_aborted_trial_restores_all_files(tmp_path, end):
    files = [example(tmp_path, x) for x in "ABC"]
    before = [f.read_bytes() for f in files]
    replies = iter([edit("A"), edit("B"), end])
    if isinstance(end, Exception):
        with pytest.raises(RuntimeError, match="lost session"):
            simulate(tmp_path, files, replies, [])
    else:
        report = simulate(tmp_path, files, replies, [])
        assert report.edits_applied == 0 and report.staged_rolled_back == 2
        assert report.remaining_errors == 1
    assert before == [f.read_bytes() for f in files]


def test_search_budget_survives_refocus(tmp_path):
    files = [example(tmp_path, "A")]
    replies = iter(dict(tool="grep", pattern=f"package {i}") for i in range(5))
    report = simulate(tmp_path, files, replies, [])
    assert report.stop_reason == "search_limit"
    assert [s.tool for s in report.steps].count("grep") == 2


def test_renamed_class_descriptor_and_smali_pagination(tmp_path):
    f = put(tmp_path / "C001a.java", """package P;
/* JADX INFO: renamed from: P.a, reason: case insensitive filesystem */
class C001a {
 /* JADX INFO: renamed from: a, reason: collision with root package name */
 int m01a(int input) { return input; }
}""")
    put(tmp_path / "smali_classes2/P/a.smali", ".class public LP/a;\n.method public a(I)I\n"
        + "    nop\n"*1600 + "    return p1\n.end method\n")
    index = SmaliIndex.from_decoded_dir(tmp_path)
    block = index.align(parse_java_file(f).methods[0]).smali_block
    assert block.full_signature == "LP/a;->a(I)I"
    request = dict(tool="read_smali", class_fqn="P.a", method_name="a", start_line=900, end_line=903)
    def run():
        return _execute_tool(request, project_dir=tmp_path, smali_index=index, compile_fn=None)[0]
    assert "900:     nop" in run() and "904:" not in run()
    request["descriptor"] = "a(Z)I"
    assert "Set descriptor" in run()


def test_default_package_alias(tmp_path):
    f = put(tmp_path / "x.java", "package defpackage; class x { int f() { return 3; } }")
    put(tmp_path / "smali/x.smali", ".class public Lx;\n.method public f()I\n.end method")
    assert SmaliIndex.from_decoded_dir(tmp_path).align(parse_java_file(f).methods[0]).status == "matched"


def test_bytecode_restores_throw_type_and_cleanup(tmp_path):
    path = put(tmp_path / "app/src/main/java/Writer.java", """class Writer {
    public static Reply send() throws Throwable {
        OutputStream stream;
        try {
            stream = open();
            try {
                stream.write(1);
                closeStream(stream);
                return finish();
            } catch (Throwable th) {
                th = th;
                closeStream(stream);
                throw th;
            }
        } catch (Throwable th2) {
            th = th2;
            stream = null;
        }
    }
}""")
    smali = put(tmp_path / "smali/Writer.smali", """.class public LWriter;
.method public static send()LReply;
.annotation system Ldalvik/annotation/Throws;
value = { Ljava/io/IOException; }
.end annotation
.catchall {:one .. :two} :catchall_0
.catchall {:two .. :three} :catchall_1
:catchall_0
move-exception v0
goto :goto_1
:catchall_1
move-exception v0
const/4 v1, 0x0
:goto_1
invoke-static {v1}, LWriter;->closeStream(Ljava/io/OutputStream;)V
throw v0
.end method""")
    errors = [JavacDiagnostic(str(path), 14, "error", "cannot find symbol", "variable th")]
    [(_, proposal)] = bytecode_edits(tmp_path, errors, tmp_path)
    assert "throws java.io.IOException" in proposal and "finally" in proposal
    assert proposal.count("closeStream(") == 1
    assert proposal.index("closeStream(") < proposal.index("return finish()")
    assert not _make_parser().parse(proposal.encode()).root_node.has_error
    smali.write_text(smali.read_text().replace("throw v0", "throw v1"))
    assert not list(bytecode_edits(tmp_path, errors, tmp_path))


def test_getter_rewrite_requires_trivial_final_getter(tmp_path):
    root = tmp_path / "app/src/main/java"
    cls = put(root / "Value.java", """class Value {
        public final int getX() { return this.x; }
        public final int getY() { return this.y + 1; }
    }""")
    f = put(root / "Update.java", """class Update {
        void f() {
            Value v = this.value;
            value = v.copy(flag ? v.x : x, flag ? v.y : y);
        }
    }""")
    errors = [JavacDiagnostic(str(f), 4, "error", f"{x} has private access in Value") for x in "xy"]
    [(_, patch)] = declaration_edits(tmp_path, errors, "")
    assert "v.getX()" in patch and "v.y" in patch
    cls.write_text(cls.read_text().replace("final ", ""))
    assert not list(declaration_edits(tmp_path, errors, ""))


def test_infer_local_reject_mixed_or_ambiguous_assignments(tmp_path):
    f = put(tmp_path / "app/src/main/java/C.java", """class C {
    void f() {
        ?? x;
        if (a) x = 42; else x = 9;
    }
}""")
    ds = [JavacDiagnostic(str(f), 3, "error", "illegal start of expression")]
    [(_, patch)] = declaration_edits(tmp_path, ds, "")
    assert "int x;" in patch
    f.write_text(f.read_text().replace("9;", "null;"))
    assert not list(declaration_edits(tmp_path, ds, ""))


def test_optional_library_must_be_imported_and_present(tmp_path):
    apk = tmp_path / "a.apk"
    with zipfile.ZipFile(apk, "w") as z:
        z.writestr("META-INF/androidx.core_core.version", "1.9.0")
        z.writestr("META-INF/androidx.tracing_tracing.version", "1.1.0")
        z.writestr("META-INF/androidx.documentfile_documentfile.version", "1.0.1")
    put(tmp_path / "app/src/main/java/x/A.java", "import androidx.tracing.Trace;\nclass A {}")
    put(tmp_path / "app/build.gradle", "dependencies {\n}")
    coords = prune_third_party_libraries(tmp_path, apk, "x").injected_coordinates
    assert "androidx.tracing:tracing:1.1.0" in coords
    assert not any("documentfile" in c for c in coords)


def test_pause_resume_rechecks_artifacts(tmp_path, monkeypatch):
    args = SimpleNamespace(backend="antigravity", preflight=False, resume=True)
    manifest = [dict(app_id=x, sha256=x*64, apk=x+".apk") for x in "ab"]
    calls = []
    def execute(cmd):
        row = manifest[min(len(calls), 1)]
        calls.append(row["app_id"])
        out = tmp_path / row["sha256"]
        job = out / "attempt-test"
        report = dict(sha256=row["sha256"], job=str(job), clean_source_build=True,
                      backend=args.backend, status="rebuilt", implementation="abc")
        for file, key in (("source.zip", "source_sha256"), ("rebuilt.apk", "apk_sha256")):
            report[key] = hashlib.sha256(put(job / file, "test").read_bytes()).hexdigest()
        put(job / "clean-build.log", "BUILD SUCCESSFUL")
        if len(calls) == 2:
            report.update(status="antigravity_timeout", clean_source_build=False)
        put(job / "report.json", json.dumps(report))
        put(out / "latest.json", json.dumps(report))
        return SimpleNamespace(returncode=int(not report["clean_source_build"]))
    monkeypatch.setattr(colab_batch.subprocess, "run", execute)
    def run():
        return colab_batch.run_batch(args, tmp_path, manifest)
    assert run() == 3
    assert json.loads((tmp_path / "summary.json").read_text())["paused"]
    assert run() == 0 and calls == ["a", "b", "b"]
    assert run() == 0 and len(calls) == 3
    monkeypatch.setenv("REDEXTER_AGENT_LABEL", "another agent")
    with pytest.raises(ValueError, match="Different implementation"):
        run()
    monkeypatch.delenv("REDEXTER_AGENT_LABEL")
    (tmp_path / ("a"*64) / "attempt-test/source.zip").write_text("corrupt")
    with pytest.raises(ValueError, match="artifact mismatch"):
        run()


def test_repeated_handler_needs_matching_exception_table(tmp_path):
    path = put(tmp_path / "app/src/main/java/Reader.java", """class Reader {
    int read() {
        try {
            while (true) {
                if (ok()) return next();
                e.printStackTrace();
                return result;
            }
        } catch (Exception e) {
            e.printStackTrace();
            return result;
        }
    }
}""")
    dex = put(tmp_path / "smali/Reader.smali", """.class public LReader;
.method read()I
.catch Ljava/lang/Exception; {:start .. :end} :handler
:handler
invoke-virtual {v1}, Ljava/lang/Exception;->printStackTrace()V
.end method""")
    ds = [JavacDiagnostic(str(path), 6, "error", "cannot find symbol", "variable e")]
    [(_, updated)] = bytecode_edits(tmp_path, ds, tmp_path)
    assert updated.count("e.printStackTrace();") == 1 and "e.printStackTrace" in updated.split("catch")[1]
    dex.write_text(dex.read_text().replace("read()I", "read(I)I"))
    assert not list(bytecode_edits(tmp_path, ds, tmp_path))


def test_skipped_branch_needs_proven_register_flow(tmp_path):
    path = put(tmp_path / "app/src/main/java/Columns.java", """class Columns {
    int count(String[] keys) {
        int n;
        int used = 0;
        for (String key : keys) {
            if ("name".equals(key)) {
                n = used + 1;
            } else {
                if ("size".equals(key)) {
                    n = used + 1;
                }
            }
            used = n;
        }
        return used;
    }
}""")
    dex = put(tmp_path / "smali/Columns.smali", """.class public LColumns;
.method count([Ljava/lang/String;)I
const-string v2, "name"
add-int/lit8 v3, v1, 0x1
:goto_1
move v1, v3
goto :goto_2
:cond_1
const-string v2, "size"
if-eqz v4, :cond_2
add-int/lit8 v3, v1, 0x1
goto :goto_1
:cond_2
:goto_2
return v1
.end method""")
    ds = [JavacDiagnostic(str(path), 13, "error", "variable n might not have been initialized")]
    [(_, updated)] = bytecode_edits(tmp_path, ds, tmp_path)
    assert "n = used;\n" in updated
    dex.write_text(dex.read_text().replace("move v1, v3", "move v1, v4"))
    assert not list(bytecode_edits(tmp_path, ds, tmp_path))
