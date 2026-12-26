import json
from dataclasses import asdict
from pathlib import Path

import pytest

from redexter import pipeline
from redexter.config import Toolchain
from redexter.repair import loop
from redexter.repair.prompts import RepairResponse
from redexter.stages.builder import BuildResult
from redexter.stages.stabilizer import _prune_library_resources


def test_resource_cleanup_preserves_app_material_names(tmp_path):
    for d in ("values", "drawable"):
        (tmp_path / d).mkdir()
    values = tmp_path / "values/colors.xml"
    values.write_text('<resources><color name="material_red">#ffff1744</color></resources>')
    drawable = tmp_path / "drawable/material_switch.xml"
    drawable.write_text("<vector/>")
    _prune_library_resources(tmp_path)
    assert "material_red" in values.read_text() and drawable.exists()


def cohort(tmp_path):
    apk = tmp_path / "sample.apk"
    apk.write_bytes(b"sample")
    root = tmp_path / "runs" / "sample"
    java = root / "B/app/src/main/java/p/A.java"
    java.parent.mkdir(parents=True)
    java.write_text("package p;\nclass A {\nint f(int a) { int b = a + 1; return missing; }\n}\n")
    smali = root / "decoded/smali/p/A.smali"
    smali.parent.mkdir(parents=True)
    smali.write_text(".class public Lp/A;\n.method f(I)I\n add-int/lit8 v0, p1, 0x1\n return v0\n.end method\n")
    log = root / "logs_deterministic/02_javac.log"
    log.parent.mkdir()
    log.write_text(f"{java}:3: error: cannot find symbol\n")
    pipeline.write_json(root / "baseline.json", dict(assembled=False, errors=1,
                        apk_sha256=pipeline.compute_sha256(apk), package="p",
                        stage=":app:compileDebugJavaWithJavac", exit_code=1))
    return [dict(app_id="sample", apk=str(apk))], root


def reply(req, method):
    return RepairResponse(req.request_id, req.arm, req.source_hash, method, model_id="fake-test")


def test_pair_resume_and_packaging(tmp_path, monkeypatch):
    apps, root = cohort(tmp_path)
    args = (apps, root.parent, Toolchain())
    results, queue = pipeline.experiment(*args)
    c, d = queue
    assert "add-int" not in c.user_prompt
    assert d.user_prompt.startswith(c.user_prompt) and "add-int" in d.user_prompt
    assert str(tmp_path) not in c.user_prompt
    assert c.source_hash == d.source_hash
    assert json.loads((root.parent / "comparison.json").read_text())["apk_builds"]["pending"] == 1
    responses = tmp_path / "batch.jsonl"
    responses.write_text(json.dumps(asdict(reply(c, "int f(int a) { return 0; }"))) + "\n")
    _, pending = pipeline.experiment(*args, responses=responses)
    assert [(q.arm, q.attempt) for q in pending] == [(c.arm, 2), (d.arm, 1)]
    assert pending[1] == d

    def build(folder, task, *rest):
        if task.endswith("assembleDebug") and folder.name == c.arm:
            apk = folder / pipeline.APK_PATH
            apk.parent.mkdir(parents=True)
            apk.write_bytes(b"debug")
        return BuildResult(task, 0, 0, "", "")

    monkeypatch.setattr(loop, "run_gradle_task", build)
    monkeypatch.setattr(pipeline, "run_gradle_task", build)
    results, queue = pipeline.experiment(*args, infer=lambda req: reply(req, "int f(int a) { return a+1; }"))
    assert not queue
    assert "missing" in (root / "B/app/src/main/java/p/A.java").read_text()
    assert results["sample"]["arms"][d.arm]["status"] == "packaging_failed"
    assert results["sample"]["arms"][c.arm]["assembled"]
    assert json.loads((root.parent / "comparison.json").read_text())["apk_builds"]["only_C"] == 1


def test_bad_identity_rejected(tmp_path):
    apps, root = cohort(tmp_path)
    def invalid(req):
        value = reply(req, "")
        value.source_hash = ""
        return value
    with pytest.raises(ValueError, match="Response"):
        pipeline.experiment(apps, root.parent, Toolchain(), infer=invalid)


def test_non_java_failure_is_not_progress(tmp_path, monkeypatch):
    apps, root = cohort(tmp_path)
    monkeypatch.setattr(loop, "run_gradle_task",
                        lambda *a: BuildResult("compile", 1, 0, "", "Gradle failed"))
    result, _ = pipeline.experiment(apps, root.parent, Toolchain(), compare=False,
                                   infer=lambda req: reply(req, "int f(int a) { return a+1; }"))
    assert result["sample"]["arms"][pipeline.ARMS[1]]["patches"] == 0


