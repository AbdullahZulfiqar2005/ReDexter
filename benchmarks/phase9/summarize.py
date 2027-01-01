"""Reconcile private direct rebuilds with both saved DEX inventories."""
import argparse
from collections import Counter
import json
from pathlib import Path

from benchmarks.colab.inputs import unique
from benchmarks.phase8.trial import score
from .compare import PIN


def summarize(original, trial):
    expected, rows = original["apps"], trial["apps"]
    if rows.keys() - expected.keys():
        raise ValueError("unexpected application")
    stats, details = Counter(), Counter()
    for name, app in expected.items():
        row = rows.get(name)
        if row is None:
            stats["not_run"] += 1
            continue
        if "error" in row:
            stats["error"] += 1
            continue
        arms = app["variants"]
        if not row["dex"] or not row["dex"] == arms["smali"]["dex"] == arms["noop"]["dex"]:
            stats["unmatched_dex"] += 1
            continue
        stats["matched_dex"] += 1
        delta = Counter(row["differences"])
        if any(type(v) is not int or v < 0 for v in delta.values()):
            raise ValueError("invalid counts")
        details.update(delta)
        changed = bool(sum(delta.values()))
        if any(arms[k]["redecode"] != ("failed" if changed else "passed") for k in ("smali", "noop")):
            stats["inconsistent_strict"] += 1
        if not changed:
            stats["identical"] += 1
        elif (delta["files"] and sum(delta[k] for k in ("removed_null", "removed_false", "removed_0x0"))
              >= delta["files"] and not any(v for k, v in delta.items()
                  if k not in {"files", "removed_null", "removed_false", "removed_0x0"})):
            stats["only_field_initializers_removed"] += 1
        else:
            stats["other_differences"] += 1
    return dict(enrolled=len(expected), apps=dict(stats), changes=dict(details),
                same_tools=original["tools"] == trial["toolchain"])


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("comparison", type=Path)
    args = parser.parse_args()
    original = read(args.baseline / "report.json")
    score(args.baseline / "manifest.json", original, PIN)
    print(json.dumps(summarize(original, read(args.comparison)), indent=2, sort_keys=True))
