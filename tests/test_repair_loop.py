"""Tests for anti-cheating guardrails, deterministic replay, and behavior checks (Execution Plan §10)."""

from __future__ import annotations

import subprocess
from pathlib import Path

from redexter.analysis.java_parser import parse_java_file
from redexter.analysis.javac_parser import cluster_and_rank_diagnostics, parse_javac_output
from redexter.analysis.smali_aligner import SmaliIndex
from redexter.config import RepairBudget, Toolchain
from redexter.repair.loop import run_repair_loop
from redexter.repair.prompts import RepairRequest, RepairResponse
from redexter.repair.validator import validate_candidate_patch
from redexter.stages.builder import BuildResult


BROKEN_JAVA = """\
package com.example.calc;

public class Calculator {
    public int add(int a, int b) {
        int sum = a + b;
        return sum_missing;
    }
}
"""

SMALI_CALC = """\
.class public Lcom/example/calc/Calculator;
.super Ljava/lang/Object;

.method public add(II)I
    .locals 1
    add-int v0, p1, p2
    return v0
.end method
"""


def _make_mini_project(tmp_path: Path) -> tuple[Path, Path, Path]:
    proj = tmp_path / "proj"
    java_file = proj / "app/src/main/java/com/example/calc/Calculator.java"
    java_file.parent.mkdir(parents=True)
    java_file.write_text(BROKEN_JAVA, encoding="utf-8")

    decoded = tmp_path / "decoded"
    smali_file = decoded / "smali/com/example/calc/Calculator.smali"
    smali_file.parent.mkdir(parents=True)
    smali_file.write_text(SMALI_CALC, encoding="utf-8")
    return proj, decoded, java_file


def _real_javac_compile(project_dir: Path) -> BuildResult:
    java_files = list((project_dir / "app/src/main/java").rglob("*.java"))
    out_dir = project_dir / "out_classes"
    out_dir.mkdir(exist_ok=True)
    proc = subprocess.run(
        ["javac", "-d", str(out_dir), *[str(f) for f in java_files]],
        capture_output=True,
        text=True,
    )
    return BuildResult(
        task="javac",
        exit_code=proc.returncode,
        seconds=0.1,
        stdout=proc.stdout,
        stderr=proc.stderr,
    )


def test_reject_stubbed_and_cheating_patches(tmp_path: Path) -> None:
    """Execution Plan §10: Include test for rejecting a stubbed method."""
    _, decoded, java_file = _make_mini_project(tmp_path)
    summary = parse_java_file(java_file)
    target = summary.methods[0]
    smali_block = SmaliIndex.from_decoded_dir(decoded).align(target).smali_block

    orig_text = java_file.read_text(encoding="utf-8")

    # 1. Stubbed return 0;
    stub_text = orig_text.replace(
        "int sum = a + b;\n        return sum_missing;",
        "return 0;",
    )
    res_stub = validate_candidate_patch(orig_text, stub_text, target, smali_block, tmp_path / "stub.java")
    assert not res_stub.accepted
    assert any("placeholder_stub" in r for r in res_stub.reasons)

    # 2. Unconditional UnsupportedOperationException
    throw_text = orig_text.replace(
        "int sum = a + b;\n        return sum_missing;",
        "throw new UnsupportedOperationException();",
    )
    res_throw = validate_candidate_patch(orig_text, throw_text, target, smali_block, tmp_path / "throw.java")
    assert not res_throw.accepted

    # 3. Out-of-scope edit (touching class name outside method span)
    oos_text = orig_text.replace("public class Calculator", "public class HackedCalculator")
    res_oos = validate_candidate_patch(orig_text, oos_text, target, smali_block, tmp_path / "oos.java")
    assert not res_oos.accepted
    assert any("out_of_scope_edit" in r for r in res_oos.reasons)


