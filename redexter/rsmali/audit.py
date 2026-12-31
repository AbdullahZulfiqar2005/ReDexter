"""Audit a paired experiment against an independently supplied input and plan."""
from difflib import unified_diff
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .experiment import _load
from .model import Invalid, digest
from .parser import parse
from .preview import comparison
from .project import _file, _json
from .tree import Tree, create_tree, inventory
from .view import rows


def _snapshot(root):
    folders, names = inventory(root)
    return {"directories": folders, "hashes": {
        name: digest((root / name).read_bytes()) for name in names}}


def audit(bundle: Path, source: Path, trusted_plan: Path):
    """Reconstruct the allowed outputs. Never use bundled paths as authority."""
    inventory(bundle)
    plan, requests = _load(trusted_plan)
    raw = _file(bundle, "evidence.json").read_bytes()
    report = json.loads(raw)
    if not isinstance(report, dict) or not isinstance(report.get("changes"), list):
        raise Invalid("invalid evidence schema")
    original = _snapshot(source)
    if original != _snapshot(bundle / "control"):
        raise Invalid("control does not match source")
    changes = []
    diff = []
    with TemporaryDirectory() as temp:
        expected = Path(temp)
        project = expected / "project"
        create_tree(source, project)
        tree = Tree(project)
        tree.write(expected / "control")
        for name in sorted(requests):
            selected = tree.select(name)
            before = selected.doc.source
            lines = list(rows(selected.doc))
            texts = [r.text for r in lines]
            for number, entry in requests[name].items():
                i = number - 1
                if (i >= len(lines) or lines[i].method != entry["method"] or
                        texts[i] != entry["before"] or digest(before) != entry["source_sha256"] or
                        entry["after"].removesuffix(";") == texts[i]):
                    raise Invalid(f"stale plan for {name}")
                texts[i] = entry["after"]
            selected.view.write_bytes(("\n".join(texts) + "\n").encode())
            after, patches = selected.compile()
            # Separately replay the recorded byte replacements against the input.
            cursor = 0
            rebuilt = bytearray()
            for patch in patches:
                if len(changes) >= len(report["changes"]):
                    raise Invalid("missing change record")
                record = report["changes"][len(changes)]
                a, b = patch.span.start, patch.span.end
                change = dict(file=name, source_line=before.count(b"\n", 0, a) + 1,
                              start=a, end=b, before=before[a:b].decode(),
                              after=patch.replacement.decode())
                if _json(change) != _json(record) or not cursor <= a < b <= len(before):
                    raise Invalid("unexpected patch record")
                rebuilt.extend(before[cursor:a] + record["after"].encode())
                changes.append(change)
                cursor = b
            rebuilt.extend(before[cursor:])
            if rebuilt != after or (bundle / "edited" / name).read_bytes() != after:
                raise Invalid(f"unexpected edited bytes in {name}")
            diff.extend(unified_diff(before.decode().splitlines(True), after.decode().splitlines(True),
                                     "control/" + name, "edited/" + name, n=1))
            page = expected / "preview" / (name + ".html")
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_bytes(comparison(selected.doc, parse(after)).encode())
        tree.write(expected / "edited")
        computed = dict(schema=1, engine="rsmali", control="byte_identical", edited="verified",
                        assembly="not_run", device="not_run", plan_sha256=digest(_json(plan)),
                        changes=changes, source_inventory=original,
                        edited_inventory=_snapshot(expected / "edited"))
        (expected / "evidence.json").write_bytes(_json(computed))
        (expected / "changes.diff").write_bytes("".join(diff).encode())
        (expected / "plan.json").write_bytes(_json(plan))
        actual = _snapshot(bundle)
        wanted = _snapshot(expected)
        if actual != wanted:
            names = set(actual["hashes"]) | set(wanted["hashes"])
            drift = sorted(n for n in names if actual["hashes"].get(n) != wanted["hashes"].get(n))
            raise Invalid("bundle differs at " + (drift[0] if drift else "directory inventory"))
    return {"status": "passed", "files_checked": len(actual["hashes"]),
            "token_edits": len(changes), "evidence_sha256": digest(raw)}
