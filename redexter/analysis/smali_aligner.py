"""Smali indexer and exact Java-to-Smali method descriptor alignment."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from redexter.analysis.java_parser import JavaMethodInfo


_CLASS_RE = re.compile(r"^\.class\s+.*?(L[^;\s]+;)\s*$")
_METHOD_START_RE = re.compile(
    r"^\.method\s+.*?(?P<name><init>|<clinit>|[^\s(]+)\((?P<params>[^)]*)\)(?P<ret>\S+)\s*$"
)
_INVOKE_RE = re.compile(
    r"^\s*invoke-(?:virtual|direct|static|interface|super)(?:/range)?\s+\{[^}]*\},\s*(?P<target>\S+->\S+)"
)

PRIMITIVE_TO_SMALI: dict[str, str] = {
    "void": "V",
    "boolean": "Z",
    "byte": "B",
    "short": "S",
    "char": "C",
    "int": "I",
    "long": "J",
    "float": "F",
    "double": "D",
}

JAVA_LANG_TYPES: set[str] = {
    "Object",
    "String",
    "CharSequence",
    "Integer",
    "Long",
    "Double",
    "Float",
    "Boolean",
    "Byte",
    "Short",
    "Character",
    "Number",
    "Throwable",
    "Exception",
    "RuntimeException",
    "Error",
    "Class",
    "System",
    "Math",
    "Runnable",
    "Thread",
    "StringBuilder",
    "StringBuffer",
    "Comparable",
    "Iterable",
    "Void",
}


@dataclass
class SmaliMethodBlock:
    class_descriptor: str   # e.g. Lcom/redexter/counter/CounterState;
    name: str               # e.g. increment or <init>
    params_desc: str        # e.g. I or II or Ljava/lang/String;I
    return_desc: str        # e.g. I or V
    smali_file: Path
    body: str
    invocations: list[str] = field(default_factory=list)

    @property
    def method_descriptor(self) -> str:
        return f"{self.name}({self.params_desc}){self.return_desc}"

    @property
    def full_signature(self) -> str:
        return f"{self.class_descriptor}->{self.method_descriptor}"


@dataclass
class AlignmentResult:
    status: str  # "matched" | "unresolved_class" | "unresolved_method" | "ambiguous"
    java_method: JavaMethodInfo
    expected_descriptor: str
    smali_block: SmaliMethodBlock | None = None
    candidates: list[SmaliMethodBlock] = field(default_factory=list)
    reason: str = ""


def parse_smali_param_list(params_desc: str) -> list[str]:
    """Split a Dalvik parameter descriptor string into individual type descriptors."""
    tokens: list[str] = []
    i = 0
    n = len(params_desc)
    while i < n:
        arr = ""
        while i < n and params_desc[i] == "[":
            arr += "["
            i += 1
        if i >= n:
            break
        if params_desc[i] == "L":
            end = params_desc.find(";", i)
            if end == -1:
                break
            tokens.append(arr + params_desc[i : end + 1])
            i = end + 1
        else:
            tokens.append(arr + params_desc[i])
            i += 1
    return tokens


_JADX_PKG_PREFIX_RE = re.compile(r"^p\d{3}(?=[A-Za-z_])")


def _strip_jadx_pkg_prefix(fqn_or_path: str) -> str:
    """Undo JADX's pNNN package rename prefix (e.g. 'p000a.w' -> 'a.w', 'p018g/F' -> 'g/F')."""
    sep = "/" if "/" in fqn_or_path else "."
    parts = fqn_or_path.removeprefix("defpackage" + sep).split(sep)
    if parts:
        parts[0] = _JADX_PKG_PREFIX_RE.sub("", parts[0])
    return sep.join(parts)