def test_correct_repair_and_deterministic_replay(tmp_path: Path) -> None:
    """Execution Plan §10: Replaying a saved response reproduces the same patch and decision."""
    good_method = "public int add(int a, int b) {\n        int sum = a + b;\n        return sum;\n    }"

    def run_once(subdir: str) -> tuple[bool, str, str]:
        proj, decoded, java_file = _make_mini_project(tmp_path / subdir)
        saved_response = {}

        def replay_model(req: RepairRequest) -> RepairResponse:
            # Verify Smali is included in arm D!
            assert "add-int v0, p1, p2" in req.user_prompt
            resp = RepairResponse(
                request_id=req.request_id,
                arm=req.arm,
                source_hash=req.source_hash,
                replacement_method=good_method,
                explanation="Fixed variable name from sum_missing to sum using Smali add-int",
                input_tokens=120,
                output_tokens=40,
            )
            saved_response["resp"] = resp
            return resp

        report = run_repair_loop(
            project_dir=proj,
            decoded_dir=decoded,
            run_id="replay_test",
            app_hash="abc123",
            arm="D_java_plus_smali",
            toolchain=Toolchain(),
            model_fn=replay_model,
            budget=RepairBudget(max_attempts_per_method=3, max_proposals_per_app=5),
            compile_fn=_real_javac_compile,
        )
        return report.clean_build, report.attempts[0].decision, java_file.read_text(encoding="utf-8")

    ok1, dec1, code1 = run_once("run1")
    ok2, dec2, code2 = run_once("run2")

    assert ok1 is True and ok2 is True
    assert dec1 == "accepted" and dec2 == "accepted"
    assert code1 == code2


def test_compile_clean_change_that_fails_behavior_check(tmp_path: Path) -> None:
    """Execution Plan §10: A compile-clean change that fails a behavior check must be caught by runtime checks."""
    proj, decoded, _ = _make_mini_project(tmp_path)
    # Wrong arithmetic: subtracts instead of adding (compiles cleanly and isn't a trivial stub!)
    buggy_method = "public int add(int a, int b) {\n        int diff = a - b;\n        return diff;\n    }"

    def buggy_model(req: RepairRequest) -> RepairResponse:
        return RepairResponse(
            request_id=req.request_id,
            arm=req.arm,
            source_hash=req.source_hash,
            replacement_method=buggy_method,
            explanation="Compiles but computes a - b instead of a + b",
        )

    report = run_repair_loop(
        project_dir=proj,
        decoded_dir=decoded,
        run_id="behavior_fail_test",
        app_hash="abc123",
        arm="C_java_only",
        toolchain=Toolchain(),
        model_fn=buggy_model,
        compile_fn=_real_javac_compile,
    )
    # Compiler is green...
    assert report.clean_build is True
    assert _real_javac_compile(proj).ok is True

    # ...but executing the compiled class catches the semantic failure (7 + 8 != 15)!
    driver = proj / "Driver.java"
    driver.write_text(
        "import com.example.calc.Calculator;\n"
        "public class Driver {\n"
        "  public static void main(String[] args) {\n"
        "    int actual = new Calculator().add(7, 8);\n"
        "    if (actual != 15) {\n"
        "      System.err.println(\"BEHAVIOR_FAIL: expected 15 got \" + actual);\n"
        "      System.exit(1);\n"
        "    }\n"
        "  }\n"
        "}\n",
        encoding="utf-8",
    )
    out_dir = proj / "out_classes"
    assert subprocess.run(["javac", "-cp", str(out_dir), "-d", str(out_dir), str(driver)]).returncode == 0
    run_proc = subprocess.run(["java", "-cp", str(out_dir), "Driver"], capture_output=True, text=True)
    assert run_proc.returncode == 1
    assert "BEHAVIOR_FAIL: expected 15 got -1" in run_proc.stderr


def test_javac_parser_and_dependency_clustering() -> None:
    sample_out = (
        "/app/A.java:12: error: cannot find symbol\n"
        "        return Helper.compute();\n"
        "               ^\n"
        "  symbol:   variable Helper\n"
        "  location: class A\n"
        "/app/Helper.java:5: error: incompatible types: String cannot be converted to int\n"
        "        return \"bad\";\n"
        "               ^\n"
        "2 errors\n"
    )
    diags = parse_javac_output(sample_out)
    assert len(diags) == 2
    assert diags[0].symbol == "variable Helper"

    # A.java depends on Helper.java -> Helper.java must be ranked first as root cause!
    dep_graph = {"/app/A.java": {"/app/Helper.java"}, "/app/Helper.java": set()}
    clusters = cluster_and_rank_diagnostics(diags, dep_graph)
    assert clusters[0].root_file == "/app/Helper.java"
    assert clusters[1].root_file == "/app/A.java"


def test_syntax_phase_progress_counts_parse_errors() -> None:
    from redexter.repair.loop import _count_syntax_errors
    diags = parse_javac_output(
        "/app/Foo.java:10: error: illegal start of expression\n"
        "/app/Foo.java:10: error: : expected\n"
        "/app/Bar.java:20: error: cannot find symbol\n"
    )
    assert _count_syntax_errors(diags) == 2
