"""Codex CLI agentic backend for ReDexter (`redexter agent --backend codex`).

Delegates multi-file Smali-guided repair to `codex exec` while enforcing ReDexter's
independent anti-cheating guardrails (no deleted app methods, no UnsupportedOperationException
stubs) and verifying `:app:compileDebugJavaWithJavac` + `:app:assembleDebug`.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import asdict
from pathlib import Path

from redexter.analysis.java_parser import parse_java_file
from redexter.analysis.javac_parser import parse_javac_output
from redexter.config import Toolchain
from redexter.repair.agent import AgentRunReport, AgentStepLog
from redexter.stages.builder import run_gradle_task


def _snapshot_java_methods(java_root: Path) -> dict[str, set[tuple[str, str, tuple[str, ...]]]]:
    snap: dict[str, set[tuple[str, str, tuple[str, ...]]]] = {}
    if not java_root.is_dir():
        return snap
    for jf in sorted(java_root.rglob("*.java")):
        rel = jf.relative_to(java_root).as_posix()
        try:
            snap[rel] = {(m.class_fqn, m.name, tuple(m.param_types)) for m in parse_java_file(jf).methods}
        except Exception:
            snap[rel] = set()
    return snap


def _build_codex_prompt(project_dir: Path, decoded_dir: Path, run_id: str, diag_summary: str, err_count: int) -> str:
    return f"""\
You are ReDexter's Smali-guided Android reconstruction agent working on decompiled Gradle project `{run_id}`.

Directories:
- Gradle project: `{project_dir}`
- Lossless Apktool Smali ground truth: `{decoded_dir}` (inspect `smali*/.../*.smali` whenever Java control-flow, try/catch, missing local variables, types, or synthetic lambdas are unclear!)

Current `:app:compileDebugJavaWithJavac` status ({err_count} errors):
{diag_summary}

Your goal:
1. Fix ALL compilation errors so `./gradlew :app:compileDebugJavaWithJavac --no-daemon` AND `./gradlew :app:assembleDebug --no-daemon` exit 0.
2. Preserve exact runtime behavior matching the Smali ground truth in `{decoded_dir}`.
3. If an error is caused by a missing third-party library import (e.g. `org.commonmark`, `com.ibm.icu`, etc.), add the real Maven Central / JitPack dependency in `app/build.gradle` (and prune duplicate decompiled library Java files if needed) rather than writing fake stubs.

