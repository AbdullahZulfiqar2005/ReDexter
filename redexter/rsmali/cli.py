"""Shared CLI for the installed command and the dependency-free entry point."""
import argparse
from collections import Counter
from difflib import unified_diff
import json
from pathlib import Path
import sys

from .archives import pack, unpack
from .audit import audit
from .context import apply_context, context_plan
from .discovery import discover, reviewed_plan
from .edits import compile_view
from .editor import editor
from .experiment import run_experiment
from .model import Invalid, digest
from .observations import observe
from .parser import parse, SHAPES
from .partial import literals
from .preview import comparison
from .project import Project, create, _file
from .references import PATTERNS
from .switches import SWITCHES

from .tree import Tree, create_tree, inventory
from .view import render, rows
from .projection import metrics

SUPPORTED = set(SHAPES) | set(PATTERNS) | SWITCHES | {"invoke-super"}


def coverage(doc):
    counts = Counter(ins.op for m in doc.methods for ins in m.code if ins.op != "label")
    return {"projection": metrics(doc, rows(doc)), "methods": len(doc.methods), "readable": sum(not m.reason for m in doc.methods),
            "partial_strings": {m.identity: len(sites) for m in doc.methods
                                if (sites := literals(doc, m))},
            "blocked": {m.identity: m.reason for m in doc.methods if m.reason},
            "recognized_instructions": sum(counts.values()),
            "forms_seen": len(counts), "forms_supported": len(SUPPORTED),
            "occurrences_in_readable_methods": {op: counts[op] for op in sorted(SUPPORTED)}}


def _diff(doc, result, name):
    sys.stdout.writelines(unified_diff(doc.source.decode().splitlines(True),
                                       result.decode().splitlines(True),
                                       "original/" + name, "export/" + name, n=1))


def _summary(project, result, patches):
    source = project.doc.source
    return {"source_sha256": digest(source), "export_sha256": digest(result),
            "owner": project.doc.owner, "coverage": coverage(project.doc),
            "changes": [{"start": p.span.start, "end": p.span.end, "line": p.span.line,
                         "before": source[p.span.start:p.span.end].decode(),
                         "after": p.replacement.decode()} for p in patches]}


def workspace(args):
    root = args.path
    if root.is_symlink():
        raise Invalid("unexpected project symlink")
    info = json.loads(_file(root, "project.json").read_bytes())
    tree = Tree(root) if isinstance(info, dict) and info.get("schema") == 2 else None
    action = args.action
    if action == "editor":
        if args.out.resolve().is_relative_to(root.resolve()):
            raise Invalid("save the editor outside the project")
        projects = (tree.select(n) for n in tree.classes) if tree else [Project.load(root)]
        page = editor(projects)
        with args.out.open("x", encoding="utf-8") as output:
            output.write(page)
        print(args.out)
        return
    if action in ("undo", "preview"):
        if not tree and args.file:
            raise Invalid("--file only applies to tree projects")
        project = tree.select(args.file) if tree else Project.load(root)
        if action == "undo":
            backup = project.undo(root if tree else None)
            print(f"View restored. Backup at {backup}" if backup else "Already at baseline")
        else:
            page = comparison(project.doc, parse(project.compile()[0]))
            if args.out.resolve().is_relative_to(root.resolve()):
                raise Invalid("save preview outside the project")
            with args.out.open("x", encoding="utf-8") as output:
                output.write(page)
            print(args.out)
        return

    single = None if tree else Project.load(root)
    if action == "export":
        if args.out.resolve().is_relative_to(root.resolve()):
            raise Invalid("export outside the project")
        count = tree.write(args.out) if tree else len(single.export(args.out))
        print(f"Exported {args.out} with {count} token edits")
        return
    if action == "verify":
        if tree:
            tree.verify(args.export)
        elif (inventory(args.export) != ([], [single.name])
              or (args.export / single.name).read_bytes() != single.compile()[0]):
            raise Invalid("export differs from expected file")
        print("Export inventory and bytes match the current project")
        return

    entries = tree.compiled() if tree else [(single, *single.compile())]
    count = methods = 0
    counts = Counter()
    report = {}
    for project, result, patches in entries:
        count += len(patches)
        methods += len(project.doc.methods)
        if action == "check":
            counts.update(metrics(project.doc, rows(project.doc)))
        if action == "diff" and patches:
            _diff(project.doc, result, project.name)
        if action == "report":
            row = _summary(project, result, patches)
            row["partition"] = tree.classes[project.name]["partition"] if tree else None
            report[project.name] = row
    if action == "check":
        print(f"Valid view, {count} token edits, {counts['verified']}/{methods} readable methods")
        print(f"Additional views: {counts['projected']} projected, {counts['mixed']} mixed, "
              f"{counts['declarations']} declarations, {counts['raw']} raw")
    if action == "report":
        print(json.dumps({"schema": 1, "stage": "text", "token_edits": count,
                          "assembly": "not_run", "device": "not_run", "files": report},
                         indent=2, sort_keys=True))


