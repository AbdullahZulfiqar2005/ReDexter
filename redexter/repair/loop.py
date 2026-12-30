"""Budgeted Smali-guided repair loop with disposable-copy rebuild, rollback, and replay."""

from __future__ import annotations

import difflib
import json
import shutil
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from redexter.analysis.java_parser import (
    JavaMethodInfo,
    build_dependency_graph,
    find_enclosing_method,
    parse_java_file,
)
from redexter.analysis.javac_parser import (
    JavacDiagnostic,
    cluster_and_rank_diagnostics,
    parse_javac_output,
)
from redexter.analysis.smali_aligner import AlignmentResult, SmaliIndex
from redexter.config import RepairBudget, Toolchain
from redexter.repair.prompts import (
    RepairRequest,
    RepairResponse,
    build_file_repair_request,
    build_repair_request,
    compute_text_hash,
)
from redexter.repair.validator import ValidationResult, validate_candidate_patch
from redexter.stages.builder import BuildResult, run_gradle_task


ModelCallback = Callable[[RepairRequest], RepairResponse | None]


@dataclass
class AttemptLog:
    attempt_index: int
    request_id: str
    method_descriptor: str
    alignment_status: str
    validation: ValidationResult | None
    decision: str  # "accepted" | "rejected_validation" | "rejected_build" | "skipped_no_response" | "skipped_hash_mismatch"
    reason: str
    errors_before: int
    errors_after: int
    diff: str = ""
    explanation: str = ""


@dataclass
class RepairRunReport:
    run_id: str
    arm: str
    clean_build: bool
    stop_reason: str
    proposals_used: int
    accepted_patches: int
    elapsed_seconds: float
    total_tokens: int
    attempts: list[AttemptLog] = field(default_factory=list)


_SYNTAX_ERROR_MARKERS = (
    "illegal start of expression",
    "illegal start of type",
    "enum constant expected here",
    "case, default, or '}' expected",
    "'{' expected",
    "';' expected",
    "; expected",
    ": expected",
    "<identifier> expected",
    "reached end of file while parsing",
    "class, interface, enum, or record expected",
    "not a statement",
)


def _count_syntax_errors(diags: list[JavacDiagnostic]) -> int:
    return sum(1 for d in diags if any(m in d.message for m in _SYNTAX_ERROR_MARKERS))


def _strip_line_num_prefix(text: str) -> str:
    """Strip accidental `123: ` line prefixes copied by models from numbered code windows."""
    import re as _re
    return "\n".join(_re.sub(r"^\s*\d+:\s?", "", ln) for ln in text.splitlines())


def _fuzzy_replace_snippet(haystack: str, old_snip: str, new_snip: str) -> str | None:
    """Replace old_snip in haystack with exact match first, then indentation-tolerant line match."""
    if not old_snip:
        return None
    if haystack.count(old_snip) > 1:
        return None
    if old_snip in haystack:
        return haystack.replace(old_snip, new_snip, 1)

    cleaned_old = _strip_line_num_prefix(old_snip)
    cleaned_new = _strip_line_num_prefix(new_snip)
    if not cleaned_old or haystack.count(cleaned_old) > 1:
        return None
    if cleaned_old in haystack:
        return haystack.replace(cleaned_old, cleaned_new, 1)

    # Indentation-tolerant line-sequence match
    old_lines = [ln.strip() for ln in cleaned_old.splitlines() if ln.strip()]
    if not old_lines:
        return None
    hay_lines = haystack.splitlines(keepends=True)
    n = len(hay_lines)
    m = len(old_lines)
    candidate = None
    for i in range(n):
        if hay_lines[i].strip() != old_lines[0]:
            continue
        # Match non-empty lines sequentially starting at i
        matched_indices = [i]
        j = i + 1
        k = 1
        while j < n and k < m:
            if not hay_lines[j].strip():
                j += 1
                continue
            if hay_lines[j].strip() == old_lines[k]:
                matched_indices.append(j)
                k += 1
                j += 1
            else:
                break
        if k == m:
            # Preserve leading indentation of first matched line
            indent = hay_lines[i][: len(hay_lines[i]) - len(hay_lines[i].lstrip())]
            new_lines = cleaned_new.splitlines()
            reindented = "\n".join((indent + ln.lstrip()) if ln.strip() else "" for ln in new_lines)
            if hay_lines[matched_indices[-1]].endswith("\n"):
                reindented += "\n"
            if candidate is not None:
                return None
            candidate = "".join(hay_lines[:i]) + reindented + "".join(hay_lines[matched_indices[-1] + 1 :])
    return candidate


