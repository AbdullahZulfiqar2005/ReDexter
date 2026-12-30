"""No subprocesses, JVM, APK tools or live inference in these tests."""
import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from redexter import rebuild
from redexter.analysis.failures import classify
from redexter.analysis.smali_aligner import SmaliIndex
from redexter.config import Toolchain
from redexter.repair.agent import _execute_tool
from redexter.stages import stabilizer
from redexter.stages.builder import BuildResult
from redexter.stages.pruner import prune_third_party_libraries
from redexter.stages.recovery import repair_locals
from redexter.verify import behavior


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def fixture(path, content=b"original", entries=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("AndroidManifest.xml", "manifest")
        z.writestr("classes.dex", b"dex\n" + content)
        z.writestr("resources.arsc", "example")
        for k, v in (entries or {}).items():
            z.writestr(k, v)
    return path


def build(code=0, text="", task=rebuild.JAVA):
    return BuildResult(task, code, 0, "", text)


def java_source(root):
    return put(root / "app/src/main/java/org/sample/Calc.java",
               "package org.sample;\nclass Calc {\n int f(int a) { return missing; }\n"
               " int f() { return 4; }\n}\n")


def test_ids_and_payload(tmp_path):
    java_source(tmp_path / "raw")
    put(tmp_path / "raw/app/src/main/java/org/sample/View.java",
        "package org.sample; class View { int v = R.id.token; }")
    put(tmp_path / "raw/app/src/main/AndroidManifest.xml", '<manifest package="org.sample"/>')
    put(tmp_path / "decoded/res/values/public.xml", '<resources><public type="id" name="token"/></resources>')
    put(tmp_path / "decoded/lib/x86/a.so", "sample")
    put(tmp_path / "decoded/assets/data/file", "sample")
    project = tmp_path / "work"
    stabilizer.stabilize_project(tmp_path / "raw", tmp_path / "decoded", fixture(tmp_path / "test.apk"),
                                 project, Toolchain(), run_builds=False)
    main = project / "app/src/main"
    assert "token" in (main / "res/values/redexter_ids.xml").read_text()
    assert (main / "jniLibs/x86/a.so").is_file() and (main / "assets/data/file").is_file()


def test_local_inference_preserves_literals_and_fields(tmp_path):
    path = put(tmp_path / "A.java", 'class A {\n ?? f = 1;\n void foo(){\n ?? n = value();\n'
               ' ?? skip = null;\n String s = "?? a = 4;";\n }\n}')
    assert len(repair_locals(tmp_path)) == 1
    assert "var n" in path.read_text() and "?? f" in path.read_text() and "?? skip" in path.read_text()
    assert repair_locals(tmp_path) == []


def test_dependencies(tmp_path):
    root = tmp_path / "app/src/main/java"
    put(root / "org/commonmark/Extension.java", "")
    put(root / "org/commonmark/ext/front/matter/Foo.java", "")
    keep = put(root / "org/commonmark/ext/custom/App.java", "")
    app = put(root / "com/example/Main.java", "")
    put(tmp_path / "app/build.gradle", "dependencies {\n}")
    apk = fixture(tmp_path / "input.apk", entries={"META-INF/androidx.core_core.version": "1.0'\nerror()"})
    result = prune_third_party_libraries(tmp_path, apk, "com.example")
    assert "org.commonmark:commonmark-ext-yaml-front-matter:0.24.0" in result.injected_coordinates
    assert app.exists() and keep.exists() and result.unresolved_versions


@pytest.mark.parametrize("result", [build(1, "Gradle failed"), build(124), build(1, "Calc.java:2: error: unknown")])
def test_reject_regressions(tmp_path, result):
    source = java_source(tmp_path)
    before = source.read_bytes()
    call = dict(tool="replace_method", method_name="f", path=str(source.relative_to(tmp_path)),
                new_method_code="int f(int a) { return a; }")
    def apply():
        return _execute_tool(call, project_dir=tmp_path, smali_index=SmaliIndex(),
                             compile_fn=lambda _: result, prev_error_count=1)
    assert "Ambiguous" in apply()[0]
    call["start_line"] = 3
    assert "REVERTED" in apply()[0]
    assert source.read_bytes() == before


def test_reject_model_build_edits_and_stubs(tmp_path):
    path = java_source(tmp_path)
    def edit(file, code):
        return _execute_tool(dict(tool="replace_lines", path=str(file.relative_to(tmp_path)),
                                  start_line=3, end_line=3, new_code=code),
                             project_dir=tmp_path, smali_index=SmaliIndex(), compile_fn=lambda _: build())
    for code in ["int f(int a) { return 0; }", "static int f(int a) { return a; }", ""]:
        assert not edit(path, code)[1]
    gradle = put(tmp_path / "app/build.gradle", "line1\nline2\nline3")
    assert not edit(gradle, "changed")[1]
    assert "line3" in gradle.read_text()


def test_smoke_no_ui_evidence(tmp_path, monkeypatch):
    monkeypatch.setattr(behavior, "verify_dedicated_emulator", lambda tc: "redexter28")
    monkeypatch.setattr(behavior, "_run_single_apk", lambda **kwargs: behavior.AppRunSnapshot(
        kwargs["label"], "x", True, True))
    result = behavior.compare_apk_behavior(original_apk=Path("a"), rebuilt_apk=Path("b"),
                                          package="demo", out_dir=tmp_path, toolchain=Toolchain())
    assert not result.passed and result.ui_text_overlap_ratio is None


@pytest.mark.parametrize("mode", ["auto", "agent", "antigravity", "preflight", "missing_output", "resource_error", "timeout"])
def test_clean_roundtrip(tmp_path, monkeypatch, mode):
    apk = fixture(tmp_path / "example.apk")
    def extraction(apk, job, tc, attempt_raw_build):
        assert not attempt_raw_build
        raw = job / "raw"
        java_source(raw)
        put(raw / "app/src/main/AndroidManifest.xml", '<manifest package="org.sample"/>')
        (job / "decoded").mkdir()
        return SimpleNamespace(raw_dir=raw, decoded_dir=job / "decoded")
    def gradle(project, task, tc, *args, **kwargs):
        if "Resources" in task:
            return build(int(mode == "resource_error"), task=task)
        if "assembleDebug" in task:
            assert not (project / rebuild.APK_PATH).exists()
            assert not (project / "local.properties").exists()
            if mode != "missing_output":
                fixture(project / rebuild.APK_PATH, b"new")
            return build(task=task)
        fixture(project / rebuild.APK_PATH, b"stale")
        if mode == "timeout":
            return build(124)
        src = project / "app/src/main/java/org/sample/Calc.java"
        if mode in ("agent", "antigravity") and "missing" in src.read_text():
            return build(1, f"{src}:3: error: cannot find symbol\n  symbol: variable missing")
        return build()
    monkeypatch.setattr(rebuild, "extract_apk", extraction)
    monkeypatch.setattr(stabilizer, "run_gradle_task", gradle)
    monkeypatch.setattr(rebuild, "run_gradle_task", gradle)
    turns = []
    def chat(messages):
        turns.append(messages)
        return dict(text=json.dumps(dict(tool="replace_method", method_name="f", start_line=3,
                         path="app/src/main/java/org/sample/Calc.java", new_method_code="int f(int a) { return a; }")))
    monkeypatch.setattr(rebuild, "AntigravityChat", lambda *args: chat)
    monkeypatch.setattr(rebuild, "GPUChat", lambda *args: pytest.fail("unexpected GPU worker"))
    for _ in range(2):
        result = rebuild.rebuild(apk, tmp_path / "out", Toolchain(), chat=chat if mode == "agent" else None,
                                 backend="antigravity" if mode == "antigravity" else "qwen",
                                 resources_only=mode == "preflight")
        if mode == "preflight":
            assert result["status"] == "resources_passed" and result["backend"] == "none"
            assert len(result["builds"]) == 1
        if mode == "antigravity":
            assert result["calls"] == 1 and result["agent"]["total_tokens"] is None
        assert result["clean_source_build"] == (mode in ("auto", "agent", "antigravity")), result.get("error")
        assert result["behavior"] == "not_measured"
    assert len(turns) == {"agent": 1, "antigravity": 2}.get(mode, 0)
    assert result["replayed"] == int(mode == "agent")


def test_malformed_build():
    assert classify(build(1, "Gradle failed"))["kind"] == "infrastructure_or_unknown"


def test_exact_resource_collisions_preserve_qualified_values(tmp_path):
    xml = '<resources><attr name="tint"/><attr name="appOwned"/></resources>'
    base = put(tmp_path / "values/styles.xml", xml)
    localized = put(tmp_path / "values-es/styles.xml", xml)
    message = "/a/transformed/core/res/values/values.xml: Duplicate value for resource 'attr/tint' with config 'DEFAULT'"
    assert stabilizer._deduplicate_aar_values(tmp_path, message) == 1
    assert "appOwned" in base.read_text() and "tint" not in base.read_text()
    assert localized.read_text() == xml


def test_no_ambiguous_edit():
    from redexter.repair.loop import _fuzzy_replace_snippet
    assert _fuzzy_replace_snippet("same\nsame\n", "same", "change") is None


def test_agent_reverts_on_compiler_exception(tmp_path):
    source = java_source(tmp_path)
    before = source.read_bytes()
    def fault(project):
        raise OSError("simulated unavailability")
    result = _execute_tool(dict(tool="replace_method", method_name="f", start_line=3,
                                path=str(source.relative_to(tmp_path)), new_method_code="int f(int a) { return a; }"),
                           project_dir=tmp_path, smali_index=SmaliIndex(), compile_fn=fault)
    assert not result[1] and "simulated" in result[0] and source.read_bytes() == before


def test_no_progress_stops_without_hitting_step_limit(tmp_path):
    (tmp_path / "decoded").mkdir()
    source = java_source(tmp_path)
    rep = rebuild.run_multi_tool_agent(project_dir=tmp_path, decoded_dir=tmp_path / "decoded",
              run_id="trial", toolchain=Toolchain(), chat_fn=lambda msgs: dict(text="bad response"),
              max_steps=120, compile_fn=lambda _: build(1, f"{source}:3: error: cannot find symbol"))
    assert rep.steps_used == 12 and not rep.clean_build and rep.stop_reason == "stalled"


def test_import_trial_rolls_back(tmp_path):
    path = put(tmp_path / "app/src/main/java/p/C.java", "package p;\nclass C { int x = R.id.text; }")
    initial = build(1, f"{path}:2: error: package R does not exist")
    history = []
    rebuild.recover_imports(tmp_path, "app.name", initial, lambda _: build(1, "network"), history)
    assert not history[0]["accepted"] and "import" not in path.read_text()
    rebuild.recover_imports(tmp_path, "app.name", initial, lambda _: build(), history)
    assert history[-1]["accepted"] and "import app.name.R;" in path.read_text()


def test_batch_denominator():
    from scripts.colab_batch import summary
    rows = [{"clean_source_build": True}] * 22 + [{"status": "pending"}] * 3
    assert not summary(rows)["target_90_percent_met"]
    rows[-1] = {"clean_source_build": True}
    report = summary(rows)
    assert report["target_90_percent_met"] and report["behavioral_checks"] == 0


def test_batch_does_not_count_prior_success(tmp_path, monkeypatch):
    import sys
    from scripts import colab_batch
    out = tmp_path / "out"
    manifest = json.loads((colab_batch.ROOT / "manifests/development_25.json").read_text())
    put(out / manifest[0]["sha256"] / "latest.json", '{"clean_source_build": true}')
    original = Path.is_dir
    monkeypatch.setattr(Path, "is_dir", lambda p: str(p) == "/content" or original(p))
    monkeypatch.setattr(sys, "argv", ["batch", "--out", str(out)])
    monkeypatch.setattr(colab_batch.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=2))
    assert colab_batch.main() == 1
    assert json.loads((out / "summary.json").read_text())["rebuilt"] == 0


