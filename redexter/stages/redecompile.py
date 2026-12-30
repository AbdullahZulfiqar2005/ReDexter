"""Retry difficult Java methods with a different JADX control-flow reconstruction."""
from collections import defaultdict
import re
import subprocess

from redexter.analysis.java_parser import _make_parser, parse_java_file
from redexter.repair.validator import validate_candidate_patch


def alternate_sources(apk, tc, job, actions):
    """Produce evidence only. Never replace the project or its build inputs."""
    destination = job / "alternate"
    flags = ["--no-res", "--no-inline-methods", "--no-inline-kotlin-lambda",
             "--no-replace-consts", "--no-finally", "-j", "2"]
    actions.append(dict(rule="alternate_jadx", flags=flags))
    try:
        with (job / "alternate-jadx.log").open("w") as log:
            run = subprocess.run([tc.jadx_bin, *flags, "-ds", str(destination), str(apk)],
                                 stdout=log, stderr=subprocess.STDOUT, timeout=600, env=tc.build_env(),
                                 cwd=job)
        actions[-1]["exit_code"] = run.returncode
    except (OSError, subprocess.TimeoutExpired) as exc:
        actions[-1]["error"] = str(exc)
        return None
    return destination if destination.is_dir() else None


def _signature(method):
    return method.class_fqn, method.name, tuple(method.param_types), method.return_type


def alternate_edits(project, diagnostics, alternate):
    root = (project / "app/src/main/java").resolve()
    by_file = defaultdict(set)
    for diagnostic in diagnostics:
        path = (project / diagnostic.file).resolve()
        if path.is_relative_to(root) and path.is_file():
            by_file[path].add(diagnostic.line)
    for path, rows in by_file.items():
        candidate = alternate / path.relative_to(root)
        if not candidate.is_file() or not candidate.resolve().is_relative_to(alternate.resolve()):
            continue
        original = path.read_bytes()
        updated = original
        index = defaultdict(list)
        for method in parse_java_file(candidate).methods:
            index[_signature(method)].append(method)
        for old in reversed(parse_java_file(path).methods):
            if not any(old.start_line <= line <= old.end_line for line in rows):
                continue
            matches = index[_signature(old)]
            if len(matches) != 1:
                continue
            new = matches[0]
            body = new.source_text
            if body == old.source_text or re.search(r"Method not decompiled|UnsupportedOperationException|\?\?", body):
                continue
            if set(old.invoked_methods) - set(new.invoked_methods):
                continue
            # Validate each replacement in isolation against the original byte range.
            trial = original[:old.start_byte] + body.encode() + original[old.end_byte:]
            if not validate_candidate_patch(original.decode(), trial.decode(), old).accepted:
                continue
            parsed = _make_parser().parse(b"class Check {\n" + body.encode() + b"\n}")
            if not parsed.root_node.has_error:
                updated = updated[:old.start_byte] + body.encode() + updated[old.end_byte:]
        if original != updated:
            yield path, updated.decode()