def java_type_to_smali(java_type: str, imports: list[str], package: str) -> str:
    """Convert a Java type string (e.g. 'int[]', 'String', 'Bundle') to a Smali descriptor.

    If an unqualified non-primitive type is not resolved via explicit imports or java.lang,
    returns a wildcard suffix token `*/SimpleName;` so the aligner can check exact vs ambiguous matches.
    """
    t = java_type.strip()
    arr_prefix = ""
    while t.endswith("[]"):
        arr_prefix += "["
        t = t[:-2].strip()

    if t in PRIMITIVE_TO_SMALI:
        return arr_prefix + PRIMITIVE_TO_SMALI[t]

    # Java uses Map.Entry where a class descriptor uses Map$Entry.
    def class_path(value):
        parts = value.split(".")
        first = next((i for i, part in enumerate(parts) if part[:1].isupper()), len(parts)-1)
        return _strip_jadx_pkg_prefix("/".join(parts[:first] + ["$".join(parts[first:])]))

    if "." in t:
        owner, _, nested = t.partition(".")
        if owner[:1].isupper():
            outer = next((i for i in imports if i.endswith("." + owner)), None)
            t = (outer or ".".join(filter(None, [package, owner]))) + "." + nested
        return arr_prefix + "L" + class_path(t) + ";"

    # Check explicit imports (import foo.bar.Baz)
    for imp in imports:
        if not imp.endswith(".*") and imp.rsplit(".", 1)[-1] == t:
            return arr_prefix + "L" + class_path(imp) + ";"

    # Check java.lang.*
    if t in JAVA_LANG_TYPES:
        return arr_prefix + f"Ljava/lang/{t};"

    # Unresolved simple name (could be same-package or wildcard import)
    return arr_prefix + f"L*/{t};"


def _descriptor_matches(expected: str, actual: str, same_pkg_prefix: str) -> bool:
    if expected == actual:
        return True
    # Handle unresolved simple-name pattern: [[L*/SimpleName;
    exp_arr = len(expected) - len(expected.lstrip("["))
    act_arr = len(actual) - len(actual.lstrip("["))
    if exp_arr != act_arr:
        return False
    exp_core = expected[exp_arr:]
    act_core = actual[act_arr:]
    if exp_core.startswith("L*/") and exp_core.endswith(";"):
        simple = exp_core[3:-1]
        # Match same package (Lcom/pkg/Simple;) or nested (Lcom/pkg/Outer$Simple;) or any package ending /Simple;
        if act_core.endswith(f"/{simple};") or act_core.endswith(f"${simple};") or act_core == f"L{simple};":
            return True
    return False