def test_retry_includes_previous_feedback_and_oversized_prompt_does_not_abort(tmp_path, monkeypatch):
    apps, root = cohort(tmp_path)
    seen_prompts = []

    def fake_infer(req):
        seen_prompts.append((req.arm, req.attempt, req.user_prompt))
        if req.arm == "C_java_only" and req.attempt == 1:
            # Return a stub so validation rejects it and attempt 2 must carry feedback
            return reply(req, "int f(int a) { return 0; }")
        if req.arm == "D_java_plus_smali":
            # Simulate an oversized prompt error from Colab worker — must NOT crash cohort
            return RepairResponse(
                req.request_id, req.arm, req.source_hash, "",
                explanation="error: prompt_exceeds_max_input (9000 > 8192)",
                model_id="fake-test",
            )
        return reply(req, "int f(int a) { return a + 1; }")

    def build(folder, task, *rest):
        if task.endswith("assembleDebug"):
            apk = folder / pipeline.APK_PATH
            apk.parent.mkdir(parents=True, exist_ok=True)
            apk.write_bytes(b"debug")
        return BuildResult(task, 0, 0, "", "")

    monkeypatch.setattr(loop, "run_gradle_task", build)
    monkeypatch.setattr(pipeline, "run_gradle_task", build)

    results, pending = pipeline.experiment(apps, root.parent, Toolchain(), infer=fake_infer)
    assert not pending
    c_prompts = [p for arm, att, p in seen_prompts if arm == "C_java_only"]
    assert len(c_prompts) == 2
    assert "Previous Attempt Feedback" in c_prompts[1]
    assert "placeholder_stub" in c_prompts[1]
    # D arm failed gracefully on oversized prompt without aborting C arm
    assert results["sample"]["arms"]["C_java_only"]["assembled"] is True
    assert results["sample"]["arms"]["D_java_plus_smali"]["assembled"] is False


def test_long_method_targeted_snippet_patch(tmp_path):
    """Long methods (>40 lines) use targeted snippet patch and apply strictly within target method."""
    from redexter.analysis.java_parser import parse_java_file
    from redexter.analysis.javac_parser import JavacDiagnostic
    from redexter.repair.loop import apply_method_replacement
    from redexter.repair.prompts import build_repair_request

    body_lines = "\n".join(f"        x += {i};" for i in range(45))
    src = (
        "package p;\n"
        "public class Big {\n"
        "    public int compute() {\n"
        "        ?? x = 0;\n"
        f"{body_lines}\n"
        "        return x;\n"
        "    }\n"
        "}\n"
    )
    jf = tmp_path / "Big.java"
    jf.write_text(src, encoding="utf-8")
    m = parse_java_file(jf).methods[0]
    req = build_repair_request(
        run_id="t", app_hash="h", arm="C_java_only", java_method=m,
        file_relpath="Big.java", file_text=src,
        diagnostics=[JavacDiagnostic("Big.java", 4, "error", "illegal start of expression", raw_block="Big.java:4: error")],
        neighbor_signatures=[], attempt=1,
    )
    assert "Targeted Snippet Patch" in req.user_prompt
    patch_json = json.dumps({"old_snippet": "?? x = 0;", "new_snippet": "int x = 0;"})
    patched = apply_method_replacement(src, m, patch_json)
    assert "int x = 0;" in patched
    assert "?? x = 0;" not in patched
    assert patched.count("\n") == src.count("\n")


def test_stage_3b_outside_method_import_or_field_repair(tmp_path):
    """Stage 3B repairs errors outside methods (e.g. broken import/field) after Stage 3A."""
    import subprocess
    proj = tmp_path / "proj"
    jf = proj / "app/src/main/java/p/Demo.java"
    jf.parent.mkdir(parents=True)
    # Error is at line 3 (field declaration OUTSIDE any method!)
    jf.write_text(
        "package p;\n"
        "public class Demo {\n"
        "    private UnknownType value = 42;\n"
        "    public int getValue() { return value; }\n"
        "}\n",
        encoding="utf-8",
    )
    decoded = tmp_path / "decoded"
    (decoded / "smali/p").mkdir(parents=True)
    (decoded / "smali/p/Demo.smali").write_text(
        ".class public Lp/Demo;\n.super Ljava/lang/Object;\n.field private value:I\n",
        encoding="utf-8",
    )

    def javac_compile(d: Path) -> BuildResult:
        out = d / "out_cls"
        out.mkdir(exist_ok=True)
        files = [str(x) for x in (d / "app/src/main/java").rglob("*.java")]
        proc = subprocess.run(["javac", "-d", str(out), *files], capture_output=True, text=True)
        return BuildResult("javac", proc.returncode, 0.1, proc.stdout, proc.stderr)

    def fake_model(req):
        assert req.method_descriptor.startswith("FILE:")
        assert ".field private value:I" in req.user_prompt
        return RepairResponse(
            req.request_id, req.arm, req.source_hash,
            json.dumps({"old_snippet": "private UnknownType value = 42;", "new_snippet": "private int value = 42;"}),
            explanation="Fixed field type using Smali .field private value:I",
            model_id="fake-test",
        )

    rep = loop.run_repair_loop(
        project_dir=proj, decoded_dir=decoded, run_id="s3b", app_hash="h",
        arm="D_java_plus_smali", toolchain=Toolchain(), model_fn=fake_model,
        compile_fn=javac_compile,
    )
    assert rep.clean_build is True
    assert rep.accepted_patches == 1
    assert "private int value = 42;" in jf.read_text()
