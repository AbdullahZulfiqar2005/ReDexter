"""Parse javac compiler diagnostics and cluster cascading errors."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path


# Standard javac error line: /path/to/Foo.java:42: error: cannot find symbol
_ERROR_RE = re.compile(
    r"^(?P<file>.+?\.java):(?P<line>\d+):\s*(?P<severity>error|warning):\s*(?P<message>.+)$"
)
_SYMBOL_RE = re.compile(r"^\s*symbol:\s*(?P<symbol>.+)$")
_LOCATION_RE = re.compile(r"^\s*location:\s*(?P<location>.+)$")


@dataclass(frozen=True)
class JavacDiagnostic:
    file: str
    line: int
    severity: str
    message: str
    symbol: str = ""
    location: str = ""
    raw_block: str = ""

    @property
    def is_declaration_or_type_error(self) -> bool:
        low = self.message.lower()
        return any(
            kw in low
            for kw in (
                "cannot find symbol",
                "incompatible types",
                "does not exist",
                "cannot be applied to given types",
                "no suitable method found",
                "method does not override",
                "missing return statement",
                "unreported exception",
                "variable ",
            )
        )


@dataclass
class ErrorCluster:
    root_file: str
    diagnostics: list[JavacDiagnostic] = field(default_factory=list)
    missing_symbols: list[str] = field(default_factory=list)


def parse_javac_output(output: str) -> list[JavacDiagnostic]:
    """Extract structured javac error diagnostics from Gradle/javac output."""
    lines = output.splitlines()
    diagnostics: list[JavacDiagnostic] = []
    i = 0
    while i < len(lines):
        m = _ERROR_RE.match(lines[i].strip())
        if not m:
            i += 1
            continue
        file_path = m.group("file").strip()
        line_no = int(m.group("line"))
        severity = m.group("severity")
        message = m.group("message").strip()
        symbol = ""
        location = ""
        block_lines = [lines[i]]

        j = i + 1
        while j < len(lines) and j < i + 8:
            nxt = lines[j]
            if _ERROR_RE.match(nxt.strip()) or nxt.strip().startswith("Note:") or re.match(r"^\d+ errors?$", nxt.strip()):
                break
            sm = _SYMBOL_RE.match(nxt)
            if sm:
                symbol = sm.group("symbol").strip()
            lm = _LOCATION_RE.match(nxt)
            if lm:
                location = lm.group("location").strip()
            block_lines.append(nxt)
            j += 1

        if severity == "error":
            diagnostics.append(
                JavacDiagnostic(
                    file=file_path,
                    line=line_no,
                    severity=severity,
                    message=message,
                    symbol=symbol,
                    location=location,
                    raw_block="\n".join(block_lines),
                )
            )
        i = j
    return diagnostics


def cluster_and_rank_diagnostics(
    diagnostics: list[JavacDiagnostic],
    dependency_graph: dict[str, set[str]] | None = None,
) -> list[ErrorCluster]:
    """Group diagnostics by file and rank root-cause / leaf files first.

    A file with fewer unresolved dependencies on other failing files is ranked earlier,
    and declaration/type errors are prioritized before caller-side cascades.
    """
    by_file: dict[str, list[JavacDiagnostic]] = defaultdict(list)
    for d in diagnostics:
        by_file[d.file].append(d)

    failing_files = set(by_file.keys())
    dep_graph = dependency_graph or {}

    def sort_key(f: str) -> tuple[int, int, int, str]:
        # Count how many OTHER failing files this file depends on (0 = leaf / root cause)
        deps_in_failing = len(dep_graph.get(f, set()) & failing_files - {f})
        diags = by_file[f]
        has_decl_err = 0 if any(d.is_declaration_or_type_error for d in diags) else 1
        earliest_line = min(d.line for d in diags)
        return (deps_in_failing, has_decl_err, earliest_line, Path(f).name)

    clusters: list[ErrorCluster] = []
    for f in sorted(failing_files, key=sort_key):
        diags = sorted(by_file[f], key=lambda d: d.line)
        symbols = sorted({d.symbol for d in diags if d.symbol})
        clusters.append(ErrorCluster(root_file=f, diagnostics=diags, missing_symbols=symbols))
    return clusters