class SmaliIndex:
    """Index of all classes and methods across all smali* directories of an apktool decode."""

    def __init__(self) -> None:
        self.by_class: dict[str, list[SmaliMethodBlock]] = {}
        self.by_full_sig: dict[str, SmaliMethodBlock] = {}
        self.class_files: dict[str, Path] = {}

    @classmethod
    def from_decoded_dir(cls, decoded_dir: Path) -> "SmaliIndex":
        idx = cls()
        smali_dirs = sorted(p for p in decoded_dir.iterdir() if p.is_dir() and p.name.startswith("smali"))
        for sdir in smali_dirs:
            for smali_file in sdir.rglob("*.smali"):
                idx._index_file(smali_file)
        return idx

    def _index_file(self, smali_file: Path) -> None:
        lines = smali_file.read_text(encoding="utf-8", errors="replace").splitlines()
        class_desc = ""
        i = 0
        while i < len(lines):
            ln = lines[i]
            if not class_desc:
                cm = _CLASS_RE.match(ln)
                if cm:
                    class_desc = cm.group(1)
                    self.class_files[class_desc] = smali_file
                    i += 1
                    continue
            mm = _METHOD_START_RE.match(ln)
            if mm and class_desc:
                name = mm.group("name")
                params_desc = mm.group("params")
                ret_desc = mm.group("ret")
                body_lines = [ln]
                invocations: list[str] = []
                i += 1
                while i < len(lines):
                    cur = lines[i]
                    body_lines.append(cur)
                    im = _INVOKE_RE.match(cur)
                    if im:
                        invocations.append(im.group("target"))
                    if cur.strip() == ".end method":
                        break
                    i += 1
                block = SmaliMethodBlock(
                    class_descriptor=class_desc,
                    name=name,
                    params_desc=params_desc,
                    return_desc=ret_desc,
                    smali_file=smali_file,
                    body="\n".join(body_lines),
                    invocations=invocations,
                )
                self.by_class.setdefault(class_desc, []).append(block)
                self.by_full_sig[block.full_signature] = block
            i += 1

    def align(self, java_method: JavaMethodInfo) -> AlignmentResult:
        """Align a JavaMethodInfo to its exact SmaliMethodBlock.

        Never selects a method by name alone: verifies owner class, method name,
        parameter count, parameter descriptors, and return descriptor.
        Marks ambiguous or missing matches as unresolved.
        """
        owner = java_method.original_owner or java_method.class_fqn
        name = java_method.original_name or java_method.name
        class_desc = "L" + owner.replace(".", "/") + ";"
        expected_params = [
            java_type_to_smali(pt, java_method.imports, java_method.package)
            for pt in java_method.param_types
        ]
        expected_ret = java_type_to_smali(java_method.return_type, java_method.imports, java_method.package)
        expected_desc = f"{name}({''.join(expected_params)}){expected_ret}"

        class_methods = self.by_class.get(class_desc)
        if not class_methods:
            # Handle JADX's pNNN renamed top-level packages (e.g. Lp000a/w; -> La/w;)
            alt_desc = "L" + _strip_jadx_pkg_prefix(owner.replace(".", "/")) + ";"
            if alt_desc != class_desc and alt_desc in self.by_class:
                class_desc = alt_desc
                class_methods = self.by_class[alt_desc]
        if not class_methods:
            return AlignmentResult(
                status="unresolved_class",
                java_method=java_method,
                expected_descriptor=f"{class_desc}->{expected_desc}",
                reason=f"Class {class_desc} not found in decoded smali*",
            )

        # Exact match first
        exact_sig = f"{class_desc}->{expected_desc}"
        if exact_sig in self.by_full_sig:
            exact = [b for b in class_methods if b.full_signature == exact_sig]
            if len(exact) > 1:
                return AlignmentResult("ambiguous", java_method, exact_sig, candidates=exact,
                                       reason=f"Duplicate Smali signature {exact_sig}")
            return AlignmentResult(
                status="matched",
                java_method=java_method,
                expected_descriptor=exact_sig,
                smali_block=self.by_full_sig[exact_sig],
            )

        # Descriptor match with simple-name wildcard resolution (only if unique!)
        pkg_prefix = "L" + java_method.package.replace(".", "/") + "/" if java_method.package else "L"
        matches: list[SmaliMethodBlock] = []
        for blk in class_methods:
            if blk.name != name:
                continue
            actual_params = parse_smali_param_list(blk.params_desc)
            if len(actual_params) != len(expected_params):
                continue
            if not _descriptor_matches(expected_ret, blk.return_desc, pkg_prefix):
                continue
            if all(
                _descriptor_matches(ep, ap, pkg_prefix)
                for ep, ap in zip(expected_params, actual_params)
            ):
                matches.append(blk)

        if len(matches) == 1:
            return AlignmentResult(
                status="matched",
                java_method=java_method,
                expected_descriptor=matches[0].full_signature,
                smali_block=matches[0],
            )
        if len(matches) > 1:
            return AlignmentResult(
                status="ambiguous",
                java_method=java_method,
                expected_descriptor=exact_sig,
                candidates=matches,
                reason=f"Ambiguous overload: {len(matches)} Smali methods match {exact_sig}",
            )
        return AlignmentResult(
            status="unresolved_method",
            java_method=java_method,
            expected_descriptor=exact_sig,
            reason=f"No Smali method matches {exact_sig} in {class_desc}",
        )