def apply_file_snippet_patch(file_text: str, replacement_text: str) -> str | None:
    """Apply a JSON {"old_snippet": ..., "new_snippet": ...} patch to a Java file for Stage 3B."""
    stripped = replacement_text.strip()
    if not (stripped.startswith("{") and '"old_snippet"' in stripped and '"new_snippet"' in stripped):
        return None
    try:
        obj = json.loads(stripped)
        old_snip = obj.get("old_snippet", "")
        new_snip = obj.get("new_snippet", "")
        if isinstance(old_snip, str) and isinstance(new_snip, str) and old_snip:
            return _fuzzy_replace_snippet(file_text, old_snip, new_snip)
    except Exception:
        return None
    return None


def _extract_class_smali_header(smali_index: SmaliIndex, file_path: Path) -> str:
    """Extract the .class / .super / .field header from the decoded .smali file matching this Java file."""
    try:
        summary = parse_java_file(file_path)
    except Exception:
        return ""
    for cls in summary.classes:
        desc = "L" + cls.replace(".", "/") + ";"
        smali_file = smali_index.class_files.get(desc)
        if smali_file and smali_file.is_file():
            lines = smali_file.read_text(encoding="utf-8", errors="replace").splitlines()
            header = []
            for ln in lines:
                if ln.startswith(".method "):
                    break
                header.append(ln)
            return "\n".join(header)
    return ""


def apply_method_replacement(file_text: str, target_method: JavaMethodInfo, replacement_method: str) -> str:
    raw = file_text.encode("utf-8")
    # Support targeted snippet patches {"old_snippet": ..., "new_snippet": ...} strictly inside target_method
    stripped = replacement_method.strip()
    if stripped.startswith("{") and '"old_snippet"' in stripped and '"new_snippet"' in stripped:
        try:
            patch_obj = json.loads(stripped)
            old_snip = patch_obj.get("old_snippet", "")
            new_snip = patch_obj.get("new_snippet", "")
            if isinstance(old_snip, str) and isinstance(new_snip, str) and old_snip:
                replaced = _fuzzy_replace_snippet(target_method.source_text, old_snip, new_snip)
                if replaced is not None:
                    replacement_method = replaced
        except Exception:
            pass
    patched = (
        raw[: target_method.start_byte]
        + replacement_method.encode("utf-8")
        + raw[target_method.end_byte :]
    )
    return patched.decode("utf-8")


def _extract_neighbor_signatures(project_java_root: Path, exclude_file: Path) -> list[str]:
    sigs: list[str] = []
    for path in sorted(project_java_root.rglob("*.java")):
        if path.resolve() == exclude_file.resolve():
            continue
        try:
            summary = parse_java_file(path)
        except Exception:
            continue
        for m in summary.methods:
            sigs.append(f"{m.class_fqn}: {m.return_type} {m.name}({', '.join(m.param_types)})")
    return sigs


