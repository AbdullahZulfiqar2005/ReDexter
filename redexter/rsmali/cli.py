"""Shared CLI for the installed command and the dependency-free entry point."""
import argparse
from collections import Counter
from difflib import unified_diff
import json
from pathlib import Path
import sys

from .edits import compile_view
from .model import Invalid
from .parser import parse, SHAPES
from .preview import comparison
from .project import Project, create
from .view import render


def coverage(doc):
    counts = Counter(ins.op for m in doc.methods for ins in m.code if ins.op != "label")
    return {"methods": len(doc.methods), "readable": sum(not m.reason for m in doc.methods),
            "blocked": {m.identity: m.reason for m in doc.methods if m.reason},
            "recognized_instructions": sum(counts.values()),
            "forms_seen": len(counts), "forms_supported": len(SHAPES),
            "occurrences_in_readable_methods": {op: counts[op] for op in sorted(SHAPES)}}


def _diff(doc, result, name):
    sys.stdout.writelines(unified_diff(doc.source.decode().splitlines(True),
                                       result.decode().splitlines(True),
                                       "original/" + name, "export/" + name, n=1))


def run(args):
    action = args.action
    path = args.path
    try:
        if action == "open":
            print(create(path, args.out))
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
            project = Project.load(path)
            if action == "undo":
                backup = project.undo()
                print(f"View restored. Backup at {backup}" if backup else "Already at baseline")
            elif action == "export":
                patches = project.export(args.out)
                print(f"Exported {args.out / project.name} with {len(patches)} token edits")
            else:
                result, patches = project.compile()
                if action == "preview":
                    page = comparison(project.doc, parse(result))
                    with args.out.open("x", encoding="utf-8") as output:
                        output.write(page)
                    print(args.out)
                elif action == "diff":
                    _diff(project.doc, result, project.name)
                else:
                    report = coverage(project.doc)
                    print(f"Valid view, {len(patches)} token edits, "
                          f"{report['readable']}/{report['methods']} readable methods")
        return 0
    except (OSError, ValueError) as exc:
        print(f"rsmali error: {exc}", file=sys.stderr)
        return 2


def configure(parser):
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("open", "check", "diff", "preview", "export", "undo", "coverage", "demo"):
        command = sub.add_parser(action)
        if action == "demo":
            command.add_argument("path", nargs="?", type=Path,
                                 default=Path("fixtures/rsmali/Counter.smali"))
        else:
            command.add_argument("path", type=Path, metavar=(
                "SOURCE.smali" if action in ("open", "coverage") else "PROJECT"))
        if action in ("open", "export", "preview"):
            command.add_argument("--out", type=Path, required=True)
        command.set_defaults(func=run)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="rsmali")
    configure(parser)
    return run(parser.parse_args(argv))
