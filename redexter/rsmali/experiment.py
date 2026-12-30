"""Reproducible offline control/edit experiment for an owned fixture directory."""
from __future__ import annotations

from difflib import unified_diff
import json
from pathlib import Path

from .model import Invalid, digest
from .parser import parse
from .preview import comparison
from .project import _json
from .tree import Tree, create_tree, inventory, staging
from .view import rows


def _unique(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise Invalid(f"duplicate plan key {key}")
        data[key] = value
    return data


def _load(plan):
    data = json.loads(plan.read_bytes(), object_pairs_hook=_unique)
    if (not isinstance(data, dict) or set(data) != {"schema", "edits"}
            or type(data["schema"]) is not int or data["schema"] != 1
            or not isinstance(data["edits"], list) or not data["edits"]):
        raise Invalid("expected a schema 1 plan with edits")
    grouped = {}
    for item in data["edits"]:
        keys = {"file", "source_sha256", "method", "line", "before", "after"}
        if (not isinstance(item, dict) or set(item) != keys
                or type(item["line"]) is not int or item["line"] < 1
                or any(not isinstance(item[k], str) for k in keys - {"line"})):
            raise Invalid("invalid edit fields")
        if item["before"] == item["after"] or any(c in item["after"] for c in "\r\n"):
            raise Invalid("expected a single changed line")
        entries = grouped.setdefault(item["file"], {})
        if item["line"] in entries:
            raise Invalid("duplicate edit line")
        entries[item["line"]] = item
    return data, grouped


def _apply(project, edits):
    baseline = list(rows(project.doc))
    lines = [row.text for row in baseline]
    checksum = digest(project.doc.source)
    for number, edit in edits.items():
        i = number - 1
        if (i >= len(lines) or edit["source_sha256"] != checksum
                or baseline[i].method != edit["method"] or lines[i] != edit["before"]):
            raise Invalid(f"{project.name} line {number} stale plan precondition")
        if edit["after"].removesuffix(";") == lines[i]:
            raise Invalid("format-only edits do not count")
        lines[i] = edit["after"]
    project.view.write_bytes(("\n".join(lines) + "\n").encode())
    return project.compile()


def _files(root):
    folders, names = inventory(root)
    return {"directories": folders, "hashes": {
        name: digest((root / name).read_bytes()) for name in names}}


def run_experiment(source: Path, plan: Path, out: Path):
    specification, grouped = _load(plan)
    with staging(source, out) as temp:
        project = temp / "project"
        create_tree(source, project)
        tree = Tree(project)
        baseline = temp / "control"
        edited = temp / "edited"
        if tree.write(baseline):
            raise Invalid("unexpected control edit")
        tree.verify(baseline)
        original = _files(source)
        if original != _files(baseline):
            raise Invalid("control differs from original input")
        changes = []
        diff = []
        for name in sorted(grouped):
            selected = tree.select(name)
            result, patches = _apply(selected, grouped[name])
            before = selected.doc.source
            for patch in patches:
                span = patch.span
                changes.append({"file": name, "source_line": span.line, "start": span.start,
                                "end": span.end, "before": before[span.start:span.end].decode(),
                                "after": patch.replacement.decode()})
            diff.extend(unified_diff(before.decode().splitlines(True),
                                     result.decode().splitlines(True),
                                     "control/" + name, "edited/" + name, n=1))
            page = temp / "preview" / (name + ".html")
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text(comparison(selected.doc, parse(result)), encoding="utf-8")
        if not changes or tree.write(edited) != len(changes):
            raise Invalid("inconsistent edit count")
        tree.verify(edited)
        actual = _files(edited)
        changed = {k for k, h in original["hashes"].items() if actual["hashes"][k] != h}
        if changed != set(grouped):
            raise Invalid("changed files differ from plan")
        if _files(source) != original:
            raise Invalid("input changed during experiment")
        report = {"schema": 1, "engine": "rsmali", "control": "byte_identical",
                  "edited": "verified", "assembly": "not_run", "device": "not_run",
                  "plan_sha256": digest(_json(specification)), "changes": changes,
                  "source_inventory": original, "edited_inventory": actual}
        (temp / "plan.json").write_bytes(_json(specification))
        (temp / "evidence.json").write_bytes(_json(report))
        (temp / "changes.diff").write_bytes("".join(diff).encode())
    return report