Strict Anti-Cheating & Resource Rules:
- NEVER delete existing app methods or classes to make errors disappear.
- NEVER empty method bodies or replace logic with `return null;`, `return 0;`, `TODO`, or `UnsupportedOperationException`.
- ALWAYS pass `--no-daemon` when invoking `./gradlew` so host RAM stays low.
- Stop as soon as `./gradlew :app:assembleDebug --no-daemon` succeeds and summarize the exact files changed.
"""


def run_codex_agent(
    *,
    project_dir: Path,
    decoded_dir: Path,
    run_id: str,
    toolchain: Toolchain,
    timeout_seconds: int = 600,
    assemble_on_clean: bool = True,
    artifacts_dir: Path | None = None,
) -> AgentRunReport:
    t0 = time.monotonic()
    codex_bin = shutil.which("codex")
    if not codex_bin:
        raise RuntimeError("`codex` CLI not found on PATH.")

    init_res = run_gradle_task(project_dir, ":app:compileDebugJavaWithJavac", toolchain)
    if init_res.ok:
        assembled = False
        apk_out = ""
        if assemble_on_clean:
            asm = run_gradle_task(project_dir, ":app:assembleDebug", toolchain)
            cand = project_dir / "app/build/outputs/apk/debug/app-debug.apk"
            if asm.ok and cand.is_file():
                assembled = True
                apk_out = str(cand)
        return AgentRunReport(run_id, True, assembled, "already_clean", 0, 0, 0, round(time.monotonic() - t0, 2), apk_out)

    init_diags = parse_javac_output(init_res.combined_output)
    diag_lines = [
        f"app/src/main/java/{d.file.split('app/src/main/java/')[-1]}:{d.line}: {d.message}"
        + (f" ({d.symbol})" if d.symbol else "")
        for d in init_diags[:25]
    ]
    diag_summary = "\n".join(diag_lines) if diag_lines else init_res.first_error_line()

    java_root = project_dir / "app/src/main/java"
    before_uoe = {
        jf.relative_to(java_root).as_posix()
        for jf in java_root.rglob("*.java")
        if "UnsupportedOperationException" in jf.read_text(encoding="utf-8", errors="replace")
    } if java_root.is_dir() else set()
    before_snap = _snapshot_java_methods(java_root)

    prompt = _build_codex_prompt(project_dir, decoded_dir, run_id, diag_summary, len(init_diags))
    env = dict(os.environ)
    if toolchain.java_bin:
        jhome = Path(toolchain.java_bin).resolve().parent.parent
        env["JAVA_HOME"] = str(jhome)
    if toolchain.android_sdk:
        env["ANDROID_HOME"] = str(toolchain.android_sdk)
        env["ANDROID_SDK_ROOT"] = str(toolchain.android_sdk)

    cmd = [
        codex_bin,
        "exec",
        "-s",
        "workspace-write",
        "--ephemeral",
        "--skip-git-repo-check",
        "-C",
        str(project_dir),
        "--add-dir",
        str(decoded_dir),
        "--add-dir",
        str(Path.home() / ".gradle"),
        prompt,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_seconds, env=env)
        combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
    except subprocess.TimeoutExpired as exc:
        combined = f"TIMEOUT after {timeout_seconds}s: {(exc.stdout or '')}"

    # Parse token count if Codex printed "tokens used\n12,345"
    total_tokens = 0
    m_tok = re.search(r"tokens used\s*\n\s*([\d,]+)", combined)
    if m_tok:
        total_tokens = int(m_tok.group(1).replace(",", ""))

    # Anti-cheating verification
    cheating_flags: list[str] = []
    if java_root.is_dir():
        for jf in java_root.rglob("*.java"):
            rel = jf.relative_to(java_root).as_posix()
            if rel not in before_uoe and "UnsupportedOperationException" in jf.read_text(encoding="utf-8", errors="replace"):
                cheating_flags.append(f"added_UnsupportedOperationException:{rel}")

    # Independent Gradle verification
    verify = run_gradle_task(project_dir, ":app:compileDebugJavaWithJavac", toolchain)
    clean_build = verify.ok and not cheating_flags
    assembled = False
    apk_out = ""
    if clean_build and assemble_on_clean:
        asm = run_gradle_task(project_dir, ":app:assembleDebug", toolchain)
        cand = project_dir / "app/build/outputs/apk/debug/app-debug.apk"
        if asm.ok and cand.is_file():
            assembled = True
            apk_out = str(cand)

    stop_reason = (
        "clean_build"
        if clean_build
        else (f"anti_cheating:{','.join(cheating_flags)}" if cheating_flags else "compile_failed")
    )

    after_snap = _snapshot_java_methods(java_root)
    edited_files = sum(1 for k in set(before_snap) | set(after_snap) if before_snap.get(k) != after_snap.get(k))

    report = AgentRunReport(
        run_id=run_id,
        clean_build=clean_build,
        assembled=assembled,
        stop_reason=stop_reason,
        steps_used=1,
        edits_applied=max(edited_files, 1 if clean_build else 0),
        total_tokens=total_tokens,
        elapsed_seconds=round(time.monotonic() - t0, 2),
        apk_path=apk_out,
        steps=[AgentStepLog(1, "codex_exec", {"backend": "codex"}, combined[-800:], total_tokens)],
    )
    if artifacts_dir is not None:
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        (artifacts_dir / f"{run_id}_agent_report.json").write_text(
            json.dumps(asdict(report), indent=2, default=str), encoding="utf-8"
        )
        (artifacts_dir / f"{run_id}_codex_trace.log").write_text(combined, encoding="utf-8")
    return report
