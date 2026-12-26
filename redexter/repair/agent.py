"""True Multi-Tool Agentic Repair Loop (read_file, grep, read_smali, edit_file, compile).

Unlike the isolated 1-shot method loop (which is kept untouched for fair C vs D ablation),
this agent can inspect multiple files, layouts, build.gradle, and exact Smali ground truth,
apply multi-file edits with anti-cheating guardrails, and iterate until `assembleDebug` exits 0.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from redexter.analysis.java_parser import parse_java_file
from redexter.analysis.javac_parser import parse_javac_output
from redexter.analysis.smali_aligner import SmaliIndex
from redexter.config import Toolchain
from redexter.repair.loop import _fuzzy_replace_snippet
from redexter.stages.builder import BuildResult, run_gradle_task


ChatCallback = Callable[[list[dict[str, str]]], dict]


AGENT_SYSTEM_PROMPT = """\
You are ReDexter, an autonomous Android APK reconstruction coding agent.
Your goal is to make this decompiled Android Gradle project compile cleanly with `:app:compileDebugJavaWithJavac` while preserving exact runtime behavior.

You have 6 tools. On EVERY turn, respond with ONLY a single JSON object choosing ONE tool call:
1. {"tool": "read_file", "path": "app/src/main/java/...", "start_line": 1, "end_line": 120}
2. {"tool": "grep", "pattern": "regex_or_text", "path": "app/src/main"}
3. {"tool": "read_smali", "class_fqn": "com.example.Foo", "method_name": "bar"}  (omit method_name for class header + method list)
4. {"tool": "edit_file", "path": "app/src/main/java/...", "old_snippet": "...", "new_snippet": "...", "reason": "..."}
5. {"tool": "compile"}  (runs javac and returns remaining compiler errors)
6. {"tool": "done", "summary": "..."}  (ONLY after compile returns 0 errors)

