"""True Multi-Tool Agentic Repair Loop (read_file, grep, read_smali, replace_lines, edit_file, compile).

Unlike the isolated 1-shot method loop (which is kept untouched for fair C vs D ablation),
this agent can inspect multiple files, layouts, build.gradle, and exact Smali ground truth,
apply line-range or snippet edits with anti-cheating guardrails and automatic compiler feedback,
and iterate until `assembleDebug` exits 0.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from redexter.analysis.java_parser import parse_java_file
from redexter.analysis.javac_parser import JavacDiagnostic, parse_javac_output
from redexter.analysis.smali_aligner import SmaliIndex
from redexter.config import Toolchain
from redexter.repair.loop import _fuzzy_replace_snippet
from redexter.stages.builder import BuildResult, run_gradle_task


ChatCallback = Callable[[list[dict[str, str]]], dict]


AGENT_SYSTEM_PROMPT = """\
You are ReDexter, an autonomous Android APK reconstruction coding agent.
Your goal is to make this decompiled Android Gradle project compile cleanly with `:app:compileDebugJavaWithJavac` while preserving exact runtime behavior.

You have 7 tools. On EVERY turn, respond with ONLY a single JSON object choosing ONE tool call:
1. {"tool": "replace_method", "path": "app/src/main/java/...", "method_name": "foo", "new_method_code": "private void foo(...) { ... }", "reason": "..."}  (PREFERRED: AST-replaces the entire method cleanly with zero line-number bugs, auto-compiles & auto-reverts if errors increase)
2. {"tool": "read_smali", "class_fqn": "com.example.Foo", "method_name": "bar"}  (omit method_name for class header + method list)
3. {"tool": "read_file", "path": "app/src/main/java/...", "start_line": 1, "end_line": 120}
4. {"tool": "grep", "pattern": "regex_or_text", "path": "app/src/main"}
5. {"tool": "replace_lines", "path": "app/src/main/java/...", "start_line": 1, "end_line": 30, "new_code": "...", "reason": "..."}  (use ONLY for imports/fields outside methods)
6. {"tool": "compile"}  (runs javac and returns remaining compiler errors with full enclosing method)
7. {"tool": "done", "summary": "..."}  (ONLY after compile returns 0 errors)

Strict Rules:
- NEVER delete methods, change method signatures (keep exact modifiers, return type, name, parameters, and do NOT add `throws`), empty method bodies, or replace logic with `return null;`, `return 0;`, `TODO`, or `UnsupportedOperationException`.
- ALWAYS use `replace_method` for any error inside a method — pass the COMPLETE fixed method from its signature to its closing `}`.
- When catching or referencing a type that might not be imported in the file (e.g. `ParseException`), use its fully-qualified name (e.g. `java.text.ParseException`) or `Exception`.
- Only call `read_smali` when decompiled Java control-flow or variables are broken/unclear (`try/catch/finally`, missing `th`/`th2`, unknown types). For obvious Java compiler errors (e.g., `unreported exception ParseException`), fix directly with `replace_method`.
- NEVER repeat the exact same tool call twice.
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


