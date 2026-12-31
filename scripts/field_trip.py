"""Prepare a checked edit against the owned Field Trip source or its disassembly."""
import json
from pathlib import Path
import sys

from redexter.rsmali.experiment import run_experiment
from redexter.rsmali.model import digest
from redexter.rsmali.parser import parse
from redexter.rsmali.view import rows

TARGETS = [
    ("title", 'result = "Trail #1: "', 'result = "Ridge #2: "'),
    ("score", "temp1 = 3", "temp1 = 4"),
    ("bonus", "result = count + 2", "result = count + 5"),
]


def prepare(root, dest):
    name = "smali/demo/Trip.smali"
    doc = parse((root / name).read_bytes())
    edits = []
    for method, before, after in TARGETS:
        matches = [(i, row) for i, row in enumerate(rows(doc), 1)
                   if row.method.startswith("Ldemo/Trip;->" + method + "(")
                   and row.text.strip() == before]
        if len(matches) != 1:
            raise ValueError(f"expected one {method} match in {name}")
        line, row = matches[0]
        edits.append(dict(file=name, method=row.method, source_sha256=digest(doc.source),
                          line=line, before=row.text, after="    " + after))
    plan = dest.with_suffix(".json")
    with plan.open("x") as handle:
        json.dump(dict(schema=1, edits=edits), handle, indent=2)
    return run_experiment(root, plan, dest)


if __name__ == "__main__":
    print(prepare(Path(sys.argv[1]), Path(sys.argv[2]))["changes"])
