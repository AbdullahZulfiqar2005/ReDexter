"""Offline regressions derived from the first development cohort."""
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace
import zipfile

import pytest

from redexter.analysis.javac_parser import JavacDiagnostic as Diagnostic
from redexter.analysis.java_parser import parse_java_file
from redexter.config import Toolchain
from redexter.repair.agent import _parse_tool_call, _progress
from redexter.repair.antigravity import AntigravityChat
from redexter.repair.validator import validate_candidate_patch
from redexter.stages import stabilizer as st
from redexter.stages.builder import BuildResult
from redexter.stages.recovery import diagnostic_edits
from redexter.stages.pruner import fingerprint_apk_libraries, _select_top_level_dependencies
from scripts import agent_reply, colab_batch


def collision(name, merged=False):
    path = "/transformed/widget/res/values/" if not merged else "/mergeDebugResources/merged.dir/values/"
    return (f"{path}values.xml:4: Duplicate value for resource 'attr/{name}' with config 'DEFAULT'"
            " and product ''. Resource was previously defined here: test.app-mergeDebugResources-2:/values/values.xml:2")


def test_more_than_three_collision_batches(monkeypatch, tmp_path):
    names = ["alpha", "beta", "gamma", "delta", "carousel_touchUpMode", "iconTintMode"]
    attrs = tmp_path / "app/src/main/res/values/attrs.xml"
    attrs.parent.mkdir(parents=True)
    attrs.write_text("<resources>" + "".join(f'<attr name="{n}"/>' for n in names)
                     + '<declare-styleable name="Launcher"><attr name="alpha" format="boolean"/></declare-styleable>'
                     + '<attr name="own" format="color"/></resources>')
    seen = []
    def fake(folder, task, tc, log):
        i = len(seen)
        seen.append(log)
        failed = i < len(names)
        return BuildResult(task, int(failed), 0, "", collision(names[i], i == 4) if failed else "")
    monkeypatch.setattr(st, "run_gradle_task", fake)
    rep = st.StabilizationReport(tmp_path, "org.demo", 35, 22, 35)
    st.build_stabilized(rep, Toolchain(), resources_only=True)
    assert rep.resource_build.ok and len(seen) == 7
    assert 'name="own"' in attrs.read_text() and 'name="alpha"' in attrs.read_text()
    assert 'format="boolean"' not in attrs.read_text() and 'iconTintMode' not in attrs.read_text()


def test_retry_stops_on_repeated_conflicts(monkeypatch, tmp_path):
    attrs = tmp_path / "app/src/main/res/values/attrs.xml"
    attrs.parent.mkdir(parents=True)
    attrs.write_text('<resources><attr name="alpha"/></resources>')
    monkeypatch.setattr(st, "run_gradle_task", lambda *a: BuildResult("res", 1, 0, "", collision("alpha")))
    rep = st.StabilizationReport(tmp_path, "org.demo", 35, 22, 35)
    st.build_stabilized(rep, Toolchain(), resources_only=True)
    assert "repeated" in rep.actions[-1] and not rep.resource_build.ok


def test_binding_artifacts(tmp_path):
    apk = tmp_path / "sample.apk"
    with zipfile.ZipFile(apk, "w") as z:
        for stem in ("baseAdapters", "library", "databindingKtx", "viewbinding", "unknown"):
            z.writestr("META-INF/androidx.databinding_" + stem + ".version", "8.3.2")
    detected, unresolved = fingerprint_apk_libraries(apk)
    coords = _select_top_level_dependencies(detected)
    assert len(unresolved) == 1
    assert {c.split(":")[1] for c in coords} == {"databinding-adapters", "databinding-runtime",
                                                     "databinding-ktx", "viewbinding"}


def test_multiline_response_preserves_java_escapes():
    raw = '{"tool":"replace_method","new_method_code":"""\nString f(){ return "a\\nb"; }\n"""}'
    assert _parse_tool_call(raw)["new_method_code"] == 'String f(){ return "a\\nb"; }'
    assert _parse_tool_call(raw[:-5]) is None
    assert _parse_tool_call(raw + raw) is None
    assert _parse_tool_call('{"tool":"replace_method","new_method_code":42}') is None


def test_signature_comment(tmp_path):
    original = 'class C {\n@Override // demo.Interface\npublic int calc(int n) { return missing; }\n}'
    p = tmp_path / "C.java"
    p.write_text(original)
    method = parse_java_file(p).methods[0]
    new = original.replace(" // demo.Interface","").replace("missing", "n+1")
    assert validate_candidate_patch(original, new, method).accepted
    for patch in (new.replace("public", "private"), new.replace(") {", ") throws Exception {"),
                  new.replace("@Override", "@Deprecated")):
        assert not validate_candidate_patch(original, patch, method).accepted


