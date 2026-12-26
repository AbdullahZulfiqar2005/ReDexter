"""Prompt builder and JSON request/response schemas for Conditions C (Java-only) and D (Java+Smali)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from redexter.analysis.java_parser import JavaMethodInfo
from redexter.analysis.javac_parser import JavacDiagnostic
from redexter.analysis.smali_aligner import SmaliMethodBlock


PROMPT_VERSION = "redexter-v4"
MAX_SMALI_CHARS = 12000
LONG_METHOD_LINE_THRESHOLD = 40


def _compact_smali_for_context(smali_body: str, max_chars: int = MAX_SMALI_CHARS) -> str:
    """Keep all executable Dalvik instructions within a fixed character ceiling.

    1. If already <= max_chars, return verbatim.
    2. Strip non-executable debug directives (.line, .local, .end local, .restart local, .prologue).
    3. If still > max_chars, keep head (60%) + tail (40%) with an explicit truncation marker.
    """
    if len(smali_body) <= max_chars:
        return smali_body
    debug_prefixes = (".line ", ".local ", ".end local", ".restart local", ".prologue")
    filtered = "\n".join(
        ln for ln in smali_body.splitlines()
        if not ln.lstrip().startswith(debug_prefixes)
    )
    if len(filtered) <= max_chars:
        return filtered
    head_budget = int(max_chars * 0.6)
    tail_budget = max_chars - head_budget - 80
    return (
        filtered[:head_budget].rstrip()
        + "\n    # [... truncated middle Smali instructions to fit fixed context ceiling ...]\n"
        + filtered[-tail_budget:].lstrip()
    )


@dataclass
class RepairRequest:
    request_id: str
    run_id: str
    app_hash: str
    arm: str  # "C_java_only" | "D_java_plus_smali"
    method_descriptor: str
    prompt_version: str
    attempt: int
    source_hash: str
    file_relpath: str
    system_prompt: str
    user_prompt: str


@dataclass
class RepairResponse:
    request_id: str
    arm: str
    source_hash: str
    replacement_method: str
    explanation: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    latency_seconds: float = 0.0
    model_id: str = ""


SYSTEM_PROMPT = (
    "You are an Android Java decompilation repair engine. "
    "Fix ONLY the target Java method so it compiles cleanly with javac while preserving exact runtime behavior. "
    "Keep the method signature, modifiers, and surrounding class unchanged. "
    "Never stub out logic with return null, return 0, TODO, or UnsupportedOperationException. "
    "Return a JSON object with keys 'replacement_method' (complete Java method text) and 'explanation' (short reason). "
    "If the prompt asks for a snippet patch on a long method, instead return a JSON object with keys "
    "'old_snippet' (exact substring inside the target method to replace), 'new_snippet' (replacement code), and 'explanation'."
)


def compute_text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_repair_request(
    *,
    run_id: str,
    app_hash: str,
    arm: str,
    java_method: JavaMethodInfo,
    file_relpath: str,
    file_text: str,
    diagnostics: list[JavacDiagnostic],
    neighbor_signatures: list[str],
    attempt: int,
    smali_block: SmaliMethodBlock | None = None,
    previous_feedback: list[str] | None = None,
) -> RepairRequest:
    if arm not in ("C_java_only", "D_java_plus_smali"):
        raise ValueError(f"Unsupported arm: {arm}")

    source_hash = compute_text_hash(file_text)
    descriptor = (
        smali_block.full_signature
        if smali_block is not None
        else f"L{java_method.class_fqn.replace('.', '/')};->{java_method.name}({','.join(java_method.param_types)}){java_method.return_type}"
    )
    diag_text = "\n".join(d.raw_block.replace(d.file, file_relpath) for d in diagnostics)
    neighbors_text = "\n".join(neighbor_signatures[:40]) if neighbor_signatures else "(none)"

    sections = [
        f"### Target Class\n{java_method.class_fqn}",
        f"### Target Method (broken JADX Java)\n```java\n{java_method.source_text}\n```",
        f"### javac Compiler Diagnostics\n```\n{diag_text}\n```",
        f"### Referenced Neighbor Signatures\n```java\n{neighbors_text}\n```",
    ]
    if previous_feedback:
        fb_text = "\n".join(f"- Attempt {i + 1}: {fb}" for i, fb in enumerate(previous_feedback))
        sections.append(f"### Previous Attempt Feedback (Fix These Issues)\n{fb_text}")
    if arm == "D_java_plus_smali" and smali_block is not None:
        compact_smali = _compact_smali_for_context(smali_block.body)
        sections.append(
            f"### Exact Aligned Smali Bytecode (Ground Truth: {smali_block.full_signature})\n"
            f"```smali\n{compact_smali}\n```"
        )

    method_line_count = java_method.source_text.count("\n") + 1
    if method_line_count > LONG_METHOD_LINE_THRESHOLD:
        sections.append(
            "### Output Format (Long Method — Targeted Snippet Patch)\n"
            "Because this method is long, DO NOT rewrite the entire method. "
            "Return ONLY a JSON object with keys `old_snippet` (exact minimal lines from the target method containing the error), "
            "`new_snippet` (fixed replacement lines), and `explanation`."
        )

    user_prompt = "\n\n".join(sections)
    req_id = compute_text_hash(json.dumps([
        run_id, app_hash, arm, descriptor, attempt, source_hash, PROMPT_VERSION, SYSTEM_PROMPT, user_prompt
    ]))[:32]
    return RepairRequest(
        request_id=req_id,
        run_id=run_id,
        app_hash=app_hash,
        arm=arm,
        method_descriptor=descriptor,
        prompt_version=PROMPT_VERSION,
        attempt=attempt,
        source_hash=source_hash,
        file_relpath=file_relpath,
        system_prompt=SYSTEM_PROMPT,
        user_prompt=user_prompt,
    )


def build_file_repair_request(
    *,
    run_id: str,
    app_hash: str,
    arm: str,
    file_relpath: str,
    file_text: str,
    focus_line: int,
    diagnostics: list[JavacDiagnostic],
    attempt: int,
    class_smali_header: str = "",
    previous_feedback: list[str] | None = None,
) -> RepairRequest:
    """Stage 3B: Build a targeted file/class-level snippet repair request for errors outside methods
    (imports, fields, class headers, R.styleable, unaligned code).
    """
    if arm not in ("C_java_only", "D_java_plus_smali"):
        raise ValueError(f"Unsupported arm: {arm}")

    source_hash = compute_text_hash(file_text)
    descriptor = f"FILE:{file_relpath}:L{focus_line}"
    lines = file_text.splitlines()
    start_idx = max(0, focus_line - 35)
    end_idx = min(len(lines), focus_line + 35)
    numbered = "\n".join(f"{i + 1}: {lines[i]}" for i in range(start_idx, end_idx))
    header_lines = "\n".join(f"{i + 1}: {lines[i]}" for i in range(0, min(30, start_idx)))

    diag_text = "\n".join(d.raw_block.replace(d.file, file_relpath) for d in diagnostics[:10])
    sections = [
        f"### Target File (Stage 3B: Class/Import/Field-Level Repair)\n{file_relpath}",
    ]
    if header_lines:
        sections.append(f"### File Imports & Header\n```java\n{header_lines}\n```")
    sections.append(f"### Failing Code Window (around line {focus_line})\n```java\n{numbered}\n```")
    sections.append(f"### javac Compiler Diagnostics\n```\n{diag_text}\n```")
    if previous_feedback:
        fb_text = "\n".join(f"- Attempt {i + 1}: {fb}" for i, fb in enumerate(previous_feedback))
        sections.append(f"### Previous Attempt Feedback (Fix These Issues)\n{fb_text}")
    if arm == "D_java_plus_smali" and class_smali_header:
        sections.append(
            f"### Class Smali Header & Fields (Ground Truth)\n```smali\n{class_smali_header[:6000]}\n```"
        )
    sections.append(
        "### Output Format (Targeted Snippet Patch)\n"
        "Return ONLY a JSON object with keys `old_snippet` (exact minimal lines from the file WITHOUT line numbers), "
        "`new_snippet` (fixed replacement lines), and `explanation`. Do NOT delete methods or stub logic."
    )

    user_prompt = "\n\n".join(sections)
    req_id = compute_text_hash(json.dumps([
        run_id, app_hash, arm, descriptor, attempt, source_hash, PROMPT_VERSION, SYSTEM_PROMPT, user_prompt
    ]))[:32]
    return RepairRequest(
        request_id=req_id,
        run_id=run_id,
        app_hash=app_hash,
        arm=arm,
        method_descriptor=descriptor,
        prompt_version=PROMPT_VERSION,
        attempt=attempt,
        source_hash=source_hash,
        file_relpath=file_relpath,
        system_prompt=SYSTEM_PROMPT,
        user_prompt=user_prompt,
    )


def write_request_jsonl(path: Path, requests: list[RepairRequest]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for req in requests:
            f.write(json.dumps(asdict(req), ensure_ascii=False) + "\n")


def load_responses_jsonl(path: Path) -> dict[str, RepairResponse]:
    responses: dict[str, RepairResponse] = {}
    if not path.is_file():
        return responses
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        resp = RepairResponse(**obj)
        responses[resp.request_id] = resp
    return responses
