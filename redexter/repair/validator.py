"""Anti-cheating guardrails for candidate Java method patches (Execution Plan §09.5 & Blueprint §3)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from redexter.analysis.java_parser import JavaMethodInfo, parse_java_source
from redexter.analysis.smali_aligner import SmaliMethodBlock


_PLACEHOLDER_PATTERNS = [
    re.compile(r"^\s*return\s+(?:null|0|0L|0\.0f?|false|\"\"|'')\s*;\s*$", re.M),
    re.compile(r"\bTODO\b|\bFIXME\b|throw\s+new\s+UnsupportedOperationException\b"),
]
_UNCONDITIONAL_THROW_RE = re.compile(r"^\s*throw\s+new\s+\w+(?:Exception|Error)\s*\(", re.M)


@dataclass
class ValidationResult:
    accepted: bool
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# A comment-looking sequence in an annotation string is part of the signature.
_JAVA_LITERAL_OR_COMMENT = re.compile(
    r'"""[\s\S]*?"""|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//[^\n]*|/\*[\s\S]*?\*/'
)


def _method_parts(source: str) -> tuple[list[str], str]:
    # Preserve spaces and punctuation in literals. Array-valued annotations can
    # contain braces before the actual method body.
    code = _JAVA_LITERAL_OR_COMMENT.sub(
        lambda m: " " if m[0].startswith("/") else m[0], source)
    tokens = re.compile(_JAVA_LITERAL_OR_COMMENT.pattern + r"|[\w$]+|[^\s\w]")
    header = []
    depth = 0
    for m in tokens.finditer(code):
        token = m[0]
        if token == "{" and depth == 0:
            return header, code[m.end():code.rfind("}")].strip()
        depth += (token == "(") - (token == ")")
        header.append(token)
    return header, ""


def _smali_invoked_method_names(smali_block: SmaliMethodBlock) -> set[str]:
    names: set[str] = set()
    for target in smali_block.invocations:
        # Format: Lpkg/Cls;->methodName(Args)Ret
        if "->" not in target:
            continue
        rhs = target.split("->", 1)[1]
        mname = rhs.split("(", 1)[0]
        if mname not in ("<init>", "<clinit>"):
            names.add(mname)
    return names


def validate_candidate_patch(
    original_file_text: str,
    patched_file_text: str,
    target_method: JavaMethodInfo,
    smali_block: SmaliMethodBlock | None = None,
    tmp_path: Path | None = None,
) -> ValidationResult:
    """Validate that a candidate method repair respects scope and anti-cheating rules.

    Rejects:
    - Out-of-scope edits (changing code outside the target method span)
    - Removed methods or altered method signature
    - Emptying/stubbing a non-empty method body (e.g. `return null;`, `return 0;`, `TODO`)
    - Newly introduced unconditional exceptions (`throw new UnsupportedOperationException(...)`)

    Flags for review (warning):
    - Dropped non-constructor method invocations compared to aligned Smali
    """
    reasons: list[str] = []
    warnings: list[str] = []

    # 1. Scope check: prefix and suffix outside target method byte span must be unchanged
    orig_bytes = original_file_text.encode("utf-8")
    patched_bytes = patched_file_text.encode("utf-8")
    prefix = orig_bytes[: target_method.start_byte]
    suffix = orig_bytes[target_method.end_byte :]

    if not patched_bytes.startswith(prefix) or not patched_bytes.endswith(suffix):
        reasons.append("out_of_scope_edit: changes detected outside target method span")
        return ValidationResult(accepted=False, reasons=reasons, warnings=warnings)

    new_method_bytes = patched_bytes[len(prefix) : len(patched_bytes) - len(suffix)]
    new_method_src = new_method_bytes.decode("utf-8", errors="replace").strip()

    if not new_method_src:
        reasons.append("removed_method: target method was deleted")
        return ValidationResult(accepted=False, reasons=reasons, warnings=warnings)

    # 2. Parse patched file with Tree-sitter to confirm method still exists with same signature
    patched_summary = parse_java_source(patched_bytes, target_method.file_path)
    matching = [m for m in patched_summary.methods
                if m.start_byte == target_method.start_byte
                and m.end_byte == len(patched_bytes) - len(suffix)
                and m.class_fqn == target_method.class_fqn
                and m.name == target_method.name
                and m.param_types == target_method.param_types
                and m.return_type == target_method.return_type]
    old_header, orig_body = _method_parts(target_method.source_text)
    new_header, new_body = _method_parts(new_method_src)
    if not matching or old_header != new_header:
        return ValidationResult(False, ["signature_changed_or_removed"])
    patched_invocations = set(matching[0].invoked_methods)

    # An empty replacement can leave an otherwise valid method with a hollow
    # API-level branch. Comments and braces in literals are not Java statements.
    def empty_blocks(body):
        stripped = _JAVA_LITERAL_OR_COMMENT.sub("literal", body)
        return len(re.findall(r"\{\s*\}", stripped))
    if empty_blocks(new_body) > empty_blocks(orig_body):
        reasons.append("new_empty_block")

    # 3. Reject emptied method body if original had statements
    if orig_body and not new_body:
        reasons.append("stubbed_empty_body: non-empty method body was emptied")

    # 4. Reject placeholder / stub returns when original body wasn't already that trivial stub
    new_stmts = [s.strip() for s in new_body.split(";") if s.strip()]
    orig_stmts = [s.strip() for s in orig_body.split(";") if s.strip()]
    if new_body != orig_body and re.fullmatch(
        r'return\s+(?:true|false|null|[-+]?\d+(?:\.\d+)?[fFdDlL]?|"(?:[^"\\]|\\.)*")\s*;', new_body
    ):
        reasons.append("placeholder_stub: constant replacement")
    if len(new_stmts) == 1 and len(orig_stmts) > 1:
        for pat in _PLACEHOLDER_PATTERNS:
            if pat.search(new_body):
                reasons.append(f"placeholder_stub: replaced multi-statement body with trivial stub ({new_body})")
                break
    elif "UnsupportedOperationException" in new_body and "UnsupportedOperationException" not in orig_body:
        reasons.append("unconditional_exception: introduced UnsupportedOperationException")
    elif "TODO" in new_method_src and "TODO" not in target_method.source_text:
        reasons.append("placeholder_todo: introduced TODO stub")

    # 5. Reject newly introduced unconditional throw as the sole body statement
    if (
        len(new_stmts) == 1
        and _UNCONDITIONAL_THROW_RE.search(new_body)
        and not _UNCONDITIONAL_THROW_RE.search(orig_body)
    ):
        reasons.append("unconditional_throw: replaced method body with unconditional throw")

    # 6. Flag dropped invoke-* calls compared to Smali ground truth
    if smali_block is not None:
        smali_calls = _smali_invoked_method_names(smali_block)
        dropped = sorted(c for c in smali_calls if c not in patched_invocations)
        if dropped:
            warnings.append(f"dropped_smali_calls: {', '.join(dropped)}")

    return ValidationResult(
        accepted=len(reasons) == 0,
        reasons=reasons,
        warnings=warnings,
    )