def run_repair_loop(
    *,
    project_dir: Path,
    decoded_dir: Path,
    run_id: str,
    app_hash: str,
    arm: str,
    toolchain: Toolchain,
    model_fn: ModelCallback,
    budget: RepairBudget | None = None,
    artifacts_dir: Path | None = None,
    compile_fn: Callable[[Path], BuildResult] | None = None,
    aligned_only: bool = False,
    app_prefix: str = "",
    initial_build: BuildResult | None = None,
) -> RepairRunReport:
    """Execute the budgeted repair loop (Execution Plan §09 & §10).

    - Uses a disposable copy for every candidate rebuild; reverts on regression.
    - Stops at first clean build, repeated unchanged state, or first exhausted limit.
    - Supports deterministic replay via `model_fn` reading saved responses.
    """
    budget = budget or RepairBudget()
    start_time = time.monotonic()
    java_root = project_dir / "app/src/main/java"
    smali_index = SmaliIndex.from_decoded_dir(decoded_dir)

    if compile_fn is None:
        compile_fn = lambda d: run_gradle_task(d, ":app:compileDebugJavaWithJavac", toolchain)

    attempts_per_method: dict[str, int] = {}
    feedback_per_method: dict[str, list[str]] = {}
    applied_request_ids: set[str] = set()
    attempt_logs: list[AttemptLog] = []
    proposals_used = 0
    accepted_patches = 0
    total_tokens = 0
    seen_states: set[str] = set()
    stop_reason = "unknown"

    while True:
        elapsed = time.monotonic() - start_time
        if elapsed >= budget.max_wall_seconds:
            stop_reason = "wall_time_budget_exhausted"
            break
        if proposals_used >= budget.max_proposals_per_app:
            stop_reason = "proposal_budget_exhausted"
            break

        build_res = initial_build or compile_fn(project_dir)
        initial_build = build_res  # Keep identical diagnostics until a patch changes this copy.
        if build_res.ok:
            stop_reason = "clean_build"
            break

        diagnostics = parse_javac_output(build_res.combined_output)
        if not diagnostics:
            stop_reason = "non_javac_build_failure"
            break

        dep_graph = build_dependency_graph(java_root)
        clusters = cluster_and_rank_diagnostics(diagnostics, dep_graph)

        # Pick the first failing method that still has attempt budget remaining
        chosen_method: JavaMethodInfo | None = None
        chosen_diags: list[JavacDiagnostic] = []
        chosen_key = ""

        if app_prefix:
            clusters.sort(key=lambda c: "/" + app_prefix.replace(".", "/") + "/" not in c.root_file)
        for cluster in clusters:
            file_path = Path(cluster.root_file)
            if not file_path.is_file() or not file_path.resolve().is_relative_to(java_root.resolve()):
                continue
            for diag in cluster.diagnostics:
                m = find_enclosing_method(file_path, diag.line)
                if m is None or (aligned_only and smali_index.align(m).status != "matched"):
                    continue
                m_key = f"{m.class_fqn}::{m.name}({','.join(m.param_types)}){m.return_type}"
                if attempts_per_method.get(m_key, 0) < budget.max_attempts_per_method:
                    chosen_method = m
                    chosen_diags = [
                        d for d in cluster.diagnostics if m.start_line <= d.line <= m.end_line
                    ]
                    chosen_key = m_key
                    break
            if chosen_method is not None:
                break

        # Stage 3B Fallback: if no aligned/enclosing method remains, target outside-method / file-level errors
        chosen_file_diag: JavacDiagnostic | None = None
        chosen_file_path: Path | None = None
        if chosen_method is None:
            for cluster in clusters:
                fp = Path(cluster.root_file)
                if not fp.is_file() or not fp.resolve().is_relative_to(java_root.resolve()):
                    continue
                for diag in cluster.diagnostics:
                    f_key = f"FILE::{fp.resolve()}::L{diag.line}"
                    if attempts_per_method.get(f_key, 0) < budget.max_attempts_per_method:
                        chosen_file_path = fp
                        chosen_file_diag = diag
                        chosen_diags = [d for d in cluster.diagnostics if abs(d.line - diag.line) <= 25]
                        chosen_key = f_key
                        break
                if chosen_file_diag is not None:
                    break

        if chosen_method is None and chosen_file_diag is None:
            stop_reason = "no_repairable_method_within_budget"
            break

        if chosen_method is not None:
            target_file = chosen_method.file_path
            file_text = target_file.read_text(encoding="utf-8")
            attempt_num = attempts_per_method.get(chosen_key, 0) + 1
            attempts_per_method[chosen_key] = attempt_num
            proposals_used += 1

            alignment: AlignmentResult = smali_index.align(chosen_method)
            smali_block = alignment.smali_block if alignment.status == "matched" else None
            align_status = alignment.status
            neighbors = [f"{m.return_type} {m.name}({', '.join(m.param_types)})"
                         for m in parse_java_file(target_file).methods
                         if m.class_fqn == chosen_method.class_fqn and m.start_byte != chosen_method.start_byte]
            rel_file = str(target_file.resolve().relative_to(project_dir.resolve()))
            req = build_repair_request(
                run_id=run_id,
                app_hash=app_hash,
                arm=arm,
                java_method=chosen_method,
                file_relpath=rel_file,
                file_text=file_text,
                diagnostics=chosen_diags,
                neighbor_signatures=neighbors,
                attempt=attempt_num,
                smali_block=smali_block,
                previous_feedback=feedback_per_method.get(chosen_key) or None,
            )
        else:
            assert chosen_file_path is not None and chosen_file_diag is not None
            target_file = chosen_file_path
            file_text = target_file.read_text(encoding="utf-8")
            attempt_num = attempts_per_method.get(chosen_key, 0) + 1
            attempts_per_method[chosen_key] = attempt_num
            proposals_used += 1

            smali_block = None
            align_status = "file_level"
            rel_file = str(target_file.resolve().relative_to(project_dir.resolve()))
            smali_hdr = _extract_class_smali_header(smali_index, target_file) if arm == "D_java_plus_smali" else ""
            req = build_file_repair_request(
                run_id=run_id,
                app_hash=app_hash,
                arm=arm,
                file_relpath=rel_file,
                file_text=file_text,
                focus_line=chosen_file_diag.line,
                diagnostics=chosen_diags,
                attempt=attempt_num,
                class_smali_header=smali_hdr,
                previous_feedback=feedback_per_method.get(chosen_key) or None,
            )

        resp = model_fn(req)
        if resp is None:
            attempt_logs.append(
                AttemptLog(
                    attempt_index=proposals_used,
                    request_id=req.request_id,
                    method_descriptor=req.method_descriptor,
                    alignment_status=align_status,
                    validation=None,
                    decision="skipped_no_response",
                    reason="model returned no response",
                    errors_before=len(diagnostics),
                    errors_after=len(diagnostics),
                )
            )
            stop_reason = "model_returned_none"
            break

        total_tokens += resp.input_tokens + resp.output_tokens

        # Match source_hash before applying (Execution Plan §11.4)
        if (resp.source_hash != req.source_hash or resp.request_id != req.request_id
                or resp.arm != req.arm):
            attempt_logs.append(
                AttemptLog(
                    attempt_index=proposals_used,
                    request_id=req.request_id,
                    method_descriptor=req.method_descriptor,
                    alignment_status=align_status,
                    validation=None,
                    decision="skipped_hash_mismatch",
                    reason=f"source_hash mismatch: expected {req.source_hash[:12]}, got {resp.source_hash[:12]}",
                    errors_before=len(diagnostics),
                    errors_after=len(diagnostics),
                )
            )
            continue

        # Guard against applying the same request_id twice
        if req.request_id in applied_request_ids:
            attempt_logs.append(
                AttemptLog(
                    attempt_index=proposals_used,
                    request_id=req.request_id,
                    method_descriptor=req.method_descriptor,
                    alignment_status=align_status,
                    validation=None,
                    decision="skipped_duplicate_request",
                    reason=f"duplicate request_id {req.request_id} already applied",
                    errors_before=len(diagnostics),
                    errors_after=len(diagnostics),
                )
            )
            continue

        # Handle oversized prompts or malformed/error model responses without aborting cohort
        if not resp.replacement_method.strip() or resp.explanation.startswith("error:"):
            reason_msg = resp.explanation or "empty replacement_method from model"
            feedback_per_method.setdefault(chosen_key, []).append(reason_msg[:300])
            attempt_logs.append(
                AttemptLog(
                    attempt_index=proposals_used,
                    request_id=req.request_id,
                    method_descriptor=req.method_descriptor,
                    alignment_status=align_status,
                    validation=None,
                    decision="rejected_model_error",
                    reason=reason_msg,
                    errors_before=len(diagnostics),
                    errors_after=len(diagnostics),
                    explanation=resp.explanation,
                )
            )
            # If prompt itself exceeded context window, exhaust remaining attempts for this method
            if "prompt_exceeds_max_input" in reason_msg:
                attempts_per_method[chosen_key] = budget.max_attempts_per_method
            continue

        if chosen_method is not None:
            patched_text = apply_method_replacement(file_text, chosen_method, resp.replacement_method)
            diff_str = "".join(
                difflib.unified_diff(
                    file_text.splitlines(keepends=True),
                    patched_text.splitlines(keepends=True),
                    fromfile=f"a/{rel_file}",
                    tofile=f"b/{rel_file}",
                )
            )
            # Anti-cheating validation (method scope)
            with tempfile.TemporaryDirectory() as td:
                tmp_java = Path(td) / target_file.name
                val = validate_candidate_patch(
                    original_file_text=file_text,
                    patched_file_text=patched_text,
                    target_method=chosen_method,
                    smali_block=smali_block,
                    tmp_path=tmp_java,
                )
        else:
            patched_opt = apply_file_snippet_patch(file_text, resp.replacement_method)
            if patched_opt is None or patched_opt == file_text:
                val = ValidationResult(accepted=False, reasons=["file_snippet_not_found: old_snippet did not match file"])
                patched_text = file_text
            else:
                patched_text = patched_opt
                # Ensure Stage 3B file-level snippet does not delete existing methods or inject stubs
                orig_methods = {(m.class_fqn, m.name, tuple(m.param_types)) for m in parse_java_file(target_file).methods}
                with tempfile.TemporaryDirectory() as td:
                    tmp_java = Path(td) / target_file.name
                    tmp_java.write_text(patched_text, encoding="utf-8")
                    new_methods = {(m.class_fqn, m.name, tuple(m.param_types)) for m in parse_java_file(tmp_java).methods}
                dropped = orig_methods - new_methods
                reasons = []
                if dropped:
                    reasons.append(f"file_patch_deleted_methods: {len(dropped)} method(s) removed")
                if "UnsupportedOperationException" in patched_text and "UnsupportedOperationException" not in file_text:
                    reasons.append("unconditional_exception: introduced UnsupportedOperationException")
                val = ValidationResult(accepted=len(reasons) == 0, reasons=reasons)
            diff_str = "".join(
                difflib.unified_diff(
                    file_text.splitlines(keepends=True),
                    patched_text.splitlines(keepends=True),
                    fromfile=f"a/{rel_file}",
                    tofile=f"b/{rel_file}",
                )
            )

        if not val.accepted:
            val_reason = "; ".join(val.reasons)
            feedback_per_method.setdefault(chosen_key, []).append(f"Validation rejected: {val_reason}")
            attempt_logs.append(
                AttemptLog(
                    attempt_index=proposals_used,
                    request_id=req.request_id,
                    method_descriptor=req.method_descriptor,
                    alignment_status=align_status,
                    validation=val,
                    decision="rejected_validation",
                    reason=val_reason,
                    errors_before=len(diagnostics),
                    errors_after=len(diagnostics),
                    diff=diff_str,
                    explanation=resp.explanation,
                )
            )
            continue

        # Disposable-copy rebuild (Execution Plan §09.6)
        with tempfile.TemporaryDirectory() as td:
            disposable = Path(td) / "candidate"
            shutil.copytree(project_dir, disposable, ignore=shutil.ignore_patterns(".gradle", "build"))
            cand_file = disposable / rel_file
            cand_file.write_text(patched_text, encoding="utf-8")
            cand_build = compile_fn(disposable)

        cand_diags = [] if cand_build.ok else parse_javac_output(cand_build.combined_output)
        before_syntax = _count_syntax_errors(diagnostics)
        after_syntax = _count_syntax_errors(cand_diags)
        syntax_phase_progress = (before_syntax > 0 and after_syntax < before_syntax)

        if cand_build.ok or (cand_build.exit_code != 124 and cand_diags and (syntax_phase_progress or len(cand_diags) < len(diagnostics))):
            target_file.write_text(patched_text, encoding="utf-8")
            applied_request_ids.add(req.request_id)
            initial_build = None
            accepted_patches += 1
            reason_str = (
                "clean_build"
                if cand_build.ok
                else (
                    f"syntax errors reduced {before_syntax} -> {after_syntax} (total: {len(diagnostics)} -> {len(cand_diags)})"
                    if syntax_phase_progress and len(cand_diags) >= len(diagnostics)
                    else f"errors reduced {len(diagnostics)} -> {len(cand_diags)}"
                )
            )
            attempt_logs.append(
                AttemptLog(
                    attempt_index=proposals_used,
                    request_id=req.request_id,
                    method_descriptor=req.method_descriptor,
                    alignment_status=align_status,
                    validation=val,
                    decision="accepted",
                    reason=reason_str,
                    errors_before=len(diagnostics),
                    errors_after=len(cand_diags),
                    diff=diff_str,
                    explanation=resp.explanation,
                )
            )
            if cand_build.ok:
                stop_reason = "clean_build"
                break
        else:
            cand_err = (
                cand_diags[0].raw_block.replace(cand_diags[0].file, rel_file)
                if cand_diags
                else cand_build.first_error_line()
            )
            feedback_per_method.setdefault(chosen_key, []).append(
                f"Build failed ({len(diagnostics)} -> {len(cand_diags)} errors): {cand_err[:280]}"
            )
            attempt_logs.append(
                AttemptLog(
                    attempt_index=proposals_used,
                    request_id=req.request_id,
                    method_descriptor=req.method_descriptor,
                    alignment_status=align_status,
                    validation=val,
                    decision="rejected_build",
                    reason=f"candidate did not resolve target error (errors: {len(diagnostics)} -> {len(cand_diags)})",
                    errors_before=len(diagnostics),
                    errors_after=len(cand_diags),
                    diff=diff_str,
                    explanation=resp.explanation,
                )
            )

        if req.request_id in seen_states:
            stop_reason = "repeated_unchanged_state"
            break
        seen_states.add(req.request_id)

    report = RepairRunReport(
        run_id=run_id,
        arm=arm,
        clean_build=(stop_reason == "clean_build"),
        stop_reason=stop_reason,
        proposals_used=proposals_used,
        accepted_patches=accepted_patches,
        elapsed_seconds=round(time.monotonic() - start_time, 2),
        total_tokens=total_tokens,
        attempts=attempt_logs,
    )

    if artifacts_dir is not None:
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        (artifacts_dir / f"{run_id}_{arm}_report.json").write_text(
            json.dumps(asdict(report), indent=2, default=str),
            encoding="utf-8",
        )

    return report