def run(args):
    action = args.action
    path = args.path
    try:
        if action == "apply-context":
            from .experiment import _unique
            plan = json.loads(args.plan.read_bytes(), object_pairs_hook=_unique)
            print(json.dumps(apply_context(path, plan, args.out), indent=2))
            return 0
        if action in ("discover", "plan-string", "plan-context"):
            if action == "discover":
                data = discover(path, args.literal, args.method, args.partition, args.limit)
            elif action == "plan-context":
                data = context_plan(path, args.literal, args.reviewed, args.to)
            else:
                data = reviewed_plan(path, args.literal, args.reviewed, args.to, args.method, args.partition)
            print(json.dumps(data, indent=2))
            return 0
        if action == "audit":
            print(json.dumps(audit(path, args.source, args.plan), indent=2))
            return 0
        if action in ("pack", "unpack"):
            (pack if action == "pack" else unpack)(path, args.out)
            print(args.out)
            return 0
        if action == "observe-counter":
            observations = observe(path)
            print(json.dumps(observations, indent=2))
            return 0 if observations["passed"] else 1
        if action == "experiment":
            report = run_experiment(path, args.plan, args.out)
            print(f"Control byte-identical. Verified {len(report['changes'])} token edits. "
                  f"Offline evidence at {args.out / 'evidence.json'}")
        elif action == "open":
            print(create_tree(path, args.out) if path.is_dir() else create(path, args.out))
        elif action in ("coverage", "demo"):
            doc = parse(path.read_bytes())
            if action == "coverage":
                print(json.dumps(coverage(doc), indent=2))
            else:
                view = render(doc)
                if compile_view(doc, view) != (doc.source, []):
                    raise Invalid("no-op failed")
                changed = view.replace(b"result = count + 1\n", b"result = count + 2\n", 1)
                changed = changed.replace(b"result = a + b\n", b"result = a - b\n", 1)
                result, patches = compile_view(doc, changed)
                if len(patches) != 2:
                    raise Invalid("expected the Counter fixture")
                print("Byte-identical no-op. Two edits reparsed. In-memory demo only.")
                _diff(doc, result, path.name)
        else:
            workspace(args)
        return 0
    except (OSError, ValueError) as exc:
        print(f"rsmali error: {exc}", file=sys.stderr)
        return 2


def configure(parser):
    sub = parser.add_subparsers(dest="action", required=True)
    apply = sub.add_parser("apply-context", help="Check a reviewed call and export a fresh tree")
    apply.add_argument("path", type=Path)
    apply.add_argument("--plan", type=Path, required=True)
    apply.add_argument("--out", type=Path, required=True)
    apply.set_defaults(func=run)
    for action, help_text in (("plan-context", "Plan a reviewed string argument by call context"),
                              ("discover", "Find literal locations without editing"),
                              ("plan-string", "Print a plan for a reviewed location")):
        cmd = sub.add_parser(action, help=help_text)
        cmd.add_argument("path", type=Path, metavar="SOURCE_DIRECTORY")
        cmd.add_argument("--literal", required=True, help="decoded string value")
        if action != "plan-context":
            cmd.add_argument("--method", help="original owner and full descriptor for ranking")
            cmd.add_argument("--partition", help="preferred Smali directory for ranking")
        if action == "discover":
            cmd.add_argument("--limit", type=int, default=50)
        else:
            cmd.add_argument("--reviewed", required=True, help="full reviewed candidate ID")
            cmd.add_argument("--to", required=True)
        cmd.set_defaults(func=run)
    checker = sub.add_parser("audit", help="Recheck a bundle against independent inputs")
    checker.add_argument("path", type=Path, metavar="EXPERIMENT")
    checker.add_argument("--source", type=Path, required=True)
    checker.add_argument("--plan", type=Path, required=True)
    checker.set_defaults(func=run)
    for action in ("pack", "unpack"):
        archive = sub.add_parser(action)
        archive.add_argument("path", type=Path)
        archive.add_argument("--out", type=Path, required=True)
        archive.set_defaults(func=run)
    oracle = sub.add_parser("observe-counter", help="Evaluate a paired Counter fixture in Python")
    oracle.add_argument("path", type=Path, metavar="EXPERIMENT")
    oracle.set_defaults(func=run)
    experiment = sub.add_parser("experiment", help="Run paired offline controls and edits")
    experiment.add_argument("path", type=Path, metavar="SOURCE_DIRECTORY")
    experiment.add_argument("--plan", type=Path, required=True)
    experiment.add_argument("--out", type=Path, required=True)
    experiment.set_defaults(func=run)
    for action in ("open", "check", "diff", "preview", "editor", "export", "undo", "report", "verify", "coverage", "demo"):
        command = sub.add_parser(action)
        if action == "demo":
            command.add_argument("path", nargs="?", type=Path,
                                 default=Path("fixtures/rsmali/Counter.smali"))
        else:
            command.add_argument("path", type=Path, metavar=(
                "SOURCE" if action in ("open", "coverage") else "PROJECT"))
        if action in ("open", "export", "preview", "editor"):
            command.add_argument("--out", type=Path, required=True)
        if action in ("preview", "undo"):
            command.add_argument("--file", help="relative .smali path in a directory project")
        if action == "verify":
            command.add_argument("export", type=Path)
        command.set_defaults(func=run)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="rsmali")
    configure(parser)
    return run(parser.parse_args(argv))