Strict Rules:
- NEVER delete methods, empty method bodies, or replace logic with `return null;`, `return 0;`, `TODO`, or `UnsupportedOperationException`.
- ALWAYS read the FULL failing method (at least 40 lines around the error line) before editing.
- ALWAYS check `read_smali` when a decompiled Java method has broken control-flow (`try/catch/finally`, missing variables like `th`/`th2`, `??` unknown types, or `this.f$0` lambdas) — Smali is 100% lossless ground truth.
- For broken JADX `try/catch/finally` blocks, replace the ENTIRE broken `try/catch/finally` block cleanly in one `edit_file` call so variables and `return`/`throw` statements are valid Java matching Smali.
- Keep `old_snippet` exact (copy code without line numbers) and ensure `new_snippet` is DIFFERENT from `old_snippet`.
- NEVER repeat the exact same tool call twice in a row.
- After editing, call `{"tool": "compile"}` to verify your fix.
"""


@dataclass
class AgentStepLog:
    step: int
    tool: str
    args: dict
    result_preview: str
    tokens: int = 0


@dataclass
class AgentRunReport:
    run_id: str
    clean_build: bool
    assembled: bool
    stop_reason: str
    steps_used: int
    edits_applied: int
    total_tokens: int
    elapsed_seconds: float
    apk_path: str = ""
    steps: list[AgentStepLog] = field(default_factory=list)


def _safe_resolve(project_dir: Path, rel_path: str) -> Path:
    target = (project_dir / rel_path).resolve()
    if not target.is_relative_to(project_dir.resolve()):
        raise ValueError(f"Path escapes project directory: {rel_path}")
    return target


def _parse_tool_call(text: str) -> dict | None:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidate = m.group(1) if m else text
    # Find first JSON object if surrounded by prose
    if not candidate.startswith("{"):
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start != -1 and end > start:
            candidate = candidate[start : end + 1]
    try:
        obj = json.loads(candidate)
        if isinstance(obj, dict) and "tool" in obj:
            return obj
    except Exception:
        return None
    return None


def _execute_tool(
    call: dict,
    *,
    project_dir: Path,
    smali_index: SmaliIndex,
    compile_fn: Callable[[Path], BuildResult],
) -> tuple[str, bool, bool]:
    """Execute one agent tool call. Returns (observation_text, edit_applied, compile_ok)."""
    tool = str(call.get("tool", ""))

    if tool == "read_file":
        try:
            p = _safe_resolve(project_dir, str(call.get("path", "")))
            if not p.is_file():
                return f"ERROR: file not found: {call.get('path')}", False, False
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
            s = max(1, int(call.get("start_line", 1)))
            if s > len(lines):
                return (
                    f"ERROR read_file: start_line {s} exceeds file length ({len(lines)} lines) in {call.get('path')}. "
                    "Note: Smali `.line` numbers come from the original source and may differ from decompiled Java line numbers; "
                    "use the line numbers from `compile` or `grep` instead."
                ), False, False
            e = min(len(lines), int(call.get("end_line", s + 120)))
            if e - s > 200:
                e = s + 200
            body = "\n".join(f"{i}: {lines[i - 1]}" for i in range(s, e + 1))
            return f"FILE {call.get('path')} (lines {s}-{e} of {len(lines)}):\n{body}", False, False
        except Exception as exc:
            return f"ERROR read_file: {exc}", False, False

    if tool == "grep":
        try:
            pat = str(call.get("pattern", ""))
            sub = str(call.get("path", "app/src/main"))
            root = _safe_resolve(project_dir, sub)
            rx = re.compile(pat)
            hits: list[str] = []
            files = [root] if root.is_file() else sorted(root.rglob("*"))
            for f in files:
                if not f.is_file() or f.suffix not in (".java", ".xml", ".gradle"):
                    continue
                for idx, ln in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if rx.search(ln):
                        rel = f.relative_to(project_dir).as_posix()
                        hits.append(f"{rel}:{idx}: {ln.strip()[:140]}")
                        if len(hits) >= 40:
                            break
                if len(hits) >= 40:
                    break
            return ("GREP MATCHES:\n" + "\n".join(hits)) if hits else "GREP: no matches.", False, False
        except Exception as exc:
            return f"ERROR grep: {exc}", False, False

    if tool == "read_smali":
        cls_fqn = str(call.get("class_fqn", "")).strip()
        mname = str(call.get("method_name", "")).strip()
        desc = cls_fqn if cls_fqn.startswith("L") else ("L" + cls_fqn.replace(".", "/") + ";")
        blocks = smali_index.by_class.get(desc)
        if not blocks:
            # Try stripping JADX pNNN prefix
            alt = "L" + re.sub(r"^p\d{3}(?=[A-Za-z_])", "", cls_fqn.replace(".", "/")) + ";"
            blocks = smali_index.by_class.get(alt)
            if blocks:
                desc = alt
        if not blocks:
            return f"SMALI: class {desc} not found.", False, False
        if mname:
            matched = [b for b in blocks if b.name == mname]
            if not matched:
                avail = sorted({b.method_descriptor for b in blocks})[:30]
                return f"SMALI: method '{mname}' not found in {desc}. Available: {', '.join(avail)}", False, False
            out = "\n\n".join(b.body for b in matched[:2])
            return f"SMALI {desc}->{mname}:\n{out[:9000]}", False, False
        # Return class header + method list
        sfile = smali_index.class_files.get(desc)
        hdr = []
        if sfile and sfile.is_file():
            for ln in sfile.read_text(encoding="utf-8", errors="replace").splitlines():
                if ln.startswith(".method "):
                    break
                hdr.append(ln)
        mlist = [b.method_descriptor for b in blocks[:40]]
        return f"SMALI HEADER {desc}:\n" + "\n".join(hdr[:60]) + "\nMETHODS:\n" + "\n".join(mlist), False, False

    if tool == "edit_file":
        try:
            rel = str(call.get("path", ""))
            p = _safe_resolve(project_dir, rel)
            if not p.is_file():
                return f"ERROR: file not found: {rel}", False, False
            old_snip = str(call.get("old_snippet", ""))
            new_snip = str(call.get("new_snippet", ""))
            if not old_snip.strip():
                return "ERROR edit_file: old_snippet cannot be empty.", False, False
            if old_snip.strip() == new_snip.strip():
                return (
                    "ERROR edit_file: old_snippet and new_snippet are identical (no-op). "
                    "Provide DIFFERENT fixed Java code in new_snippet."
                ), False, False
            orig = p.read_text(encoding="utf-8", errors="replace")
            patched = _fuzzy_replace_snippet(orig, old_snip, new_snip)
            if patched is None or patched == orig:
                return f"ERROR edit_file: old_snippet not found in {rel}. Use read_file to inspect exact lines.", False, False
            # Anti-cheating checks on Java files
            if p.suffix == ".java":
                if "UnsupportedOperationException" in patched and "UnsupportedOperationException" not in orig:
                    return "REJECTED (anti-cheating): cannot introduce UnsupportedOperationException.", False, False
                orig_m = {(m.class_fqn, m.name, tuple(m.param_types)) for m in parse_java_file(p).methods}
                p.write_text(patched, encoding="utf-8")
                new_m = {(m.class_fqn, m.name, tuple(m.param_types)) for m in parse_java_file(p).methods}
                if orig_m - new_m:
                    p.write_text(orig, encoding="utf-8")
                    return f"REJECTED (anti-cheating): edit deleted {len(orig_m - new_m)} method(s). Reverted.", False, False
            else:
                p.write_text(patched, encoding="utf-8")
            return f"OK: edited {rel} successfully.", True, False
        except Exception as exc:
            return f"ERROR edit_file: {exc}", False, False

    if tool == "compile":
        res = compile_fn(project_dir)
        if res.ok:
            return "COMPILE SUCCESS: 0 javac errors! You may now call {\"tool\": \"done\"}.", False, True
        diags = parse_javac_output(res.combined_output)
        if not diags:
            return f"COMPILE FAILED (non-javac): {res.first_error_line()}", False, False
        lines = []
        for d in diags[:15]:
            rel = d.file.split("app/src/main/java/")[-1] if "app/src/main/java/" in d.file else d.file
            lines.append(f"app/src/main/java/{rel}:{d.line}: {d.message}" + (f" ({d.symbol})" if d.symbol else ""))
        return f"COMPILE FAILED ({len(diags)} errors, showing first {len(lines)}):\n" + "\n".join(lines), False, False

    return f"ERROR: unknown tool '{tool}'.", False, False


def run_multi_tool_agent(
    *,
    project_dir: Path,
    decoded_dir: Path,
    run_id: str,
    toolchain: Toolchain,
    chat_fn: ChatCallback,
    max_steps: int = 30,
    compile_fn: Callable[[Path], BuildResult] | None = None,
    assemble_on_clean: bool = True,
    artifacts_dir: Path | None = None,
) -> AgentRunReport:
    """Run the multi-tool coding agent until compile succeeds or max_steps is reached."""
    t0 = time.monotonic()
    smali_index = SmaliIndex.from_decoded_dir(decoded_dir)
    if compile_fn is None:
        compile_fn = lambda d: run_gradle_task(d, ":app:compileDebugJavaWithJavac", toolchain)

    # Initial compile
    init_res = compile_fn(project_dir)
    if init_res.ok:
        return AgentRunReport(run_id, True, False, "already_clean", 0, 0, 0, round(time.monotonic() - t0, 2))

    init_diags = parse_javac_output(init_res.combined_output)
    diag_summary = "\n".join(
        f"app/src/main/java/{d.file.split('app/src/main/java/')[-1]}:{d.line}: {d.message}"
        + (f" ({d.symbol})" if d.symbol else "")
        for d in init_diags[:20]
    )

    messages: list[dict[str, str]] = [
        {"role": "system", "content": AGENT_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Project `{run_id}` currently fails `:app:compileDebugJavaWithJavac` with {len(init_diags)} errors:\n"
                f"{diag_summary}\n\n"
                "Inspect the failing file(s) and matching Smali, fix the errors, and run `compile` to verify."
            ),
        },
    ]

    steps_log: list[AgentStepLog] = []
    edits_applied = 0
    total_tokens = 0
    clean_build = False
    stop_reason = "max_steps_reached"
    recent_signatures: list[str] = []

    for step in range(1, max_steps + 1):
        # Keep conversation window bounded (system + initial user + last 12 turns)
        trimmed = messages if len(messages) <= 14 else (messages[:2] + messages[-12:])
        reply = chat_fn(trimmed)
        text = str(reply.get("text", ""))
        tok = int(reply.get("input_tokens", 0)) + int(reply.get("output_tokens", 0))
        total_tokens += tok
        messages.append({"role": "assistant", "content": text})

        call = _parse_tool_call(text)
        if call is None:
            obs = "ERROR: Please respond with ONLY a valid JSON tool call object."
            messages.append({"role": "user", "content": obs})
            steps_log.append(AgentStepLog(step, "invalid_json", {}, obs, tok))
            continue

        sig = json.dumps(call, sort_keys=True)
        if sig in recent_signatures[-3:] and call.get("tool") != "compile":
            obs = (
                "ERROR (loop detected): You already ran this exact tool call recently. "
                "Do NOT repeat it. Either read a wider line range or apply a DIFFERENT edit_file patch."
            )
            messages.append({"role": "user", "content": obs})
            steps_log.append(AgentStepLog(step, "loop_blocked", call, obs, tok))
            continue
        recent_signatures.append(sig)

        if call.get("tool") == "done":
            # Verify compile actually passes before accepting done
            verify = compile_fn(project_dir)
            if verify.ok:
                clean_build = True
                stop_reason = "clean_build"
                steps_log.append(AgentStepLog(step, "done", call, "verified_clean_build", tok))
                break
            obs = f"NOT DONE YET: compile still has errors ({verify.first_error_line()})."
            messages.append({"role": "user", "content": obs})
            steps_log.append(AgentStepLog(step, "done_rejected", call, obs, tok))
            continue

        obs, did_edit, is_clean = _execute_tool(
            call, project_dir=project_dir, smali_index=smali_index, compile_fn=compile_fn
        )
        if did_edit:
            edits_applied += 1
        steps_log.append(AgentStepLog(step, str(call.get("tool")), call, obs[:300], tok))
        messages.append({"role": "user", "content": obs})
        if is_clean:
            clean_build = True
            stop_reason = "clean_build"
            break

    assembled = False
    apk_out = ""
    if clean_build and assemble_on_clean:
        asm = run_gradle_task(project_dir, ":app:assembleDebug", toolchain)
        cand_apk = project_dir / "app/build/outputs/apk/debug/app-debug.apk"
        if asm.ok and cand_apk.is_file():
            assembled = True
            apk_out = str(cand_apk)

    report = AgentRunReport(
        run_id=run_id,
        clean_build=clean_build,
        assembled=assembled,
        stop_reason=stop_reason,
        steps_used=len(steps_log),
        edits_applied=edits_applied,
        total_tokens=total_tokens,
        elapsed_seconds=round(time.monotonic() - t0, 2),
        apk_path=apk_out,
        steps=steps_log,
    )
    if artifacts_dir is not None:
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        (artifacts_dir / f"{run_id}_agent_report.json").write_text(
            json.dumps(asdict(report), indent=2, default=str), encoding="utf-8"
        )
    return report
