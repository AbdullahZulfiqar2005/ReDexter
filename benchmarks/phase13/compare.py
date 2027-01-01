"""Compare two private no-edit runs and print aggregate timings only."""
import argparse
from hashlib import sha256
import json
from pathlib import Path


def compare(before, after):
    roots = before, after

    def read(file):
        return [json.loads((root / file).read_bytes()) for root in roots]

    a, b = read("report.json")
    for key in ("input_sha256", "classes", "methods", "projection", "dex", "strict",
                "different_files", "differences"):
        if a[key] != b[key]:
            raise ValueError(f"comparison changed {key}")
    for root, report in zip(roots, (a, b)):
        if report["token_edits"] != 0 or (root / "changes.diff").stat().st_size:
            raise ValueError("expected two no-edit runs")
        if not all(report[key] for key in ("signature_verified", "payload_verified", "export_verified")):
            raise ValueError("missing verification")
        if sha256((root / "rebuilt.apk").read_bytes()).hexdigest() != report["apk_sha256"]:
            raise ValueError("APK differs from report")
    for file in ("project/project.json", "mismatches.txt"):
        if (before / file).read_bytes() != (after / file).read_bytes():
            raise ValueError(f"different {file}")
    old, new = read("timings.json")
    first, second = old["elapsed_seconds"], new["elapsed_seconds"]
    print(f"{len(b['dex'])} matching DEX hashes, {b['classes']} classes, strict {b['strict']}")
    print(f"Elapsed {first:.2f}s -> {second:.2f}s, {first/second:.2f}x, saved {first-second:.2f}s")
    for scope in ("worker", "local"):
        for stage in old[scope]:
            if stage in new[scope]:
                x, y = old[scope][stage], new[scope][stage]
                print(f"{stage:42} {x:9.2f} {y:9.2f} {x-y:+9.2f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    compare(args.before, args.after)