def _format_diagnostics_with_context(
    project_dir: Path,
    diags: list[JavacDiagnostic],
    *,
    max_diags: int = 12,
    context_spots: int = 2,
) -> str:
    """Format javac diagnostics plus the FULL enclosing method (via Tree-sitter) for the first error locations."""
    parsed_cache: dict[Path, list] = {}

    def _enclosing_method(p: Path, line_no: int):
        if p not in parsed_cache:
            try:
                parsed_cache[p] = parse_java_file(p).methods
            except Exception:
                parsed_cache[p] = []
        best = None
        for m in parsed_cache[p]:
            if m.start_line <= line_no <= m.end_line:
                if best is None or (m.end_line - m.start_line) < (best.end_line - best.start_line):
                    best = m
        return best

    lines: list[str] = []
    for d in diags[:max_diags]:
        rel = d.file.split("app/src/main/java/")[-1] if "app/src/main/java/" in d.file else d.file
        full_rel = f"app/src/main/java/{rel}"
        p = (project_dir / full_rel).resolve()
        m = _enclosing_method(p, d.line) if p.is_file() else None
        m_tag = f" [in method `{m.name}` lines {m.start_line}-{m.end_line}]" if m else ""
        lines.append(f"{full_rel}:{d.line}{m_tag}: {d.message}" + (f" ({d.symbol})" if d.symbol else ""))
    out = f"COMPILE FAILED ({len(diags)} errors, showing first {len(lines)}):\n" + "\n".join(lines)

    seen_keys: set[tuple[str, str]] = set()
    snippets: list[str] = []
    for d in diags:
        rel = "app/src/main/java/" + d.file.split("app/src/main/java/")[-1] if "app/src/main/java/" in d.file else d.file
        p = (project_dir / rel).resolve()
        if not p.is_file():
            continue
        m = _enclosing_method(p, d.line)
        key = (rel, m.name if m else str(d.line // 15))
        if key in seen_keys:
            continue
        seen_keys.add(key)
        flines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        if m and (m.end_line - m.start_line) <= 100:
            s, e = m.start_line, m.end_line
            hdr = f"FULL METHOD `{m.name}` in {rel} (lines {s}-{e})"
        else:
            s = max(1, d.line - 15)
            e = min(len(flines), d.line + 15)
            hdr = f"CONTEXT {rel} (lines {s}-{e} of {len(flines)})"
        body = "\n".join(f"{i}: {flines[i - 1]}" for i in range(s, e + 1))
        snippets.append(f"\n--- {hdr} ---\n{body}")
        if len(snippets) >= context_spots:
            break
    return out + "".join(snippets)


def _apply_validated_patch(
    *,
    p: Path,
    rel: str,
    orig: str,
    patched: str,
    project_dir: Path,
    compile_fn: Callable[[Path], BuildResult],
    prev_error_count: int | None,
    auto_compile: bool,
) -> tuple[str, bool, bool, int | None]:
    """Validate anti-cheating guardrails, write file, and optionally auto-compile & revert on regression."""
    if patched == orig:
        return "ERROR: patch produced no changes.", False, False, prev_error_count

    if p.suffix == ".java":
        if "UnsupportedOperationException" in patched and "UnsupportedOperationException" not in orig:
            return "REJECTED (anti-cheating): cannot introduce UnsupportedOperationException.", False, False, prev_error_count
        if patched.count("{") != patched.count("}"):
            return (
                f"REJECTED (syntax): unbalanced braces in {rel} "
                f"('{{'={patched.count('{')} vs '}}'={patched.count('}')}). Check your start_line/end_line and braces."
            ), False, False, prev_error_count
        orig_m = {(m.class_fqn, m.name, tuple(m.param_types)) for m in parse_java_file(p).methods}
        p.write_text(patched, encoding="utf-8")
        new_m = {(m.class_fqn, m.name, tuple(m.param_types)) for m in parse_java_file(p).methods}
        if orig_m - new_m:
            p.write_text(orig, encoding="utf-8")
            return f"REJECTED (anti-cheating): edit deleted/altered {len(orig_m - new_m)} method signature(s). Reverted.", False, False, prev_error_count
    else:
        p.write_text(patched, encoding="utf-8")

    if not auto_compile:
        return f"OK: edited {rel} successfully.", True, False, prev_error_count

    res = compile_fn(project_dir)
    if res.ok:
        return f"OK: edited {rel} AND COMPILE SUCCESS (0 javac errors)! Call {{\"tool\": \"done\"}}.", True, True, 0

    diags = parse_javac_output(res.combined_output)
    new_cnt = len(diags)
    if prev_error_count is not None and new_cnt > prev_error_count:
        p.write_text(orig, encoding="utf-8")
        err_preview = "\n".join(f"  line {d.line}: {d.message}" + (f" ({d.symbol})" if d.symbol else "") for d in diags[:5])
        return (
            f"REVERTED {rel}: your edit increased errors from {prev_error_count} -> {new_cnt}:\n"
            f"{err_preview}\nFix those issues and try again."
        ), False, False, prev_error_count

    diag_txt = _format_diagnostics_with_context(project_dir, diags) if diags else f"COMPILE FAILED: {res.first_error_line()}"
    return f"OK: edited {rel} (errors: {prev_error_count} -> {new_cnt}).\n{diag_txt}", True, False, new_cnt


def _execute_tool(
    call: dict,
    *,
    project_dir: Path,
    smali_index: SmaliIndex,
    compile_fn: Callable[[Path], BuildResult],
    prev_error_count: int | None = None,
    auto_compile_edits: bool = True,
) -> tuple[str, bool, bool, int | None]:
    """Execute one agent tool call. Returns (observation_text, edit_applied, compile_ok, new_error_count)."""
    tool = str(call.get("tool", ""))

    if tool == "read_file":
        try:
            p = _safe_resolve(project_dir, str(call.get("path", "")))
            if not p.is_file():
                return f"ERROR: file not found: {call.get('path')}", False, False, prev_error_count
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
            s = max(1, int(call.get("start_line", 1)))
            if s > len(lines):
                return (
                    f"ERROR read_file: start_line {s} exceeds file length ({len(lines)} lines) in {call.get('path')}. "
                    "Note: Smali `.line` numbers come from the original source and may differ from decompiled Java line numbers; "
                    "use the line numbers from `compile` or `grep` instead."
                ), False, False, prev_error_count
            e = min(len(lines), int(call.get("end_line", s + 120)))
            if e - s > 200:
                e = s + 200
            body = "\n".join(f"{i}: {lines[i - 1]}" for i in range(s, e + 1))
            return f"FILE {call.get('path')} (lines {s}-{e} of {len(lines)}):\n{body}", False, False, prev_error_count
        except Exception as exc:
            return f"ERROR read_file: {exc}", False, False, prev_error_count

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
            return ("GREP MATCHES:\n" + "\n".join(hits)) if hits else "GREP: no matches.", False, False, prev_error_count
        except Exception as exc:
            return f"ERROR grep: {exc}", False, False, prev_error_count

    if tool == "read_smali":
        cls_fqn = str(call.get("class_fqn", "")).strip()
        mname = str(call.get("method_name", "")).strip()
        desc = cls_fqn if cls_fqn.startswith("L") else ("L" + cls_fqn.replace(".", "/") + ";")
        blocks = smali_index.by_class.get(desc)
        if not blocks:
            alt = "L" + re.sub(r"^p\d{3}(?=[A-Za-z_])", "", cls_fqn.replace(".", "/")) + ";"
            blocks = smali_index.by_class.get(alt)
            if blocks:
                desc = alt
        if not blocks:
            return f"SMALI: class {desc} not found.", False, False, prev_error_count
        if mname:
            matched = [b for b in blocks if b.name == mname]
            if not matched:
                avail = sorted({b.method_descriptor for b in blocks})[:30]
                return f"SMALI: method '{mname}' not found in {desc}. Available: {', '.join(avail)}", False, False, prev_error_count
            out = "\n\n".join(b.body for b in matched[:2])
            return f"SMALI {desc}->{mname}:\n{out[:9000]}", False, False, prev_error_count
        sfile = smali_index.class_files.get(desc)
        hdr = []
        if sfile and sfile.is_file():
            for ln in sfile.read_text(encoding="utf-8", errors="replace").splitlines():
                if ln.startswith(".method "):
                    break
                hdr.append(ln)
        mlist = [b.method_descriptor for b in blocks[:40]]
        return f"SMALI HEADER {desc}:\n" + "\n".join(hdr[:60]) + "\nMETHODS:\n" + "\n".join(mlist), False, False, prev_error_count

    if tool == "replace_method":
        try:
            rel = str(call.get("path", ""))
            mname = str(call.get("method_name", "")).strip()
            new_code = str(call.get("new_method_code", "")).strip()
            p = _safe_resolve(project_dir, rel)
            if not p.is_file():
                return f"ERROR: file not found: {rel}", False, False, prev_error_count
            if not mname or not new_code:
                return "ERROR replace_method: method_name and new_method_code are required.", False, False, prev_error_count
            orig_bytes = p.read_bytes()
            orig = orig_bytes.decode("utf-8", errors="replace")
            parsed = parse_java_file(p)
            matches = [m for m in parsed.methods if m.name == mname]
            if not matches:
                avail = sorted({m.name for m in parsed.methods})[:30]
                return f"ERROR replace_method: method '{mname}' not found in {rel}. Available: {', '.join(avail)}", False, False, prev_error_count
            target = matches[0]
            # Strip accidental leading "123: " line numbers and repair JSON-unescaped '\n' char literals
            cleaned = "\n".join(re.sub(r"^\s*\d+:\s?", "", ln) for ln in new_code.splitlines())
            cleaned = cleaned.replace("'\n'", "'\\n'").replace("'\r'", "'\\r'").replace("'\t'", "'\\t'")
            patched_bytes = orig_bytes[: target.start_byte] + cleaned.encode("utf-8") + orig_bytes[target.end_byte :]
            patched = patched_bytes.decode("utf-8", errors="replace")
            return _apply_validated_patch(
                p=p,
                rel=rel,
                orig=orig,
                patched=patched,
                project_dir=project_dir,
                compile_fn=compile_fn,
                prev_error_count=prev_error_count,
                auto_compile=auto_compile_edits,
            )
        except Exception as exc:
            return f"ERROR replace_method: {exc}", False, False, prev_error_count

    if tool == "replace_lines":
        try:
            rel = str(call.get("path", ""))
            p = _safe_resolve(project_dir, rel)
            if not p.is_file():
                return f"ERROR: file not found: {rel}", False, False, prev_error_count
            orig = p.read_text(encoding="utf-8", errors="replace")
            lines = orig.splitlines()
            s = int(call.get("start_line", 0))
            e = int(call.get("end_line", 0))
            new_code = str(call.get("new_code", ""))
            if s < 1 or e < s or s > len(lines):
                return f"ERROR replace_lines: invalid range {s}-{e} for file with {len(lines)} lines.", False, False, prev_error_count
            e = min(e, len(lines))
            # Strip accidental leading "123: " line numbers if the model copied them
            cleaned_new = [re.sub(r"^\s*\d+:\s?", "", ln) for ln in new_code.splitlines()]
            patched_lines = lines[: s - 1] + cleaned_new + lines[e:]
            patched = "\n".join(patched_lines) + ("\n" if orig.endswith("\n") else "")
            return _apply_validated_patch(
                p=p,
                rel=rel,
                orig=orig,
                patched=patched,
                project_dir=project_dir,
                compile_fn=compile_fn,
                prev_error_count=prev_error_count,
                auto_compile=auto_compile_edits,
            )
        except Exception as exc:
            return f"ERROR replace_lines: {exc}", False, False, prev_error_count

    if tool == "edit_file":
        try:
            rel = str(call.get("path", ""))
            p = _safe_resolve(project_dir, rel)
            if not p.is_file():
                return f"ERROR: file not found: {rel}", False, False, prev_error_count
            old_snip = str(call.get("old_snippet", ""))
            new_snip = str(call.get("new_snippet", ""))
            if not old_snip.strip():
                return "ERROR edit_file: old_snippet cannot be empty.", False, False, prev_error_count
            if old_snip.strip() == new_snip.strip():
                return (
                    "ERROR edit_file: old_snippet and new_snippet are identical (no-op). "
                    "Provide DIFFERENT fixed Java code in new_snippet."
                ), False, False, prev_error_count
            orig = p.read_text(encoding="utf-8", errors="replace")
            patched = _fuzzy_replace_snippet(orig, old_snip, new_snip)
            if patched is None or patched == orig:
                return f"ERROR edit_file: old_snippet not found in {rel}. Use replace_lines instead.", False, False, prev_error_count
            return _apply_validated_patch(
                p=p,
                rel=rel,
                orig=orig,
                patched=patched,
                project_dir=project_dir,
                compile_fn=compile_fn,
                prev_error_count=prev_error_count,
                auto_compile=auto_compile_edits,
            )
        except Exception as exc:
            return f"ERROR edit_file: {exc}", False, False, prev_error_count

    if tool == "compile":
        res = compile_fn(project_dir)
        if res.ok:
            return "COMPILE SUCCESS: 0 javac errors! You may now call {\"tool\": \"done\"}.", False, True, 0
        diags = parse_javac_output(res.combined_output)
        if not diags:
            return f"COMPILE FAILED (non-javac): {res.first_error_line()}", False, False, prev_error_count
        return _format_diagnostics_with_context(project_dir, diags), False, False, len(diags)

    return f"ERROR: unknown tool '{tool}'.", False, False, prev_error_count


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
    auto_compile_edits: bool = True,
) -> AgentRunReport:
    """Run the multi-tool coding agent until compile succeeds or max_steps is reached."""
    t0 = time.monotonic()
    smali_index = SmaliIndex.from_decoded_dir(decoded_dir)
    if compile_fn is None:
        compile_fn = lambda d: run_gradle_task(d, ":app:compileDebugJavaWithJavac", toolchain)

    init_res = compile_fn(project_dir)
    if init_res.ok:
        return AgentRunReport(run_id, True, False, "already_clean", 0, 0, 0, round(time.monotonic() - t0, 2))

    init_diags = parse_javac_output(init_res.combined_output)
    cur_err_count: int | None = len(init_diags) if init_diags else None
    diag_summary = (
        _format_diagnostics_with_context(project_dir, init_diags)
        if init_diags
        else f"COMPILE FAILED (non-javac): {init_res.first_error_line()}"
    )

    messages: list[dict[str, str]] = [
        {"role": "system", "content": AGENT_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Project `{run_id}` currently fails `:app:compileDebugJavaWithJavac`:\n"
                f"{diag_summary}\n\n"
                "Inspect matching Smali if needed, fix the errors using `replace_lines` (which auto-compiles), and iterate until 0 errors."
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
                "Do NOT repeat it. Either read a different line range or apply a DIFFERENT replace_lines patch."
            )
            messages.append({"role": "user", "content": obs})
            steps_log.append(AgentStepLog(step, "loop_blocked", call, obs, tok))
            continue
        recent_signatures.append(sig)

        if call.get("tool") == "done":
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

        obs, did_edit, is_clean, cur_err_count = _execute_tool(
            call,
            project_dir=project_dir,
            smali_index=smali_index,
            compile_fn=compile_fn,
            prev_error_count=cur_err_count,
            auto_compile_edits=auto_compile_edits,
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
