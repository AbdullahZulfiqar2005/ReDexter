"""Rank recurring compiler diagnostics from saved ReDexter runs without rebuilding."""
import argparse
import json
from collections import defaultdict
from pathlib import Path


def prefix(package):
    return ".".join(package.lower().split(".")[:2])


def placeholder_lines(attempt):
    """Count locations once when javac reports both question marks."""
    diagnostic = attempt / "deterministic.json"
    if not diagnostic.is_file():
        return None
    name = json.loads(diagnostic.read_text()).get("log")
    if not name:
        return None
    log = attempt / Path(name).name
    if not log.is_file():
        return None
    lines = log.read_text(errors="replace").splitlines()
    return len({line for line, snippet in zip(lines, lines[1:])
                if ".java:" in line and ": error: illegal start of expression" in line
                and "??" in snippet})


def overlap(directory):
    snapshot = json.loads((directory / "summary.json").read_text())
    issues = defaultdict(dict)
    families = {}
    placeholders = {}
    completed = blocked = 0
    for row in snapshot["apps"]:
        if not row.get("job"):
            continue
        attempt = directory / row["sha256"] / Path(row["job"]).name
        report = json.loads((attempt / "report.json").read_text())
        if report["sha256"] != row["sha256"] or report["status"] != row["status"]:
            raise ValueError(f"Evidence mismatch for {row['app_id']}")
        completed += 1
        package = report.get("package") or row.get("package")
        if package:
            families[row["app_id"]] = prefix(package)
        if report["clean_source_build"]:
            continue
        blocked += 1
        count = placeholder_lines(attempt)
        if count is not None:
            placeholders[row["app_id"]] = count
        diagnostics = attempt / "deterministic.json"
        if diagnostics.exists():
            for message, count in json.loads(diagnostics.read_text())["groups"].items():
                issues[message][row["app_id"]] = count
    ranked = []
    for message, counts in issues.items():
        namespaces = sorted({families[k] for k in counts if k in families})
        ranked.append(dict(message=message, namespaces=namespaces, app_count=len(counts),
                           occurrences=sum(counts.values()), by_app=counts))
    ranked.sort(key=lambda g: (-len(g["namespaces"]), -g["app_count"], -g["occurrences"], g["message"]))
    return dict(enrolled=len(snapshot["apps"]), reports=completed, blocked=blocked,
                placeholder_lines_by_app=placeholders, diagnostics=ranked)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(overlap(args.directory), indent=2))