def test_progress_requires_more_than_changed_line_numbers():
    def diag(n, name):
        return Diagnostic("A.java", n, "error", "cannot find symbol", name)
    before = [diag(1,"a"), diag(2,"b")]
    assert not _progress(before, [diag(7,"a"), diag(8,"b")])
    assert not _progress(before, [diag(1,"a"), diag(2,"c")])
    assert _progress(before, [diag(1,"a"), diag(8,"a")])


def test_diagnostic_specific_source_corrections(tmp_path):
    f = tmp_path / "app/src/main/java/demo/C.java"
    f.parent.mkdir(parents=True)
    f.write_text('''class C implements Listener {
    void run() {
        Listener.CC.$default$run(this);
        for (Uri x : intent.getParcelableArrayListExtra("items")) {}
        int x = android.R.style.TextAppearance.Small;
    }
}''')
    errors = [Diagnostic(str(f), 3, "error", "cannot find symbol", "variable CC"),
              Diagnostic(str(f), 4, "error", "incompatible types: Parcelable cannot be converted to Uri"),
              Diagnostic(str(f), 5, "error", "int cannot be dereferenced")]
    [(path, proposed)] = diagnostic_edits(tmp_path, errors, "demo")
    assert "Listener.super.run();" in proposed
    assert "intent.<Uri>getParcelableArrayListExtra" in proposed
    assert "TextAppearance_Small" in proposed and f.read_text() != proposed


def test_agent_file_exchange(tmp_path, monkeypatch):
    job = tmp_path / "digest/attempt"
    job.mkdir(parents=True)
    provider = AntigravityChat(tmp_path, job, time.monotonic()+3)
    mailbox = tmp_path / "antigravity"
    def respond(seconds):
        pending = json.loads((mailbox / "pending.json").read_text())
        assert pending["messages"][0]["content"] == "example"
        with pytest.raises(ValueError):
            agent_reply.reply(mailbox, "0"*32, {"tool": "compile"})
        agent_reply.reply(mailbox, pending["request_id"], {"tool": "compile"})
    monkeypatch.setattr(time, "sleep", respond)
    answer = provider([{"role":"user","content":"example"}])
    assert json.loads(answer["text"]) == {"tool": "compile"}
    assert not (mailbox / "pending.json").exists()
    assert AntigravityChat(tmp_path, job, 0)([])["error"] == "antigravity_timeout"


def test_preflight_uses_only_previous_blockers(monkeypatch, tmp_path):
    original = Path.is_dir
    monkeypatch.setattr(Path, "is_dir", lambda p: str(p)=="/content" or original(p))
    monkeypatch.setattr(sys, "argv", ["batch","--preflight","--out",str(tmp_path)])
    calls = []
    def mock(command):
        calls.append(command)
        return SimpleNamespace(returncode=1)
    monkeypatch.setattr(colab_batch.subprocess, "run", mock)
    assert colab_batch.main() == 1
    assert len(calls) == 17 and all("--resources-only" in cmd for cmd in calls)
    data = json.loads((tmp_path / "preflight/summary.json").read_text())
    assert data["resources_passed"] == 0 and "rebuilt" not in data


def test_annotation_literal_signature(tmp_path):
    original = 'class C { @Tags({"https://a/b", "x y"}) public int f(int n) { return missing; } }'
    path = tmp_path / "C.java"
    path.write_text(original)
    method = parse_java_file(path).methods[0]
    updated = original.replace("missing", "n + 1")
    assert validate_candidate_patch(original, updated, method).accepted
    for patch in (updated.replace("a/b", "b/a"), updated.replace("x y", "xy"),
                  updated.replace("public", "private")):
        assert not validate_candidate_patch(original, patch, method).accepted


def test_diagnostic_does_not_change_literals(tmp_path):
    path = tmp_path / "app/src/main/java/C.java"
    path.parent.mkdir(parents=True)
    path.write_text('class C { String s = "android.R.style.TextAppearance.Small"; int x = 2.foo; }')
    errors = [Diagnostic(str(path), 1, "error", "int cannot be dereferenced")]
    assert not list(diagnostic_edits(tmp_path, errors, "demo"))


def test_d8_collection_calls_are_scoped(tmp_path):
    path = tmp_path / "app/src/main/java/C.java"
    path.parent.mkdir(parents=True)
    path.write_text("""class C {
    void f() {
        java.util.List.EL.sort(list, cmp);
        java.util.Map.EL.merge(byId, key, value, fn);
        Object c = java.util.Comparator.EL.thenComparingInt(java.util.Comparator.CC.comparingInt(
                first), second);
        java.util.List.EL.sort(untouched, cmp);
    }
}""")
    group = [Diagnostic(str(path), n, "error", "cannot find symbol", "variable EL") for n in (3, 4, 5)]
    [(_, patch)] = diagnostic_edits(tmp_path, group, "demo")
    assert "list.sort( cmp)" in patch and "byId.merge( key, value, fn)" in patch
    assert "java.util.Comparator.comparingInt(" in patch and "first).thenComparingInt( second)" in patch
    assert "java.util.List.EL.sort(untouched, cmp);" in patch
