"""Tests for Auto Maven Central Library Resolver and True Multi-Tool Agent."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from redexter.config import Toolchain
from redexter.repair.agent import run_multi_tool_agent
from redexter.stages.builder import BuildResult
from redexter.stages.maven_resolver import discover_unpruned_third_party_packages


def test_discover_unpruned_third_party_packages(tmp_path: Path) -> None:
    java_root = tmp_path / "java"
    # App package (must NOT be discovered)
    for name in ("Main.java", "Helper.java", "Util.java"):
        p = java_root / "com/example/myapp" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("package com.example.myapp; class X {}", encoding="utf-8")
    # Unpruned third-party library (MUST be discovered)
    for name in ("Parser.java", "Node.java", "HtmlRenderer.java"):
        p = java_root / "org/commonmark/parser" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("package org.commonmark.parser; class Y {}", encoding="utf-8")

    found = discover_unpruned_third_party_packages(java_root, "com.example.myapp")
    assert len(found) == 1
    assert found[0][0] == "org/commonmark"
    assert found[0][1].startswith("org.commonmark.parser.")


def test_multi_tool_agent_reads_smali_and_fixes_bug(tmp_path: Path) -> None:
    proj = tmp_path / "proj"
    jf = proj / "app/src/main/java/com/demo/Eula.java"
    jf.parent.mkdir(parents=True)
    jf.write_text(
        "package com.demo;\n"
        "public class Eula {\n"
        "    public static String read() throws Throwable {\n"
        "        try { return \"ok\"; } catch (Throwable th2) { th = th2; }\n"
        "    }\n"
        "}\n",
        encoding="utf-8",
    )
    decoded = tmp_path / "decoded"
    (decoded / "smali/com/demo").mkdir(parents=True)
    (decoded / "smali/com/demo/Eula.smali").write_text(
        ".class public Lcom/demo/Eula;\n.super Ljava/lang/Object;\n"
        ".method public static read()Ljava/lang/String;\n    throw v0\n.end method\n",
        encoding="utf-8",
    )

    def javac_compile(d: Path) -> BuildResult:
        out = d / "cls"
        out.mkdir(exist_ok=True)
        files = [str(x) for x in (d / "app/src/main/java").rglob("*.java")]
        proc = subprocess.run(["javac", "-d", str(out), *files], capture_output=True, text=True)
        return BuildResult("javac", proc.returncode, 0.1, proc.stdout, proc.stderr)

    scripted_turns = [
        json.dumps({"tool": "read_file", "path": "app/src/main/java/com/demo/Eula.java", "start_line": 1, "end_line": 20}),
        json.dumps({"tool": "read_smali", "class_fqn": "com.demo.Eula", "method_name": "read"}),
        json.dumps({
            "tool": "edit_file",
            "path": "app/src/main/java/com/demo/Eula.java",
            "old_snippet": "try { return \"ok\"; } catch (Throwable th2) { th = th2; }",
            "new_snippet": "try { return \"ok\"; } catch (Throwable th2) { throw th2; }",
            "reason": "Smali throws caught Throwable directly",
        }),
        json.dumps({"tool": "compile"}),
    ]
    turn_idx = {"i": 0}

    def fake_chat(messages):
        i = turn_idx["i"]
        turn_idx["i"] += 1
        return {"text": scripted_turns[i], "input_tokens": 100, "output_tokens": 30}

    report = run_multi_tool_agent(
        project_dir=proj, decoded_dir=decoded, run_id="demo_eula",
        toolchain=Toolchain(), chat_fn=fake_chat, max_steps=10,
        compile_fn=javac_compile, assemble_on_clean=False,
    )
    assert report.clean_build is True
    assert report.edits_applied == 1
    assert "throw th2;" in jf.read_text()