def test_colab_setup_without_real_processes(tmp_path, monkeypatch):
    from scripts import colab_rebuild
    monkeypatch.setattr(colab_rebuild, "CACHE", tmp_path)
    monkeypatch.setattr(colab_rebuild, "ROOT", tmp_path)
    monkeypatch.setenv("ANDROID_HOME", str(tmp_path / "fake"))
    monkeypatch.setenv("PATH", "")
    calls = []
    monkeypatch.setattr(colab_rebuild, "run", lambda *a: calls.append(a))
    monkeypatch.setattr(colab_rebuild, "JADX", colab_rebuild.checksum(put(tmp_path / "jadx.jar", "mock")))
    monkeypatch.setattr(colab_rebuild, "APKTOOL", colab_rebuild.checksum(put(tmp_path / "apktool.jar", "mock")))
    colab_rebuild.java_tools()
    assert "jadx.cli.JadxCLI" in (tmp_path / "jadx").read_text()
    put(tmp_path / "sdk/cmdline-tools/latest/bin/sdkmanager", "")
    with pytest.raises(RuntimeError, match="SDK incomplete"):
        colab_rebuild.android_sdk()
    assert "platforms;android-36" in calls[-1]


def test_behavior_detects_wrong_calculation_despite_matching_ui(tmp_path, monkeypatch):
    monkeypatch.setattr(behavior, "verify_dedicated_emulator", lambda tc: "redexter28")
    def snapshot(**kwargs):
        label = kwargs["label"]
        return behavior.AppRunSnapshot(label, "x", True, True, visible_texts=["Calculator"],
                                      observations={"0:result": "4" if label == "original" else "5"})
    monkeypatch.setattr(behavior, "_run_single_apk", snapshot)
    result = behavior.compare_apk_behavior(original_apk=Path("a"), rebuilt_apk=Path("b"),
                      package="demo", out_dir=tmp_path, toolchain=Toolchain(), scenario=[("equals", "result")])
    assert result.ui_text_overlap_ratio == 1
    assert not result.passed and result.functional_status == "failed"


def test_nested_array_descriptors():
    from redexter.analysis.smali_aligner import java_type_to_smali
    assert java_type_to_smali("Map.Entry[]", ["java.util.Map"], "demo") == "[Ljava/util/Map$Entry;"
    assert java_type_to_smali("Entry", ["java.util.Map.Entry"], "demo") == "Ljava/util/Map$Entry;"


def test_identity_check(tmp_path, monkeypatch):
    def inspect(cmd, **kwargs):
        return SimpleNamespace(stdout=f"package: name='org.sample'\nlaunchable-activity: name='{cmd[-1]}'")
    monkeypatch.setattr(rebuild.subprocess, "run", inspect)
    with pytest.raises(ValueError, match="mismatch"):
        rebuild.check_package(Toolchain(), "different", "original", "org.sample")


def test_wrong_apk_or_partial_export(tmp_path):
    path = fixture(tmp_path / "example.apk")
    with pytest.raises(ValueError, match="Identical"):
        rebuild.verify_artifact(path, path)
    with pytest.raises(ValueError, match="no Java"):
        rebuild.profile(path, tmp_path)
